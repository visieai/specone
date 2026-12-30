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
import itertools
import os
import posixpath
import re
import stat
import subprocess
import threading
import time
import tomllib
from bisect import bisect_left, bisect_right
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

    "*.tfvars.json",
    "*.tfstate.*",
    ".terraformrc",
    "terraform.rc",
    "postgresql/pgpass.conf",
    ".yarnrc",
    ".s3cfg",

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

    "*.env",
    ".dev.vars",
    "local.settings.json",
    "application_default_credentials.json",
    ".credentials.json",
    ".codex/auth.json",
    "composer/auth.json",
    ".composer/auth.json",

    "service-account*.json",
    "*-service-account*.json",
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
MAX_PATTERN_CHARS = 256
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




SECRET_VALUE_KINDS: tuple[tuple[str, str], ...] = (


    (
        "private-key",
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----(?:(?!-----BEGIN ).)*?"
        r"-----END [A-Z0-9 ]*-----",
    ),
    ("aws-access-key", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA)[0-9A-Z]{16}\b"),
    ("github-token", r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    ("github-token", r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ("gitlab-token", r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    ("slack-token", r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),
    ("google-api-key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ("stripe-key", r"\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}\b"),
    ("ai-api-key", r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"),
    ("npm-token", r"\bnpm_[A-Za-z0-9]{36}\b"),
    ("jwt", r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
)
SECRET_VALUE_RE = re.compile("|".join(pattern for _kind, pattern in SECRET_VALUE_KINDS), re.DOTALL)








SECRET_ASSIGN_RE = re.compile(
    r"""(?<![\w.-])([\w.-]{1,128})(["']?\s*[:=]\s*)(["'])[^"'\r\n]{8,}\3"""
)




_NAME = r"(?<![\w.-])(?=[\w.-]{0,128}?(?i:key|secret|token|password))[\w.-]{1,128}"
SECRET_ASSIGN_WIDE_RE = re.compile(
    rf"""({_NAME})(["']?\s*[:=]\s*)(["'])"""
    r"""(?:(?:\\.|(?!\3)[^\\\r\n]){8,}|(?:(?!\3)[^\r\n]){8,})\3"""
)
_SECRET_NAME_RE = re.compile(r"(?i)key|secret|token|password")



SECRET_UNQUOTED_RE = re.compile(r"""(?<![\w.-])([\w.-]{1,128})(\s*[:=][ \t]*)([^\s"'*]\S{7,})""")


BEARER_RE = re.compile(r"(?i)\b(bearer[ \t]+)[A-Za-z0-9._~+/-]{16,}=*")





PRIVATE_KEY_OPEN_RE = re.compile(
    r"(-----BEGIN [A-Z0-9 ]{0,64}PRIVATE KEY(?: BLOCK)?-----)(\r?\n)?[\s\S]+"
)

AUTH_HEADER_RE = re.compile(
    r"""(?i)(\bauthorization["']?[ \t]*[:=][ \t]*["']?(?:bearer|basic)[ \t]+)[^\s"']{8,}"""
)


URL_PASSWORD_RE = re.compile(
    r"(?i)(\b[a-z][a-z0-9+.-]{0,31}://[^\s:/@]{0,256}:)[^\s/]{1,1024}?"
    r"(?=@[^\s@/]{0,256}(?:[/\s?#]|$))"
)



SECRET_QUOTED_KEY_RE = re.compile(
    rf"""(["'])({_NAME})\1([ \t]*(?:=>|[:=]|\][ \t]*=)[ \t]*)"""
    r"""(["'])(?:\\.|(?!\4)[^\\\r\n]){8,}\4"""
)


_TYPE = (
    r"""&?[\w.]{1,128}(?:\[[^"'\r\n]{0,64}\]|<[^"'\r\n]{0,64}>)?\??"""
    r"(?: \| (?:None|null|undefined))?"
)
_VALUE = r"""(?P<q>["'])(?:\\.|(?!(?P=q))[^\\\r\n]){8,}(?P=q)"""

SECRET_TYPED_RE = re.compile(
    rf"(?P<head>(?:\bvar[ \t]+{_NAME}[ \t]+{_TYPE}|{_NAME}[ \t]*:(?:[ \t]*{_TYPE})?)[ \t]*=[ \t]*)"
    rf"{_VALUE}"
)

SECRET_DEFAULT_RE = re.compile(
    rf"""(?P<head>(?:{_NAME}[ \t]*(?::(?:[ \t]*{_TYPE})?[ \t]*)?=[ \t]*(?:os\.)?"""
    r"""(?:getenv|environ\.setdefault)\([ \t]*["'][\w.-]{1,128}|"""
    rf"""\b(?:getenv|environ\.setdefault)\([ \t]*["']{_NAME})["'][ \t]*,[ \t]*){_VALUE}"""
)

SECRET_ESCAPED_RE = re.compile(
    rf"""(?P<head>(?P<q>\\["']){_NAME}(?P=q)[ \t]*:[ \t]*)"""
    r"(?P=q)(?:(?!(?P=q))[^\r\n]){8,}(?P=q)"
)
_MASK_CODE = r"\g<head>\g<q>***\g<q>"




_ANY_TYPE = _TYPE.replace(r" \| ", r" ?\| ?")
_CALL = r"(?:getenv|environ\.(?:get|setdefault))\([ \t]*"
SECRET_ANY_RE = re.compile(
    rf"""(?:(?:{_NAME}[ \t]*(?::(?:[ \t]*{_ANY_TYPE})?[ \t]*)?=[ \t]*(?:os\.)?{_CALL}"""
    rf"""["'][\w.-]{{1,128}}|\b{_CALL}["']{_NAME})["'][ \t]*,[ \t]*"""
    rf"""|(?:\b(?:var|const)[ \t]+{_NAME}[ \t]+{_ANY_TYPE}|{_NAME}[ \t]*:(?:[ \t]*{_ANY_TYPE})?)"""
    rf"""[ \t]*=[ \t]*|(?P<k>["']){_NAME}(?P=k)[ \t]*(?:=>|\][ \t]*=)[ \t]*"""
    rf"""|{_NAME}["']?\s*[:=]\s*)"""
    r"""(?=(?P<q>["'])(?P<value>(?:\\.|(?!(?P=q))[^\\\r\n]){8,})(?P=q))"""
)

SECRET_XML_RE = re.compile(r"<([\w.-]{1,128})>[^<\r\n]{8,}</\1>")

ENV_NOT_MASKED = frozenset({"PWD", "OLDPWD"})
MIN_SECRET_CHARS = 8


def _mask_assign(match: re.Match[str]) -> str:
    "."
    name, sep, quote = match.group(1), match.group(2), match.group(3)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}{quote}***{quote}"


def _mask_unquoted(match: re.Match[str]) -> str:
    "."
    name, sep = match.group(1), match.group(2)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}***"


def _mask_xml(match: re.Match[str]) -> str:
    "."
    name = match.group(1)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"<{name}>***</{name}>"


def _mask_open_key(match: re.Match[str]) -> str:
    "."
    return f"{match.group(1)}{match.group(2) or ''}***"


def _secret_env_values() -> list[str]:
    "."
    values = {
        value
        for name, value in os.environ.items()
        if name not in ENV_NOT_MASKED
        and len(value) >= MIN_SECRET_CHARS
        and _SECRET_NAME_RE.search(name)
    }
    return sorted(values, key=len, reverse=True)


_Span = tuple[int, int]


def _shown(text: str, masks: list[_Span]) -> str:
    "."
    out: list[str] = []
    end = 0
    for start, stop in masks:
        out += [text[end:start], "***"]
        end = stop
    return "".join([*out, text[end:]])


def _merged(spans: list[_Span]) -> list[_Span]:
    "."
    out: list[_Span] = []
    for start, stop in sorted(spans):
        if out and start < out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], stop))
        else:
            out.append((start, stop))
    return out


