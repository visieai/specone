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

import base64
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
PREFIX = "specone-"

BACKUP_DIR = ".specone/backup/skills"
LEFTOVER_REASON = "leftover of a failed update"

NOT_SHIPPED = "no longer shipped by specone"

RETIRED_NAME_RE = re.compile(r"specone-[A-Za-z0-9._-]+")
SKIP_NAMES = frozenset({"__pycache__", ".DS_Store"})
SKIP_SUFFIXES = (".pyc",)
CHECKED = "2026-12-01"



PLUGIN_FILE_RE = re.compile(rb"\$\{CLAUDE_PLUGIN_ROOT\}/((?:agents|templates)/[A-Za-z0-9._-]+)")
REFERENCES = "references"



SKILL_FILE_RE = re.compile(rb"\$\{CLAUDE_PLUGIN_ROOT\}/skills/([A-Za-z0-9_-]+)/")



PART_NOTE = b"Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.\n\n"
SIBLING_CODE_RE = re.compile(rb"`(\.\./specone-[A-Za-z0-9_-]+/[A-Za-z0-9._-]+)`")

READS_CLAUDE_SKILLS = ("cursor", "copilot", "cline", "opencode")


@dataclass(frozen=True)
class ToolTarget:
    "."









    name: str
    folder: str
    source: str
    checked: str
    note: str = ""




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





MARKERS: dict[str, tuple[str, ...]] = {
    "codex": (".codex",),
    "cursor": (".cursor",),
    "gemini": (".gemini",),
    "copilot": (".github/copilot-instructions.md",),
    "windsurf": (".windsurf",),
    "cline": (".clinerules", ".cline"),
    "opencode": ("opencode.json", ".opencode"),
}


def detect_tools(root: Path) -> list[dict[str, str]]:
    "."











    found = []
    for name in TOOL_NAMES:
        marker = next((m for m in MARKERS.get(name, ()) if os.path.exists(root / m)), None)
        if marker is not None:
            found.append({"tool": name, "marker": marker})
    return found


@dataclass(frozen=True)
class ToolItem:
    "."
























    tool: str
    path: str
    method: Method
    source: Path
    planned: ReleaseMap | None = field(default=None, compare=False, repr=False)
    leftover: str | None = field(default=None, compare=False, repr=False)
    reason: str | None = field(default=None, compare=False, repr=False)
    backup: str | None = field(default=None, compare=False, repr=False)
    retired: str | None = field(default=None, compare=False, repr=False)

    def to_dict(self) -> dict[str, str]:
        "."
        data = {"tool": self.tool, "path": self.path, "method": self.method}
        if self.backup is not None:
            data["backup"] = self.backup
        return data


SKILL_FOLDERS: frozenset[str] = frozenset(t.folder for t in TOOLS)
INIT_ROOT_FILES = frozenset({"AGENTS.md", ".claude/settings.json"})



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
    "."











    if rel.startswith(".specone/") or rel in INIT_ROOT_FILES:
        return True
    folder, _sep, rest = rel.partition(f"/{PREFIX}")
    return bool(rest) and folder in SKILL_FOLDERS


def is_tool_output(rel: str) -> bool:
    "."











    parts = rel.split("/")
    return (
        any(part in TOOL_OUTPUT_DIRS for part in parts[:-1])
        or parts[-1] in TOOL_OUTPUT_NAMES
        or parts[-1].endswith(TOOL_OUTPUT_SUFFIXES)
    )


SPEC_RECORD_FILES = frozenset({"state.json", "metrics.json"})


def is_spec_record(rel: str, specs_dir: str) -> bool:
    "."








    folder, _sep, name = rel.rpartition("/")
    parent, _sep, leaf = folder.rpartition("/")
    return name in SPEC_RECORD_FILES and bool(leaf) and parent == specs_dir.strip("/")


def not_feature_file(rel: str, specs_dir: str | None = None) -> bool:
    "."










    if specs_dir is not None and is_spec_record(rel, specs_dir):
        return True
    return is_init_file(rel) or is_tool_output(rel)


CONFIG_FILE = CONFIG_PATH.as_posix()
"""The project config: its commands drive every proof run, so it is reviewed."""


