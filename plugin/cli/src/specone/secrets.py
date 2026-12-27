"""The secret list, its one matcher and the shared file walker (specs: CLI-PROJECT, SECRET-LIST).

Every command that lists project files uses `walk_files`, so no command ever
opens a file that matches the secret list (brief section 14): the built-in
`DENYLIST` plus the project's `[secrets] files`. `secret_match` is the one
matcher; the hook, the deny rules, the walker, the readers and the diff
filters all use it. Standard library only (the review Action's test loads
this file on its own). Always import this module as `specone.secrets`; it is
not the standard library `secrets` module.
"""

from __future__ import annotations

import contextlib
import fnmatch
import functools
import os
import posixpath
import re
import stat
import subprocess
import threading
import time
import tomllib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, TypeVar, cast

T = TypeVar("T")

DENYLIST: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "credentials*",
    ".npmrc",
    ".netrc",
    ".pypirc",
    ".yarnrc.yml",
    ".git-credentials",
    "pip.conf",
    "pip.ini",
    "*.tfvars",
    "*.tfstate",
    ".pgpass",
    ".dockercfg",
    ".docker/config.json",
    ".kube/config",
    "*.jks",
    "*.keystore",
    ".ssh/",
    ".aws/",
    "secrets/",
    # SECRET-LIST-MORE-AC01: token files the GitHub templates and tools' docs name.
    "*.tfvars.json",
    "*.tfstate.*",
    ".terraformrc",
    "terraform.rc",
    "postgresql/pgpass.conf",
    ".yarnrc",
    ".s3cfg",
    # SECURITY-HARDEN-AC03: more key and token files.
    "id_ecdsa*",
    "id_dsa*",
    "*.ppk",
    "*.p8",
    "_netrc",
    ".envrc",
    ".vault-token",
    "gh/hosts.yml",
    "github cli/hosts.yml",
    ".gnupg/",
    ".azure/",
)
"""The built-in secret list (SECRET-LIST-AC01): name patterns (no `/`) match the
file name, path patterns (an inner `/`) the path's last parts, folder patterns
(a trailing `/`) any file whose folder parts include that folder."""

ENV_EXAMPLES: tuple[str, ...] = (".env.example", ".env.sample", ".env.template")
"""Example env files the built-in `.env.*` pattern skips (SECRET-LIST-AC02)."""

KEY_PATTERNS: tuple[str, ...] = (
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    "*.keystore",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "id_dsa*",
    "*.ppk",
    "*.p8",
)
"""Key-type files a `!` entry can never allow (SECRET-LIST-AC04, owner 2026-12-23)."""
KEY_FOLDERS: tuple[str, ...] = (".ssh", ".gnupg")
"""Folders whose files a `!` entry can never allow (SECRET-LIST-AC04, SECURITY-HARDEN-AC03)."""
GUARD_ONLY: tuple[str, ...] = ("github cli/hosts.yml",)
"""Built-in patterns init writes no deny rule for; the guard covers them (SECURITY-HARDEN-AC03)."""

CONFIG_FILE = ".specone/config.toml"
MAX_CONFIG_BYTES = 1_000_000
MAX_SECRET_ENTRIES = 200
MAX_PATTERN_CHARS = 256  # one entry, as written (review F12)
PROTECTED_NAMES = ("spec.md", "design.md", "state.json", "review.sarif")
GLOB_CHARS = "*?["
_DRIVE = re.compile(r"[A-Za-z]:/")

PATTERN_RULE = (
    "`!` takes one exact file path, so a pattern can never open every matching secret file"
)
PATH_RULE = (
    "`!` takes one exact file path inside the project, with no `..`, no leading `/`, "
    "no trailing `/` and no `\\`"
)
KEY_RULE = (
    "`!` never opens a key file (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, "
    "`*.keystore`, `id_rsa*`, `id_ed25519*`, `id_ecdsa*`, `id_dsa*`, `*.ppk`, `*.p8` "
    "or a file under `.ssh/` or `.gnupg/`)"
)
TABLE_ERROR = '[secrets] must be a table, such as `[secrets] files = ["certs/"]`'
LIST_ERROR = (
    '[secrets] files must be a list of file patterns (strings), such as ["certs/", "!pip.conf"]'
)

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        "dist",
        "build",
        "out",
        "coverage",
        ".next",
        ".specone",
    }
)

GIT_TIMEOUT_SECONDS = 60

COMMIT_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
"""A git object name (SHA-1 or SHA-256): check a state-file value with it
before passing it to git, so it can never be read as an option."""
READER_GRACE_SECONDS = 1.0
MAX_TEXT_BYTES = 1_000_000