def _in_text(spans: list[_Span], masks: list[_Span]) -> list[_Span]:
    "."
    at: list[int] = []
    cut = 0
    for start, stop in masks:
        at.append(start - cut)
        cut += stop - start - 3

    def place(pos: int, before: int, side: int) -> int:
        "."
        if before < 0:
            return pos
        past = pos - at[before] - 3
        return masks[before][side] if past < 0 else masks[before][1] + past

    return [
        (place(a, bisect_right(at, a) - 1, 0), place(b, bisect_left(at, b) - 1, 1))
        for a, b in spans
    ]


def _any_values(text: str) -> list[_Span]:
    "."





    spans = [match.span("value") for match in SECRET_ANY_RE.finditer(text)]
    for match in SECRET_ESCAPED_RE.finditer(text):
        spans.append((match.end("head") + 2, match.end() - 2))
    return spans




_MASK_PASSES: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], str] | str], ...] = (
    (SECRET_VALUE_RE, "***"),
    (PRIVATE_KEY_OPEN_RE, _mask_open_key),
    (AUTH_HEADER_RE, r"\1***"),
    (BEARER_RE, r"\1***"),
    (URL_PASSWORD_RE, r"\1***"),
    (SECRET_QUOTED_KEY_RE, r"\1\2\1\3\4***\4"),
    (SECRET_XML_RE, _mask_xml),
    (SECRET_ASSIGN_RE, _mask_assign),
    (SECRET_TYPED_RE, _MASK_CODE),
    (SECRET_DEFAULT_RE, _MASK_CODE),
    (SECRET_ESCAPED_RE, _MASK_CODE),
    (SECRET_UNQUOTED_RE, _mask_unquoted),
    (SECRET_ASSIGN_WIDE_RE, r"\1\2\3***\3"),
)