def not_proof_file(rel: str, specs_dir: str | None = None) -> bool:
    "."













    return rel != CONFIG_FILE and not_feature_file(rel, specs_dir)


def parse_tools(value: str) -> tuple[str, ...]:
    "."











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
    "."
    return Path(__file__).parent / "templates" / "skills"


def _skip(path: Path) -> bool:
    "."
    return bool(SKIP_NAMES.intersection(path.parts)) or path.name.endswith(SKIP_SUFFIXES)


LINK_MARK = b"\0symlink\0"


def folder_files(folder: Path) -> dict[str, bytes]:
    "."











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
    "."







    return sorted(p for p, data in files.items() if data.startswith(LINK_MARK))



PLUGIN_COMMAND_RE = re.compile(rb"/specone:(<name>|[a-z][a-z-]*)")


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


def owner_only(path: Path) -> bool:
    "."









    return owner_only_text(path.read_text(encoding="utf-8"))


def owner_only_text(text: str) -> bool:
    "."







    head = text.split("\n---\n", 1)[0]
    return "\ndisable-model-invocation: true\n" in f"{head}\n"


def _portable_commands(skills: Path, text: bytes) -> bytes:
    "."





    def one(match: re.Match[bytes]) -> bytes:
        skill = skills / match.group(1).decode() / "SKILL.md"
        if skill.is_file() and owner_only(skill):
            return match.group(0)
        return PREFIX.encode() + match.group(1)

    return PLUGIN_COMMAND_RE.sub(one, text)


def render_portable(skill_dir: Path) -> dict[str, bytes]:
    "."

























    files = folder_files(skill_dir)
    links = symlinks_in(files)
    if links:
        raise SpeconeError(
            f"refusing symlink(s) in skill {skill_dir.name}: {', '.join(links)}; "
            "replace them with files"
        )
    own = list(files)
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
        body = _portable_commands(skill_dir.parent, b"\n".join(lines))
        body = RENAME_SENTENCE_RE.sub(lambda _m: PORTABLE_RULE, body)
        files["SKILL.md"] = _sibling_links(body)
        for name in [n for n in own if n.endswith(".md") and n != "SKILL.md"]:

            part = _portable_commands(skill_dir.parent, files[name].replace(PART_NOTE, b""))
            files[name] = _sibling_links(part)
    return dict(sorted(files.items()))


def _sibling_links(text: bytes) -> bytes:
    "."
    return SIBLING_CODE_RE.sub(rb"[\1](\1)", SKILL_FILE_RE.sub(rb"../specone-\1/", text))


RELEASES_FILE = "skill-releases.json"
ReleaseMap = dict[str, str]


def load_releases(path: Path) -> dict[str, list[ReleaseMap]]:
    "."










    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    table = data.pop("#", [])
    if not isinstance(table, list):
        return {}
    try:
        numbered = {n: base64.b64decode(f"{h}=", validate=True).hex() for n, h in enumerate(table)}
    except ValueError:
        return {}
    for maps in data.values():
        if not isinstance(maps, list):
            return {}
        for release in maps:
            if isinstance(release, dict):
                for name, value in release.items():
                    if type(value) is int:
                        release[name] = numbered.get(value)
            if not isinstance(release, dict) or not all(
                isinstance(v, str) for v in release.values()
            ):
                return {}
    return data


def _raise(exc: OSError) -> None:
    "."
    raise exc


def _release_hashes(
    folder: Path, strict: bool = False, *, skip_unlistable: bool = False
) -> ReleaseMap | None:
    "."
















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
    "."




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



LINK_FILE_MAX_BYTES = 4096


def _is_link_file(target: Path, source: Path, real_parent: Path) -> bool:
    "."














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
    "."







    target = root / rel
    real_parent = target.parent.resolve()
    if not real_parent.is_relative_to(root):
        return "conflict"
    if not os.path.lexists(target):
        return "link" if inside else "copy"
    if target.is_symlink():
        try:
            link = os.path.relpath(source, real_parent)
        except ValueError:
            return "conflict"
        same = os.readlink(target) == link and target.exists()
        return "unchanged" if same else "conflict"
    if _is_link_file(target, source, real_parent):
        return "copy"
    if _same_copy(target, source):
        return "unchanged"
    return "update" if _release_hashes(target, strict=True) in releases else "conflict"


