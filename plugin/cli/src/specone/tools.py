"""Place the portable specone skills for each AI tool (spec: INSTALL-ANY-TOOL).

`specone init --tools claude,codex` puts one `specone-<skill>` folder per specone
skill into the project skills folder each tool documents. A target is a
relative symlink to the portable skill when specone sits inside the project
(a git submodule), so a specone update reaches every tool; it is a copy when
specone is outside the project or a symlink cannot be made. A target that
already exists is reported `unchanged` when it is exactly what specone would
write, else `conflict`, and is never changed (AC03), except an untouched copy
of an earlier release, which is `update`d (SKILL-UPGRADE), and, with
`--replace-skills`, a conflicting real folder, which is replaced after its old
copy moves to `.specone/backup/skills/` (INIT-CONFLICT-HELP). A folder of a
skill an earlier release shipped and this one does not is removed when it is
untouched, else reported as a conflict that `--replace-skills` moves to the
backup (SKILL-CLEANUP). Only `specone-*` entries are looked at, so the skills
of Spec Kit (`speckit-*`), Superpowers or a team stay untouched.

This module defines no `register`: it is not a command; `init` uses it.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from specone.command import SpeconeError, UsageError
from specone.project import CONFIG_PATH
from specone.secrets import git, git_text

Method = Literal["link", "copy", "update", "unchanged", "conflict", "remove"]
# One lstat entry of a folder: relative POSIX name, file type, size, mtime in ns.
Listing = tuple[tuple[str, int, int, int], ...]
PREFIX = "specone-"
# INIT-CONFLICT-HELP-AC02: where `--replace-skills` keeps the old copies.
BACKUP_DIR = ".specone/backup/skills"
LEFTOVER_REASON = "leftover of a failed update"
# SKILL-CLEANUP-AC01: the report text for a skill this release no longer ships.
NOT_SHIPPED = "no longer shipped by specone"
# A retired name from the release hash list: one plain folder name, never a path.
RETIRED_NAME_RE = re.compile(r"specone-[A-Za-z0-9._-]+")
SKIP_NAMES = frozenset({"__pycache__", ".DS_Store"})
SKIP_SUFFIXES = (".pyc",)
CHECKED = "2026-12-01"
# A plugin file a skill names as `${CLAUDE_PLUGIN_ROOT}/agents/<f>` or `/templates/<f>`.
# Outside the Claude Code plugin the variable is not filled in, so the portable
# copy ships each named file in its own `references/` folder (Agent Skills).
PLUGIN_FILE_RE = re.compile(rb"\$\{CLAUDE_PLUGIN_ROOT\}/((?:agents|templates)/[A-Za-z0-9._-]+)")
REFERENCES = "references"
# Tools whose docs say they also read `.claude/skills/` (research note section 5).
READS_CLAUDE_SKILLS = ("cursor", "copilot", "cline", "opencode")


@dataclass(frozen=True)
class ToolTarget:
    """One AI tool and the project skills folder its docs name.

    Attributes:
        name: The `--tools` name, for example `codex`.
        folder: The project skills folder, root-relative POSIX.
        source: The official docs page the folder was taken from.
        checked: The date the docs were read, `YYYY-MM-DD`.
        note: A one-line setup note for the text report, or empty.
    """

    name: str
    folder: str
    source: str
    checked: str
    note: str = ""


# Folders from each tool's official docs, read on CHECKED
# (docs/research/plugin-formats.md sections 3 and 5).
TOOLS: tuple[ToolTarget, ...] = (
    ToolTarget(
        "claude",
        ".claude/skills",
        "https://code.claude.com/docs/en/skills",
        CHECKED,
        "Claude Code: with the specone plugin installed, skip claude in --tools "
        "(the skills would show twice); it reads AGENTS.md only without a CLAUDE.md, "
        "so add @AGENTS.md to CLAUDE.md",
    ),
    # The old codex and cursor docs URLs 308-redirect here (checked CHECKED);
    # both pages still name `.agents/skills`.
    ToolTarget("codex", ".agents/skills", "https://learn.chatgpt.com/docs/build-skills", CHECKED),
    ToolTarget(
        "cursor", ".agents/skills", "https://docs.grok.com/build/agents-window/skills", CHECKED
    ),
    ToolTarget(
        "gemini",
        ".agents/skills",
        "https://geminicli.com/docs/cli/skills/",
        CHECKED,
        "Gemini: Antigravity CLI (agy, which replaced Gemini CLI) reads AGENTS.md; "
        "the older Gemini CLI reads it only with the setting context.fileName "
        '= ["AGENTS.md", "GEMINI.md"] in .gemini/settings.json',
    ),
    ToolTarget(
        "antigravity",
        ".agents/skills",
        "https://antigravity.google/docs/skills",
        CHECKED,
        "Antigravity: a second name for the folder gemini uses; Antigravity CLI "
        "(agy) reads .agents/skills/ and AGENTS.md",
    ),
    ToolTarget(
        "copilot",
        ".agents/skills",
        "https://docs.github.com/en/copilot/concepts/agents/about-agent-skills",
        CHECKED,
        "Copilot: VS Code reads the root AGENTS.md only with the setting "
        "chat.useAgentsMdFile turned on",
    ),
)
# More tools (INSTALL-ANY-TOOL Constraints, easy-on-every-platform item 3),
# docs read on CHECKED. Aider has no skills folder: it reads files given with
# `--read` (or `read:` in .aider.conf.yml), so it relies on AGENTS.md.
TOOLS += (
    ToolTarget(
        "windsurf",
        ".agents/skills",
        "https://docs.devin.ai/desktop/cascade/skills",
        CHECKED,
        "Windsurf (Devin Desktop): reads .agents/skills/ and AGENTS.md",
    ),
    ToolTarget(
        "cline",
        ".cline/skills",
        "https://docs.cline.bot/features/skills",
        CHECKED,
        "Cline: reads .cline/skills/ (and .claude/skills/)",
    ),
    ToolTarget(
        "opencode",
        ".agents/skills",
        "https://opencode.ai/docs/skills/",
        CHECKED,
        "OpenCode: reads .agents/skills/ (and .opencode/skills/, .claude/skills/)",
    ),
    ToolTarget(
        "zed",
        ".agents/skills",
        "https://zed.dev/docs/ai/skills",
        CHECKED,
        "Zed: reads .agents/skills/ only in a trusted worktree",
    ),
)
TOOL_NAMES = tuple(t.name for t in TOOLS)


@dataclass(frozen=True)
class ToolItem:
    """One skill folder placed for one tool (AC02, AC03).

    Attributes:
        tool: The tool name.
        path: The target, root-relative POSIX (`.agents/skills/specone-spec`).
        method: `link`, `copy`, `update`, `unchanged`, `conflict` or
            `remove`; before `apply_tools` `link`, `copy`, `update` and
            `remove` are what would be done.
        source: The portable skill folder the target links to or copies.
        planned: For `update`, the copy's file hashes at planning; the target
            must still match them just before the swap (end-review F10).
        leftover: For a `conflict` left by a failed update and a failed undo,
            the staging folder holding the old copy, root-relative POSIX
            (SWAP-ROLLBACK-FAIL-AC02).
        reason: For a `conflict` `--replace-skills` cannot replace, why
            (`a link`, `not a folder`, ...); None for a real folder inside
            the project (INIT-CONFLICT-HELP-AC03).
        backup: For an `update` made by `--replace-skills`, where the old copy
            goes (or went), root-relative POSIX (INIT-CONFLICT-HELP-AC02).
        listing: For that `update`, the target's lstat listing at planning;
            it must be the same just before the move.
        kept: For a fresh `link` or `copy`, a backup folder that still holds
            an old copy of this skill (INIT-CONFLICT-HELP-AC04).
        retired: For a skill this release no longer ships (SKILL-CLEANUP), what
            the target was at planning: `folder`, `link` or `file`; None for a
            current skill.
    """

    tool: str
    path: str
    method: Method
    source: Path
    planned: ReleaseMap | None = field(default=None, compare=False, repr=False)
    leftover: str | None = field(default=None, compare=False, repr=False)
    reason: str | None = field(default=None, compare=False, repr=False)
    backup: str | None = field(default=None, compare=False, repr=False)
    listing: Listing | None = field(default=None, compare=False, repr=False)
    kept: str | None = field(default=None, compare=False, repr=False)
    retired: str | None = field(default=None, compare=False, repr=False)

    def to_dict(self) -> dict[str, str]:
        """Returns the JSON form `{tool, path, method}`, plus `backup` when set."""
        data = {"tool": self.tool, "path": self.path, "method": self.method}
        if self.backup is not None:
            data["backup"] = self.backup
        return data


SKILL_FOLDERS: frozenset[str] = frozenset(t.folder for t in TOOLS)
INIT_ROOT_FILES = frozenset({"AGENTS.md", ".claude/settings.json"})
# Caches and installed packages a test or build run leaves behind (recheck
# round 2 B3). A project without a .gitignore for them still must not count
# them as feature files.
TOOL_OUTPUT_DIRS = frozenset(
    {
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".hypothesis",
        ".tox",
        ".nox",
        "node_modules",
        ".next",
        ".nyc_output",
    }
)
TOOL_OUTPUT_SUFFIXES = (".pyc", ".pyo")
TOOL_OUTPUT_NAMES = frozenset({".DS_Store", "Thumbs.db"})


def is_init_file(rel: str) -> bool:
    """Tells whether `specone init` writes this path (owner plan 2026-12-02, D1).

    Such files never count as feature files: in lane checks, review scopes,
    handoffs and `map --fill`.

    Args:
        rel: A root-relative POSIX path.

    Returns:
        True for `.specone/**`, `AGENTS.md` and a placed `specone-*` skill
        under a tool's skills folder.
    """
    if rel.startswith(".specone/") or rel in INIT_ROOT_FILES:
        return True
    folder, _sep, rest = rel.partition(f"/{PREFIX}")
    return bool(rest) and folder in SKILL_FOLDERS


def is_tool_output(rel: str) -> bool:
    """Tells whether a path is a cache or installed package, not a feature file.

    Such files never count in lane checks, review scopes, handoffs and
    `map --fill` (recheck round 2 B3).

    Args:
        rel: A root-relative POSIX path.

    Returns:
        True for a path inside a cache or `node_modules` folder, a compiled
        Python file, or an OS folder-view file.
    """
    parts = rel.split("/")
    return (
        any(part in TOOL_OUTPUT_DIRS for part in parts[:-1])
        or parts[-1] in TOOL_OUTPUT_NAMES
        or parts[-1].endswith(TOOL_OUTPUT_SUFFIXES)
    )


SPEC_RECORD_FILES = frozenset({"state.json", "metrics.json"})


def is_spec_record(rel: str, specs_dir: str) -> bool:
    """Tells whether a path is a spec's own state or metrics file (D0045).

    Args:
        rel: A root-relative POSIX path.
        specs_dir: The root-relative POSIX specs folder, such as `specs/features`.

    Returns:
        True for `<specs_dir>/<folder>/state.json` or `metrics.json`.
    """
    folder, _sep, name = rel.rpartition("/")
    parent, _sep, leaf = folder.rpartition("/")
    return name in SPEC_RECORD_FILES and bool(leaf) and parent == specs_dir.strip("/")


def not_feature_file(rel: str, specs_dir: str | None = None) -> bool:
    """Tells whether a changed path is never a feature file.

    Args:
        rel: A root-relative POSIX path.
        specs_dir: The root-relative specs folder; with it, a spec's
            `state.json` and `metrics.json` are not feature files either.

    Returns:
        True for a file `specone init` writes, a cache (`is_tool_output`) or a
        spec's own state or metrics file.
    """
    if specs_dir is not None and is_spec_record(rel, specs_dir):
        return True
    return is_init_file(rel) or is_tool_output(rel)


CONFIG_FILE = CONFIG_PATH.as_posix()
"""The project config: its commands drive every proof run, so it is reviewed."""


def not_proof_file(rel: str, specs_dir: str | None = None) -> bool:
    """Tells whether a changed path never counts for review, verify and done.

    Like `not_feature_file`, except that `.specone/config.toml` counts: its
    test, check, lint and typecheck commands drive every proof run
    (PROOF-INPUTS-AC03 to AC05). The quick-lane file count and `map --fill`
    keep using `not_feature_file`.

    Args:
        rel: A root-relative POSIX path.
        specs_dir: The root-relative specs folder, as for `not_feature_file`.

    Returns:
        True when the path is not a feature file and is not the config.
    """
    return rel != CONFIG_FILE and not_feature_file(rel, specs_dir)


def parse_tools(value: str) -> tuple[str, ...]:
    """Parses the `--tools` value (AC02).

    Args:
        value: Comma-separated tool names, lower case; spaces around a name
            are ignored.

    Returns:
        The names in input order, duplicates dropped.

    Raises:
        UsageError: For an empty or unknown name (exit 2), naming the valid ones.
    """
    valid = ", ".join(TOOL_NAMES)
    names: list[str] = []
    for raw in value.split(","):
        name = raw.strip()
        if not name:
            raise UsageError(f"--tools: empty tool name in {value!r}; valid names: {valid}")
        if name not in TOOL_NAMES:
            raise UsageError(f"--tools: unknown tool {name!r}; valid names: {valid}")
        if name not in names:
            names.append(name)
    return tuple(names)


def portable_skills_dir() -> Path:
    """Returns the portable skills shipped with this package (`templates/skills`)."""
    return Path(__file__).parent / "templates" / "skills"


def _skip(path: Path) -> bool:
    """Tells whether a file is a cache file that is never compared or copied."""
    return bool(SKIP_NAMES.intersection(path.parts)) or path.name.endswith(SKIP_SUFFIXES)


LINK_MARK = b"\0symlink\0"


def folder_files(folder: Path) -> dict[str, bytes]:
    """Reads the files of a skill folder, without cache files.

    A symlink below the folder is never followed (its target could be a
    secret outside specone): it is recorded as a marker plus its link text,
    so it never equals a real file.

    Args:
        folder: The folder.

    Returns:
        Relative POSIX path to bytes, sorted by path.
    """
    files: dict[str, bytes] = {}
    for current, dirs, names in os.walk(folder, followlinks=False):
        base = Path(current)
        for name in sorted(dirs + names):
            path = base / name
            rel = path.relative_to(folder)
            if _skip(rel):
                continue
            if path.is_symlink():
                files[rel.as_posix()] = LINK_MARK + os.readlink(path).encode()
            elif path.is_file():
                files[rel.as_posix()] = path.read_bytes()
    return dict(sorted(files.items()))


def symlinks_in(files: dict[str, bytes]) -> list[str]:
    """Names the entries of a `folder_files` result that are symlinks.

    Args:
        files: A `folder_files` result.

    Returns:
        The relative paths of the symlinks, sorted.
    """
    return sorted(p for p, data in files.items() if data.startswith(LINK_MARK))


# INSTALL-ANY-TOOL-AC06: portable copies name commands as other tools call them.
PLUGIN_COMMAND_RE = re.compile(rb"/specone:(<name>|[a-z][a-z-]*)")
# After the commands are rewritten, the plugin's conditional sentence reads
# "write each `specone-<name>` command as the skill `specone-<name>`".
RENAME_SENTENCE_RE = re.compile(
    rb"If this skill is named `specone-[a-z-]+`, write each `specone-<name>` command as"
    rb"\s+the skill `specone-<name>`\."
)
PORTABLE_RULE = (
    b"The CLI may name a command as `/specone:<name>` (the Claude Code plugin\n"
    b"form), `/specone-<name>` or the skill `specone-<name>`; in this tool\n"
    b"always write it as `specone-<name>` with this tool's prefix:\n"
    b"Claude Code: `/specone-<name>`. Codex chat (including Next): `$specone-<name>`.\n"
    b"Other tools: the skill `specone-<name>`. Never prefix CLI commands."
)


def render_portable(skill_dir: Path) -> dict[str, bytes]:
    """Renders the portable copy of one plugin skill (D0028).

    Agent Skills require `name` to equal the folder name, so the copy in
    `specone-<skill>/` gets `name: specone-<skill>`. Its `SKILL.md` also names
    commands the way other tools call them: `/specone:<name>` becomes
    `specone-<name>`, and the plugin's conditional "if this skill is named"
    sentence becomes one plain rule for the CLI's own output
    (INSTALL-ANY-TOOL-AC06). Every other byte and file stays as
    it is. Each plugin file the skill names as
    `${CLAUDE_PLUGIN_ROOT}/agents/<file>` or `.../templates/<file>` is added
    as `references/<file>`, because outside the plugin that variable is not
    filled in (INSTALL-ANY-TOOL-AC02).

    Args:
        skill_dir: A folder `plugin/skills/<skill>/`.

    Returns:
        Relative POSIX path to bytes for the folder `specone-<skill>/`.

    Raises:
        SpeconeError: When the skill folder holds a symlink, or a named plugin
            file is missing or would clash with a file of the skill.
    """
    files = folder_files(skill_dir)
    links = symlinks_in(files)
    if links:
        raise SpeconeError(
            f"refusing symlink(s) in skill {skill_dir.name}: {', '.join(links)}; "
            "replace them with files"
        )
    own = list(files)  # the skill folder's own files, before references are added
    text = files.get("SKILL.md")
    if text is not None:
        plugin_root = skill_dir.parent.parent
        for match in sorted(set(PLUGIN_FILE_RE.findall(text))):
            rel = match.decode()
            source = plugin_root / rel
            dest = f"{REFERENCES}/{Path(rel).name}"
            if source.is_symlink() or not source.is_file():
                raise SpeconeError(
                    f"skill {skill_dir.name} names ${{CLAUDE_PLUGIN_ROOT}}/{rel}, "
                    "which is missing or a symlink"
                )
            data = source.read_bytes()
            if files.get(dest, data) != data:
                raise SpeconeError(f"skill {skill_dir.name}: {dest} clashes with {rel}")
            files[dest] = data
        lines = text.split(b"\n")
        end = lines.index(b"---", 1) if lines and lines[0] == b"---" and b"---" in lines[1:] else 0
        for i in range(1, end):
            if lines[i].startswith(b"name:"):
                lines[i] = f"name: {PREFIX}{skill_dir.name}".encode()
                break
        body = PLUGIN_COMMAND_RE.sub(rb"specone-\1", b"\n".join(lines))
        files["SKILL.md"] = RENAME_SENTENCE_RE.sub(lambda _m: PORTABLE_RULE, body)
        for name in [n for n in own if n.endswith(".md") and n != "SKILL.md"]:
            # The skill's own parts read on demand name commands the same way.
            files[name] = PLUGIN_COMMAND_RE.sub(rb"specone-\1", files[name])
    return dict(sorted(files.items()))


RELEASES_FILE = "skill-releases.json"
ReleaseMap = dict[str, str]


def load_releases(path: Path) -> dict[str, list[ReleaseMap]]:
    """Reads the release hash list shipped with the CLI (SKILL-UPGRADE).

    Args:
        path: The `skill-releases.json` file.

    Returns:
        Skill name to its per-release maps of relative POSIX path to SHA-256;
        `{}` when the file is missing, unreadable, not JSON or the wrong shape,
        so no copy counts as untouched (SKILL-UPGRADE-AC02).
    """
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    for maps in data.values():
        if not isinstance(maps, list):
            return {}
        for release in maps:
            if not isinstance(release, dict) or not all(
                isinstance(v, str) for v in release.values()
            ):
                return {}
    return data


def _raise(exc: OSError) -> None:
    """Raises a listing error `os.walk` would otherwise skip silently."""
    raise exc


def _release_hashes(
    folder: Path, strict: bool = False, *, skip_unlistable: bool = False
) -> ReleaseMap | None:
    """Hashes the exact bytes of each file in a real folder, never following links.

    Cache files (`_skip`) are left out. Only regular files are opened, so a
    FIFO is never read (it would block).

    Args:
        folder: The folder.
        strict: When True, a cache file makes the folder not a release copy
            (SKILL-UPGRADE-AC02: an added file is a conflict).
        skip_unlistable: When True, a subfolder that cannot be listed is
            skipped instead of giving None (the `unchanged` check).

    Returns:
        Relative POSIX path to SHA-256 hex digest, or None when the folder is
        not a real folder, holds a link or a non-regular file, cannot be read,
        or (strict) holds a cache file.
    """
    if folder.is_symlink() or not folder.is_dir():
        return None
    hashes: ReleaseMap = {}
    try:
        for current, dirs, names in os.walk(
            folder, onerror=None if skip_unlistable else _raise, followlinks=False
        ):
            base = Path(current)
            kept = [d for d in dirs if not _skip((base / d).relative_to(folder))]
            if strict and len(kept) != len(dirs):
                return None
            dirs[:] = kept
            for name in dirs:
                if (base / name).is_symlink():
                    return None
            for name in names:
                path = base / name
                rel = path.relative_to(folder)
                if _skip(rel):
                    if strict:
                        return None
                    continue
                if not stat.S_ISREG(os.lstat(path).st_mode):
                    return None
                hashes[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None
    return hashes


def _same_copy(target: Path, source: Path) -> bool:
    """Tells whether a real folder holds exactly the files of the source.

    A target holding a link or a non-regular file (a FIFO) is never equal,
    and such a file is never opened.
    """
    found = _release_hashes(target, skip_unlistable=True)
    if found is None:
        return False
    try:
        wanted = {
            rel: hashlib.sha256(data).hexdigest() for rel, data in folder_files(source).items()
        }
    except OSError:
        return False
    return found == wanted


# A link git wrote as a plain file is one short line; larger files are never read.
LINK_FILE_MAX_BYTES = 4096


def _is_link_file(target: Path, source: Path, real_parent: Path) -> bool:
    """Tells whether a plain file holds exactly the link init would write.

    A clone without symlink support (git `core.symlinks=false`, the Windows
    default) writes each committed link as a small file whose content is the
    link text. That file is the link init placed, not a user's file, so it
    may be replaced by a copy (INSTALL-ANY-TOOL-AC03).

    Args:
        target: The target path.
        source: The portable skill folder.
        real_parent: The resolved folder of the target.

    Returns:
        True for such a file.
    """
    if target.is_symlink() or not target.is_file():
        return False
    try:
        if target.stat().st_size > LINK_FILE_MAX_BYTES:
            return False
        link = os.path.relpath(source, real_parent)
        text = target.read_bytes().decode("utf-8").strip()
    except (OSError, ValueError):
        return False
    return text.replace("\\", "/") == link.replace("\\", "/")


def _plan_one(
    root: Path, rel: str, source: Path, inside: bool, releases: Sequence[ReleaseMap] = ()
) -> Method:
    """Plans one target path: what would be written, or what is already there.

    The target's folder is resolved first: when a symlinked tool folder (for
    example `.agents -> ../elsewhere`) leads outside the project, the item is
    a `conflict` and nothing is written there. A link that does not resolve
    is a `conflict` too. A copy that differs from the current skill but equals
    one of `releases` is `update` (SKILL-UPGRADE-AC01).
    """
    target = root / rel
    real_parent = target.parent.resolve()
    if not real_parent.is_relative_to(root):
        return "conflict"
    if not os.path.lexists(target):
        return "link" if inside else "copy"
    if target.is_symlink():
        try:
            link = os.path.relpath(source, real_parent)
        except ValueError:  # Windows: another drive
            return "conflict"
        same = os.readlink(target) == link and target.exists()
        return "unchanged" if same else "conflict"
    if _is_link_file(target, source, real_parent):
        return "copy"
    if _same_copy(target, source):
        return "unchanged"
    return "update" if _release_hashes(target, strict=True) in releases else "conflict"


def _leftover_staging(root: Path, rel: str) -> str | None:
    """Finds the staging folder a failed update and a failed undo left (SWAP-ROLLBACK-FAIL-AC02).

    Only a target inside the project that is missing or an empty real folder
    counts; only names are listed and folders checked, so no file is opened.

    Args:
        root: The resolved project root.
        rel: The target, root-relative POSIX.

    Returns:
        The first `.<skill>-<suffix>` folder next to the target holding an `old`
        folder, root-relative POSIX, or None.
    """
    target = root / rel
    try:
        if not target.parent.resolve().is_relative_to(root) or (
            os.path.lexists(target)
            and (target.is_symlink() or not target.is_dir() or any(target.iterdir()))
        ):
            return None
        # F3, F4 (CWE-78): only the `tempfile.mkdtemp` form `.<skill>-<suffix>`;
        # another skill's folder or shell syntax never reaches a restore command.
        name = re.compile(rf"\.{re.escape(target.name)}-[a-z0-9_]+")
        found = sorted(
            p.name
            for p in target.parent.glob(f".{target.name}-*")
            if name.fullmatch(p.name) and not (p / "old").is_symlink() and (p / "old").is_dir()
        )
    except OSError:
        return None
    return f"{Path(rel).parent.as_posix()}/{found[0]}" if found else None


def _restore_how(path: str, staging: str) -> str:
    """Says how to move the old copy in `staging` back to `path` (SWAP-ROLLBACK-FAIL F1)."""
    return f"remove {path} if it is an empty folder, then run: mv {staging}/old {path}"


def _restore_step(path: str, staging: str) -> str:
    """Says how to put back the old copy a double failure left in `staging`."""
    return (
        f"a failed update left {path} missing or empty and its old copy in {staging}/old; "
        + _restore_how(path, staging)
    )


def _planned_hashes(root: Path, rel: str, method: Method) -> ReleaseMap | None:
    """Returns the hashes an `update` target had at planning, else None."""
    return _release_hashes(root / rel, strict=True) if method == "update" else None


def utc_stamp() -> str:
    """Returns the current UTC time as `YYYYMMDDTHHMMSSZ` (tests patch it)."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _flat(rel: str) -> str:
    """Returns a target's tool folder with each `/` written as `__` (`.claude__skills`)."""
    return Path(rel).parent.as_posix().replace("/", "__")