def _mask_text(text: str) -> str:
    "."
    masked = text
    for value in _secret_env_values():
        masked = masked.replace(value, "***")


    text, masks = masked, list[_Span]()
    for pattern, substitute in _MASK_PASSES:
        spans: list[_Span] = []
        for match in pattern.finditer(masked):
            new = match.expand(substitute) if isinstance(substitute, str) else substitute(match)
            if new != match[0]:
                head = new.rindex("***")
                spans.append((match.start() + head, match.end() - (len(new) - head - 3)))
        if spans:
            masks = _merged(masks + _in_text(spans, masks))
            masked = _shown(text, masks)
    return _shown(text, _merged(masks + _any_values(text)))


def mask_secret_values(text: object) -> object:
    "."















    if not isinstance(text, str):
        return text
    return _mask_text(text)


def _path_forms(path: Path) -> list[str]:
    "."
    forms = {str(path), path.as_posix()}
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        resolved = path
    forms |= {str(resolved), resolved.as_posix()}
    return sorted((f for f in forms if len(f.strip("/\\")) > 0), key=len, reverse=True)


_PATH_SEPS = "/\\"

_SEP_PATTERN = r"(?:\\\\|[/\\])"


def _is_name_char(char: str) -> bool:
    "."
    return char.isalnum() or char in "_.-~"


def _in_longer_path(text: str, start: int) -> bool:
    "."







    if text[start] not in _PATH_SEPS:
        return start > 0 and (_is_name_char(text[start - 1]) or text[start - 1] in _PATH_SEPS)
    i = start
    while i > 0 and _is_name_char(text[i - 1]):
        i -= 1
    return i < start and i > 0 and text[i - 1] in _PATH_SEPS


def _mask_prefix(text: str, path: Path, mark: str) -> str:
    "."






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
    "."


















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
    except (RuntimeError, KeyError):
        return text
    if home.parent == home:
        return text
    return _mask_prefix(text, home, "~")


@dataclass(frozen=True)
class SecretEntry:
    "."











    text: str
    allow: bool
    path: str = ""
    steps: tuple[tuple[str, str], ...] = ()
    folder: bool = False
    anchored: bool = False


@dataclass(frozen=True)
class SecretRules:
    "."
















    roots: tuple[str, ...] = ()
    entries: tuple[SecretEntry, ...] = ()
    specs_dir: str = "specs/features"
    error: str | None = None
    ignored: tuple[str, ...] = ()
    declared: bool = False
    text: str = ""

    @property
    def adding(self) -> tuple[str, ...]:
        "."
        return tuple(entry.text for entry in self.entries if not entry.allow)


BUILT_IN = SecretRules()
_ACTIVE: list[SecretRules] = []
_MATCHES: dict[tuple[int, bool, str], str | None] = {}
"""`secret_match` results for absolute paths under the active rules with a
root (cleared by `active`), so the walker and the reader check each file once."""
_MAX_MATCHES = 8192