def _leftover_staging(root: Path, rel: str) -> str | None:
    "."












    target = root / rel
    try:
        if not target.parent.resolve().is_relative_to(root) or (
            os.path.lexists(target)
            and (target.is_symlink() or not target.is_dir() or any(target.iterdir()))
        ):
            return None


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
    "."
    return f"remove {path} if it is an empty folder, then run: mv {staging}/old {path}"


def _restore_step(path: str, staging: str) -> str:
    "."
    return (
        f"a failed update left {path} missing or empty and its old copy in {staging}/old; "
        + _restore_how(path, staging)
    )


def _planned_hashes(root: Path, rel: str, method: Method) -> ReleaseMap | None:
    "."
    return _release_hashes(root / rel, strict=True) if method == "update" else None


def utc_stamp() -> str:
    "."
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _flat(rel: str) -> str:
    "."
    return Path(rel).parent.as_posix().replace("/", "__")


def _backup_root(root: Path, name: str, made: list[Path] | None = None) -> str:
    "."












    parts = Path(BACKUP_DIR).parts
    for n in range(1, len(parts) + 1):
        rel = "/".join(parts[:n])
        path = root / rel
        if not os.path.lexists(path):
            if made is None:
                break
            os.mkdir(path)
            made.append(path)
            continue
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
    stamp, _, suffix = name.partition("-")
    n = int(suffix) if suffix.isdigit() else 1
    while True:
        path = root / BACKUP_DIR / name
        if made is None:
            if not os.path.lexists(path):
                return f"{BACKUP_DIR}/{name}"
        else:
            with contextlib.suppress(FileExistsError):
                os.mkdir(path)
                made.append(path)
                return f"{BACKUP_DIR}/{name}"
        n += 1
        name = f"{stamp}-{n}"


def _backup_move(root: Path, target: Path, planned: str, made: list[Path]) -> str:
    "."







    plan = Path(planned)
    run = next((p for p in made if p.parent == root / BACKUP_DIR), None)
    if run is None:
        run = root / _backup_root(root, plan.parent.parent.name, made)
    flat = run / plan.parent.name
    if not os.path.lexists(flat):
        os.mkdir(flat)
        made.append(flat)
    os.replace(target, flat / target.name)
    return (flat / target.name).relative_to(root).as_posix()


def _clean(made: list[Path]) -> None:
    "."
    for path in reversed(made):
        with contextlib.suppress(OSError):
            os.rmdir(path)
    made[:] = [p for p in made if os.path.lexists(p)]


def _conflict_reason(root: Path, rel: str) -> str | None:
    "."
    target = root / rel
    if not target.parent.resolve().is_relative_to(root):
        return "outside the project"
    if target.is_symlink():
        return "a link"
    if not target.is_dir():
        return "not a folder"
    return None


def _dangling_init_link(target: Path, source: Path, real_parent: Path) -> bool:
    "."
    try:
        return os.readlink(target) == os.path.relpath(source, real_parent) and not target.exists()
    except (OSError, ValueError):
        return False


def _plan_retired(
    root: Path, tool: str, rel: str, source: Path, known: Sequence[ReleaseMap]
) -> ToolItem:
    "."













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
    return replace(item, retired="folder")