def check_backup_dir(root: Path) -> None:
    """Checks that `.specone/backup/skills` and its parents are real folders inside the project.

    A missing folder is fine (it is made when needed). Only the three names
    are looked at; nothing behind a link is read (INIT-CONFLICT-HELP-AC03).

    Args:
        root: The resolved project root.

    Raises:
        SpeconeError: When one is a link, not a folder, or resolves outside
            the project (exit 1).
    """
    parts = Path(BACKUP_DIR).parts
    for n in range(1, len(parts) + 1):
        rel = "/".join(parts[:n])
        path = root / rel
        if not os.path.lexists(path):
            return
        if path.is_symlink():
            why = "is a link"
        elif not path.is_dir():
            why = "is not a folder"
        elif not path.resolve().is_relative_to(root):
            why = "resolves outside the project"
        else:
            continue
        raise SpeconeError(
            f"cannot keep old skill copies: {rel} {why}; make it a real folder inside "
            "the project (or remove it), then run init again; nothing was replaced"
        )


def _free_backup(root: Path, stamp: str) -> str:
    """Returns the first backup folder name not taken: `<stamp>`, `<stamp>-2`, ..."""
    name, n = stamp, 1
    while os.path.lexists(root / BACKUP_DIR / name):
        n += 1
        name = f"{stamp}-{n}"
    return f"{BACKUP_DIR}/{name}"


