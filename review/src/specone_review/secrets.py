"""Secret file names and secret values kept out of model requests (REVIEW-HARDEN-AC08).

This mirrors the CLI's secret list, its name, path and folder rules and its
masking rules in `plugin/cli/src/specone/secrets.py`, because the Action
never imports the CLI (REVIEW-HARDEN-AC01); `review/tests/test_review_secrets.py`
keeps both equal. The adding `[secrets] files` entries of the base and the
head config both apply (their union); a `!` entry never does, so a pull
request can neither drop an entry nor allow a secret file (SECRET-LIST-AC07).
Standard library only. Always import it as `specone_review.secrets`.
"""

from __future__ import annotations

import fnmatch
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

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
)
"""The CLI's built-in list, in the same order (SECRET-LIST-AC07)."""

ENV_EXAMPLES: tuple[str, ...] = (".env.example", ".env.sample", ".env.template")
"""Example env files the built-in `.env.*` pattern skips (SECRET-LIST-AC02)."""

CONFIG_FILE = ".specone/config.toml"
MAX_CONFIG_BYTES = 1_000_000
PROTECTED_NAMES = ("spec.md", "design.md", "state.json", "review.sarif")

SECRET_VALUE_RE = re.compile(
    "|".join(
        (
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?-----END [A-Z0-9 ]*-----",
            r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA)[0-9A-Z]{16}\b",  # AWS access key IDs
            r"\bgh[pousr]_[A-Za-z0-9]{30,}\b",  # GitHub tokens
            r"\bgithub_pat_[A-Za-z0-9_]{20,}\b",
            r"\bglpat-[A-Za-z0-9_-]{20,}\b",  # GitLab
            r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b",  # Slack
            r"\bAIza[0-9A-Za-z_-]{35}\b",  # Google API keys
            r"\b[sr]k_(?:live|test)_[0-9A-Za-z]{16,}\b",  # Stripe
            r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b",  # Anthropic / OpenAI
            r"\bnpm_[A-Za-z0-9]{36}\b",
            r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",  # JWT
        )
    ),
    re.DOTALL,
)

# A quoted value of 8+ characters assigned to a name whose name has key,
# secret, token or password in it; the name stays, the value becomes `***`.
SECRET_ASSIGN_RE = re.compile(r"""(?<![\w.-])([\w.-]{1,128})(\s*[:=]\s*)(["'])[^"'\r\n]{8,}\3""")
_SECRET_NAME_RE = re.compile(r"(?i)key|secret|token|password")
# An unquoted value of 8+ characters up to the next whitespace.
SECRET_UNQUOTED_RE = re.compile(r"""(?<![\w.-])([\w.-]{1,128})(\s*[:=][ \t]*)([^\s"'*]\S{7,})""")


def _mask_assign(match: re.Match[str]) -> str:
    """Masks one quoted assignment's value when its name looks secret."""
    name, sep, quote = match.group(1), match.group(2), match.group(3)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}{quote}***{quote}"


def _mask_unquoted(match: re.Match[str]) -> str:
    """Masks one unquoted assignment's value when its name looks secret."""
    name, sep = match.group(1), match.group(2)
    if not _SECRET_NAME_RE.search(name):
        return match.group(0)
    return f"{name}{sep}***"


def mask_secret_values(text: str) -> str:
    """Replaces secret values with `***`, with the CLI's rules.

    Args:
        text: The text that goes into a request.

    Returns:
        The text with every private key block, known key or token format and
        secret-named assignment value replaced by `***`.
    """
    masked = SECRET_VALUE_RE.sub("***", text)
    masked = SECRET_ASSIGN_RE.sub(_mask_assign, masked)
    return SECRET_UNQUOTED_RE.sub(_mask_unquoted, masked)


@dataclass(frozen=True)
class _Entry:
    """One adding `[secrets] files` entry, as a pattern over lower-case text."""

    regex: re.Pattern[str]
    folder: bool
    anchored: bool


_ENTRIES: list[_Entry] = []
_SPECS_DIR: list[str] = ["specs/features"]