@contextlib.contextmanager
def active(rules: SecretRules) -> Iterator[SecretRules]:
    "."










    _ACTIVE.append(rules)
    _clear_caches()
    try:
        yield rules
    finally:
        _ACTIVE.pop()
        _clear_caches()


def _clear_caches() -> None:
    "."
    for cache in (_FOLDER_REAL, _MATCHES, _SHIELDS):
        cache.clear()


def current_rules() -> SecretRules:
    "."
    return _ACTIVE[-1] if _ACTIVE else BUILT_IN


def _root_forms(root: str | os.PathLike[str] | None) -> tuple[str, ...]:
    "."
    if root is None:
        return ()
    given = os.path.abspath(os.fspath(root))
    forms = [given.replace("\\", "/"), os.path.realpath(given).replace("\\", "/")]
    return tuple(dict.fromkeys(form.rstrip("/") or "/" for form in forms))


@functools.lru_cache(maxsize=8)
def _cwd_forms(cwd: str) -> tuple[str, ...]:
    "."
    return _root_forms(cwd)


def _here() -> tuple[str, ...]:
    "."
    try:
        return _cwd_forms(os.getcwd())
    except OSError:
        return ()


def _glob(pattern: str) -> tuple[tuple[str, str], ...]:
    "."




    steps: list[tuple[str, str]] = []
    index, size = 0, len(pattern)
    while index < size:
        if pattern.startswith("**/", index):
            steps.append(("dirs", ""))
            index += 3
            continue
        if pattern.startswith("/**", index) and index + 3 == size:
            steps.append(("tail", ""))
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
    "."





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
    "."




    wild = [index for index, (kind, _value) in enumerate(steps) if kind != "char"]
    if not wild:
        return text == "".join(value for _kind, value in steps)
    if not text.endswith("".join(value for _kind, value in steps[wild[-1] + 1 :])):
        return False
    ends = _glob_ends(steps, text)
    return bool(ends) and ends[-1] == len(text)


def _key_file(parts: list[str]) -> bool:
    "."
    folders, name = parts[:-1], parts[-1]
    return any(folder in folders for folder in KEY_FOLDERS) or any(
        fnmatch.fnmatchcase(name, p) for p in KEY_PATTERNS
    )


def _entry_problem(item: str) -> str | None:
    "."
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
    "."
    if item.startswith("!"):
        return SecretEntry(item, True, path=item[1:].lower())
    folder = item.endswith("/")
    body = item[:-1] if folder else item
    anchored = "/" in body
    body = body[1:] if body.startswith("/") else body
    return SecretEntry(item, False, steps=_glob(body.lower()), folder=folder, anchored=anchored)


def _specone_samples(specs_dir: str) -> list[list[str]]:
    "."
    samples = [".specone/config.toml", ".specone/state/example.json"]
    samples += [f"{specs_dir}/example/{name}" for name in PROTECTED_NAMES]
    return [sample.lower().split("/") for sample in samples]


def parse_rules(
    config: Mapping[str, Any] | None, root: str | os.PathLike[str] | None
) -> SecretRules:
    "."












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


def find_project(
    start: str | os.PathLike[str], known: dict[Path, Path | None] | None = None
) -> Path | None:
    "."




    known = {} if known is None else known
    folder = Path(os.path.abspath(os.fspath(start)))
    found, passed = None, []
    for candidate in itertools.chain((folder,), folder.parents):
        if candidate in known:
            found = known[candidate]
            break
        passed.append(candidate)
        if (candidate / CONFIG_FILE).is_file():
            found = candidate
            break
    known.update(dict.fromkeys(passed, found))
    return found


def load_rules(start: str | os.PathLike[str]) -> SecretRules:
    "."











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
    "."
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
    "."
    return bool(_NAME_RE.match(name)) or (name.startswith(".env.") and name not in ENV_EXAMPLES)


def _built_in(low: list[str], parts: list[str]) -> str | None:
    "."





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
    "."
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
    "."
    if low[0] == ".specone":
        return True
    folder = specs_dir.lower().split("/")
    return low[-1] in PROTECTED_NAMES and low[: len(folder)] == folder and len(low) > len(folder)