def _listing(folder: Path) -> Listing | None:
    """Lists every entry below a real folder by lstat, never following links.

    File contents are not read, so links and FIFOs are safe (INIT-CONFLICT-HELP
    Constraints).

    Returns:
        Sorted (name, type, size, mtime) entries, or None when the folder is
        not a real folder or a part of it cannot be listed.
    """
    entries: list[tuple[str, int, int, int]] = []
    try:
        if not stat.S_ISDIR(os.lstat(folder).st_mode):
            return None
        for current, dirs, names in os.walk(folder, onerror=_raise, followlinks=False):
            for name in (*dirs, *names):
                path = Path(current) / name
                info = os.lstat(path)
                rel = path.relative_to(folder).as_posix()
                entries.append((rel, stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns))
    except OSError:
        return None
    return tuple(sorted(entries))


def _conflict_reason(root: Path, rel: str) -> str | None:
    """Says why a conflict cannot be replaced, or None for a real folder inside the project."""
    target = root / rel
    if not target.parent.resolve().is_relative_to(root):
        return "outside the project"
    if target.is_symlink():
        return "a link"
    if not target.is_dir():
        return "not a folder"
    return None


def _kept_backup(root: Path, rel: str) -> str | None:
    """Finds the newest backup folder holding an old copy of a target (INIT-CONFLICT-HELP-AC04).

    Only folder names are listed; nothing is read when the backup folder is a
    link or not a real folder.
    """
    base = root / BACKUP_DIR
    try:
        check_backup_dir(root)
        if not base.is_dir():
            return None
        name = Path(rel).name
        found = sorted(
            p.name
            for p in base.iterdir()
            if not p.is_symlink()
            and p.is_dir()
            and not (p / _flat(rel)).is_symlink()
            and (p / _flat(rel) / name).is_dir()
        )
    except (OSError, SpeconeError):
        return None
    return f"{BACKUP_DIR}/{found[-1]}/{_flat(rel)}/{name}" if found else None