def plan_tools(
    root: Path, names: Sequence[str], skills_dir: Path, replace_skills: bool = False
) -> tuple[ToolItem, ...]:
    "."
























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
    retired_real: dict[Path, ToolItem] = {}
    backups: dict[Path, str] = {}
    backup_root: str | None = None
    items: list[ToolItem] = []

    def backup_path(rel: str, skill: str) -> str:
        nonlocal backup_root
        if backup_root is None:
            backup_root = _backup_root(base, utc_stamp())
        real = (base / rel).parent.resolve() / skill
        return backups.setdefault(real, f"{backup_root}/{_flat(rel)}/{skill}")

    for name in names:
        for skill in skills:
            rel = f"{table[name].folder}/{skill}"
            source = source_dir / skill
            if rel not in planned:


                leftover = _leftover_staging(base, rel)
                known = tuple(releases.get(skill, ()))
                method: Method = (
                    "conflict" if leftover else _plan_one(base, rel, source, inside, known)
                )
                item = ToolItem(name, rel, method, source, _planned_hashes(base, rel, method))
                if method == "conflict":
                    reason = LEFTOVER_REASON if leftover else _conflict_reason(base, rel)
                    item = replace(item, leftover=leftover, reason=reason)
                    if reason is None and replace_skills:
                        item = replace(item, method="update", backup=backup_path(rel, skill))
                planned[rel] = item
            items.append(replace(planned[rel], tool=name))
        folder = (base / table[name].folder).resolve()
        if not folder.is_relative_to(base):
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


def outdated_copies(root: Path, names: Sequence[str], skills_dir: Path) -> tuple[int, list[str]]:
    "."


















    base = root.resolve()
    items = plan_tools(base, names, skills_dir)
    present: set[Path] = set()
    for item in items:
        if os.path.lexists(base / item.path):
            present.add((base / item.path).parent.resolve())
    old: set[Path] = set()
    folders: set[str] = set()
    for item in items:
        target = base / item.path
        real_parent = target.parent.resolve()
        if item.method in ("update", "remove"):
            pass
        elif item.method not in ("copy", "link") or os.path.lexists(target):
            continue
        elif real_parent not in present:
            continue
        old.add(real_parent / target.name)
        folders.add(Path(item.path).parent.as_posix())
    return len(old), sorted(folders)


def _inside_parent(root: Path, item: ToolItem) -> Path:
    "."




    real_parent = (root / item.path).parent.resolve()
    if not real_parent.is_relative_to(root):
        raise SpeconeError(f"{Path(item.path).parent.as_posix()} resolves outside the project")
    return real_parent


def _copy_skill(source: Path, dest: Path) -> None:
    "."
    shutil.copytree(
        source, dest, symlinks=True, ignore=shutil.ignore_patterns(*SKIP_NAMES, "*.pyc")
    )


def _write(root: Path, item: ToolItem, symlink: Callable[..., None]) -> Method:
    "."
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
    "."
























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
    "."





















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


def _replace(root: Path, item: ToolItem, made: list[Path], done: Sequence[str]) -> str:
    "."




















    real_parent = _inside_parent(root, item)
    target = real_parent / Path(item.path).name
    so_far = f"\nalready replaced or updated in this run: {', '.join(done) or 'none'}"
    backup = ""

    def fail(exc: OSError) -> SpeconeError:
        return SpeconeError(f"cannot replace {item.path}: {exc}{so_far}")

    def aside(staging: Path) -> Path:
        nonlocal backup
        backup = _backup_move(root, target, str(item.backup), made)
        return root / backup

    def both_failed(exc: OSError, staging: Path, old: Path) -> SpeconeError:
        shutil.rmtree(staging, ignore_errors=True)
        return SpeconeError(
            f"cannot replace {item.path}: {exc.strerror or exc}; putting the old copy "
            f"back failed too; the old copy is kept in "
            f"{old.parent.parent.relative_to(root).as_posix()}\n"
            f"to restore: remove {item.path} if present, then run: "
            f"mv {old.relative_to(root).as_posix()} {item.path}" + so_far
        )

    staging = _swap(item.source, target, fail, aside, both_failed, lambda: _clean(made))
    try:
        shutil.rmtree(staging)
    except OSError as exc:
        rel = f"{Path(item.path).parent.as_posix()}/{staging.name}"
        raise SpeconeError(
            f"replaced {item.path} (old copy in {backup}) but cannot remove {rel}: {exc}"
        ) from exc
    return backup


def _still_retired(target: Path, item: ToolItem, real_parent: Path) -> bool:
    "."
    if item.retired == "link":
        return target.is_symlink() and _dangling_init_link(target, item.source, real_parent)
    if item.retired == "file":
        return _is_link_file(target, item.source, real_parent)
    return item.planned is not None and _release_hashes(target, strict=True) == item.planned