def windows_name(part: str) -> str:
    "."




    return part.split(":", 1)[0].rstrip(". ") or part


def _plain_name(text: str) -> bool:
    "."





    low = text.lower()
    if _FOLDER_RE.search(low):
        return False
    name = low.replace("\\", "/").rsplit("/", 1)[-1]
    for form in {name, windows_name(name)}:
        if form in ("", ".", "..") or form in _PATH_ENDS or _name_hit(form):
            return False
    return True


def secret_match(
    path: str | os.PathLike[str], rules: SecretRules | None = None, *, allow: bool = True
) -> str | None:
    "."














    if rules is not None:
        return _secret_match(path, rules, allow)
    rules = current_rules()
    text = os.fspath(path)
    if not rules.roots or not os.path.isabs(text):
        return _secret_match(text, rules, allow)
    key = (id(rules), allow, text)
    if key in _MATCHES:
        return _MATCHES[key]
    if len(_MATCHES) >= _MAX_MATCHES:
        _MATCHES.clear()
    hit = _MATCHES[key] = _secret_match(text, rules, allow)
    return hit


def _secret_match(path: str | os.PathLike[str], rules: SecretRules, allow: bool) -> str | None:
    "."
    if not rules.entries and _plain_name(os.fspath(path)):
        return None
    parts, inside = _split(path, rules)
    if not parts:
        return None


    own = (
        bool(rules.entries)
        and inside
        and _specone_file([p.lower() for p in parts], rules.specs_dir)
    )
    hit = _parts_match(parts, inside, own, rules, allow)
    windows = [windows_name(part) for part in parts]
    if hit is None and windows != parts:
        hit = _parts_match(windows, inside, own, rules, allow)
    return hit


def _parts_match(
    parts: list[str], inside: bool, own: bool, rules: SecretRules, allow: bool
) -> str | None:
    "."
    low = [part.lower() for part in parts]
    hit = _built_in(low, parts)
    if not rules.entries:
        return hit
    joined = "/".join(low)
    for entry in rules.entries:
        if entry.allow:
            if allow and inside and joined == entry.path:
                hit = None
        elif not own and _entry_hit(entry, low, inside):
            hit = "/".join(parts)
    return hit


def is_secret(path: str | os.PathLike[str], rules: SecretRules | None = None) -> bool:
    "."









    return secret_match(path, rules) is not None


def deny_forms(rules: SecretRules | None = None) -> list[str]:
    "."





    rules = rules if rules is not None else current_rules()
    forms = [_deny_form(p, built_in=True) for p in DENYLIST if p not in GUARD_ONLY]
    forms += [_deny_form(text) for text in rules.adding if text not in rules.ignored]
    return list(dict.fromkeys(forms))


def _deny_form(pattern: str, *, built_in: bool = False) -> str:
    "."
    folder = pattern.endswith("/")
    body = pattern[:-1] if folder else pattern
    if "/" in body and not built_in:
        return "/" + body.lstrip("/") + ("/**" if folder else "")
    if folder:
        return f"**/{body}/**"
    return f"**/{body}" if "/" in body else body


def deny_rule_matches(rule: str, rel: str) -> bool:
    "."





    found = re.fullmatch(r"(?:Read|Edit)\((.+)\)", rule)
    if found is None:
        return False
    pattern = found.group(1)
    if pattern.startswith(("//", "~")) or _entry_problem(pattern) is not None:
        return False
    low = rel.lower().split("/")
    return _entry_hit(_entry(pattern.removeprefix("./")), low, True)


def config_warning(rules: SecretRules) -> dict[str, Any] | None:
    "."
    if rules.error is None:
        return None
    return {
        "code": "secrets_config_invalid",
        "app": None,
        "files": [CONFIG_FILE],
        "message": rules.error,
    }


def ignored_message(entry: str) -> str:
    "."
    return (
        f"[secrets] files: `{entry}` matches specone's own files (`.specone/`, or "
        "spec.md, design.md, state.json or review.sarif under specs_dir); it never "
        "applies to them"
    )


def ignored_warnings(rules: SecretRules) -> list[dict[str, Any]]:
    "."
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
    "."



















    top = Path(os.path.abspath(root))
    listed = git_files(top)
    paths = walk_folder(top) if listed is None else listed
    for path in paths:
        if not is_secret(path) and is_regular_file(path):
            yield path