def _retired_listing(folder: Path) -> Listing | None:
    """The lstat listing of a retired folder, or of the folder alone when a part cannot be listed.

    A retired folder that cannot be listed is still moved whole by
    `--replace-skills` (SKILL-CLEANUP Constraints), so its own lstat entry is
    the re-check then.
    """
    listing = _listing(folder)
    if listing is not None:
        return listing
    try:
        info = os.lstat(folder)
    except OSError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        return None
    return (("", stat.S_IFMT(info.st_mode), info.st_size, info.st_mtime_ns),)


def _dangling_init_link(target: Path, source: Path, real_parent: Path) -> bool:
    """Tells whether a link holds init's exact link text and points nowhere (SKILL-CLEANUP-AC03)."""
    try:
        return os.readlink(target) == os.path.relpath(source, real_parent) and not target.exists()
    except (OSError, ValueError):  # ValueError: Windows, another drive
        return False


def _plan_retired(
    root: Path, tool: str, rel: str, source: Path, known: Sequence[ReleaseMap]
) -> ToolItem:
    """Plans one existing target of a retired skill (SKILL-CLEANUP-AC01 to AC03).

    Args:
        root: The resolved project root.
        tool: The tool name.
        rel: The target, root-relative POSIX; it exists.
        source: Where the skill would be in the current skills folder (it is not).
        known: The skill's per-release hash maps.

    Returns:
        A `remove` item for an untouched copy, an empty folder, or init's own
        dangling link (or link file); else a `conflict`, with `reason` for a
        link or a file, and the lstat listing for a real folder.
    """
    target = root / rel
    real_parent = target.parent.resolve()
    item = ToolItem(tool, rel, "conflict", source)
    if target.is_symlink():
        if _dangling_init_link(target, source, real_parent):
            return replace(item, method="remove", retired="link")
        return replace(item, reason="a link")
    if not target.is_dir():
        if _is_link_file(target, source, real_parent):
            return replace(item, method="remove", retired="file")
        return replace(item, reason="not a folder")
    hashes = _release_hashes(target, strict=True)
    if hashes is not None and (not hashes or hashes in known):
        return replace(item, method="remove", retired="folder", planned=hashes)
    listing = _retired_listing(target)
    reason = None if listing is not None else "cannot be listed"
    return replace(item, retired="folder", listing=listing, reason=reason)


