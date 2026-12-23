"""The secret file denylist and the shared project file walker (spec: CLI-PROJECT).

Every command that lists project files uses `walk_files`, so no command ever
opens a file that matches the denylist (brief section 14). Always import this
module as `specone.secrets`; it is not the standard library `secrets` module.
"""

from __future__ import annotations

import fnmatch
import os
import re
import stat
import subprocess
import threading
import time
from collections.abc import Iterator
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


def mask_local_paths(text: str, root: Path) -> str:
    """Masks local folders in text that is committed (CLI-HARDENING-AC08).

    The project root becomes `<project>` first, then the user's home folder
    `~`. Only a whole path prefix matches: one followed by a path separator
    or the end of the name, so `<root>2` is not changed.

    Args:
        text: The text, such as a test run's full output.
        root: The project root.

    Returns:
        The masked text.
    """
    text = _mask_prefix(text, root, "<project>")
    try:
        home = Path.home()
    except (RuntimeError, KeyError):  # no home folder known
        return text
    if home.parent == home:  # never mask a bare `/` or drive root
        return text
    return _mask_prefix(text, home, "~")


def is_secret(name: str) -> bool:
    """Tells whether a file name matches the secret denylist.

    Args:
        name: A file name (not a path). Matching ignores case.

    Returns:
        True when the file must never be opened.
    """
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern) for pattern in DENYLIST)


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
        if not is_secret(path.name) and is_regular_file(path):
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


def git(root: Path, *args: str) -> bytes | None:
    """Runs git and returns its raw stdout (the one git runner of the CLI).

    Args:
        root: The folder to run in.
        *args: The git arguments.

    Returns:
        The stdout, or None when git is missing, fails or times out.
    """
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
    if is_secret(path.name):
        raise PermissionError(f"refusing to open a secret file: {path.name}")
    if os.path.islink(path):  # also where O_NOFOLLOW is missing, such as Windows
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