def _glob(pattern: str) -> str:
    """Turns a gitignore glob into a regular expression (`*`, `?`, `[...]`, `**`)."""
    out: list[str] = []
    index, size = 0, len(pattern)
    while index < size:
        if pattern.startswith("**/", index):
            out.append("(?:[^/]*/)*")
            index += 3
            continue
        if pattern.startswith("/**", index) and index + 3 == size:
            out.append("(?:/.*)?")
            index += 3
            continue
        if pattern.startswith("**", index):
            out.append(".*")
            index += 2
            continue
        char = pattern[index]
        if char == "*":
            out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        elif char == "[":
            end = index + 1
            if end < size and pattern[end] in "!^":
                end += 1
            if end < size and pattern[end] == "]":
                end += 1
            end = pattern.find("]", end)
            if end < 0:
                out.append(re.escape(char))
            else:
                inner = pattern[index + 1 : end]
                if inner[:1] in ("!", "^"):
                    inner = "^" + inner[1:]
                out.append("[" + inner.replace("\\", "\\\\") + "]")
                index = end + 1
                continue
        elif char == "\\" and index + 1 < size:
            out.append(re.escape(pattern[index + 1]))
            index += 2
            continue
        else:
            out.append(re.escape(char))
        index += 1
    return "".join(out)


def _entry(item: object) -> _Entry | None:
    """An adding entry, or None for a `!` entry or a bad one."""
    if (
        not isinstance(item, str)
        or not item.strip()
        or item.startswith("!")
        or not item.strip("/")
        or any(char in item for char in "\n\r\0")
    ):
        return None
    folder = item.endswith("/")
    body = item[:-1] if folder else item
    anchored = "/" in body
    try:
        # One leading `/` anchors the entry, as in the CLI (REVIEW-HARDEN-AC08).
        regex = re.compile(_glob((body[1:] if body.startswith("/") else body).lower()))
    except re.error:
        return None
    return _Entry(regex, folder, anchored)


def config_entries(root: Path) -> list[str]:
    """The adding `[secrets] files` entries of `<root>/.specone/config.toml`.

    Pull request content: read only as a regular file (no link) of at most
    1 MB that is valid UTF-8 TOML; otherwise none. `!` entries are left out.
    """
    folder = root / ".specone"
    path = root / CONFIG_FILE
    try:
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            return []
        if path.stat().st_size > MAX_CONFIG_BYTES:
            return []
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return []
    table = config.get("secrets")
    files = table.get("files") if isinstance(table, dict) else None
    if not isinstance(files, list):
        return []
    # Every valid adding entry applies, as in the CLI (a long list only warns there).
    return [i for i in files if isinstance(i, str) and _entry(i)]


def use_entries(entries: Iterable[str], specs_dir: str = "specs/features") -> None:
    """Sets the adding entries this run applies: the base and head entries together.

    Args:
        entries: The adding entries.
        specs_dir: The specs folder, whose spec files no entry hides.
    """
    _ENTRIES[:] = [e for e in (_entry(item) for item in dict.fromkeys(entries)) if e]
    _SPECS_DIR[:] = [specs_dir.strip("/").lower() or "specs/features"]


def _built_in(low: list[str]) -> bool:
    """Whether the built-in list matches a lower-case path (name, path and folder rules)."""
    name, folders = low[-1], low[:-1]
    for pattern in DENYLIST:
        if pattern.endswith("/"):
            if pattern[:-1] in folders:
                return True
        elif "/" in pattern:
            pieces = pattern.split("/")
            if low[-len(pieces) :] == pieces:
                return True
        elif fnmatch.fnmatchcase(name, pattern) and not (
            pattern == ".env.*" and name in ENV_EXAMPLES
        ):
            return True
    return False


def _entry_hit(entry: _Entry, low: list[str]) -> bool:
    """Whether an adding entry matches a lower-case root-relative path (gitignore rules)."""
    if entry.anchored:
        prefixes = ["/".join(low[:count]) for count in range(1, len(low))]
        if not entry.folder:
            prefixes.append("/".join(low))
        return any(entry.regex.fullmatch(prefix) for prefix in prefixes)
    names = low[:-1] if entry.folder else low
    return any(entry.regex.fullmatch(name) for name in names)


def _specone_file(low: list[str]) -> bool:
    """Whether a path is one of specone's own files, which entries never hide."""
    folder = _SPECS_DIR[0].split("/")
    return low[0] == ".specone" or (
        low[-1] in PROTECTED_NAMES and low[: len(folder)] == folder and len(low) > len(folder)
    )


def is_secret(path: str) -> bool:
    """Tells whether a file is on the secret list (the CLI's rules, SECRET-LIST-AC07).

    Args:
        path: A root-relative POSIX path or a file name. Matching ignores case.

    Returns:
        True when the file must never go into a request.
    """
    low = [part.lower() for part in path.replace("\\", "/").split("/") if part not in ("", ".")]
    if not low:
        return False
    if _built_in(low):
        return True
    return not _specone_file(low) and any(_entry_hit(entry, low) for entry in _ENTRIES)