def plan_tools(
    root: Path, names: Sequence[str], skills_dir: Path, replace_skills: bool = False
) -> tuple[ToolItem, ...]:
    """Plans one item per tool and portable skill, without writing (AC02, AC03).

    With `replace_skills`, a conflict that is a real folder inside the project
    is planned as `update` with a backup path (INIT-CONFLICT-HELP-AC02); every
    other conflict gets its reason (AC03). After each tool's current skills
    come its existing targets of retired skills, sorted by name: `remove`, or
    a `conflict` that `replace_skills` turns into `remove` with a backup path
    (SKILL-CLEANUP); a tool folder that resolves outside the project is not
    looked at.

    Args:
        root: The project root.
        names: Tool names from `parse_tools`.
        skills_dir: The folder holding the `specone-*` portable skills.
        replace_skills: Whether `--replace-skills` was given.

    Returns:
        Items in tool order, then skill order; a path shared by two tools,
        or a retired target reached through two tool folders, gets the same
        method for both.

    Raises:
        SpeconeError: With `replace_skills`, when the backup folder is a link,
            not a folder or outside the project (exit 1, nothing written).
    """
    base = root.resolve()
    source_dir = skills_dir.resolve()
    inside = source_dir.is_relative_to(base)
    skills = sorted(
        p.name for p in source_dir.iterdir() if p.name.startswith(PREFIX) and p.is_dir()
    )
    releases = load_releases(source_dir.parent / RELEASES_FILE)
    retired = sorted(n for n in releases if RETIRED_NAME_RE.fullmatch(n) and n not in skills)
    table = {t.name: t for t in TOOLS}
    planned: dict[str, ToolItem] = {}
    retired_real: dict[Path, ToolItem] = {}  # SKILL-CLEANUP: one plan per real target
    backups: dict[Path, str] = {}  # one backup per real target folder
    backup_root: str | None = None
    items: list[ToolItem] = []

    def backup_path(rel: str, skill: str) -> str:
        nonlocal backup_root
        if backup_root is None:
            check_backup_dir(base)
            backup_root = _free_backup(base, utc_stamp())
        real = (base / rel).parent.resolve() / skill
        return backups.setdefault(real, f"{backup_root}/{_flat(rel)}/{skill}")

    for name in names:
        for skill in skills:
            rel = f"{table[name].folder}/{skill}"
            source = source_dir / skill
            if rel not in planned:
                # SWAP-ROLLBACK-FAIL-AC02: a skill left broken by a double failure
                # is a conflict, never written again.
                leftover = _leftover_staging(base, rel)
                known = tuple(releases.get(skill, ()))
                method: Method = (
                    "conflict" if leftover else _plan_one(base, rel, source, inside, known)
                )
                item = ToolItem(name, rel, method, source, _planned_hashes(base, rel, method))
                if method == "conflict":
                    reason = LEFTOVER_REASON if leftover else _conflict_reason(base, rel)
                    listing = None if reason else _listing(base / rel)
                    if reason is None and listing is None:
                        reason = "cannot be listed"
                    item = replace(item, leftover=leftover, reason=reason, listing=listing)
                    if reason is None and replace_skills:
                        item = replace(item, method="update", backup=backup_path(rel, skill))
                elif method in ("link", "copy"):
                    item = replace(item, kept=_kept_backup(base, rel))
                planned[rel] = item
            items.append(replace(planned[rel], tool=name))
        folder = (base / table[name].folder).resolve()
        if not folder.is_relative_to(base):  # SKILL-CLEANUP: never listed or read
            continue
        for skill in retired:
            rel = f"{table[name].folder}/{skill}"
            if rel not in planned:
                if not os.path.lexists(base / rel):
                    continue
                real = folder / skill
                if real not in retired_real:
                    item = _plan_retired(
                        base, name, rel, source_dir / skill, tuple(releases[skill])
                    )
                    if item.method == "conflict" and item.reason is None and replace_skills:
                        item = replace(item, method="remove", backup=backup_path(rel, skill))
                    retired_real[real] = item
                planned[rel] = replace(retired_real[real], path=rel)
            items.append(replace(planned[rel], tool=name))
    return tuple(items)


def _inside_parent(root: Path, item: ToolItem) -> Path:
    """Returns the resolved folder of an item's target.

    Raises:
        SpeconeError: When that folder resolves outside the project.
    """
    real_parent = (root / item.path).parent.resolve()
    if not real_parent.is_relative_to(root):
        raise SpeconeError(f"{Path(item.path).parent.as_posix()} resolves outside the project")
    return real_parent


def _copy_skill(source: Path, dest: Path) -> None:
    """Copies a skill folder, keeping links and leaving cache files out."""
    shutil.copytree(
        source, dest, symlinks=True, ignore=shutil.ignore_patterns(*SKIP_NAMES, "*.pyc")
    )


def _write(root: Path, item: ToolItem, symlink: Callable[..., None]) -> Method:
    """Writes one target: a relative link, or a copy when linking fails."""
    target = root / item.path
    real_parent = _inside_parent(root, item)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SpeconeError(f"cannot create {Path(item.path).parent.as_posix()}: {exc}") from exc
    if _is_link_file(target, item.source, real_parent):
        try:
            target.unlink()
        except OSError as exc:
            raise SpeconeError(f"cannot replace {item.path}: {exc}") from exc
    if item.method == "link":
        try:
            symlink(
                os.path.relpath(item.source, real_parent), str(target), target_is_directory=True
            )
            return "link"
        except (OSError, ValueError):
            pass
    try:
        _copy_skill(item.source, target)
    except OSError as exc:
        raise SpeconeError(f"cannot copy {item.path}: {exc}") from exc
    return "copy"


def _swap(
    source: Path,
    target: Path,
    fail: Callable[[OSError], SpeconeError],
    aside: Callable[[Path], Path],
    both_failed: Callable[[OSError, Path, Path], SpeconeError],
    undo: Callable[[], None] = lambda: None,
) -> Path:
    """Puts a new skill copy in place of `target`: the one staging, swap and undo flow.

    Shared by `_update` (SKILL-UPGRADE-AC01) and `_replace`
    (INIT-CONFLICT-HELP-AC04). The new copy is written into a hidden folder
    next to the target first; `aside` checks the target again and moves the
    old copy away; the new copy is moved into place. A failure before the
    old copy moved leaves it in place; a failed move into place moves it
    back. The staging folder is removed on every failure except a failed
    undo, which `both_failed` reports.

    Args:
        source: The current skill folder.
        target: The target folder, under its resolved parent.
        fail: Builds the error for a failed step.
        aside: Checks the target and moves the old copy; returns where it went.
        both_failed: Builds the error when the move into place and the undo fail.
        undo: Cleans up after a failure that left the old copy in place.

    Returns:
        The staging folder, still to be removed by the caller.

    Raises:
        SpeconeError: When a step fails (exit 1).
    """
    try:
        staging = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    except OSError as exc:
        raise fail(exc) from exc
    new = staging / "new"
    try:
        _copy_skill(source, new)
        old = aside(staging)
    except SpeconeError:
        shutil.rmtree(staging, ignore_errors=True)
        undo()
        raise
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        undo()
        raise fail(exc) from exc
    try:
        os.replace(new, target)
    except OSError as exc:
        try:
            os.replace(old, target)
        except OSError:
            raise both_failed(exc, staging, old) from exc
        shutil.rmtree(staging, ignore_errors=True)
        undo()
        raise fail(exc) from exc
    return staging