def _remove(root: Path, item: ToolItem, made: list[Path], removed: Sequence[str]) -> str | None:
    "."






















    real_parent = _inside_parent(root, item)
    target = real_parent / Path(item.path).name
    so_far = f"\nalready removed in this run: {', '.join(removed) or 'none'}"
    if item.backup is not None:
        try:
            return _backup_move(root, target, item.backup, made)
        except (OSError, SpeconeError) as exc:
            _clean(made)
            raise SpeconeError(f"cannot remove {item.path}: {exc}" + so_far) from exc
    if not _still_retired(target, item, real_parent):
        raise SpeconeError(
            f"cannot remove {item.path}: it changed since planning; it is left as it is" + so_far
        )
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
    "."




















    base = root.resolve()
    done: dict[str, Method] = {}
    kept: dict[str, str] = {}
    real_done: dict[Path, str] = {}
    history: list[str] = []
    made: list[Path] = []
    for item in items:
        if item.method == "remove":
            continue
        if item.backup is not None and item.path not in done:
            real = _inside_parent(base, item) / Path(item.path).name
            if real not in real_done:
                real_done[real] = _replace(base, item, made, history)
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
            real_removed[real] = _remove(base, item, made, removed)
            removed.append(item.path)
        done[item.path] = "remove"
        if real_removed[real] is not None:
            kept[item.path] = str(real_removed[real])
    return tuple(
        replace(i, method=done.get(i.path, i.method), backup=kept.get(i.path, i.backup))
        for i in items
    )



CHECK_IGNORE_RE = re.compile(r"^(.*?):(\d+):(.*)\t(.*)$")


def ignored_warning(
    root: Path, items: Sequence[ToolItem], extra: Sequence[str]
) -> dict[str, Any] | None:
    "."














    shown: dict[str, str] = {}
    for rel in extra:
        shown[rel] = rel
    for item in items:
        if item.method != "conflict":
            shown[item.path] = f"{item.path.rsplit('/', 1)[0]}/{PREFIX}*"
    if not shown:
        return None
    out = git(root, "check-ignore", "-v", "--", *shown)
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
    "."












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
    "."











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
    "."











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

    paths = {path: entry for path, entry in paths.items() if entry[0].method != "unchanged"}
    if not paths:
        return []
    lines = ["", "skills:"]
    conflicts = False
    for path, (item, tools) in paths.items():
        line = f"  {words[item.method]} {path} ({', '.join(tools)})"
        extra: list[str] = []
        if item.method == "remove" and item.backup:
            line += f": old copy {'would be ' if dry_run else ''}kept in {item.backup}"
        elif item.method == "remove":
            line += f": {NOT_SHIPPED}"
        elif item.method == "update" and item.backup:
            line += f": old copy {'would be ' if dry_run else ''}kept in {item.backup}"
        elif item.leftover and replace_skills:
            line += f": not replaced ({LEFTOVER_REASON})"
            extra.append(f"    {_restore_step(path, item.leftover)}")
        elif item.leftover:
            line += f": not written; {_restore_step(path, item.leftover)}"
        elif item.method == "conflict" and item.reason:
            line += f": not replaced ({item.reason})"
        elif item.method == "conflict" and item.retired:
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
    "."
    head = f"{item.path}: not replaced ({item.reason})"
    if item.reason == "a link":
        return f"{head}; remove the link (what it points to stays) and run init again"
    if item.reason == "not a folder":
        return f"{head}; move the file away (after saving it) and run init again"
    folder = Path(item.path).parent.as_posix()
    return (
        f"{head}; {folder} resolves outside the project: make it a real folder "
        "inside the project and run init again"
    )


def conflict_warning(
    items: Sequence[ToolItem], command: str | None = None
) -> dict[str, Any] | None:
    "."














    conflicts = [i for i in items if i.method == "conflict"]
    paths = sorted({i.path for i in conflicts})
    if not paths:
        return None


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
    "."







    wanted = set(names)
    return [name for name in TOOL_NAMES if name in wanted]