def find_program(name: str, *, path: str | None = None, windows: bool | None = None) -> str | None:
    "."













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
    "."










    stdout = git(top, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if stdout is None:
        return None
    names = {os.fsdecode(raw) for raw in stdout.split(b"\0") if raw}
    return [top / name for name in sorted(names) if not name.endswith("/")]


def in_git_tree(root: Path) -> bool:
    "."







    return any((folder / ".git").exists() for folder in (root, *root.parents))


_READ_ONLY: list[dict[tuple[Any, ...], Any]] = []
"""One cache per running read-only command (`read_only`); empty otherwise."""


@contextlib.contextmanager
def read_only() -> Iterator[None]:
    "."








    _READ_ONLY.append({})
    try:
        yield
    finally:
        _READ_ONLY.pop()


def memo(key: tuple[Any, ...], compute: Callable[[], T]) -> T:
    "."








    if not _READ_ONLY:
        return compute()
    cache = _READ_ONLY[-1]
    if key not in cache:
        cache[key] = compute()
    return cast(T, cache[key])


def git(root: Path, *args: str) -> bytes | None:
    "."










    return memo(("git", str(root), args), lambda: _git(root, *args))


def _git(root: Path, *args: str) -> bytes | None:
    "."
    program = find_program("git")
    if program is None:
        return None
    argv = [program, "-c", "core.quotepath=off"]
    checkout = args[:1] == ("switch",) or args[:2] == ("worktree", "add")
    if checkout:
        argv += args
        _SHIELDS.clear()
    else:
        shield = _git_shield(program, root)
        if shield is None:
            return None
        argv += [*GIT_READ, *shield, *args]
        verb = next((arg for arg in args if not arg.startswith("-")), "")
        if shield and verb in ("status", "diff"):
            argv.insert(argv.index(verb, len(argv) - len(args)) + 1, "--ignore-submodules=dirty")
    result = run_quietly(argv, root)
    if result is None or result[0] != 0:
        return None
    return result[1]



GIT_READ: tuple[str, ...] = (
    "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
    "-c", "log.showSignature=false",
)
_LFS_FILTER = {
    "clean": ("git-lfs clean -- %f",),
    "smudge": ("git-lfs smudge -- %f", "git-lfs smudge --skip -- %f"),
    "process": ("git-lfs filter-process", "git-lfs filter-process --skip"),
}
"""What `git lfs install --local` writes; these run from a repository's own config too."""
_LFS_COMMAND_RE = re.compile(r"\bgit\S*[- ]+lfs\b", re.IGNORECASE)
_SHIELDS: dict[str, tuple[str, ...]] = {}
"""The `-c` settings per folder, for one command: cleared by `active`."""


def _git_shield(program: str, root: Path) -> tuple[str, ...] | None:
    "."







    if str(root) in _SHIELDS:
        return _SHIELDS[str(root)]
    entries = _git_config(program, root)
    if entries is None:
        return None
    filters: dict[str, tuple[bool, str]] = {}
    users: dict[str, str] = {}
    settings: dict[str, str] = {}
    for own, key, value in entries:
        section, _dot, rest = key.partition(".")
        name, _dot, variable = rest.rpartition(".")
        if section == "filter" and variable in _LFS_FILTER:
            filters[key] = (own, value)
            if not own:
                users[key] = value
        elif own and section == "hook":
            settings[f"hook.{name}.enabled"] = "false"
        elif own and key.startswith("lfs.extension.") and variable in ("clean", "smudge"):
            settings[key] = ""

    extension = any(own and key.startswith("lfs.extension.") for own, key, _value in entries)
    for key, (own, value) in filters.items():
        name, _dot, variable = key.rpartition(".")
        standard = name == "filter.lfs" and value in _LFS_FILTER[variable]
        safe = users.get(key, "") if own and not standard else value
        if extension and (name == "filter.lfs" or _LFS_COMMAND_RE.search(safe)):
            safe = ""
        elif own and variable == "process" and not safe and users.get(f"{name}.clean"):
            return None
        if safe != value:
            settings[key] = safe
            if not safe:
                settings[f"{name}.required"] = "false"
    if extension:
        settings |= {f"filter.lfs.{variable}": "" for variable in _LFS_FILTER}
        settings["filter.lfs.required"] = "false"
    if any("=" in key for key in settings):
        return None
    shield = tuple(part for key, value in settings.items() for part in ("-c", f"{key}={value}"))
    _SHIELDS[str(root)] = shield
    return shield


def _git_config(program: str, root: Path) -> list[tuple[bool, str, str]] | None:
    "."




    if "GIT_CONFIG" in os.environ:
        return None
    listing = [program, "config", "--list", "-z", "--includes"]
    result = run_quietly([*listing, "--show-scope"], root)
    scoped = result is not None and result[0] == 0
    if not scoped:
        result = run_quietly([*listing, "--local"], root)
    if result is None or result[0] != 0:
        return None
    raw = result[1]
    if not scoped:
        extra = run_quietly([*listing, "--worktree"], root)
        raw += extra[1] if extra is not None and extra[0] == 0 else b""
    try:
        parts = [os.fsdecode(part) for part in raw.split(b"\0")[:-1]]
    except UnicodeDecodeError:
        return None
    scopes = parts[::2] if scoped else ["local"] * len(parts)
    items = parts[1::2] if scoped else parts
    if len(scopes) != len(items):
        return None
    pairs = [item.partition("\n") for item in items]
    return [
        (scope not in ("system", "global", "command"), key, value)
        for scope, (key, _sep, value) in zip(scopes, pairs, strict=True)
    ]


def git_text(root: Path | None, *args: str) -> str | None:
    "."









    if root is None:
        return None
    out = git(root, *args)
    return None if out is None else os.fsdecode(out).strip() or None


def _drain(fd: int, chunks: list[bytes] | None) -> None:
    "."
    while data := os.read(fd, 1 << 16):
        if chunks is not None:
            chunks.append(data)


def run_quietly(argv: list[str], cwd: Path) -> tuple[int, bytes] | None:
    "."



















    in_read, in_write = os.pipe()
    out_read, out_write = os.pipe()
    err_read, err_write = os.pipe()
    os.close(in_write)
    try:
        process = subprocess.Popen(
            argv, cwd=cwd, stdin=in_read, stdout=out_write, stderr=err_write
        )
    except (OSError, ValueError):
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


        reader.join(max(0.0, deadline - time.monotonic()) + READER_GRACE_SECONDS)
    if any(reader.is_alive() for reader in readers):
        return None
    os.close(out_read)
    os.close(err_read)
    return None if timed_out else (code, b"".join(chunks))


def walk_folder(top: Path) -> Iterator[Path]:
    "."









    for dirpath, dirnames, filenames in os.walk(top, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames if name not in IGNORED_DIRS and not name.startswith(".")
        )
        folder = Path(dirpath)
        for name in sorted(filenames):
            yield folder / name


def is_regular_file(path: Path) -> bool:
    "."








    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode)


class TooLargeError(OSError):
    "."


def read_text_bounded(path: Path, limit: int = MAX_TEXT_BYTES) -> str:
    "."















    data = read_bounded(path, limit)
    if len(data) > limit:
        raise TooLargeError(f"larger than {limit} bytes: {path.name}")
    return data.decode("utf-8")


_FOLDER_REAL: dict[str, str] = {}
"""Resolved folders of this command's reads (cleared by `active`), so a scan
of many files in a few folders resolves each folder once."""


def _resolved(path: Path, link: bool) -> str:
    "."




    absolute = os.path.abspath(path)
    if link:
        return os.path.realpath(absolute)
    folder, name = os.path.split(absolute)
    return os.path.join(_real_folder(folder), name)


def _real_folder(folder: str) -> str:
    "."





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
    "."







    return Path(_resolved(path, os.path.islink(path)))


def read_bounded(path: Path, limit: int) -> bytes:
    "."




















    if is_secret(path):
        raise PermissionError(f"refusing to open a secret file: {path.name}")
    link = os.path.islink(path)
    real = _resolved(path, link)
    if real != os.fspath(path) and is_secret(real):
        raise PermissionError(f"refusing to open a secret file: {path.name}")
    if link:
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