def _update(root: Path, item: ToolItem, updated: Sequence[str] = ()) -> Method:
    """Replaces an untouched old copy with the current skill (SKILL-UPGRADE-AC01).

    The new copy is written into a hidden folder next to the target first;
    then the old copy is moved aside, the new one moved into place and the
    old one removed. On a failure the old copy is put back and no hidden
    folder is left. When only the removal fails, the new skill stays in
    place and the error names the hidden folder left behind. Just before the
    swap the target is checked again against its hashes at planning; a copy
    changed since planning, even to another release, is left as it is
    (end-review F10). When the swap and the undo both fail, the hidden
    folder is kept and the error says how to restore the old copy
    (SWAP-ROLLBACK-FAIL-AC01).

    Args:
        root: The resolved project root.
        item: The `update` item.
        updated: The paths already updated in this run, for that error.

    Raises:
        SpeconeError: When the target changed since planning, or the
            copy, the swap or the removal fails (exit 1).
    """
    real_parent = _inside_parent(root, item)
    target = real_parent / Path(item.path).name

    def fail(exc: OSError) -> SpeconeError:
        return SpeconeError(f"cannot update {item.path}: {exc}")

    def aside(staging: Path) -> Path:
        current = _release_hashes(target, strict=True)
        if item.planned is None or current != item.planned:
            raise SpeconeError(f"cannot update {item.path}: it changed since planning")
        old = staging / "old"
        os.replace(target, old)
        return old

    def both_failed(exc: OSError, staging: Path, old: Path) -> SpeconeError:
        rel = f"{Path(item.path).parent.as_posix()}/{staging.name}"
        return SpeconeError(
            f"cannot update {item.path}: {exc.strerror or exc}; putting the old copy "
            f"back failed too; {rel} is kept with the old copy in {rel}/old and the "
            f"new one in {rel}/new\n"
            f"to restore: {_restore_how(item.path, rel)}\n"
            f"already updated in this run: {', '.join(updated) or 'none'}"
        )

    staging = _swap(item.source, target, fail, aside, both_failed)
    try:
        shutil.rmtree(staging)
    except OSError as exc:
        raise SpeconeError(
            f"updated {item.path} but cannot remove the old copy in {staging}: {exc}"
        ) from exc
    return "update"


@dataclass
class _Backups:
    """The one backup folder of a `--replace-skills` run (INIT-CONFLICT-HELP-AC02).

    It is made with an exclusive mkdir when the first old copy moves; a taken
    name gets the next suffix, so an earlier backup is never merged into.
    `clean` removes the empty folders this run made after a failure.
    """

    root: Path
    made: str | None = None
    created: list[Path] = field(default_factory=list)

    def _mkdir(self, path: Path) -> None:
        os.mkdir(path)
        self.created.append(path)

    def folder(self, planned: str, flat: str) -> str:
        """Makes (once) the backup folder and its flattened tool folder.

        Args:
            planned: The backup folder named at planning, root-relative.
            flat: The flattened tool folder.

        Returns:
            The backup folder really used, root-relative POSIX.
        """
        if self.made is None:
            check_backup_dir(self.root)
            parts = Path(BACKUP_DIR).parts
            for n in range(1, len(parts) + 1):
                path = self.root.joinpath(*parts[:n])
                if not os.path.lexists(path):
                    self._mkdir(path)
            # The planned name may already carry a suffix (`<stamp>-3`): count on
            # from it, never stack a second one (`<stamp>-3-2`).
            name = Path(planned).name
            stamp, _, suffix = name.partition("-")
            n = int(suffix) if suffix.isdigit() else 1
            while True:
                try:
                    self._mkdir(self.root / BACKUP_DIR / name)
                    break
                except FileExistsError:
                    n += 1
                    name = f"{stamp}-{n}"
            self.made = f"{BACKUP_DIR}/{name}"
        flat_dir = self.root / self.made / flat
        if not os.path.lexists(flat_dir):
            self._mkdir(flat_dir)
        return self.made

    def clean(self) -> None:
        """Removes the folders this run made that are still empty, newest first."""
        for path in reversed(self.created):
            with contextlib.suppress(OSError):
                os.rmdir(path)
        self.created = [p for p in self.created if os.path.lexists(p)]
        if self.made is not None and not os.path.lexists(self.root / self.made):
            self.made = None


def _replace(
    root: Path, item: ToolItem, backup_plan: str, backups: _Backups, done: Sequence[str]
) -> str:
    """Replaces a conflicting copy, keeping the old one in the backup folder (INIT-CONFLICT-HELP).

    The flow is `_update`'s: the new copy goes into a hidden staging folder
    next to the target first; the target's lstat listing is checked against
    the one taken at planning; the old folder is moved whole into the backup
    with one `os.replace` (links inside it are moved, never followed); the
    new one is moved into place. A failure before the old copy moved leaves
    it in place; a failed move into place moves it back; when that fails too
    the error names the backup and the restore line (AC04).

    Args:
        root: The resolved project root.
        item: The `update` item with a `backup`.
        backup_plan: That `backup`, the old copy's path named at planning.
        backups: The run's backup folder.
        done: The paths already replaced or updated in this run, for errors.

    Returns:
        The backup path of the old copy, root-relative POSIX.

    Raises:
        SpeconeError: When the target changed since planning, or a step fails (exit 1).
    """
    real_parent = _inside_parent(root, item)
    target = real_parent / Path(item.path).name
    planned = Path(backup_plan)
    flat = planned.parent.name
    so_far = f"\nalready replaced or updated in this run: {', '.join(done) or 'none'}"
    made = ""

    def fail(exc: OSError) -> SpeconeError:
        return SpeconeError(f"cannot replace {item.path}: {exc}{so_far}")

    def aside(staging: Path) -> Path:
        nonlocal made
        if item.listing is None or _listing(target) != item.listing:
            raise SpeconeError(
                f"cannot replace {item.path}: it changed since planning; it is left as it is"
                + so_far
            )
        made = backups.folder(planned.parent.parent.as_posix(), flat)
        old = root / made / flat / target.name
        os.replace(target, old)
        return old

    def both_failed(exc: OSError, staging: Path, old: Path) -> SpeconeError:
        shutil.rmtree(staging, ignore_errors=True)
        return SpeconeError(
            f"cannot replace {item.path}: {exc.strerror or exc}; putting the old copy "
            f"back failed too; the old copy is kept in {made}\n"
            f"to restore: remove {item.path} if present, then run: "
            f"mv {old.relative_to(root).as_posix()} {item.path}" + so_far
        )

    staging = _swap(item.source, target, fail, aside, both_failed, backups.clean)
    backup = f"{made}/{flat}/{target.name}"
    try:
        shutil.rmtree(staging)
    except OSError as exc:
        rel = f"{Path(item.path).parent.as_posix()}/{staging.name}"
        raise SpeconeError(
            f"replaced {item.path} (old copy in {backup}) but cannot remove {rel}: {exc}"
        ) from exc
    return backup