# The known secret-value formats, each with its kind (SECURITY-CHECKS Glossary):
# masking joins them into one pattern, `specone audit` reports a match by kind.
SECRET_VALUE_KINDS: tuple[tuple[str, str], ...] = (
    ("private-key", r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?-----END [A-Z0-9 ]*-----"),
    ("aws-access-key", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA)[0-9A-Z]{16}\b"),
    ("github-token", r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    ("github-token", r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ("gitlab-token", r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    ("slack-token", r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),
    ("google-api-key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ("stripe-key", r"\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}\b"),
    ("ai-api-key", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"),  # Anthropic / OpenAI
    ("npm-token", r"\bnpm_[A-Za-z0-9]{36}\b"),
    ("jwt", r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
)
SECRET_VALUE_RE = re.compile("|".join(pattern for _kind, pattern in SECRET_VALUE_KINDS), re.DOTALL)


# A quoted value of 8+ characters assigned to a name (CLI-FINDINGS-AC04). The
# name is bounded and has no inner alternation, so matching stays linear on long
# text (for example `key-key-...`); `_SECRET_NAME_RE` then checks that the name
# has key, secret, token or password in it. The name stays, the value becomes `***`.
SECRET_ASSIGN_RE = re.compile(r"""(?<![\w.-])([\w.-]{1,128})(\s*[:=]\s*)(["'])[^"'\r\n]{8,}\3""")
_SECRET_NAME_RE = re.compile(r"(?i)key|secret|token|password")
# An unquoted value of 8+ characters up to the next whitespace (CLI-FINDINGS-AC04):
# `PASSWORD=<value>`, `password: <value>`. It never starts with a quote (the
# quoted form above) or `*` (already masked). Bounded name, one greedy run: linear.
SECRET_UNQUOTED_RE = re.compile(r"""(?<![\w.-])([\w.-]{1,128})(\s*[:=][ \t]*)([^\s"'*]\S{7,})""")


def _mask_assign(match: re.Match[str]) -> str:
    """Masks one assignment's value when its name looks secret (CLI-FINDINGS-AC04)."""
    name, sep, quote = match.group(1), match.group(2), match.group(3)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}{quote}***{quote}"


def _mask_unquoted(match: re.Match[str]) -> str:
    """Masks one unquoted assignment's value when its name looks secret (AC04)."""
    name, sep = match.group(1), match.group(2)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}***"


def mask_secret_values(text: object) -> object:
    """Replaces secret values with `***` (CLI-FINDINGS-AC01, AC04).

    Covers private key blocks, common access key and token formats, and
    quoted values of 8 or more characters, and unquoted values of 8 or more
    characters up to the next whitespace, assigned to a name that contains
    `key`, `secret`, `token` or `password` (any case).

    Args:
        text: The text; any other value is returned unchanged.

    Returns:
        The text with every match replaced by `***`.
    """
    if not isinstance(text, str):
        return text
    masked = SECRET_VALUE_RE.sub("***", text)
    masked = SECRET_ASSIGN_RE.sub(_mask_assign, masked)
    return SECRET_UNQUOTED_RE.sub(_mask_unquoted, masked)


def _path_forms(path: Path) -> list[str]:
    """Returns the text forms of an absolute path: as given, resolved, and with `/`."""
    forms = {str(path), path.as_posix()}
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        resolved = path
    forms |= {str(resolved), resolved.as_posix()}
    return sorted((f for f in forms if len(f.strip("/\\")) > 0), key=len, reverse=True)


_PATH_SEPS = "/\\"
# One separator in a path form: `\\` (escaped, as in JSON output), `/` or `\`.
_SEP_PATTERN = r"(?:\\\\|[/\\])"


def _is_name_char(char: str) -> bool:
    """Tells whether `char` can be part of a file or folder name."""
    return char.isalnum() or char in "_.-~"


def _in_longer_path(text: str, start: int) -> bool:
    """Tells whether the match at `start` is the tail of a longer path.

    A match that starts with a separator is a tail when a name that itself
    follows a separator comes right before it (`/srv` + `/work/proj`); any
    other text before it, such as `/`, `file://`, `-I`, `-L` or `@`, keeps
    it a path of its own. A match that starts with a name (a drive such as
    `C:`) is a tail when a name character or separator comes before it.
    """
    if text[start] not in _PATH_SEPS:
        return start > 0 and (_is_name_char(text[start - 1]) or text[start - 1] in _PATH_SEPS)
    i = start
    while i > 0 and _is_name_char(text[i - 1]):
        i -= 1
    return i < start and i > 0 and text[i - 1] in _PATH_SEPS


def _mask_prefix(text: str, path: Path, mark: str) -> str:
    r"""Writes `mark` for every whole `path` prefix in `text`.

    Each form matches with any mix of `/`, `\` and escaped `\\` separators.
    A prefix matches only when it is not the tail of a longer path and a
    path separator or the end of the name comes after it, so `<path>2` and
    `/srv<path>` are kept.
    """
    for form in _path_forms(path):
        parts = re.split(r"[/\\]+", form)
        pattern = re.compile(_SEP_PATTERN.join(map(re.escape, parts)) + r"(?![\w.\-~])")
        text = pattern.sub(
            lambda m: m.group(0) if _in_longer_path(m.string, m.start()) else mark, text
        )
    return text


def mask_local_paths(
    text: str, root: Path, also: Path | None = None, also_top: Path | None = None
) -> str:
    """Masks local folders in text that is committed (CLI-HARDENING-AC08).

    The project root becomes `<project>` first, then the user's home folder
    `~`. Only a whole path prefix matches: one followed by a path separator
    or the end of the name, so `<root>2` is not changed.

    Args:
        text: The text, such as a test run's full output.
        root: The project root.
        also: Another folder that stands for the project root, such as the
            project inside a clean checkout (CLEAN-RUN-AC01), masked first.
        also_top: The folder above `also` that stands for the git top level
            (the clean checkout's own folder when the project root is below
            the top level); it is written as the real top level, then masked
            like any other path, so a checkout path never shows.

    Returns:
        The masked text.
    """
    if also is not None:
        text = _mask_prefix(text, also, "<project>")
        if also_top is not None and also_top != also:
            try:
                depth = len(also.relative_to(also_top).parts)
            except ValueError:
                depth = 0
            if depth:
                real_top = root.resolve().parents[depth - 1]
                text = _mask_prefix(text, also_top, str(real_top))
    text = _mask_prefix(text, root, "<project>")
    try:
        home = Path.home()
    except (RuntimeError, KeyError):  # no home folder known
        return text
    if home.parent == home:  # never mask a bare `/` or drive root
        return text
    return _mask_prefix(text, home, "~")


@dataclass(frozen=True)
class SecretEntry:
    """One `[secrets] files` entry (SECRET-LIST-AC04).

    Attributes:
        text: The entry as written.
        allow: Whether it starts with `!` (allows one exact file).
        path: For a `!` entry, the lower-case root-relative path it allows.
        steps: For an adding entry, the gitignore pattern as `_glob` steps
            over lower-case text (empty for a `!` entry).
        folder: Whether the entry ends in `/` (a folder).
        anchored: Whether a leading or inner `/` anchors it to the root.
    """

    text: str
    allow: bool
    path: str = ""
    steps: tuple[tuple[str, str], ...] = ()
    folder: bool = False
    anchored: bool = False


@dataclass(frozen=True)
class SecretRules:
    """The secret list of one project: the built-in list plus `[secrets] files`.

    Attributes:
        roots: The project root as given and resolved, POSIX forms; empty
            means the current folder (SECRET-LIST-AC03).
        entries: The entries in config order; no `!` entry while any
            entry is bad (SECRET-LIST-AC05).
        specs_dir: The project's `specs_dir`, for the files specone keeps.
        error: The `secrets_config_invalid` message for the first bad
            entry, or None.
        ignored: Adding entries that match specone's own files there
            (`secrets_entry_ignored`).
        declared: Whether the config has a `secrets` key.
        text: The config file's text as read by `load_rules` ("" when it
            was not read), for the hook's `[secrets]` write check.
    """

    roots: tuple[str, ...] = ()
    entries: tuple[SecretEntry, ...] = ()
    specs_dir: str = "specs/features"
    error: str | None = None
    ignored: tuple[str, ...] = ()
    declared: bool = False
    text: str = ""

    @property
    def adding(self) -> tuple[str, ...]:
        """The adding entries as written, in config order."""
        return tuple(entry.text for entry in self.entries if not entry.allow)


BUILT_IN = SecretRules()
_ACTIVE: list[SecretRules] = []
_MATCHES: dict[tuple[int, bool, str], str | None] = {}
"""`secret_match` results for absolute paths under the active rules with a
root (cleared by `active`), so the walker and the reader check each file once."""
_MAX_MATCHES = 8192


@contextlib.contextmanager
def active(rules: SecretRules) -> Iterator[SecretRules]:
    """Makes `rules` the default of every check while the block runs.

    `cli.main` wraps each command in it with the project's rules, so the
    walker, the readers and every caller apply `[secrets] files`.

    Args:
        rules: The rules.

    Yields:
        The rules.
    """
    _ACTIVE.append(rules)
    _FOLDER_REAL.clear()
    _MATCHES.clear()
    try:
        yield rules
    finally:
        _ACTIVE.pop()
        _FOLDER_REAL.clear()
        _MATCHES.clear()


def current_rules() -> SecretRules:
    """The active rules, or the built-in list with the current folder as root."""
    return _ACTIVE[-1] if _ACTIVE else BUILT_IN


def _root_forms(root: str | os.PathLike[str] | None) -> tuple[str, ...]:
    """The POSIX forms of a root: as given (absolute) and resolved."""
    if root is None:
        return ()
    given = os.path.abspath(os.fspath(root))
    forms = [given.replace("\\", "/"), os.path.realpath(given).replace("\\", "/")]
    return tuple(dict.fromkeys(form.rstrip("/") or "/" for form in forms))


@functools.lru_cache(maxsize=8)
def _cwd_forms(cwd: str) -> tuple[str, ...]:
    """The POSIX forms of the current folder (cached per folder)."""
    return _root_forms(cwd)


def _here() -> tuple[str, ...]:
    """The current folder's forms, the root when no project is known (AC03)."""
    try:
        return _cwd_forms(os.getcwd())
    except OSError:  # the current folder was removed
        return ()


def _glob(pattern: str) -> tuple[tuple[str, str], ...]:
    """Turns a gitignore glob into steps for `_glob_ends` (`*`, `?`, `[...]`, `**`).

    Raises:
        re.error: A `[...]` class that is not valid.
    """
    steps: list[tuple[str, str]] = []
    index, size = 0, len(pattern)
    while index < size:
        if pattern.startswith("**/", index):
            steps.append(("dirs", ""))  # (?:[^/]*/)*: any text ending in `/`, or none
            index += 3
            continue
        if pattern.startswith("/**", index) and index + 3 == size:
            steps.append(("tail", ""))  # (?:/.*)?
            index += 3
            continue
        if pattern.startswith("**", index):
            steps.append(("all", ""))
            index += 2
            continue
        char = pattern[index]
        if char == "*":
            steps.append(("star", ""))
        elif char == "?":
            steps.append(("one", ""))
        elif char == "[":
            end = index + 1
            if end < size and pattern[end] in "!^":
                end += 1
            if end < size and pattern[end] == "]":
                end += 1
            end = pattern.find("]", end)
            if end < 0:
                steps.append(("char", char))
            else:
                inner = pattern[index + 1 : end]
                if inner[:1] in ("!", "^"):
                    inner = "^" + inner[1:]
                steps.append(("set", re.compile("[" + inner.replace("\\", "\\\\") + "]").pattern))
                index = end + 1
                continue
        elif char == "\\" and index + 1 < size:
            steps.append(("char", pattern[index + 1]))
            index += 2
            continue
        else:
            steps.append(("char", char))
        index += 1
    return tuple(steps)


def _glob_ends(steps: tuple[tuple[str, str], ...], text: str) -> list[int]:
    """The lengths of the prefixes of `text` that the steps match, ending at `/` or the end.

    A set-of-states walk, so the time is linear in the text times the steps,
    never exponential like a backtracking regular expression (review F12).
    State `2 * p` is at step `p`; `2 * p + 1` is inside a `**` step.
    """
    last = len(steps)
    head = 0
    while head < last and steps[head][0] == "char":
        head += 1
    if not text.startswith("".join(value for _kind, value in steps[:head])):
        return []

    def close(states: set[int]) -> set[int]:
        todo = list(states)
        while todo:
            state = todo.pop()
            step = state // 2
            if step < last and (
                (state % 2 == 0 and steps[step][0] in ("star", "all", "dirs", "tail"))
                or (state % 2 == 1 and steps[step][0] == "tail")
            ):
                ahead = 2 * (step + 1)
                if ahead not in states:
                    states.add(ahead)
                    todo.append(ahead)
        return states

    states = close({0})
    ends = [0] if not text and 2 * last in states else []
    for index, char in enumerate(text):
        moved: set[int] = set()
        for state in states:
            step = state // 2
            if step == last:
                continue
            kind, value = steps[step]
            inside = state % 2 == 1
            if (
                (kind == "char" and char == value)
                or (kind == "one" and char != "/")
                or (kind == "set" and re.fullmatch(value, char))
            ):
                moved.add(2 * (step + 1))
            elif (kind == "star" and char != "/") or kind == "all":
                moved.add(state)
            elif kind == "dirs":
                moved.add(2 * step + 1)
                if char == "/":
                    moved.add(2 * (step + 1))
            elif kind == "tail" and (inside or char == "/"):
                moved.add(2 * step + 1)
        states = close(moved)
        if not states:
            break
        at = index + 1
        if 2 * last in states and (at == len(text) or text[at] == "/"):
            ends.append(at)
    return ends


def _glob_match(steps: tuple[tuple[str, str], ...], text: str) -> bool:
    """Whether the steps match all of `text` (linear time, review F12).

    The plain text after the last wildcard (and, in `_glob_ends`, before
    the first) is checked first, so most names are decided without the walk.
    """
    wild = [index for index, (kind, _value) in enumerate(steps) if kind != "char"]
    if not wild:
        return text == "".join(value for _kind, value in steps)
    if not text.endswith("".join(value for _kind, value in steps[wild[-1] + 1 :])):
        return False
    ends = _glob_ends(steps, text)
    return bool(ends) and ends[-1] == len(text)


def _key_file(parts: list[str]) -> bool:
    """Whether a lower-case path names a key-type file (SECRET-LIST-AC04)."""
    folders, name = parts[:-1], parts[-1]
    return any(folder in folders for folder in KEY_FOLDERS) or any(
        fnmatch.fnmatchcase(name, p) for p in KEY_PATTERNS
    )


def _entry_problem(item: str) -> str | None:
    """The `secrets_config_invalid` message for one entry, or None (SECRET-LIST-AC05)."""
    shown = f"[secrets] files: `{item}` is not allowed: "
    if not item.strip():
        return "[secrets] files: an entry is empty"
    if any(char in item for char in "\n\r\0"):
        return f"[secrets] files: {item!r} has a line break or NUL"
    if len(item) > MAX_PATTERN_CHARS:
        return shown + f"an entry is longer than {MAX_PATTERN_CHARS} characters"
    if not item.startswith("!"):
        if not item.strip("/"):
            return shown + "it names no file"
        try:
            _glob(item.lower())
        except re.error:
            return shown + "it is not a valid pattern"
        return None
    path = item[1:]
    if any(char in path for char in GLOB_CHARS):
        return shown + PATTERN_RULE
    parts = path.split("/")
    if (
        not path
        or "\\" in path
        or path.startswith("/")
        or path.endswith("/")
        or any(part in ("", ".", "..") for part in parts)
    ):
        return shown + PATH_RULE
    if _key_file([part.lower() for part in parts]):
        return shown + KEY_RULE
    return None


def _entry(item: str) -> SecretEntry:
    """Parses one valid entry."""
    if item.startswith("!"):
        return SecretEntry(item, True, path=item[1:].lower())
    folder = item.endswith("/")
    body = item[:-1] if folder else item
    anchored = "/" in body
    body = body[1:] if body.startswith("/") else body
    return SecretEntry(item, False, steps=_glob(body.lower()), folder=folder, anchored=anchored)


def _specone_samples(specs_dir: str) -> list[list[str]]:
    """Paths of files specone keeps, to find entries that would hide them."""
    samples = [".specone/config.toml", ".specone/state/example.json"]
    samples += [f"{specs_dir}/example/{name}" for name in PROTECTED_NAMES]
    return [sample.lower().split("/") for sample in samples]


def parse_rules(
    config: Mapping[str, Any] | None, root: str | os.PathLike[str] | None
) -> SecretRules:
    """Builds a project's secret rules from its loaded config (SECRET-LIST-AC04, AC05).

    Any bad entry, or a `[secrets]` or `files` value of the wrong type, gives
    the first problem as `error` and turns off every `!` entry; valid adding
    entries still apply.

    Args:
        config: The loaded `.specone/config.toml` (None: none).
        root: The project root (None: the current folder).

    Returns:
        The rules.
    """
    config = config or {}
    raw_specs = config.get("specs_dir")
    specs_dir = raw_specs.strip("/") if isinstance(raw_specs, str) else "specs/features"
    table = config.get("secrets")
    error: str | None = None
    files: Any = None
    if table is not None and not isinstance(table, dict):
        error = TABLE_ERROR
    elif isinstance(table, dict):
        files = table.get("files")
    entries: list[SecretEntry] = []
    if files is not None and not isinstance(files, list):
        error = error or LIST_ERROR
    elif isinstance(files, list):
        for item in files:
            problem = LIST_ERROR if not isinstance(item, str) else _entry_problem(item)
            if problem is None:
                entries.append(_entry(item))
            error = error or problem
        if error is None and len(files) > MAX_SECRET_ENTRIES:
            error = f"[secrets] files: more than {MAX_SECRET_ENTRIES} entries"
    if error is not None:
        entries = [entry for entry in entries if not entry.allow]
    samples = _specone_samples(specs_dir)
    ignored = tuple(
        entry.text
        for entry in entries
        if not entry.allow and any(_entry_hit(entry, sample, True) for sample in samples)
    )
    return SecretRules(
        _root_forms(root), tuple(entries), specs_dir, error, ignored, "secrets" in config
    )


def find_project(start: str | os.PathLike[str]) -> Path | None:
    """The nearest folder, from `start` upward, that holds `.specone/config.toml`."""
    folder = Path(os.path.abspath(os.fspath(start)))
    for candidate in (folder, *folder.parents):
        if (candidate / CONFIG_FILE).is_file():
            return candidate
    return None


def load_rules(start: str | os.PathLike[str]) -> SecretRules:
    """Reads the rules of the project around `start`, failing safe (SECRET-LIST-AC05).

    The config is read only when it is a regular file (no link) of at most
    1 MB that is valid TOML; otherwise the built-in list applies. Without a
    project, `start` is the root (SECRET-LIST-AC03).

    Args:
        start: The folder to start from, such as a hook call's `cwd`.

    Returns:
        The rules.
    """
    root = find_project(start)
    if root is None:
        return SecretRules(_root_forms(start))
    try:
        data = read_bounded(root / CONFIG_FILE, MAX_CONFIG_BYTES)
        if len(data) > MAX_CONFIG_BYTES:
            raise OSError("too large")
        text = data.decode("utf-8")
        config = tomllib.loads(text)
    except (OSError, ValueError, RecursionError):
        return SecretRules(_root_forms(root))
    rules = parse_rules(config, root)
    return replace(rules, text=text)


def _split(path: str | os.PathLike[str], rules: SecretRules) -> tuple[list[str], bool]:
    """A path's parts below the project root, and whether it is inside the project."""
    text = os.fspath(path).replace("\\", "/")
    if text.startswith("~"):
        return [part for part in text.split("/") if part not in ("", ".")], False
    if text.startswith("/") or _DRIVE.match(text):
        norm = posixpath.normpath(text)
        low = norm.lower()
        for root in rules.roots or _here():
            base = root.lower().rstrip("/")
            if low == base:
                return [], True
            if low.startswith(base + "/"):
                rest = norm[len(base) + 1 :]
                return [part for part in rest.split("/") if part], True
        return [part for part in norm.split("/") if part], False
    norm = posixpath.normpath(text)
    parts = [part for part in norm.split("/") if part not in ("", ".")]
    return parts, not parts or parts[0] != ".."


_NAME_RE = re.compile(
    "|".join(
        fnmatch.translate(pattern)
        for pattern in DENYLIST
        if "/" not in pattern and pattern != ".env.*"
    )
)
"""The built-in name patterns as one matcher, `.env.*` aside (it has an exception)."""
_FOLDERS = frozenset(pattern[:-1] for pattern in DENYLIST if pattern.endswith("/"))
_PATH_ENDS = frozenset(
    pattern.rsplit("/", 1)[1] for pattern in DENYLIST if "/" in pattern.rstrip("/")
)
_FOLDER_RE = re.compile("|".join(re.escape(folder) for folder in sorted(_FOLDERS)))


def _name_hit(name: str) -> bool:
    """Whether a lower-case file name matches a built-in name pattern (SECRET-LIST-AC01, AC02)."""
    return bool(_NAME_RE.match(name)) or (name.startswith(".env.") and name not in ENV_EXAMPLES)


def _built_in(low: list[str], parts: list[str]) -> str | None:
    """The file or path the built-in list matches, or None (SECRET-LIST-AC01..AC03).

    Most paths have no built-in folder and no path pattern's last part, so
    only the name decides: one compiled matcher for all name patterns. The
    rest go through the list in order, so the result is the same.
    """
    name, folders = low[-1], low[:-1]
    if name not in _PATH_ENDS and _FOLDERS.isdisjoint(folders):
        return parts[-1] if _name_hit(name) else None
    for pattern in DENYLIST:
        if pattern.endswith("/"):
            folder = pattern[:-1]
            if folder in folders:
                return "/".join(parts[folders.index(folder) :])
        elif "/" in pattern:
            pieces = pattern.split("/")
            if len(low) >= len(pieces) and low[-len(pieces) :] == pieces:
                return "/".join(parts[-len(pieces) :])
        elif fnmatch.fnmatchcase(name, pattern) and not (
            pattern == ".env.*" and name in ENV_EXAMPLES
        ):
            return parts[-1]
    return None


def _entry_hit(entry: SecretEntry, low: list[str], inside: bool) -> bool:
    """Whether an adding entry matches a lower-case path (gitignore rules)."""
    if entry.allow:
        return False
    if entry.anchored:
        if not inside:
            return False
        joined = "/".join(low)
        ends = _glob_ends(entry.steps, joined)
        return any(end < len(joined) or not entry.folder for end in ends if end)
    names = low[:-1] if entry.folder else low
    return any(_glob_match(entry.steps, name) for name in names)


def _specone_file(low: list[str], specs_dir: str) -> bool:
    """Whether a root-relative path is one of specone's own files (SECRET-LIST-AC05)."""
    if low[0] == ".specone":
        return True
    folder = specs_dir.lower().split("/")
    return low[-1] in PROTECTED_NAMES and low[: len(folder)] == folder and len(low) > len(folder)


def _plain_name(text: str) -> bool:
    """Whether the built-in list surely misses a path, decided from its text.

    True only when the last part is a real name that no name pattern matches
    and is no path pattern's last part, and no built-in folder name appears
    anywhere in the text; anything else takes the full match.
    """
    low = text.lower()
    name = low.replace("\\", "/").rsplit("/", 1)[-1]
    if name in ("", ".", "..") or name in _PATH_ENDS or _FOLDER_RE.search(low):
        return False
    return not _name_hit(name)


def secret_match(
    path: str | os.PathLike[str], rules: SecretRules | None = None, *, allow: bool = True
) -> str | None:
    """The secret file or path a path names, or None (the one matcher, SECRET-LIST).

    The built-in list applies first (with the example env file exception),
    then each `[secrets] files` entry in order; the last entry that matches
    decides. An adding entry never applies to specone's own files.

    Args:
        path: A path, root-relative or absolute, with either slash.
        rules: The rules (default: the active rules).
        allow: Whether `!` entries apply (False for a search glob).

    Returns:
        What matched, for a message (`.kube/config`, `.ssh/config`,
        `certs/a.crt`), or None when the file is not secret.
    """
    if rules is not None:
        return _secret_match(path, rules, allow)
    rules = current_rules()
    text = os.fspath(path)
    if not rules.roots or not os.path.isabs(text):  # depends on the current folder
        return _secret_match(text, rules, allow)
    key = (id(rules), allow, text)
    if key in _MATCHES:
        return _MATCHES[key]
    if len(_MATCHES) >= _MAX_MATCHES:
        _MATCHES.clear()
    hit = _MATCHES[key] = _secret_match(text, rules, allow)
    return hit


def _secret_match(path: str | os.PathLike[str], rules: SecretRules, allow: bool) -> str | None:
    """`secret_match` with the rules given, never cached."""
    if not rules.entries and _plain_name(os.fspath(path)):
        return None
    parts, inside = _split(path, rules)
    if not parts:
        return None
    low = [part.lower() for part in parts]
    hit = _built_in(low, parts)
    if not rules.entries:
        return hit
    own = inside and _specone_file(low, rules.specs_dir)
    joined = "/".join(low)
    for entry in rules.entries:
        if entry.allow:
            if allow and inside and joined == entry.path:
                hit = None
        elif not own and _entry_hit(entry, low, inside):
            hit = "/".join(parts)
    return hit


def is_secret(path: str | os.PathLike[str], rules: SecretRules | None = None) -> bool:
    """Tells whether a file is on the secret list (CLI-PROJECT-AC03, SECRET-LIST).

    Args:
        path: The file's path (root-relative or absolute) or name. Matching
            ignores case.
        rules: The rules (default: the active rules).

    Returns:
        True when the file must never be opened.
    """
    return secret_match(path, rules) is not None


def deny_forms(rules: SecretRules | None = None) -> list[str]:
    """The Claude Code deny rule patterns for the list and the adding entries (AC08).

    A name pattern as it is; a path pattern as `**/<pattern>`; a folder as
    `**/<folder>/**`; an anchored entry as `/<path>` (relative to the
    project). Entries that would hide specone's own files are left out.
    """
    rules = rules if rules is not None else current_rules()
    forms = [_deny_form(p, built_in=True) for p in DENYLIST if p not in GUARD_ONLY]
    forms += [_deny_form(text) for text in rules.adding if text not in rules.ignored]
    return list(dict.fromkeys(forms))


def _deny_form(pattern: str, *, built_in: bool = False) -> str:
    """One pattern in Claude Code's permission rule syntax."""
    folder = pattern.endswith("/")
    body = pattern[:-1] if folder else pattern
    if "/" in body and not built_in:  # anchored user entry
        return "/" + body.lstrip("/") + ("/**" if folder else "")
    if folder:
        return f"**/{body}/**"
    return f"**/{body}" if "/" in body else body


def deny_rule_matches(rule: str, rel: str) -> bool:
    """Whether a `Read(...)` or `Edit(...)` deny rule matches a root-relative file.

    Rules follow gitignore syntax as in Claude Code: a bare name matches at
    any depth, `/path` is relative to the project, `**/` reaches any folder.
    Absolute (`//`) and home (`~/`) rules never match a project file here.
    """
    found = re.fullmatch(r"(?:Read|Edit)\((.+)\)", rule)
    if found is None:
        return False
    pattern = found.group(1)
    if pattern.startswith(("//", "~")) or _entry_problem(pattern) is not None:
        return False
    low = rel.lower().split("/")
    return _entry_hit(_entry(pattern.removeprefix("./")), low, True)


def config_warning(rules: SecretRules) -> dict[str, Any] | None:
    """The `secrets_config_invalid` warning of init, findings scope and audit (AC05)."""
    if rules.error is None:
        return None
    return {
        "code": "secrets_config_invalid",
        "app": None,
        "files": [CONFIG_FILE],
        "message": rules.error,
    }


def ignored_message(entry: str) -> str:
    """The `secrets_entry_ignored` message for one entry (SECRET-LIST-AC05, AC08)."""
    return (
        f"[secrets] files: `{entry}` matches specone's own files (`.specone/`, or "
        "spec.md, design.md, state.json or review.sarif under specs_dir); it never "
        "applies to them"
    )


def ignored_warnings(rules: SecretRules) -> list[dict[str, Any]]:
    """The `secrets_entry_ignored` warnings of init, one per ignored entry (AC08)."""
    return [
        {
            "code": "secrets_entry_ignored",
            "app": None,
            "files": [CONFIG_FILE],
            "message": ignored_message(entry),
        }
        for entry in rules.ignored
    ]


def walk_files(root: Path) -> Iterator[Path]:
    """Lists the project's files, skipping secrets and ignored files.

    Inside a git repository the list is git's own view of `root`: tracked
    files plus untracked files that are not ignored (`git ls-files --cached
    --others --exclude-standard`), so `.gitignore` is followed and nested
    worktrees or repositories are skipped. When git is not installed or
    `root` is not in a git repository, the folder is walked instead,
    skipping hidden folders and `IGNORED_DIRS`.

    Only regular files are listed: symlinks (to files or folders), FIFOs,
    sockets and devices are skipped, so a link named like a test file can
    never lead to a secret file or outside the project. Secret names are
    always dropped. No file is ever opened.

    Args:
        root: The folder to walk.

    Yields:
        Absolute paths of non-secret regular files, sorted.
    """
    top = Path(os.path.abspath(root))
    listed = git_files(top)
    paths = walk_folder(top) if listed is None else listed
    for path in paths:
        if not is_secret(path) and is_regular_file(path):
            yield path


def find_program(name: str, *, path: str | None = None, windows: bool | None = None) -> str | None:
    """Finds a program on PATH, never in the current folder (FORK-SECURITY-AC05).

    On Windows `shutil.which` searches the current folder before PATH, so a
    `git.bat` in a cloned repository would run. This lookup reads only the
    absolute PATH entries; relative ones (`""`, `.`) are skipped everywhere.

    Args:
        name: The program name, such as `git`.
        path: The PATH to search (None: the process PATH).
        windows: Whether to try the PATHEXT suffixes (None: this OS).

    Returns:
        The absolute path of the first match, or None.
    """
    if windows is None:
        windows = os.name == "nt"
    suffixes = [""]
    if windows and not os.path.splitext(name)[1]:
        pathext = os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
        suffixes = [ext for ext in pathext.lower().split(";") if ext] + [""]
    search = os.environ.get("PATH", "") if path is None else path
    for folder in search.split(os.pathsep):
        if not folder or not os.path.isabs(folder):
            continue
        for suffix in suffixes:
            candidate = os.path.join(folder, name + suffix)
            if os.path.isfile(candidate) and (windows or os.access(candidate, os.X_OK)):
                return candidate
    return None


def git_files(top: Path) -> list[Path] | None:
    """Lists a folder's files as git sees them.

    Args:
        top: The absolute folder to list; git runs with it as the current
            folder, so only files under it are listed.

    Returns:
        Sorted absolute paths of tracked and untracked, not ignored entries
        (folder entries such as nested worktrees are dropped), or None when
        git is missing, fails, or `top` is not in a git repository.
    """
    stdout = git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if stdout is None:
        return None
    names = {os.fsdecode(raw) for raw in stdout.split(b"\0") if raw}
    return [top / name for name in sorted(names) if not name.endswith("/")]


def in_git_tree(root: Path) -> bool:
    """Tells whether a folder or one of its parents holds a `.git` entry.

    Args:
        root: The folder to check.

    Returns:
        True when `root` or a parent has `.git` (FIX-BATCH-THREE-AC02).
    """
    return any((folder / ".git").exists() for folder in (root, *root.parents))


_READ_ONLY: list[dict[tuple[Any, ...], Any]] = []
"""One cache per running read-only command (`read_only`); empty otherwise."""


@contextlib.contextmanager
def read_only() -> Iterator[None]:
    """Caches git output and `memo` results while a read-only command runs (QA-MASS-AC05).

    `specone next` asks the same git questions for every spec (the review
    diff, the rename list, the commit log); in this block each is asked once.
    Only a command that changes no file and no git data may use it.

    Yields:
        None.
    """
    _READ_ONLY.append({})
    try:
        yield
    finally:
        _READ_ONLY.pop()


def memo(key: tuple[Any, ...], compute: Callable[[], T]) -> T:
    """Returns `compute()`, cached by `key` inside a `read_only` block.

    Args:
        key: The cache key (hashable); name the caller in it.
        compute: Makes the value.

    Returns:
        The value; outside `read_only`, always a fresh one.
    """
    if not _READ_ONLY:
        return compute()
    cache = _READ_ONLY[-1]
    if key not in cache:
        cache[key] = compute()
    return cast(T, cache[key])


def git(root: Path, *args: str) -> bytes | None:
    """Runs git and returns its raw stdout (the one git runner of the CLI).

    Inside `read_only` the same call in the same folder runs once.

    Args:
        root: The folder to run in.
        *args: The git arguments.

    Returns:
        The stdout, or None when git is missing, fails or times out.
    """
    return memo(("git", str(root), args), lambda: _git(root, *args))


def _git(root: Path, *args: str) -> bytes | None:
    """Runs git once (see `git`)."""
    program = find_program("git")
    if program is None:
        return None
    result = run_quietly([program, "-c", "core.quotepath=off", *args], root)
    if result is None or result[0] != 0:
        return None
    return result[1]


def git_text(root: Path | None, *args: str) -> str | None:
    """Runs git and returns its whole output, decoded and stripped.

    Args:
        root: The folder to run in (None: no git).
        *args: The git arguments.

    Returns:
        The text, or None when `root` is None, git is missing, fails or
        times out, or the output is empty.
    """
    if root is None:
        return None
    out = git(root, *args)
    return None if out is None else os.fsdecode(out).strip() or None


def _drain(fd: int, chunks: list[bytes] | None) -> None:
    """Reads a raw pipe until it closes, keeping the data when `chunks` is a list."""
    while data := os.read(fd, 1 << 16):
        if chunks is not None:
            chunks.append(data)


def run_quietly(argv: list[str], cwd: Path) -> tuple[int, bytes] | None:
    """Runs a program and returns its exit code and stdout.

    Uses raw pipes read with `os.read` and no `open` call at all (not even
    on `os.devnull`), so the walker provably opens no file. stdin is an
    empty pipe; stderr is read and dropped. Each pipe is read in its own
    thread, which works on every OS: `selectors` cannot wait on pipes on
    Windows (CLI-WINDOWS-AC01). Both pipes are drained, so large output
    never blocks the program (CLI-WINDOWS-AC04).

    Args:
        argv: The program (an absolute path) and its arguments.
        cwd: The folder to run in.

    Returns:
        `(exit code, stdout)`, or None when the program cannot start (also
        for an argument with a NUL byte), runs longer than
        `GIT_TIMEOUT_SECONDS` (it is then killed and has ended before this
        returns), or when a process the program started still holds a pipe
        open after that deadline plus `READER_GRACE_SECONDS`.
    """
    in_read, in_write = os.pipe()
    out_read, out_write = os.pipe()
    err_read, err_write = os.pipe()
    os.close(in_write)
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            argv, cwd=cwd, stdin=in_read, stdout=out_write, stderr=err_write
        )
    except (OSError, ValueError):  # ValueError: a NUL byte in an argument (FIX-BATCH-THREE-AC06)
        for fd in (in_read, out_read, out_write, err_read, err_write):
            os.close(fd)
        return None
    for fd in (in_read, out_write, err_write):
        os.close(fd)
    chunks: list[bytes] = []
    readers = [
        threading.Thread(target=_drain, args=(out_read, chunks), daemon=True),
        threading.Thread(target=_drain, args=(err_read, None), daemon=True),
    ]
    for reader in readers:
        reader.start()
    deadline = time.monotonic() + GIT_TIMEOUT_SECONDS
    timed_out = False
    try:
        code = process.wait(timeout=GIT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        code = process.wait()
        timed_out = True
    for reader in readers:
        # A process the program started may keep a pipe open after it ends;
        # wait for the output only until the deadline (plus a short grace).
        reader.join(max(0.0, deadline - time.monotonic()) + READER_GRACE_SECONDS)
    if any(reader.is_alive() for reader in readers):
        return None  # the readers keep their pipe ends; they close at exit
    os.close(out_read)
    os.close(err_read)
    return None if timed_out else (code, b"".join(chunks))


def walk_folder(top: Path) -> Iterator[Path]:
    """Walks a folder without git, pruning hidden and ignored folders.

    Args:
        top: The absolute folder to walk. Symlinked folders are not followed
            and unreadable folders are skipped.

    Yields:
        Absolute paths of every file name found, sorted by name within each
        folder.
    """
    for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames if name not in IGNORED_DIRS and not name.startswith(".")
        )
        folder = Path(dirpath)
        for name in sorted(filenames):
            yield folder / name


def is_regular_file(path: Path) -> bool:
    """Tells whether a path is a regular file and not a symlink.

    Args:
        path: The path to check; it is never opened.

    Returns:
        True for a regular file; False for a symlink, FIFO, socket, device,
        folder or a path that cannot be checked.
    """
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode)


class TooLargeError(OSError):
    """A file is larger than the limit it is read with (STATE-SIZE-AC06)."""


def read_text_bounded(path: Path, limit: int = MAX_TEXT_BYTES) -> str:
    """Reads a small UTF-8 file that specone itself owns (design.md, review.sarif).

    Same protections as `read_bounded`: no symlink, FIFO or secret name.

    Args:
        path: The file to read.
        limit: The largest size accepted, in bytes.

    Returns:
        The decoded text.

    Raises:
        OSError: When `read_bounded` refuses the file; `TooLargeError` when
            it is too large.
        UnicodeDecodeError: When the file is not valid UTF-8.
    """
    data = read_bounded(path, limit)
    if len(data) > limit:
        raise TooLargeError(f"larger than {limit} bytes: {path.name}")
    return data.decode("utf-8")


_FOLDER_REAL: dict[str, str] = {}
"""Resolved folders of this command's reads (cleared by `active`), so a scan
of many files in a few folders resolves each folder once."""


def _resolved(path: Path, link: bool) -> str:
    """A path with its links resolved, as `os.path.realpath` gives it (review F13).

    A file that is not itself a link resolves to its resolved folder plus its
    name, and folders are resolved once per command; a link is resolved in full.
    """
    absolute = os.path.abspath(path)
    if link:
        return os.path.realpath(absolute)
    folder, name = os.path.split(absolute)
    return os.path.join(_real_folder(folder), name)


def _real_folder(folder: str) -> str:
    """`os.path.realpath` of an absolute, normalized folder, cached per command.

    On POSIX a folder that is not a link resolves to its resolved parent plus
    its name, so a scan over many sibling folders resolves the shared parents
    once; a link, or any folder on Windows (junctions), is resolved in full.
    """
    real = _FOLDER_REAL.get(folder)
    if real is None:
        parent, name = os.path.split(folder)
        if os.name == "nt" or not name or parent == folder or os.path.islink(folder):
            real = os.path.realpath(folder)
        else:
            real = os.path.join(_real_folder(parent), name)
        _FOLDER_REAL[folder] = real
    return real


def real_path(path: Path) -> Path:
    """`path.resolve()`, with folders resolved once per command (STATE speed).

    Args:
        path: The path.

    Returns:
        The absolute path with its links resolved.
    """
    return Path(_resolved(path, os.path.islink(path)))


def read_bounded(path: Path, limit: int) -> bytes:
    """Reads at most `limit + 1` bytes of a regular, non-secret file.

    A symlink is refused before opening (also where O_NOFOLLOW is missing),
    and the file is opened without following a final symlink and without
    blocking, then checked to be a regular file, so a FIFO, device or link
    swapped in after the walk is refused instead of read.

    Args:
        path: The file to read.
        limit: The largest size the caller accepts. A result longer than
            this means the file is too large.

    Returns:
        The first `limit + 1` bytes (or fewer) of the file.

    Raises:
        OSError: When the name is on the denylist, the path is a symlink or
            not a regular file, or the file cannot be read.
    """
    # The path as given and with its links resolved, so a link to a secret
    # folder (`public -> certs/`) never reaches a secret file (review F13).
    if is_secret(path):
        raise PermissionError(f"refusing to open a secret file: {path.name}")
    link = os.path.islink(path)
    real = _resolved(path, link)
    if real != os.fspath(path) and is_secret(real):
        raise PermissionError(f"refusing to open a secret file: {path.name}")
    if link:  # also where O_NOFOLLOW is missing, such as Windows
        raise OSError(f"{path.name} is a symlink")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"not a regular file: {path.name}")
        chunks: list[bytes] = []
        remaining = limit + 1
        while remaining > 0:
            chunk = os.read(fd, min(remaining, 1 << 16))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)