def _still_retired(target: Path, item: ToolItem, real_parent: Path) -> bool:
    """Checks a retired target again just before it is removed (SKILL-CLEANUP-AC04)."""
    if item.retired == "link":
        return target.is_symlink() and _dangling_init_link(target, item.source, real_parent)
    if item.retired == "file":
        return _is_link_file(target, item.source, real_parent)
    if item.backup is not None:
        return item.listing is not None and _retired_listing(target) == item.listing
    return item.planned is not None and _release_hashes(target, strict=True) == item.planned


def _remove(root: Path, item: ToolItem, backups: _Backups, removed: Sequence[str]) -> str | None:
    """Removes a retired skill's target, or moves it to the backup (SKILL-CLEANUP).

    The target is checked again first; a target changed since planning is
    left as it is. A link (or link file) is deleted. A folder moves with one
    `os.replace`, whole, into a fresh hidden `.<skill>-rm-<suffix>` folder
    next to it, which is then deleted, so the skill's name is never left
    half-deleted; with a backup it moves into the run's backup folder instead.

    Args:
        root: The resolved project root.
        item: The `remove` item.
        backups: The run's backup folder.
        removed: The paths already removed in this run, for errors.

    Returns:
        The backup path of the old copy, root-relative POSIX, or None.

    Raises:
        SpeconeError: When the target changed since planning, or a step fails
            (exit 1); a failed step before the move leaves the target in place.
    """
    real_parent = _inside_parent(root, item)
    target = real_parent / Path(item.path).name
    so_far = f"\nalready removed in this run: {', '.join(removed) or 'none'}"
    if not _still_retired(target, item, real_parent):
        raise SpeconeError(
            f"cannot remove {item.path}: it changed since planning; it is left as it is" + so_far
        )
    if item.backup is not None:
        planned = Path(item.backup)
        flat = planned.parent.name
        try:
            made = backups.folder(planned.parent.parent.as_posix(), flat)
            os.replace(target, root / made / flat / target.name)
        except (OSError, SpeconeError) as exc:
            backups.clean()
            raise SpeconeError(f"cannot remove {item.path}: {exc}" + so_far) from exc
        return f"{made}/{flat}/{target.name}"
    if item.retired != "folder":
        try:
            os.unlink(target)
        except OSError as exc:
            raise SpeconeError(f"cannot remove {item.path}: {exc}" + so_far) from exc
        return None
    try:
        staging = Path(tempfile.mkdtemp(prefix=f".{target.name}-rm-", dir=real_parent))
    except OSError as exc:
        raise SpeconeError(f"cannot remove {item.path}: {exc}" + so_far) from exc
    try:
        os.replace(target, staging / target.name)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.rmdir(staging)
        raise SpeconeError(f"cannot remove {item.path}: {exc}" + so_far) from exc
    try:
        shutil.rmtree(staging)
    except OSError as exc:
        rel = f"{Path(item.path).parent.as_posix()}/{staging.name}"
        raise SpeconeError(
            f"removed {item.path} but cannot delete {rel}: {exc}; it holds only the "
            f"old copy and can be deleted" + so_far
        ) from exc
    return None


def apply_tools(
    root: Path, items: Sequence[ToolItem], symlink: Callable[..., None] = os.symlink
) -> tuple[ToolItem, ...]:
    """Writes the planned `link`, `copy` and `update` items, each path once (AC02).

    An item with a `backup` replaces a conflicting copy (INIT-CONFLICT-HELP-AC02);
    one real folder reached by two paths is replaced once. The `remove` items
    run after every write, so a failed write removes nothing (SKILL-CLEANUP-AC04);
    one real target reached by two paths is removed once.

    Args:
        root: The project root.
        items: Items from `plan_tools`.
        symlink: The function that makes a link (tests pass one that fails).

    Returns:
        The items with the method each write really used (and the backup
        really used); `unchanged` and `conflict` items are returned as they
        are and nothing is touched.

    Raises:
        SpeconeError: When a folder cannot be created, copied, updated or
            removed (exit 1).
    """
    base = root.resolve()
    done: dict[str, Method] = {}
    kept: dict[str, str] = {}
    real_done: dict[Path, str] = {}
    history: list[str] = []
    backups = _Backups(base)
    for item in items:
        if item.method == "remove":
            continue
        if item.backup is not None and item.path not in done:
            real = _inside_parent(base, item) / Path(item.path).name
            if real not in real_done:
                real_done[real] = _replace(base, item, item.backup, backups, history)
                history.append(f"{item.path} (old copy in {real_done[real]})")
            done[item.path], kept[item.path] = "update", real_done[real]
        elif item.method == "update" and item.path not in done:
            done[item.path] = _update(base, item, history)
            history.append(item.path)
        elif item.method in ("link", "copy") and item.path not in done:
            done[item.path] = _write(base, item, symlink)
    removed: list[str] = []
    real_removed: dict[Path, str | None] = {}
    for item in items:
        if item.method != "remove" or item.path in done:
            continue
        real = _inside_parent(base, item) / Path(item.path).name
        if real not in real_removed:
            real_removed[real] = _remove(base, item, backups, removed)
            removed.append(item.path)
        done[item.path] = "remove"
        if real_removed[real] is not None:
            kept[item.path] = str(real_removed[real])
    return tuple(
        replace(i, method=done.get(i.path, i.method), backup=kept.get(i.path, i.backup))
        for i in items
    )


# One `git check-ignore -v` line: `<source>:<line>:<pattern><TAB><path>`.
CHECK_IGNORE_RE = re.compile(r"^(.*?):(\d+):(.*)\t(.*)$")


def ignored_warning(
    root: Path, items: Sequence[ToolItem], extra: Sequence[str]
) -> dict[str, Any] | None:
    """Warns when git ignores the paths init wrote, so `git add` skips them.

    A rule such as `skills/` in a project `.gitignore` also matches
    `.agents/skills/`, and the placed skills then never reach a clone. Runs
    `git check-ignore` only; outside a git repository or without git there
    is no warning.

    Args:
        root: The project root.
        items: The placed (or planned) skill items.
        extra: Other root-relative paths init writes (`.specone`, `AGENTS.md`).

    Returns:
        A `tools_ignored` warning in the `specone.init/1` form, or None.
    """
    shown: dict[str, str] = {}
    for rel in extra:
        shown[rel] = rel
    for item in items:
        if item.method != "conflict":
            shown[item.path] = f"{item.path.rsplit('/', 1)[0]}/{PREFIX}*"
    if not shown:
        return None
    out = git(root, "check-ignore", "-v", "--", *shown)  # exit 1 (none ignored) is None
    rules: dict[str, str] = {}
    sources: list[str] = []
    for raw in os.fsdecode(out or b"").splitlines():
        match = CHECK_IGNORE_RE.match(raw)
        if match is None:
            continue
        source, line, pattern, path = match.groups()
        if pattern.startswith("!") or path not in shown:
            continue
        rules.setdefault(shown[path], f"{source}:{line}: {pattern}")
        if source not in sources:
            sources.append(source)
    if not rules:
        return None
    named = ", ".join(f"{path} ({rule})" for path, rule in rules.items())
    return {
        "code": "tools_ignored",
        "app": None,
        "files": sources,
        "message": (
            f"git ignores {named}, so `git add` skips them and clones miss them; "
            "narrow the rule or add a `!<path>` line after it, then check with "
            "`git check-ignore -v <path>`"
        ),
    }


def symlinks_warning(root: Path, items: Sequence[ToolItem]) -> dict[str, Any] | None:
    """Warns when git does not keep the skill links (INSTALL-ANY-TOOL Constraints).

    With `core.symlinks=false` git shows a placed link as changed, and
    `git add -A` would commit a copy for everyone.

    Args:
        root: The project root.
        items: The placed (or planned) skill items.

    Returns:
        A `symlinks_disabled` warning in the `specone.init/1` form, or None
        (no linked skill, outside git, or links allowed).
    """
    paths = sorted({i.path for i in items if i.method == "link"})
    if not paths:
        return None
    value = (git_text(root, "config", "--get", "core.symlinks") or "").lower()
    if value not in ("false", "no", "off", "0"):
        return None
    return {
        "code": "symlinks_disabled",
        "app": None,
        "files": paths,
        "message": (
            "git has core.symlinks=false here, so it shows the linked skills as changed "
            "and `git add -A` would replace them with copies for everyone; add only the "
            "paths init prints"
        ),
    }


def duplicate_warning(items: Sequence[ToolItem]) -> dict[str, Any] | None:
    """Warns when Cursor or Copilot would list every specone skill twice.

    Both read `.claude/skills/` as well as `.agents/skills/` (research note
    section 5), so placing `claude` together with either puts each skill in
    two folders they read.

    Args:
        items: The placed (or planned) items.

    Returns:
        A `skills_duplicated` warning in the `specone.init/1` form, or None.
    """
    names = {i.tool for i in items}
    both = [t for t in READS_CLAUDE_SKILLS if t in names]
    if "claude" not in names or not both:
        return None
    readers = " and ".join(both)
    return {
        "code": "skills_duplicated",
        "app": None,
        "files": [],
        "message": (
            f"{readers} also {'read' if len(both) > 1 else 'reads'} .claude/skills/, "
            "so with claude in --tools every "
            f"specone-* skill shows twice there; leave claude or {readers} out of --tools"
        ),
    }


def report_lines(
    items: Sequence[ToolItem],
    dry_run: bool,
    command: str | None = None,
    replace_skills: bool = False,
) -> list[str]:
    """Builds the text report: one line per path with its tools, then notes.

    Args:
        items: The placed (or planned) items.
        dry_run: Whether nothing was written.
        command: The exact `init ... --replace-skills` command for this run
            (INIT-CONFLICT-HELP-AC01), or None.
        replace_skills: Whether `--replace-skills` was given.

    Returns:
        The lines; empty when there are no items.
    """
    if not items:
        return []
    words: dict[str, str] = {
        "link": "would link" if dry_run else "linked",
        "copy": "would copy" if dry_run else "copied",
        "update": "would update" if dry_run else "updated",
        "unchanged": "unchanged",
        "conflict": "conflict",
        "remove": "would remove" if dry_run else "removed",
    }
    paths: dict[str, tuple[ToolItem, list[str]]] = {}
    for item in items:
        paths.setdefault(item.path, (item, []))[1].append(item.tool)
    lines = ["", "skills:"]
    conflicts = False
    for path, (item, tools) in paths.items():
        line = f"  {words[item.method]} {path} ({', '.join(tools)})"
        extra: list[str] = []
        if item.method == "remove" and item.backup:  # SKILL-CLEANUP-AC02
            line += f": old copy {'would be ' if dry_run else ''}kept in {item.backup}"
        elif item.method == "remove":  # SKILL-CLEANUP-AC01
            line += f": {NOT_SHIPPED}"
        elif item.method == "update" and item.backup:  # INIT-CONFLICT-HELP-AC02
            line += f": old copy {'would be ' if dry_run else ''}kept in {item.backup}"
        elif item.kept:  # INIT-CONFLICT-HELP-AC04: the old copy is safe in a backup
            line += f": an old copy is kept in {item.kept}"
        elif item.leftover and replace_skills:  # INIT-CONFLICT-HELP-AC03
            line += f": not replaced ({LEFTOVER_REASON})"
            extra.append(f"    {_restore_step(path, item.leftover)}")
        elif item.leftover:  # SWAP-ROLLBACK-FAIL-AC02
            line += f": not written; {_restore_step(path, item.leftover)}"
        elif item.method == "conflict" and item.reason:
            line += f": not replaced ({item.reason})"
        elif item.method == "conflict" and item.retired:  # SKILL-CLEANUP-AC02
            conflicts = True
            line += f": {NOT_SHIPPED}, and it differs from every release; left as is"
        elif item.method == "conflict":
            conflicts = True
            line += ": exists and differs, left as is"
        lines += [line, *extra]
    if conflicts and command:
        lines.append(
            f"  to replace a conflict: run {command} (the old copy is kept in "
            f"{BACKUP_DIR}/, which you can delete when no longer needed), or remove it "
            "by hand (after saving your changes) and run init again"
        )
    elif conflicts:
        lines.append(
            "  to replace a conflict: remove it (after saving your changes), then run "
            "the same specone init --tools command again"
        )
    placed = {i.tool for i in items if i.method in ("link", "copy")}
    lines += [f"note: {t.note}" for t in TOOLS if t.name in placed and t.note]
    return lines


def _fix_step(item: ToolItem) -> str:
    """Says why a conflict was not replaced and how to fix it by hand (INIT-CONFLICT-HELP-AC01)."""
    head = f"{item.path}: not replaced ({item.reason})"
    if item.reason == "a link":
        return f"{head}; remove the link (what it points to stays) and run init again"
    if item.reason == "not a folder":
        return f"{head}; move the file away (after saving it) and run init again"
    if item.reason == "outside the project":
        folder = Path(item.path).parent.as_posix()
        return (
            f"{head}; {folder} resolves outside the project: make it a real folder "
            "inside the project and run init again"
        )
    return f"{head}; fix its permissions and run init again"


def conflict_warning(
    items: Sequence[ToolItem], command: str | None = None
) -> dict[str, Any] | None:
    """Names the skill targets left as they are because they differ (AC03).

    Init still exits 0 (it never fails on existing files), so scripts and CI
    read this warning to see that some skills were not placed. It names the
    exact `--replace-skills` command when a conflict is a real folder inside
    the project, and each other conflict with its reason and fix
    (INIT-CONFLICT-HELP-AC01).

    Args:
        items: The placed (or planned) items.
        command: The exact `init ... --replace-skills` command for this run, or None.

    Returns:
        A `skills_conflict` warning in the `specone.init/1` form, or None.
    """
    conflicts = [i for i in items if i.method == "conflict"]
    paths = sorted({i.path for i in conflicts})
    if not paths:
        return None
    # SWAP-ROLLBACK-FAIL-AC02: name each leftover staging folder and its restore
    # step; only the other conflicts exist and differ (F2).
    steps = sorted({_restore_step(i.path, i.leftover) for i in conflicts if i.leftover})
    fixes = sorted({_fix_step(i) for i in conflicts if i.reason and not i.leftover})
    differ = sorted({i.path for i in conflicts if not i.leftover and not i.reason})
    if differ:
        how = (
            f"to replace them run: {command} (each old copy is kept in {BACKUP_DIR}/, "
            "which you can delete when no longer needed), or "
            if command
            else ""
        )
        # SKILL-CLEANUP: init never puts back a skill specone no longer ships.
        retired = any(i.retired for i in conflicts if i.path in differ)
        after = (
            "and run init again (a skill specone no longer ships is not put back)"
            if retired
            else "and run init again to replace it"
        )
        fixes.insert(
            0,
            f"{len(differ)} skill folder(s) exist and differ from specone's, so they were "
            f"left as they are; {how}remove one (after saving your changes) {after}",
        )
    message = "\n".join([*fixes, *steps])
    return {"code": "skills_conflict", "app": None, "files": paths, "message": message}


def order_tools(names: Sequence[str]) -> list[str]:
    """Sorts tool names in `TOOLS` order, dropping duplicates and unknown names.

    Args:
        names: Tool names.

    Returns:
        The known names, each once, in table order.
    """
    wanted = set(names)
    return [name for name in TOOL_NAMES if name in wanted]
