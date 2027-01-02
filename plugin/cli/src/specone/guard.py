"""`specone guard`: the plugin's PreToolUse hook (specs: SECRET-GUARD, HUMAN-ONLY).

Claude Code sends each tool call's JSON on stdin. A `deny` decision, with a
reason Claude sees, goes to a call that names a secret file (the CLI's own
list, `secrets.DENYLIST`; SECRET-GUARD AC01, AC02), a Bash call that runs a
human-only command (`specone approve`, also with `--pr`, `findings waive`,
the removed `findings accept`, `audit waive`, `--force`; HUMAN-ONLY-AC01, APPROVE-PR-AC03,
WAIVER-HUMAN-AC04) or approves a
pull request with `gh` (APPROVE-PR-AC06), or a call
that writes a spec's `state.json` or `review.sarif` (HUMAN-ONLY-AC06), or
an agent write to the `[secrets]` setting in `.specone/config.toml`
(SECRET-LIST-AC06). The secret list is the project's: the built-in list and
`[secrets] files`, read from the one config file found from the call's `cwd`
(SECRET-LIST-AC06, SECRET-GUARD-AC03); every value is checked as a whole
path with the path and folder rules.
Everything else, and any input this module does not understand, is let
through without output (SECRET-GUARD-AC03): a hook that crashed or exited 2
would block the user's session.

`cli.main` runs this before the normal project loading, so a broken
`.specone/config.toml` can never turn into exit 2 ("block").
"""

from __future__ import annotations

import bisect
import contextlib
import contextvars
import dataclasses
import errno
import fnmatch
import functools
import io
import itertools
import json
import os
import posixpath
import re
import shlex
import signal
import stat
import sys
import threading
import time
import tomllib
from collections.abc import Callable, Container, Iterable, Iterator
from pathlib import Path
from typing import IO, Any

from specone import guard_text, secrets
from specone.command import Result, Subparsers, add_command
from specone.owner import ADVISORY_USAGE, SLASH, USAGES
from specone.secrets import DENYLIST, SecretRules, windows_name

# SECURITY-HARDEN-AC01: tools whose `command` runs the Bash checks.
COMMAND_TOOLS = ("Bash", "Monitor", "PowerShell")
# Tool name -> the tool_input keys that hold a path, a glob or a file pattern.
PATH_KEYS: dict[str, tuple[str, ...]] = {
    "Read": ("file_path",),
    "Edit": ("file_path",),
    "Write": ("file_path",),
    "MultiEdit": ("file_path",),
    "NotebookEdit": ("notebook_path",),
    "Grep": ("path", "glob"),
    "Glob": ("pattern", "path"),
}
GLOB_TAIL = "*?"
GLOB_CHARS = "*?["
# One sample name per secret pattern, and names that are never secret: a glob
# that matches a secret sample but no ordinary name is refused (`.e?v`), while
# `*` or `.*` stay allowed because they also match ordinary files.
SECRET_SAMPLES = tuple(pattern.replace("*", "x") for pattern in DENYLIST if "/" not in pattern)
# The ordinary names include one per extension the list shares with ordinary
# files (`*.tfvars.json`, `.yarnrc.yml`, `pip.ini`, `pip.conf`), so `*.json`
# or `*.conf` stays allowed (SECRET-LIST-AC06).
ORDINARY_SAMPLES = (
    "readme.md", "main.py", "notes.txt", "src", ".gitignore",
    "package.json", "ci.yml", "setup.ini", "app.conf", "app-config.json",
)  # fmt: skip
SHELL_SPLIT = re.compile(r"[;&|<>()]+")
UNQUOTE = str.maketrans("", "", "'\"")
DRIVE = re.compile(r"[A-Za-z]:[\\/]")  # a drive path: `C:\x` or `c:/x` (GUARD-WINDOWS-AC01)
# A `:` that is not a drive colon: one not followed by a slash, not after a
# letter, or after a letter that is not at the start of a piece (a drive
# letter comes first or after `=`, `@`, `<` or `:`; GUARD-WINDOWS-AC01).
NOT_DRIVE_COLON = re.compile(r":(?![\\/])|(?<![A-Za-z]):|(?<=[^=@<:][A-Za-z]):")
WINDOWS = os.name == "nt"
CHANGES_FOLDER = re.compile(r"(?:^|[\s;&|(`])(?:cd|pushd)(?=[\s;&|)]|$)")
# A PowerShell folder change: any case, optionally module-qualified (SECURITY-HARDEN-AC01).
PS_CHANGES_FOLDER = re.compile(
    r"(?:^|[\s;&|(`])(?:[\w.-]+[/\\])?(?:set-location|sl|chdir|push-location|cd|pushd)"
    r"(?=[\s;&|)]|$)",
    re.IGNORECASE,
)


@functools.lru_cache(maxsize=8)
def _samples(adding: tuple[str, ...]) -> tuple[str, ...]:
    """Sample names for the built-in name patterns and the project's name entries."""
    extra = (entry.replace("*", "x") for entry in adding if "/" not in entry)
    return tuple(dict.fromkeys((*SECRET_SAMPLES, *(e.lower() for e in extra))))


@functools.lru_cache(maxsize=8)
def _candidate(adding: tuple[str, ...]) -> re.Pattern[str]:
    """Literal pieces of the secret patterns and the project's adding entries.

    `.env`, `id_rsa`, `.pem`, `certs/`, ... and the glob characters: a word
    without any of them names no secret file (SECRET-LIST-AC06).
    """
    pieces = {
        re.escape(piece.lstrip("/"))
        for pattern in (*DENYLIST, *adding)
        for piece in re.split(r"[*?\[\]]+", pattern)
        if piece.lstrip("/")
    }
    return re.compile("|".join(sorted(pieces | {r"[*?\[]"})), re.IGNORECASE)


def _rules(rules: SecretRules | None) -> SecretRules:
    """The rules a check uses (default: the active rules)."""
    return rules if rules is not None else secrets.current_rules()


def _absolute(path: str) -> bool:
    """Whether a path is absolute: `/...` or a drive path on any OS (GUARD-WINDOWS-AC01)."""
    return path.startswith("/") or bool(DRIVE.match(path))


def _join(base: str, path: str) -> str:
    """`posixpath.join`, except that a drive path stands alone, in `/` form (GUARD-WINDOWS-AC01)."""
    return path.replace("\\", "/") if DRIVE.match(path) else posixpath.join(base, path)


def _full(path: str, cwd: str) -> str:
    """A path joined with the call's folder unless it is absolute or from home."""
    if DRIVE.match(path):
        return path.replace("\\", "/")
    if not cwd or path.startswith(("/", "~")):
        return path
    return posixpath.join(cwd.replace("\\", "/"), path)


def _home(path: str) -> str:
    """`expanduser`, or the path as given when Python cannot read it (SECRET-GUARD-AC03)."""
    with contextlib.suppress(OSError, ValueError):
        return os.path.expanduser(path)
    return path


def _real(path: str) -> str:
    """`os.path.realpath`, asked once per path in one hook call (slow on Windows)."""
    work = FOLDER_WORK.get()
    if work is None:
        return os.path.realpath(path)
    work.tick()
    if len(path) > MAX_KEPT_PATH:
        return os.path.realpath(path)
    if path not in work.real:
        slashes = path.replace("\\", "/") if WINDOWS else path
        if not os.path.isabs(path) or posixpath.normpath(slashes) != slashes:
            # relative, or with `..`, `.` or `//`: only the real lookup
            work.real[path] = os.path.realpath(path)
            return work.real[path]
        work.real[path] = _below_missing(path, work) or os.path.realpath(path)
        at, real = path, work.real[path]
        for _ in range(MAX_PARENTS):  # it and its near parents that do not exist
            if at in work.missing or not _is_missing(at, real):
                break
            work.missing.add(at)
            work.real[at] = real
            at, real = os.path.dirname(at), os.path.dirname(real)
    return work.real[path]


def _is_missing(path: str, real: str) -> bool:
    """Whether nothing is there; a path that may not be read is not missing.

    A path too long for the system counts only when no link in it was followed.
    """
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError as error:
        return error.errno == errno.ENAMETOOLONG and path == real
    except ValueError:
        return False
    return False


def _below_missing(path: str, work: FolderWork) -> str | None:
    """The real path when a near parent is known not to exist: no link can be below it."""
    parent, names = path, []
    for _ in range(MAX_PARENTS):
        parent, name = os.path.split(parent)
        if not name:
            return None
        names.append(name)
        if parent in work.missing:
            return os.path.normpath(os.path.join(work.real[parent], *reversed(names)))
    return None


def _realpath(path: str, cwd: str = "") -> str | None:
    """A path with links followed, or None when it cannot be resolved.

    A lone surrogate or a NUL makes `os.path.realpath` raise; such a path is
    left to the name checks, so it never skips the others (final audit).
    A relative path is taken from `cwd` ("" for the current folder). The
    result is in `/` form on Windows. On another OS a drive path stays
    absolute, in `/` form, unless a real entry named like its drive (`C:`)
    is there: then it is a folder, and its links are followed
    (GUARD-WINDOWS-AC01, AC02; review F1).
    """
    try:
        if not WINDOWS:
            if DRIVE.match(cwd) and not _absolute(path):  # a drive folder: join in `/` form
                path, cwd = posixpath.join(cwd.replace("\\", "/"), path), ""
            if DRIVE.match(path):
                path = path.replace("\\", "/")
                if not os.path.lexists(os.path.join(cwd, path[:2])):
                    return posixpath.normpath(path)
        real = _real(os.path.join(cwd, path))
    except (OSError, ValueError):
        return None
    return real.replace("\\", "/") if WINDOWS else real


def _path_secret(path: str, cwd: str, rules: SecretRules, allow: bool, folder: bool) -> str | None:
    """The secret file or folder one whole value names (SECRET-LIST-AC06)."""
    base = path.rstrip("/")
    trimmed = base.rstrip(GLOB_TAIL)  # `.env*` names `.env`, `secrets/**` names `secrets/`
    probes = [(base, folder or path.endswith("/"))]
    if trimmed != base:
        probes.append((trimmed.rstrip("/"), trimmed.endswith("/")))
    for probe, is_folder in probes:
        if not probe:
            continue
        full = _full(probe, cwd)
        found = secrets.secret_match(full, rules, allow=allow)
        if found:
            return found
        if is_folder and secrets.secret_match(full + "/x", rules, allow=False):
            return probe + "/"
    name = base.rsplit("/", 1)[-1]
    if any(char in name for char in GLOB_CHARS):
        glob = name.lower()
        samples = _samples(rules.adding)
        hit = next((s for s in samples if _glob_match(s, glob)), None)
        if hit and not any(_glob_match(s, glob) for s in ORDINARY_SAMPLES):
            return name
    if any(char in folder_part for folder_part in base.split("/")[:-1] for char in GLOB_CHARS):
        return _folder_glob(base, rules)
    return None


def _glob_match(name: str, glob: str) -> bool:
    """Whether a name matches a glob; a `[` with no `]` after it is literal (SECRET-GUARD-AC03).

    Such a `[` is a plain character either way, but fnmatch looks for its `]`
    in the rest of the word each time: a word full of `[` took seconds.
    """
    if not any(char in glob for char in GLOB_CHARS):
        return name == glob
    glob = glob.replace("[^", "[!")  # bash's `[^x]` is fnmatch's `[!x]` (final audit)
    last = glob.rfind("]")
    if "[" in glob[last + 1 :]:
        glob = glob[: last + 1] + glob[last + 1 :].replace("[", "[[]")
    return fnmatch.fnmatchcase(name, glob)


def _glob_hits(glob: str, sample: str) -> bool:
    """Whether a path part with wildcards reaches a secret sample and no ordinary name."""
    glob = glob.lower()
    return _glob_match(sample, glob) and not any(_glob_match(s, glob) for s in ORDINARY_SAMPLES)


def _folder_glob(base: str, rules: SecretRules) -> str | None:
    """The path or folder pattern a path with a wildcard folder part reaches, or None.

    `~/.kub?/config` reaches `.kube/config` and `~/.ss?/x` reaches `.ssh/`
    (SECRET-GUARD-AC02): each pattern part is matched against the path's
    parts, wildcard parts only when no ordinary name matches them.
    """
    parts = [part for part in base.split("/") if part not in ("", ".")]
    patterns = [p for p in (*DENYLIST, *rules.adding) if "/" in p.strip("/")] + [
        p for p in (*DENYLIST, *rules.adding) if p.endswith("/") and "/" not in p.rstrip("/")
    ]
    for pattern in dict.fromkeys(patterns):
        wanted = pattern.strip("/").lower().split("/")
        sample = [part.replace("*", "x") for part in wanted]
        folder = pattern.endswith("/")
        spots = range(len(parts) - len(wanted) + 1) if folder else [len(parts) - len(wanted)]
        for start in spots:
            if start < 0:
                continue
            window = parts[start : start + len(wanted)]
            if all(
                _glob_hits(part, want)
                if any(c in part for c in GLOB_CHARS)
                else fnmatch.fnmatchcase(part.lower(), pat)
                for part, want, pat in zip(window, sample, wanted, strict=True)
            ):
                return pattern
    return None


GLOB_MARKS = re.compile(r"\s+|[,{}]")


def _glob_list(value: str) -> list[str]:
    """The globs of one Grep `glob`: split at white space and at commas outside braces.

    A comma is inside braces when the next brace after it is `}`. Read from the
    end, so a long value stays linear.
    """
    parts, end, closing = [], len(value), False
    for mark in reversed(list(GLOB_MARKS.finditer(value))):
        if mark[0] in "{}":
            closing = mark[0] == "}"
        elif mark[0] != "," or not closing:
            parts.append(value[mark.end() : end])
            end = mark.start()
    return [value[:end], *reversed(parts)]


JOINED_FLAG = re.compile(r"-[A-Za-z]")  # a short flag with its value joined: `-T<file>`


def secret_name(
    value: str,
    cwd: str = "",
    rules: SecretRules | None = None,
    allow: bool = True,
    folder: bool = False,
) -> str | None:
    """Returns the secret file or path a path, glob or shell word names, or None.

    The whole value is checked with the path and folder rules, as it is and
    with trailing glob characters removed (`.env*` names `.env`,
    `.kube/config*` names `.kube/config`). A relative value is taken from
    `cwd`, so a `!` entry allows only its own file.

    Args:
        value: The path, glob or word.
        cwd: The call's working folder ("" when unknown).
        rules: The project's rules (default: the active rules).
        allow: Whether `!` entries apply (False for a search glob).
        folder: Whether the value is a folder searched inside.
    """
    rules = _rules(rules)
    word = value.strip().strip("'\"")
    pieces = [word, *word.split("=")[1:]]  # `X=.env` names `.env`
    # Final audit: a name glued to a prefix: `rev:<file>` and `<file>:/dst`, a
    # joined short flag (`-T<file>`), and curl's `@<file>` (`-d@<file>`, `f=@<file>`).
    if ":" in word:
        pieces += _colon_pieces(word)
    if JOINED_FLAG.match(word):
        pieces.append(word[2:])
    glued = [piece.strip()[1:] for piece in pieces if piece.strip().startswith(("@", "<"))]
    # curl's form suffixes: `f=@<file>;type=text/plain` (final audit re-check)
    pieces += [*glued, *(re.split(r"[;,]", piece, maxsplit=1)[0].strip() for piece in glued)]
    for piece in dict.fromkeys(pieces):
        path = piece.replace("\\", "/")
        if not path.strip("/"):
            continue
        found = _path_secret(path, cwd, rules, allow, folder)
        if found:
            return found
    return None


SEARCH_PROGRAM = re.compile(r"(?:^|[\s;&|(])(?:grep|egrep|rg|sed|awk)\s")
SEARCH_START = re.compile(
    r"[ \t]*(?:[A-Za-z_][A-Za-z0-9_]*=[^\s;&|()]*[ \t]+)*(?:grep|egrep|rg|sed|awk)\s"
)


def _search_alternation(command: str) -> str:
    """The command with a backslash before `|` dropped inside quotes in a search program's part.

    GUARD-SHELL-AC06: one pass; a part starts after `;`, `|`, `&`, `(` or a
    line break outside quotes, and counts when its program is `grep`,
    `egrep`, `rg`, `sed` or `awk` (review F4, F9).
    """
    out: list[str] = []
    quote = ""
    breaks = set(_segment_breaks(command, {}))  # review F25: one scanner for where parts start
    search = False
    index = 0
    while index < len(command):
        if index == 0 or index in breaks:
            search = SEARCH_START.match(command, index) is not None
        char = command[index]
        pair = command[index : index + 2]
        if quote and pair == "\\|" and search:
            out.append("|")
            index += 2
            continue
        if char == "\\" and quote != "'" and index + 1 < len(command):
            out.append(pair)
            index += 2
            continue
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        out.append(char)
        index += 1
    return "".join(out)


def shell_words(command: str) -> list[str]:
    """Splits a shell command into words, redirect targets included.

    A command over `MAX_COMMAND` characters is split on white space only:
    `shlex` builds each word one character at a time, which on a very long
    word would pass the hook's time limit (SECRET-GUARD-AC03).
    """
    if not WINDOWS and len(command) <= MAX_COMMAND and SEARCH_PROGRAM.search(command):
        # GUARD-SHELL-AC06: a `\|` inside a quoted search pattern is alternation, not a path.
        command = _search_alternation(command)
    spaced = SHELL_SPLIT.sub(lambda m: f" {m.group(0)} ", command)
    if len(spaced) > MAX_COMMAND:
        # Every quote goes (over-matching, never under-matching),
        # and each distinct word is checked once, so the check stays linear.
        # A backslash is checked both as an escape (dropped) and as a Windows
        # path separator (`/`).
        plain = spaced.translate(UNQUOTE)
        both = plain.replace("\\", "").split() + plain.replace("\\", "/").split()
        # Only a word with a literal piece of a secret pattern or a project
        # entry, or a glob character, can name a secret file (SECRET-GUARD-AC03:
        # stays fast; SECRET-LIST-AC06).
        candidate = _candidate(secrets.current_rules().adding)
        return [w for w in dict.fromkeys(both) if candidate.search(w)]
    try:
        words = shlex.split(spaced, posix=True)
    except ValueError:  # unbalanced quotes: a plain split is good enough here
        words = [w.strip("'\"") for w in spaced.split()]
    if "\\" in spaced:  # `shlex` drops a Windows separator: `.docker\config.json`
        words += [w.strip("'\"").replace("\\", "/") for w in spaced.split() if "\\" in w]
    return [w for w in words if w and not SHELL_SPLIT.fullmatch(w)]


def _bash_secret_words(
    command: str, rules: SecretRules, depth: int = 0, notes: str | None = None
) -> list[str]:
    """The words a Bash command can open a file by, as bash reads them (SECRET-GUARD-AC02).

    Each `$'...'` is decoded, the `$` of `$"..."` dropped and each brace list
    expanded (`.{a,b}`). Past the brace limits, or in a very long command, a
    braced word is matched as a pattern instead: the secret sample it can
    make is added as a word. `notes` is the one of `_text_heredocs`.
    """
    plain, named = _text_heredocs(command, notes)
    text = _ansi_c(plain)
    words = [*shell_words(text), *named]
    words += [word[1:] for word in words if word.startswith("$") and len(word) > 1]
    if '$"' in text:  # bash drops the `$` of `$"..."` inside a word too (final audit)
        words += shell_words(text.replace('$"', '"'))
    if depth < MAX_NESTING:  # `"$(cat <file>)"`: bash runs it (final audit)
        for inner in quoted_substitutions(command):
            words += _bash_secret_words(inner, rules, depth + 1)
    braced = [word for word in words if "{" in word and "}" in word]
    if len(command) > MAX_COMMAND:
        braced = [w for w in text.split() if "{" in w and "}" in w]
    if not braced:
        return words
    expanded = None
    if len(command) <= MAX_COMMAND:
        expanded = _expand_words(words, [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS])
    if expanded is not None:
        return list(dict.fromkeys([*words, *expanded]))
    hits = (_brace_hit(word, rules) for word in braced)
    return [*words, *(hit for hit in hits if hit)]


# The `git` and `gh` subcommands that read a body as text. Any other one could be
# an alias, and a `!` alias hands the body to a shell (task review F1).
# `hash-object` is left out: `--stdin-paths` reads each body line as a path (review F12).
TEXT_SUBCOMMANDS = {
    "git": ("commit", "tag", "notes", "interpret-trailers", "stripspace"),
    "gh": ("pr", "issue", "release", "gist", "api"),
}
PIPE_PIECES = re.compile(r"\|\||&&|[;&|\n]")
# A name written as a path: right after a `/`, a quote or a backtick (`secret_named`).
PATH_NAME = re.compile(r"""[/'"`]([^\s/'"`()\[\],;]+)""")
# Grouping, substitution or process substitution can feed a body to another program.
NOT_PLAIN = re.compile(r"[(){}`]")
# A redirect and its target as written: `>`, `>>`, `>|`, `2>`, `&>`.
REDIRECT = re.compile(r">>?\|?\s*(\S*)")
# The only write target a prose body may go to: a plain relative name, with no
# glob, quote, `$` or `~`, and no part starting with `.` (`.git`, `.specone`,
# any case), checked as written (task review F2).
PLAIN_TARGET = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
FD_TARGET = re.compile(r"&(?:\d+|-)")
# Flags that make git read each stdin line as a path, not text (review F12).
PATH_FLAGS = ("--stdin-paths", "--pathspec-from-file")
# git's top-level flags that take no value. Before a text subcommand only these,
# `-C <dir>` and a `--name=value` flag may come: a flag with a separate value
# (`--namespace commit x`) hides the real subcommand, and `--exec-path` or
# `-c`/`--config*` change the program, so the body stays checked (review F20).
GIT_PLAIN_FLAGS = (
    "-p",
    "-P",
    "--paginate",
    "--no-pager",
    "--bare",
    "--no-replace-objects",
    "--no-lazy-fetch",
    "--no-optional-locks",
    "--no-advice",
    "--literal-pathspecs",
    "--glob-pathspecs",
    "--noglob-pathspecs",
    "--icase-pathspecs",
)


CHANGES_PROGRAM = ("--config", "--exec-path")
# GUARD-PROSE-AC05: what a call that writes notes may hold more.
READER_NAMES = ("cat", "tee")  # a file of this name could run later in the same call
NOTES_ENDINGS = (".md", ".txt")
JOINS_NOTES = ("", "&&", ";", "\n")  # what may stand before and after a program beside notes
NOT_IN_TARGET = re.compile(r"[$`\\*?\[\]{}\x00-\x1f\x7f]")
PLAIN_NOTES = "notes.md"  # stands for an accepted target
TEE_OPTIONS = ("-a", "-i", "--append")
LAUNCHER_ENDINGS = ("/specone", "/specone.cmd")


def _plain_target(target: str) -> bool:
    """Whether a write target is a plain relative name, stdout or `/dev/null`."""
    if target in ("-", "/dev/null") or FD_TARGET.fullmatch(target):
        return True
    if _reader_name(target):
        return False
    return bool(PLAIN_TARGET.fullmatch(target)) and "/." not in target


def _reader_name(target: str) -> bool:
    """Whether a file is named `cat` or `tee`, in any case and with any ending (GUARD-PROSE)."""
    return posixpath.basename(target).lower().split(".", 1)[0] in READER_NAMES


def _path_flag(word: str) -> bool:
    """Whether a word is a PATH_FLAGS entry or a long-option prefix of one (review F16)."""
    name = word.split("=", 1)[0]
    return name.startswith("--") and len(name) > 2 and any(f.startswith(name) for f in PATH_FLAGS)


def _words(piece: str) -> list[str] | None:
    """The words of a simple command as bash unquotes them, redirects removed.

    None when the quotes do not close. Every check reads this one word form, so
    a quoted or escaped `"tee"` cannot pass one check and fail another (review F18).
    """
    try:
        return shlex.split(REDIRECT.sub(" ", piece))
    except ValueError:
        return None


def _text_reader(piece: str) -> bool:
    """Whether a simple command is a text reader (`cat`, `tee`, `git commit`, ...).

    Only the bare word `specone` counts, not a path to a launcher the same
    call could write (task review F3). Every write target must be plain.
    A flag that reads paths from stdin (`--pathspec-from-file=-`) makes the
    body a list of paths, not text (review F12), and so does any unique
    prefix git accepts for it (`--pathspec-from=-`, review F16). Words are
    read unquoted, as bash runs them (review F17). Any `$` (`$'..'`, `$VAR`)
    or a quoted or escaped program name makes it not a reader: shlex does
    not expand them as bash does (review F17, F18). Before the subcommand
    only `-C <dir>` and GIT_PLAIN_FLAGS (git) and `--name=value` flags other
    than `--config*` and `--exec-path` may come: any other flag could hide
    the real subcommand or change the program (review F20).
    """
    if not all(_plain_target(target) for target in REDIRECT.findall(piece)):
        return False
    words = _words(piece)
    raw = REDIRECT.sub(" ", piece).split()
    if not words or "$" in piece or raw[0] != words[0]:
        return False
    first = words[0]
    if first == "tee":
        return all(_plain_target(word) for word in words[1:] if not word.startswith(("-", "<")))
    if first in ("cat", "specone"):
        return True
    if first not in TEXT_SUBCOMMANDS or "!" in piece:
        return False
    if any(_path_flag(word) for word in words):
        return False
    return _subcommand(first, words[1:]) in TEXT_SUBCOMMANDS[first]


def _subcommand(first: str, words: list[str]) -> str | None:
    """The subcommand after plain options only; None when an option may change it (review F20)."""
    rest = iter(words)
    for word in rest:
        if first == "git" and word == "-C":  # `git -C <dir> commit`
            next(rest, None)
        elif first == "git" and word in GIT_PLAIN_FLAGS:
            continue
        elif word.startswith("--") and "=" in word and not word.startswith(CHANGES_PROGRAM):
            continue  # `git --git-dir=<dir> commit`
        elif word.startswith("-"):  # `-c alias.x='!sh'`, `--namespace commit x`, `gh -R`
            return None
        else:
            return word
    return None


def _writes_file(piece: str) -> bool:
    """Whether a simple command writes to a file: not stdout, `/dev/null` or `&N`.

    Reads the unquoted words, so `"tee" run.sh` counts as a write; words that
    cannot be read count as a write (review F18).
    """
    targets = REDIRECT.findall(piece)
    words = _words(piece)
    if words is None:
        return True
    if words[:1] == ["tee"]:
        targets += [word for word in words[1:] if not word.startswith(("-", "<"))]
    return any(
        not (target in ("-", "/dev/null") or FD_TARGET.fullmatch(target)) for target in targets
    )


def _notes_target(word: guard_text.Word, call: str) -> bool:
    """Whether a write target is one GUARD-PROSE-AC05 adds: absolute, in quotes, or both."""
    path = word.text
    if word.raw and not _absolute(path):
        return False  # a plain relative one is left to PLAIN_TARGET
    if not word.raw and call[word.start + 1 : word.end - 1] != path:
        return False  # not one whole quoted word
    if not path or path.startswith(("~", "-")) or NOT_IN_TARGET.search(path):
        return False
    hidden = any(part.startswith(".") for part in path.split("/"))
    return not (hidden or path.endswith("/") or _reader_name(path))


def _cli_launchers(words: Iterable[guard_text.Word], cwd: str) -> set[str]:
    """Which of these words are the project's launcher or this CLI's own (GUARD-PROSE-AC05).

    The real path of such a word must be one of these files, and the path itself no link.
    """
    paths = {w.text for w in words if w.soft < 0 and w.text.endswith(LAUNCHER_ENDINGS)}
    if not paths:
        return set()
    folders = [(Path(__file__).resolve().parents[2] / "bin").as_posix()]
    root = _realpath(_project_root(cwd)) if cwd else None
    if root:
        folders.append(f"{root}/.specone/bin")
    known = {os.path.normcase(folder + name) for folder in folders for name in LAUNCHER_ENDINGS}
    found = set()
    for path in paths:
        full = _full(path, cwd)
        if _absolute(full) and not _is_link(full) and os.path.isfile(full):
            real = _realpath(full)
            if real is not None and os.path.normcase(real) in known:
                found.add(path)
    return found


def _notes_call(call: str, cwd: str) -> tuple[str, list[bool]]:
    """A heredoc call with GUARD-PROSE-AC05's new forms written as the plain ones.

    An accepted write target becomes `notes.md`, a launcher path `specone`,
    and `mkdir`, `wc`, `ls` and `git add` go where they may stand beside
    notes. `_text_heredocs` then judges the result by its own rules. The
    second value tells for each heredoc whether `specone findings add` itself
    reads it. A call that cannot be read for sure comes back as it is.
    """
    commands = guard_text.split(call)
    if commands is None:
        return call, []
    edits: list[tuple[int, int, str]] = []
    targets: list[guard_text.Word] = []
    reports: list[bool] = []
    launchers = _cli_launchers((c.words[0] for c in commands if c.words), cwd)
    for command in commands:
        first = command.words[0] if command.words else None
        cli = first is not None and first.raw and first.text == "specone"
        if first is not None and first.soft < 0 and first.text in launchers:
            edits.append((first.start, first.end, "specone"))
            cli = True
        adds = [word.text for word in command.words[1:3] if word.raw] == ["findings", "add"]
        for mark, word in command.redirects:
            if mark in ("<<", "<<-"):
                reports.append(cli and adds)
            elif ">" in mark and not (mark == ">&" and guard_text.DIGITS.fullmatch(word.text)):
                targets.append(word)
        if first is not None and first.raw and first.text == "tee":
            targets += [word for word in command.words[1:] if word.text not in TEE_OPTIONS]
    for word in filter(lambda word: _notes_target(word, call), targets):  # `/dev/null` is no file
        edits.append((word.start, word.end, word.text if word.text == "/dev/null" else PLAIN_NOTES))
    if targets and all(word.text.endswith(NOTES_ENDINGS) for word in targets):
        edits += [(c.start, c.end, "") for c in commands if _beside_notes(c)]
    out: list[str] = []
    copied = 0
    for start, end, text in sorted(edits):
        out += (call[copied:start], text)
        copied = end
    return "".join([*out, call[copied:]]), reports


def _beside_notes(command: guard_text.Command) -> bool:
    """Whether a simple command is one that may stand beside notes, with no pipe and no write."""
    return (
        guard_text.known_options(command, guard_text.BESIDE_NOTES)
        and command.before in JOINS_NOTES
        and command.after in JOINS_NOTES
        and all(mark == "<" for mark, _ in command.redirects)
    )


def _text_heredocs(command: str, notes: str | None = None) -> tuple[str, list[str]]:
    """The command without its prose heredoc bodies, and the extra words to check.

    The extra words are the paths a prose body names, or, for a checked body,
    its words split on white space and quotes.

    E2E-FIXES-AC01: a body read as text by `cat`, `tee`, `git`, `gh` or the
    CLI is prose: a secret name in it counts only when written as a path. It
    counts as prose only when every simple command in the call is such a
    reader and every write target is a plain relative name; otherwise a body
    written to a file could run later in the same call (task review F2). When
    any piece writes a file, every piece must be `cat` or `tee`: `git`, `gh` or
    the CLI could run that file (task review F4). A body counts as prose only
    when the call has no CR, its delimiter is a plain word and an exact line
    closed it (gap audit). Any other body, and the command line, stay whole.

    `notes` is the working folder of a Bash call the agent makes itself. It
    turns on GUARD-PROSE-AC05's wider forms (`_notes_call`); a body that
    `specone findings add` reads then names no file at all.
    """
    if "<<" not in command or len(command) > MAX_COMMAND:
        return command, []
    text, _, docs = _heredoc_scan(command)
    # Bash reads no quotes in a body: a checked body is also split on quotes
    # (`os.system('cat <name>')`, task review F4).
    checked = [w for _, _, a, b, _ in docs for w in re.split(r"[\s'\"]+", command[a:b]) if w]
    if "\r" in command or not all(exact for *_, exact in docs):  # gap audit: bash ends a
        return command, checked  # body only at an exact line; a trimmed compare is unsafe
    reports: list[bool] = []
    if notes is not None:
        text, reports = _notes_call(text, notes)
    if NOT_PLAIN.search(text):
        return command, checked
    pieces = [piece for piece in PIPE_PIECES.split(text.replace("\\\n", " ")) if piece.strip()]
    if not all(_text_reader(piece) for piece in pieces):
        return command, checked
    if any(_writes_file(piece) for piece in pieces) and not all(
        (_words(piece) or [""])[0] in ("cat", "tee") for piece in pieces
    ):  # `git commit` or `specone testrun` could run the written file (task review F4, F18)
        return command, checked
    kept: list[str] = []
    named: list[str] = []
    copied = 0
    if len(reports) != len(docs):
        reports = [False] * len(docs)
    for (_, _, body_start, body_end, _), report in zip(docs, reports, strict=True):
        if not report:
            named += PATH_NAME.findall(command[body_start:body_end])
        kept.append(command[copied:body_start])
        copied = body_end
    kept.append(command[copied:])
    return "".join(kept), named


def _brace_regex(text: str) -> str:
    """A regex for the names bash's brace expansion makes of one word part."""
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "{":
            depth, end, cuts = 1, index + 1, [index]
            while end < len(text) and depth:
                if text[end] == "{":
                    depth += 1
                elif text[end] == "}":
                    depth -= 1
                elif text[end] == "," and depth == 1:
                    cuts.append(end)
                end += 1
            if depth or len(cuts) == 1:  # no list: `{1..300}` or a literal brace
                out.append(".*" if not depth and ".." in text[index:end] else re.escape(char))
                index = end if not depth and ".." in text[index:end] else index + 1
                continue
            cuts.append(end - 1)
            items = [text[a + 1 : b] for a, b in itertools.pairwise(cuts)]
            out.append("(?:" + "|".join(dict.fromkeys(map(_brace_regex, items))) + ")")
            index = end
        elif char in "*?":
            out.append(".*" if char == "*" else ".")
            index += 1
        else:
            out.append(re.escape(char))
            index += 1
    return "".join(out)


MAX_BRACE_PART = 4096  # characters of one braced path part matched as a pattern
MAX_BRACE_FREE = 4  # its stars and lists: a regex tries every split of a name over them
FOLDER_SAMPLES = tuple(
    dict.fromkeys(
        p.strip("/").split("/")[0] for p in DENYLIST if "/" in p.strip("/") or p.endswith("/")
    )
)


def _brace_parts(word: str) -> list[str]:
    """A word split on `/` outside brace lists: an item may hold a `/`."""
    parts, depth, start = [], 0, 0
    for index, char in enumerate(word):
        if char == "{":
            depth += 1
        elif char == "}" and depth:
            depth -= 1
        elif char == "/" and not depth:
            parts.append(word[start:index])
            start = index + 1
    return [*parts, word[start:]]


ITEM_FOLDERS = re.compile(r"(?<=[{,])[^{},]*/")


def _brace_hit(word: str, rules: SecretRules) -> str | None:
    """The secret name or folder sample a braced word can make, or None (linear)."""
    samples = (*_samples(rules.adding), *FOLDER_SAMPLES)
    for part in _brace_parts(word.strip("'\"").replace("\\", "/").lower()):
        if "{" not in part:
            continue
        free = part.count("*") + part.count("{")
        if len(part) > MAX_BRACE_PART or free > MAX_BRACE_FREE:
            # SECRET-GUARD-AC03: no regex; over-match instead
            flat = INNER_BRACES.sub(_range_star, part).translate(BRACE_MARKS)
            hit = next((s for s in samples if _in_order(s, flat)), None)
        else:
            # An item may lead into a folder (`{a/.e,b}nv`): its last part counts too.
            hit = None
            for text in dict.fromkeys((part, ITEM_FOLDERS.sub("", part))):
                try:
                    pattern = re.compile(_brace_regex(text))
                except re.error:
                    continue
                if any(pattern.fullmatch(s) for s in ORDINARY_SAMPLES):
                    continue
                hit = next((s for s in samples if pattern.fullmatch(s)), None)
                if hit:
                    break
        if hit:
            return hit + "/" if hit in FOLDER_SAMPLES else hit
    return None


BRACE_MARKS = str.maketrans("", "", "{},")
INNER_BRACES = re.compile(r"\{[^{}]*\}")
NUMBER_RANGE = re.compile(r"\{-?[0-9]+(?:\.\.-?[0-9]+){1,2}\}")
DIGITS_MARK = "\0"  # stands for a number range: it makes digits and `-`, nothing else


def _range_star(braces: re.Match[str]) -> str:
    """`{a..z}` as `*`, `{1..9}` as digits; any other list as it is."""
    if NUMBER_RANGE.fullmatch(braces[0]):
        return DIGITS_MARK
    return "*" if ".." in braces[0] else braces[0]


def _in_order(sample: str, text: str) -> bool:
    """Whether a text can make a sample with its characters in order (linear over-match).

    A `?` or `[` in the text stands for one sample character and a `*` for
    the rest, as the glob bash applies after brace expansion would.
    """
    index = 0
    for char in text:
        if index == len(sample) or char == "*":
            return True
        if char == DIGITS_MARK:
            while index < len(sample) and sample[index] in "-0123456789":
                index += 1
        elif char in "?[" or char == sample[index]:
            index += 1
    return index == len(sample)


def _colon_pieces(word: str) -> list[str]:
    r"""A word split at each `:` except a drive colon (GUARD-WINDOWS-AC01).

    `C:\proj\pip.conf` stays whole; `rev:C:/x` gives `rev` and `C:/x`;
    `C:foo`, a lone `C:` and `\\?\C:\x` split as before.
    """
    return NOT_DRIVE_COLON.split(word)


# The search values that are patterns: a `!` entry never applies to them,
# since a pattern with no `/` also reaches other folders (SECRET-LIST-AC06).
PATTERN_KEYS = {("Grep", "glob"), ("Glob", "pattern")}
FOLDER_KEYS = {("Grep", "path"), ("Glob", "path")}


MAX_RESOLVED_WORDS = 200  # Bash words resolved through links per call (review F13)


def _resolved(words: list[str], cwd: str) -> list[str]:
    """The Bash words that lead through a link, with the link resolved (review F13).

    So `cat public/a.crt`, where `public` links to a secret folder, names the
    secret file. Words with a glob character are left to the pattern checks.
    """
    found: list[str] = []
    for word in words[:MAX_RESOLVED_WORDS]:
        path = word.strip().strip("'\"")
        if not path or "\0" in path or any(char in path for char in GLOB_CHARS):
            continue
        full = _home(_full(path, cwd))
        try:
            real = _real(full)
        except (OSError, ValueError):
            continue
        if real != os.path.normpath(os.path.abspath(full)):
            found.append(real)
    return found


# GUARD-SHELL-AC06 (2026-12-28): names of environment variables in code, not files.
CODE_NAMES = frozenset({"process.env", "import.meta.env", "Deno.env", "Bun.env"})


def _entry_names(full: str, rules: SecretRules) -> bool:
    """Whether a `[secrets] files` adding entry names a path (GUARD-GAPS-THREE-AC01).

    An exact `!` entry first clears the built-in hit, so only a later adding
    entry can match. A path outside the project counts as named (fail closed).
    """
    adding = tuple(entry for entry in rules.entries if not entry.allow)
    if not adding:
        return False
    path = full.replace("\\", "/")
    for root in rules.roots:
        top = root.rstrip("/") + "/"
        if path.lower().startswith(top.lower()):
            rel = path[len(top) :].lower()
            opened = secrets.SecretEntry("!" + rel, True, path=rel)
            found = dataclasses.replace(rules, entries=(opened, *adding))
            return secrets.secret_match(path, found) is not None
    return True


def _code_name_word(word: str, cwd: str, rules: SecretRules, dots: bool = True) -> bool:
    """Whether a command word is secret only through a code name (GUARD-SHELL-AC06).

    The word, or its part after `=`, must end in a code name (exact case) as
    its last space-separated part; no file of that name may exist from `cwd`;
    the project's `[secrets] files` must not name it; and the word with that
    name swapped for a plain one must name no secret file.
    """
    plain = word.strip().strip("'\"")
    for piece in dict.fromkeys([plain, plain.split("=", 1)[-1]]):  # review F30: the end only
        # GUARD-GAPS-THREE-AC01: one trailing `\.` (a regex's escaped dot) is read off,
        # in Bash only: in PowerShell a backslash is a path separator (spec Constraints).
        dot = dots and piece.endswith("\\.") and not piece.endswith("\\.\\.")
        stem = piece[:-2] if dot else piece
        bare = plain[: len(plain) - len(piece)] + stem
        parts = stem.split()
        name = parts[-1] if parts else ""
        code = windows_name(name)  # `process.env.` ends a sentence (SECRETS-HARDEN-TWO-AC04)
        if name[len(code) :].strip(". :"):
            continue  # `process.env:<file>` names a file after a git ref
        if code not in CODE_NAMES or any(  # review F31: the whole word or piece as a file
            os.path.lexists(_full(path, cwd)) for path in (code, name, piece, plain, stem, bare)
        ):
            continue
        if any(_entry_names(_full(path, cwd), rules) for path in {code, name}):
            continue  # a `[secrets] files` entry names it
        rest = bare[: len(bare) - len(name)] + "x"
        if secret_name(rest, cwd, rules) is None:
            return True
    return False


def named_secret(
    tool: str, tool_input: dict[str, Any], cwd: str = "", rules: SecretRules | None = None
) -> str | None:
    """Returns the secret file a tool call names, or None (AC01, AC02; SECRET-LIST-AC06).

    A file tool's path is also checked after following links, so a link with
    a harmless name that points at a secret file is refused too.

    A Bash call that names one is read once more without its text words, when
    the call is clear (GUARD-PROSE-AC06), and once without the stars of Python
    code and arithmetic (GUARD-PROSE-AC08). A nested string (it has ICASE_KEY)
    and a PowerShell call are not.
    """
    rules = _rules(rules)
    command = tool_input.get("command")
    direct = tool in COMMAND_TOOLS and tool != "PowerShell" and ICASE_KEY not in tool_input
    found = _named_secret(tool, tool_input, cwd, rules, cwd if direct else None)
    if found and direct and isinstance(command, str):
        plain = guard_text.without_stars(command, MAX_COMMAND)
        if plain != command:  # GUARD-PROSE-AC08
            found = _named_secret(tool, {"command": plain}, cwd, rules, cwd)
    if found and direct and isinstance(command, str):
        rest = guard_text.without_text(command, cwd, MAX_COMMAND)
        if rest is not None:
            return _named_secret(tool, {"command": rest}, cwd, rules, cwd)
    return found


def _named_secret(
    tool: str, tool_input: dict[str, Any], cwd: str, rules: SecretRules, notes: str | None
) -> str | None:
    """`named_secret` with every word as it is; `notes` is the one of `_text_heredocs`."""
    values: Iterable[tuple[Any, bool, bool]]
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        words: list[str] = []
        if isinstance(command, str):
            words = _bash_secret_words(command, rules, notes=notes)
        if tool == "PowerShell" and isinstance(command, str):
            # The backtick escapes as PowerShell reads them (GUARD-WINDOWS review F8),
            # and a backslash as a separator, never an escape (review F11), so
            # `Get-Content x\ .env` names `.env` and is refused: the safer reading,
            # described in the spec's Constraints (review F12).
            words += _bash_secret_words(powershell_command(command), rules)
        if isinstance(command, str) and "release" in command.partition("gh")[2]:
            # `gh release create v1 '<file>#<label>'` (GUARD-CLOSE-AC05)
            words += [word.split("#", 1)[0] for word in words if "#" in word]
        words = list(dict.fromkeys(words))  # nested substitutions repeat words
        # After `cd` a word may name another folder's file: no `!` entry applies.
        # PowerShell also changes folder by Set-Location and its aliases, any case.
        changes = PS_CHANGES_FOLDER if tool == "PowerShell" else CHANGES_FOLDER
        allow = not (isinstance(command, str) and changes.search(command))
        if allow:  # GUARD-SHELL-AC06: never after a folder change
            bash = tool != "PowerShell"
            exempt = {word for word in words if _code_name_word(word, cwd, rules, bash)}
            # GUARD-GAPS-THREE-AC01: the `/` reading of an exempt word's `\.` goes too (Bash).
            seps = {word.replace("\\", "/") for word in exempt if bash and "\\" in word}
            words = [
                word
                for word in words
                if word not in exempt and word.replace("'", "").replace('"', "") not in seps
            ]
        values = [(word, allow, False) for word in [*words, *_resolved(words, cwd)]]
    else:
        keys = PATH_KEYS.get(tool, ())
        paths = [
            (tool_input.get(k), (tool, k) not in PATTERN_KEYS, (tool, k) in FOLDER_KEYS)
            for k in keys
        ]
        for value, allow, is_folder in list(paths):
            if isinstance(value, str) and not allow and tool == "Grep":
                # Grep may split `glob` into several globs (final audit re-check).
                parts = _glob_list(value)
                paths += [(part, allow, is_folder) for part in parts if part and part != value]
            if not isinstance(value, str) or "{" not in value or allow:
                continue
            # A Grep or Glob pattern's brace list, expanded as for Bash (final audit).
            budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]
            expanded = _expand_words([value], budget)
            if expanded is None:
                hit = _brace_hit(value, rules)
                if hit:
                    return hit
                continue
            paths += [(word, allow, is_folder) for word in expanded if word != value]
        real = [
            (_realpath(p, cwd), allow, is_folder)
            for p, allow, is_folder in paths
            if isinstance(p, str) and p and not any(c in p for c in GLOB_CHARS)
        ]
        values = [*paths, *real]
    for value, allow, is_folder in values:
        if isinstance(value, str):
            found = secret_name(value, cwd, rules, allow, is_folder)
            if found:
                return found
    return None


# HUMAN-ONLY: the commands only the owner runs, and the files only the CLI writes.
MERGE_DRIVER = "state merge"
HUMAN_ONLY = {
    ("approve",): "approve",
    ("findings", "waive"): "findings waive",
    ("findings", "accept"): "findings accept",  # WAIVE-ONE-AC07: removed, still refused
    ("audit", "waive"): "audit waive",  # WAIVER-HUMAN-AC04: stores an advisory waiver
    ("owner",): "owner",  # OWNER-COMMANDS-AC01: the owner skills' own command
    # STATE-MERGE: git runs the merge driver; an agent running it writes any state.json.
    ("state", "merge"): MERGE_DRIVER,
    ("upgrade",): "upgrade",  # UPGRADE-CMD-AC05
}
# OWNER-COMMANDS-AC04: the slash command a person types for each human-only command.
SLASH_COMMANDS = {
    "approve": f"`{USAGES['approve']}`",
    "findings waive": f"`{USAGES['waive']}`",
    "findings accept": f"`{USAGES['waive']}`",  # WAIVE-ONE-AC07: the waive usage
    "audit waive": f"`{ADVISORY_USAGE}`",  # WAIVER-HUMAN-AC04
}
# WAIVER-HUMAN-AC04: a line that cannot be split but runs `audit waive`.
RAW_AUDIT_WAIVE = re.compile(r"\baudit\s+waive\b")
ALL_SLASH = f"`{SLASH['approve']}` or `{SLASH['waive']}`"
OWNER_SUB = re.compile(r"\bowner\s+(approve|waive|accept)\b")
VALUE_FLAGS = ("--root",)  # global flags that take a value (command.global_flags)
GLOBAL_FLAGS = (*VALUE_FLAGS, "--json")  # the CLI flags that may stand before a command
HELP_WORDS = ("-h", "--help")
PROOF_FILES = ("state.json", "review.sarif")
# WAIVER-STORE-AC05: the stored audit waivers; only the CLI writes them, anywhere in the tree.
WAIVER_STORE = "audit-waivers.toml"
WRITE_GUARDED = (*PROOF_FILES, WAIVER_STORE)
# Shell operators inside one command: subshells, substitutions and redirects.
OPERATOR = re.compile(r"<<<|<<|>>|\$\(|[()`<>]")
REDIRECTS = ("<<<", "<<", ">>", "<", ">")
WRITES = (">>", ">")
SPECONE_WORD = re.compile(r"\bspecone\b", re.IGNORECASE)
RAW_KEYWORD = re.compile(r"\b(approve|waive|accept|owner|upgrade|state\s+merge)\b|--force(?![\w-])")
RAW_QUOTES = re.compile(r"[\\\"']")
RAW_VARIABLE = re.compile(r"\$(?:[A-Za-z_0-9@*]|\{[A-Za-z_0-9@*])")  # GUARD-GAPS-TWO-AC05
RAW_HUMAN_WORD = re.compile(r"\b(approve|waive|accept|owner|state\s+merge)\b")
# APPROVE-PR-AC06: an agent never approves a pull request on GitHub, since
# `specone approve --pr` would record that review as the owner's approval.
GH_REVIEW = "gh pr review --approve"
GH_API = "gh api review event APPROVE"
GH_VALUE_FLAGS = ("-R", "--repo", "-b", "--body", "-F", "--body-file")
GH_VALUE_LETTERS = "bFR"  # `gh pr review` short flags that take a value
# Raw text checks, each a linear search: the `gh` word, then a later word.
# `gh`, `gh.exe` or `GH` (case-insensitive disks), not part of a longer name (review F8).
RAW_GH = re.compile(r"(?<![\w.-])gh(?:\.exe)?(?![\w.-])", re.IGNORECASE)
RAW_PR = re.compile(r"\bpr\b")
RAW_REVIEW = re.compile(r"\breview\b")
RAW_APPROVE_FLAG = re.compile(r"(?<!\S)-(?:-approve\b|[A-Za-z]*a)")
RAW_API = re.compile(r"\bapi\b")
# The review event in a field (`event=APPROVE`), JSON or GraphQL (`event: APPROVE`).
EVENT_APPROVE = re.compile(r"\bevent\s*[:=]\s*approve\b", re.IGNORECASE)
# A `gh api` write to a review: the reviews endpoint or a review mutation, with a
# field, an input body, POST or a mutation (review F7: the event may come from a
# variable, a file or an escape). A COMMENT or REQUEST_CHANGES event shown inline
# lets it through.
REVIEW_TARGET = re.compile(
    r"pulls/[^/\s]+/reviews\b|\b(?:add|submit)PullRequestReview\b", re.IGNORECASE
)
API_WRITE = re.compile(
    r"(?<!\S)-(?:[fF]|-field|-raw-field|-input)|\bPOST\b|\bmutation\b", re.IGNORECASE
)
EVENT_OTHER = re.compile(r"\bevent\s*[:=]\s*(?:comment|request_changes)\b", re.IGNORECASE)


TOO_COMPLEX = "a command too complex to check"
# FIX-BATCH-FIVE-AC01: bash's ANSI-C quoting `$'...'` and its escapes.
ANSI_C_ESCAPE = re.compile(
    r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|c.|.)", re.DOTALL
)
ANSI_C_LETTERS = {
    "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n",
    "r": "\r", "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
}  # fmt: skip
LINE_BREAK = re.compile(r"[\n\r\v\f\x85\u2028\u2029]")
QUOTED_BRACE = re.compile(r"['\"\\\\][{},]|[{},]['\"]")  # a quote or backslash at a brace mark
RAW_ANSI_C = re.compile(r"\$'[^']*\\")  # an escape inside an unclosed `$'...'`
MAX_BRACE_WORDS = 256  # words one simple command's brace lists may make
MAX_BRACE_MARKS = 2048  # braces and commas in one simple command before it is too complex
MAX_BRACE_STEPS = 1024  # brace lists one simple command may expand, one at a time
MAX_DIGITS = 18  # a longer sequence end or step makes more words than the limit
BRACE_MARK = re.compile(r"[{},]")
SEQUENCE = re.compile(
    r"(?P<a>-?\d+)\.\.(?P<b>-?\d+)(?:\.\.(?P<s>-?\d+))?"
    r"|(?P<x>[A-Za-z])\.\.(?P<y>[A-Za-z])(?:\.\.(?P<t>-?\d+))?"
)
CLI_SUFFIXES = (".cmd", ".exe", ".bat", ".py")


def _ansi_c_char(match: re.Match[str]) -> str:
    """One `$'...'` escape as bash reads it."""
    code = match.group(1)
    head = code[0]
    if head in "xuU" and len(code) > 1:
        value = int(code[1:], 16)
        return chr(value) if value <= 0x10FFFF else match.group(0)
    if head in "01234567":
        return chr(int(code, 8) & 0xFF)
    if head == "c" and len(code) == 2:
        return chr(ord(code[1]) & 0x1F)
    return ANSI_C_LETTERS.get(code, match.group(0))  # bash keeps an unknown escape


def _ansi_c(command: str) -> str:
    """Rewrites each unquoted `$'...'` as the single-quoted text bash makes of it.

    FIX-BATCH-FIVE-AC01: one left-to-right scan that keeps bash's quoting:
    `$'` inside single or double quotes, or after a backslash, is literal.
    The text ends at its first NUL, as in bash; a line break it makes becomes
    a space, so it never starts a new line for the heredoc and part split.
    An unclosed `$'` is kept as it is (the raw fallback then decides).
    """
    if "$'" not in command:
        return command
    out: list[str] = []
    index = copied = 0
    size = len(command)
    while index < size:
        char = command[index]
        if char == "\\":
            index += 2
        elif char == "'":
            closing = command.find("'", index + 1)
            index = size if closing < 0 else closing + 1
        elif char == '"':
            index += 1
            while index < size and command[index] != '"':
                index += 2 if command[index] == "\\" else 1
            index += 1
        elif char == "$" and command.startswith("$'", index):
            end = index + 2
            while end < size and command[end] != "'":
                end += 2 if command[end] == "\\" else 1
            if end >= size:
                break
            text = ANSI_C_ESCAPE.sub(_ansi_c_char, command[index + 2 : end]).split("\0", 1)[0]
            text = LINE_BREAK.sub(" ", text).replace("'", "'\\''")
            out.append(command[copied:index] + "'" + text + "'")
            index = copied = end + 1
        else:
            index += 1
    out.append(command[copied:])
    return "".join(out)


def _brace(word: str) -> tuple[int, int, list[str]] | None:
    """The leftmost brace list bash expands in a word: (open, close, items), or None.

    Comma lists need a top-level comma; `{}`, one-item `{a}` and `${...}` stay
    literal; a sequence is `x..y[..step]` of integers or single letters.
    """
    stack: list[tuple[int, list[int]]] = []
    best: tuple[int, int, list[str]] | None = None
    for mark in BRACE_MARK.finditer(word):
        at, char = mark.start(), mark.group(0)
        if char == "{":
            stack.append((at, []))
        elif char == "," and stack:
            stack[-1][1].append(at)
        elif char == "}" and stack:
            opened, commas = stack.pop()
            if opened > 0 and word[opened - 1] == "$":
                continue
            if best is not None and best[0] < opened:
                continue
            inner = word[opened + 1 : at]
            items: list[str] | None = None
            if commas:
                cuts = [opened, *commas, at]
                items = [word[cuts[i] + 1 : cuts[i + 1]] for i in range(len(cuts) - 1)]
            else:
                items = _sequence(inner)
            if items is not None:
                best = (opened, at, items)
    return best


def _sequence(inner: str) -> list[str] | None:
    """The items of a `{x..y[..step]}` sequence, or None (at most MAX_BRACE_WORDS + 1)."""
    found = SEQUENCE.fullmatch(inner)
    if found is None:
        return None
    if max(len(found[k] or "") for k in ("a", "b", "s", "t")) > MAX_DIGITS:
        return [""] * (MAX_BRACE_WORDS + 1)  # bash would make more words than the limit
    if found["a"] is not None:
        first, last, step = int(found["a"]), int(found["b"]), int(found["s"] or 1)
        render: Callable[[int], str] = str
    else:
        first, last, step = ord(found["x"]), ord(found["y"]), int(found["t"] or 1)
        render = chr
    step = abs(step) or 1
    direction = 1 if last >= first else -1
    count = abs(last - first) // step + 1
    count = min(count, MAX_BRACE_WORDS + 1)  # more than the limit is too complex anyway
    return [render(first + direction * step * i) for i in range(count)]


def _expand(word: str, budget: list[int]) -> list[str] | None:
    """The words bash's brace expansion makes of one word, or None past the budget.

    `budget` is [words left, steps left], shared by one simple command.
    """
    results: list[str] = []
    pending = [word]
    while pending:
        current = pending.pop()
        found = _brace(current)
        if found is None:
            results.append(current)
        else:
            budget[1] -= 1
            opened, closed, items = found
            head, tail = current[:opened], current[closed + 1 :]
            pending.extend(head + item + tail for item in reversed(items))
        if len(results) + len(pending) > budget[0] or budget[1] < 0:
            return None
    return results


def _expand_words(words: list[str], budget: list[int]) -> list[str] | None:
    """A simple command's words after brace expansion, or None when too complex.

    FIX-BATCH-FIVE-AC01: the brace lists of one simple command may make at
    most MAX_BRACE_WORDS words. `budget` ([words, steps, marks] left) is
    shared by the whole command, so MAX_BRACE_STEPS and MAX_BRACE_MARKS keep
    the work linear (SECRET-GUARD-AC03); past them it is too complex.
    """
    braced = [word for word in words if "{" in word and "}" in word]
    if not braced:
        return words
    budget[2] -= sum(len(BRACE_MARK.findall(word)) for word in braced)
    if budget[2] < 0:
        return None
    out: list[str] = []
    words_left = MAX_BRACE_WORDS
    for word in words:
        if "{" not in word or "}" not in word:
            out.append(word)
            continue
        step_budget = [words_left, budget[1]]
        made = _expand(word, step_budget)
        budget[1] = step_budget[1]
        if made is None:
            return None
        if made != [word]:
            words_left -= len(made)
            if words_left < 0:
                return None
        out.extend(made)
    return out


def _cli_name(word: str) -> bool:
    """Tells whether a word names the specone CLI (FIX-BATCH-FIVE-AC02).

    The last path part, without case and with one `.cmd`, `.exe`, `.bat` or
    `.py` cut, is `specone`.
    """
    # A trailing `/` is the package folder, which python runs too (final audit).
    name = word.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    for suffix in CLI_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return name == "specone"


def _raw_human_only(part: str) -> str | None:
    """The human-only word after `specone` on a line that cannot be split.

    Each line is searched once from its first `specone`, so the check stays
    linear (security review, CWE-407).
    """
    for raw in part.split("\n"):
        # Quotes and backslashes join a word for bash (`imp\\ort`, `im""port`).
        line = RAW_QUOTES.sub("", raw)
        first = SPECONE_WORD.search(line)
        if first is None:
            continue
        found = RAW_KEYWORD.search(line, first.end())
        if found:
            return found.group(0)
    return None


def _raw_variable_human_only(part: str) -> str | None:
    """The human-only word after a `$NAME` or `${NAME}` on a line that cannot be split.

    GUARD-GAPS-TWO-AC05: each line is searched once from its first expansion,
    so the check stays linear; an assignment is not read here.
    """
    for raw in part.split("\n"):
        line = RAW_QUOTES.sub("", raw)
        first = RAW_VARIABLE.search(line)
        if first is None:
            continue
        found = RAW_HUMAN_WORD.search(line, first.end())
        if found:
            return found.group(0)
    return None


def _raw_gh_review(part: str) -> bool:
    """Tells whether a line that cannot be split runs `gh pr review` with an approve flag."""
    for raw in part.split("\n"):
        line = RAW_QUOTES.sub("", raw)
        gh = RAW_GH.search(line)
        pr = RAW_PR.search(line, gh.end()) if gh else None
        review = RAW_REVIEW.search(line, pr.end()) if pr else None
        if review and RAW_APPROVE_FLAG.search(line, review.end()):
            return True
    return False


def _gh_api_approves(command: str) -> bool:
    """Tells whether a command runs `gh api` with the review event APPROVE (APPROVE-PR-AC06).

    The whole raw text counts, heredoc bodies and piped input included, with
    quotes and backslashes removed; the event may stand before `gh`
    (`echo '{"event": "APPROVE"}' | gh api ... --input -`).
    """
    text = RAW_QUOTES.sub("", command)
    gh = RAW_GH.search(text)
    if gh is None or RAW_API.search(text, gh.end()) is None:
        return False
    if EVENT_APPROVE.search(text) is not None:
        return True
    writes_review = REVIEW_TARGET.search(text) is not None and API_WRITE.search(text) is not None
    return writes_review and EVENT_OTHER.search(text) is None


def _approve_flag(flag: str) -> bool:
    """Tells whether a `gh pr review` flag approves: `--approve`, `-a` or a group like `-ab`."""
    if not flag.startswith("-"):
        return False
    if flag == "--approve" or flag.startswith("--approve="):
        return True
    if flag.startswith("--"):
        return False
    for letter in flag[1:].split("=", 1)[0]:
        if letter == "a":
            return True
        if letter in GH_VALUE_LETTERS:
            return False  # the rest of the group is that flag's value
    return False


def _gh_alias_approves(expansion: str) -> bool:
    """Tells whether a `gh alias set` expansion approves a pull request."""
    if human_only(expansion.removeprefix("!")) is not None:
        return True  # a shell alias (`!gh pr review --approve`, `--shell`)
    try:
        return _gh_review_approves(["gh", *shlex.split(expansion)])
    except ValueError:
        return _raw_gh_review("gh " + expansion)


def _is_gh(word: str) -> bool:
    """Tells whether a word names the `gh` program (a path, `gh.exe` or `GH` too)."""
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(".exe") == "gh"


def _gh_review_approves(words: list[str], gh_in_part: bool = False) -> bool:
    """Tells whether a simple command approves a pull request with `gh` (APPROVE-PR-AC06).

    `gh pr review` with `--approve` or `-a` counts, and so does `gh alias set`
    whose expansion does that. With `gh_in_part`, the part names `gh` (for
    example `$(command -v gh) pr review ...`), so the command words may also
    start the simple command. One pass: the approve flags are found once,
    from the right, and each start reads at most 8 words (CWE-407, review F6).
    """
    approve_after = [False] * (len(words) + 1)
    for index in range(len(words) - 1, -1, -1):
        approve_after[index] = approve_after[index + 1] or _approve_flag(words[index])
    starts = [index + 1 for index, word in enumerate(words) if _is_gh(word)]
    if gh_in_part:
        starts.append(0)
    for start in starts:
        names: list[str] = []
        after_review = len(words)
        skip = False
        for index in range(start, min(len(words), start + 8)):
            word = words[index]
            if skip:
                skip = False
            elif word.startswith("-"):
                skip = word in GH_VALUE_FLAGS
            else:
                names.append(word)
                if len(names) == 2:
                    after_review = index + 1
                if len(names) == 4:
                    break
        if names[:2] == ["pr", "review"] and approve_after[after_review]:
            return True
        if names[:2] == ["alias", "set"] and len(names) >= 4 and _gh_alias_approves(names[3]):
            return True
    return False


# sed and perl in-place flags (`-i`, `-i.bak`, `-pi`, `--in-place`), not `-MList` or `-Ilib`.
IN_PLACE = re.compile(r"^-[nrsEplae0]*i|^--in-place")
# Written redirects bash accepts that would split at `|` or `&`: `>|`, `>&file`, `&>`.
CLOBBER = re.compile(r">\||>&(?![0-9-])|&>")
# A longer command is not parsed (the work would pass the hook's timeout): it is
# refused when it names the CLI or a proof file (security review, CWE-407).
MAX_COMMAND = 64_000
# GUARD-GAPS-TWO-AC03: flags of the extra write tools that take the next word.
TRUNCATE_VALUE_FLAGS = ("-s", "--size", "-r", "--reference")
LN_VALUE_FLAGS = ("-S", "--suffix")
RSYNC_VALUE_FLAGS = ("-e", "--rsh", "-f", "--filter", "--exclude", "--include")
GIT_VALUE_FLAGS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace")
RAW_REDIRECT = re.compile(r">>?\s*['\"]?([^\s'\";&|<>()]+)")


HEREDOC_WORD_END = " \t\n;&|<>()"
PLAIN_DELIMITER = re.compile(r"[A-Za-z0-9_]+")


def _heredocs(command: str) -> tuple[str, tuple[str, ...]]:
    """The command with heredoc bodies taken out, and the bodies bash expands."""
    text, bodies, _ = _heredoc_scan(command)
    return text, bodies


@functools.lru_cache(maxsize=32)
def _heredoc_scan(
    command: str,
) -> tuple[str, tuple[str, ...], tuple[tuple[int, int, int, int, bool], ...]]:
    """The command without heredoc bodies, the bodies bash expands, and each heredoc.

    Each heredoc is (`<<` index, end of its line, body start, body end,
    exact). `exact` is True when the delimiter is a plain word
    (`[A-Za-z0-9_]+`) and a line equal to it closed the body, as bash
    compares it; a trimmed line, a CR or the end of input is not exact.

    One scan that keeps bash's quoting (final audit, third round): a `<<`
    is a heredoc only in command text, not inside quotes, a comment or
    `$((...))`, after a backslash or as `<<<`. The delimiter is a whole shell
    word (`EOF-1`, `E"O"F`). A quoted delimiter keeps its body pure data;
    bash runs the `$(...)` and backticks of an unquoted body, so those bodies
    are returned to be checked.
    """
    if "<<" not in command:
        return command, (), ()
    kept: list[str] = []
    bodies: list[str] = []
    docs: list[tuple[int, int, int, int, bool]] = []
    starts: list[int] = []  # the `<<` index of each pending heredoc
    stack = ["c"]  # c: command, b: backticks, q: '...', d: "...", A: $((...)), a: (...) in it
    pending: list[tuple[str, bool, bool]] = []  # delimiter, quoted, `<<-`
    index = copied = 0
    size = len(command)
    while index < size:
        char, top = command[index], stack[-1]
        if char == "\n" and pending and top not in "qd":
            kept.append(command[copied : index + 1])
            head_end = index
            index += 1
            for (end, quoted, tabs), start in zip(pending, starts, strict=True):
                lines: list[str] = []
                body_start = body_end = index
                exact = False
                while index < size:
                    stop = command.find("\n", index)
                    stop = size if stop < 0 else stop
                    line = command[index:stop]
                    if (line.lstrip("\t") if tabs else line).strip() == end:
                        exact = PLAIN_DELIMITER.fullmatch(end) is not None and (
                            (line.lstrip("\t") if tabs else line) == end
                        )
                        body_end = index
                        index = stop
                        break
                    lines.append(line)
                    index = body_end = min(stop + 1, size)
                docs.append((start, head_end, body_start, body_end, exact))
                if not quoted:
                    bodies.append("\n".join(lines))
            pending, starts = [], []
            copied = index
            continue
        step = 1
        if top == "q":
            if char == "'":
                stack.pop()
        elif char == "\\":
            step = 2
        elif top == "d" and char == '"':
            stack.pop()
        elif command.startswith("$((", index) and top != "q":
            stack.append("A")
            step = 3
        elif command.startswith("$(", index):
            stack.append("c")
            step = 2
        elif char == "`":
            if top == "b":
                stack.pop()
            else:
                stack.append("b")
        elif top == "d":
            pass
        elif top in "Aa":
            if char == "(":
                stack.append("a")
            elif char == ")":
                step = 2 if top == "A" and command.startswith("))", index) else 1
                stack.pop()
            elif char in "'\"":
                stack.append("q" if char == "'" else "d")
        elif char in "'\"":
            stack.append("q" if char == "'" else "d")
        elif char == "#" and (index == 0 or command[index - 1] in WORD_START):
            stop = command.find("\n", index)  # a comment runs to the end of its line
            step = (size if stop < 0 else stop) - index
        elif command.startswith("((", index) and (index == 0 or command[index - 1] in WORD_START):
            stack.append("A")
            step = 2
        elif char == "(":
            stack.append("c")
        elif char == ")":
            if len(stack) > 1:
                stack.pop()
        elif command.startswith("<<<", index):
            step = 3
        elif command.startswith("<<", index):
            step = _heredoc_word(command, index, pending) - index
            starts += [index] * (len(pending) - len(starts))
        index += max(step, 1)
    kept.append(command[copied:])
    return "".join(kept), tuple(bodies), tuple(docs)


def _heredoc_word(command: str, index: int, pending: list[tuple[str, bool, bool]]) -> int:
    """Reads the delimiter after the `<<` at `index`; returns the index after it."""
    end = index + 2
    tabs = command.startswith("-", end)
    end += tabs
    while end < len(command) and command[end] in " \t":
        end += 1
    word: list[str] = []
    quoted = False
    while end < len(command) and command[end] not in HEREDOC_WORD_END:
        char = command[end]
        if char in "'\"":
            closing = command.find(char, end + 1)
            closing = len(command) if closing < 0 else closing
            word.append(command[end + 1 : closing])
            quoted, end = True, closing + 1
        elif char == "\\":
            word.append(command[end + 1 : end + 2])
            quoted, end = True, end + 2
        else:
            word.append(char)
            end += 1
    if word or quoted:
        pending.append(("".join(word), quoted, tabs))
    return end


def _parts(command: str, seps: list[str] | None = None) -> list[str]:
    """Splits a command at `;`, `&&`, `||`, `|`, `&` and newlines outside quotes.

    With `seps`, each separator character is added to it, one per split
    (GUARD-SHELL: a pipe into a shell).

    Heredoc bodies are dropped first, backslash line breaks joined, and
    `>|`, `>&file` and `&>` read as `>`. Text inside quotes stays in its part,
    so a multi-line message is not read as commands.
    """
    text = CLOBBER.sub(">", _heredocs(command)[0].replace("\\\n", ""))
    parts: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if char == "\\" and quote == '"' and index + 1 < len(text):
                current.append(text[index : index + 2])
                index += 2
                continue
            if char == quote:
                quote = ""
            current.append(char)
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char == "\\" and index + 1 < len(text):
            current.append(text[index : index + 2])
            index += 2
            continue
        elif char == "&" and current and current[-1] in "<>":
            current.append(char)  # `2>&1`, `>&2`, `<&0`: a redirect, not `&` (final audit)
        elif char in ";|&\n":
            parts.append("".join(current))
            current = []
            if seps is not None:
                seps.append(char)
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


MAX_NESTING = 3  # double-quoted substitutions read inside each other (final audit)


def _close_paren(text: str, index: int) -> int:
    """The index of the `)` that closes a `$(` whose text starts at `index` (or the end).

    Quoted text inside is skipped, so a `)` in a string does not close it.
    """
    depth = 1
    size = len(text)
    while index < size:
        char = text[index]
        if char == "\\":
            index += 1
        elif char in "'\"":
            closing = text.find(char, index + 1)
            if char == '"':
                while closing > 0 and text[closing - 1] == "\\":
                    closing = text.find(char, closing + 1)
            index = size if closing < 0 else closing
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return size


CASE_WORD = re.compile(r"(?<![\w-])case\s")
WORD_START = " \t\n;&|()"


def quoted_substitutions(command: str) -> list[str]:
    """The text of each `$(...)` or backtick inside double quotes (final audit).

    Bash runs them, but `shlex` keeps a double-quoted word whole, so the
    checks read each one as its own command. Single-quoted text, `$'...'`,
    comments and quoted-heredoc bodies are never run, so they are skipped;
    an unquoted heredoc body is read as double-quoted text whose quotes are
    plain characters (final audit, third round). Nested ones are found when
    the caller reads the returned text.
    """
    if "$(" not in command and "`" not in command:
        return []
    text, bodies = _heredocs(command)
    found = _substitutions(text)
    for body in bodies:
        found += _substitutions(body, body=True)
    return found


def _substitutions(command: str, body: bool = False) -> list[str]:
    """One left-to-right scan for `quoted_substitutions`; a `body` is all double-quoted."""
    found: list[str] = []
    index = 0
    size = len(command)
    double = body
    while index < size:
        char = command[index]
        if char == "\\":
            index += 2
            continue
        if not double and command.startswith("$'", index):  # `$'\''`: escapes inside
            index += 2
            while index < size and command[index] != "'":
                index += 2 if command[index] == "\\" else 1
            index += 1
            continue
        if char == "'" and not double:
            closing = command.find("'", index + 1)
            index = size if closing < 0 else closing + 1
            continue
        if char == "#" and not double and (index == 0 or command[index - 1] in WORD_START):
            closing = command.find("\n", index)  # a comment runs to the end of its line
            index = size if closing < 0 else closing
            continue
        if char == '"' and not body:
            double = not double
        elif double and command.startswith("$(", index):
            end = _close_paren(command, index + 2)
            inner = command[index + 2 : end]
            if CASE_WORD.search(inner):  # a `case` pattern's `)` closes too early:
                found.append(command[index + 2 :])  # read the rest once, then stop
                break
            found.append(inner)
            index = end
        elif double and char == "`":
            end = index + 1
            while end < size and command[end] != "`":
                end += 2 if command[end] == "\\" else 1
            end = min(end, size)
            found.append(command[index + 1 : end].replace("\\`", "`").replace("\\\\", "\\"))
            index = end
        index += 1
    return found


def _segments(
    part: str, marks: list[str] | None = None
) -> list[tuple[list[str], list[str]]] | None:
    """Splits one command part into simple commands and their write targets.

    Subshells, substitutions and backticks start a new simple command; a
    redirect's target is taken out of the words (and kept when it is written),
    and comments are dropped. Returns None when the part cannot be split.
    With `marks`, the group marks (`(`, `)`, a backtick) before each simple
    command are added to it, then the ones after the last.
    """
    part = PWD_WORD.sub("$PWD", _drop_comment(part))
    spaced = OPERATOR.sub(lambda m: f" {m.group(0)} ", part)
    try:
        tokens = shlex.split(spaced, posix=True)
    except ValueError:
        return None
    segments: list[tuple[list[str], list[str]]] = [([], [])]
    groups = [""]
    pending: str | None = None
    for token in tokens:
        words, writes = segments[-1]
        if pending is not None and token in ("(", ")", "`", "$("):
            pending = None  # a substitution as the target: its words are its own command
            segments.append(([], []))
            groups.append(token[-1])
        elif pending is not None:
            if pending in WRITES and not token.startswith("&"):
                writes.append(token)
            pending = None
        elif token in REDIRECTS:
            if words and words[-1].isdigit():
                words.pop()  # `2>` is one redirect
            pending = token
        elif token in ("(", ")", "`", "$("):
            segments.append(([], []))
            groups.append(token[-1])
        else:
            words.append(token)
    if marks is not None:
        before = ""
        for segment, group in zip(segments, groups, strict=True):
            before += group
            if segment[0] or segment[1]:
                marks.append(before)
                before = ""
        marks.append(before)
    return [segment for segment in segments if segment[0] or segment[1]]


# `$(pwd)` and `` `pwd` `` are the current folder, as `$PWD` is (final audit, third round).
PWD_WORD = re.compile(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`")


def _drop_comment(part: str) -> str:
    """A part without its comments: a `#` that starts a word, outside quotes, to the line end.

    `shlex` would also cut at a `#` inside a word (`a#b`), which bash keeps
    (final audit, third round).
    """
    if "#" not in part:
        return part
    out: list[str] = []
    index = copied = 0
    size = len(part)
    while index < size:
        char = part[index]
        if char == "\\":
            index += 2
            continue
        if char == "'":
            closing = part.find("'", index + 1)
            index = size if closing < 0 else closing + 1
            continue
        if char == '"':
            index += 1
            while index < size and part[index] != '"':
                index += 2 if part[index] == "\\" else 1
            index += 1
            continue
        if char == "#" and (index == 0 or part[index - 1] in WORD_START + "<>`"):
            stop = part.find("\n", index)
            out.append(part[copied:index])
            index = copied = size if stop < 0 else stop
            continue
        index += 1
    out.append(part[copied:])
    return "".join(out)


def _specone_module(name: str) -> bool:
    """Tells whether a `python -m` module is `specone` or `specone.<x>` (GUARD-GAPS-TWO-AC01)."""
    return name == "specone" or name.startswith("specone.")


def _main_file(word: str) -> bool:
    """Tells whether a path ends in `specone/__main__.py`, any case (GUARD-GAPS-TWO-AC01)."""
    return word.replace("\\", "/").lower().split("/")[-2:] == ["specone", "__main__.py"]


def _cli_starts(words: list[str]) -> list[int]:
    """The indexes where the specone CLI's own words start (HUMAN-ONLY-AC01).

    The CLI is a word named `specone` (a path to it, or the module name in
    `python -m specone`), python's joined `-<flags>m<module>` (GUARD-GAPS-AC02),
    a `specone.<x>` module after a bare `-m`, or a `specone/__main__.py` path
    (GUARD-GAPS-TWO-AC01). One pass, so the hook stays linear in the
    command's length.
    """
    starts: list[int] = []
    module_next = python = False
    for index, word in enumerate(words):
        joined = PYTHON_MODULE_FLAG.fullmatch(word) if word.startswith("-") else None
        if (
            _cli_name(word)
            or _main_file(word)
            or (joined is not None and _module_word(joined[1], python))
            or (module_next and _module_word(word, python))
        ):
            starts.append(index + 1)
        module_next = joined is not None and not joined[1]
        # any `py...` word (python3, py, pypy3) counts, failing closed
        python = python or word.replace("\\", "/").rsplit("/", 1)[-1].lower().startswith("py")
    return starts


def _module_word(name: str, python: bool) -> bool:
    """Tells whether a `-m` value runs the CLI (GUARD-GAPS-TWO review F2).

    `specone` always; `specone.<x>` only after a `py...` word, so
    `git commit -m specone.notes` is not the CLI.
    """
    return name == "specone" or (python and _specone_module(name))


# FIX-BATCH-FOUR-AC07: words that run the next word as the command.
WRAPPERS = frozenset(
    {
        "env", "command", "exec", "sudo", "nohup", "time", "timeout", "nice", "xargs", "uvx",
        "stdbuf", "ionice", "busybox",
    }
)  # fmt: skip
# GUARD-GAPS-TWO-AC05: more runners, counted as wrappers only in the variable scan (review F9).
VARIABLE_WRAPPERS = WRAPPERS | {"doas", "setsid"}
FOLDER_FLAGS = ("-C", "--chdir")  # wrapper flags whose value is never the program
RUN_WRAPPERS = frozenset({"uv", "pipx", "poetry"})  # followed by `run`
# Shell words that come before a command: `if x; then rm y; fi`, `{ rm y; }`, `! rm y`.
KEYWORDS = frozenset({"if", "then", "else", "elif", "while", "until", "do", "!", "{", "builtin"})
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)
PYTHON = re.compile(r"python(?:3(?:\.\d+)?)?")
PYTHON_VALUE_FLAGS = ("-X", "-W")
PYTHON_MODULE_FLAG = re.compile(r"-[bBdEhiIOPqRsSuvVx]*m(.*)", re.DOTALL)


def _python_module_start(words: list[str], index: int) -> int | None:
    """The index after `-m specone` in a python command starting at `index`, or None.

    `-m specone.<x>` and a `specone/__main__.py` script count too (GUARD-GAPS-TWO-AC01).
    """
    while index < len(words):
        word = words[index]
        module = PYTHON_MODULE_FLAG.fullmatch(word)
        if module:  # `-m`, or `-m` joined with other flags (`-Im`, `-Imspecone`)
            if module[1]:
                return index + 1 if _specone_module(module[1]) else None
            follows = words[index + 1] if index + 1 < len(words) else ""
            return index + 2 if _specone_module(follows) else None
        if not word.startswith("-"):
            return index + 1 if _main_file(word) or _cli_name(word) else None
        index += 2 if word in PYTHON_VALUE_FLAGS else 1
    return None


def _command_start(words: list[str]) -> int | None:
    """The index after the specone command word of a simple command, or None."""
    index = _command_index(words)
    if index is None:
        return None
    word = words[index]
    if _cli_name(word):
        return index + 1
    if PYTHON.fullmatch(word.replace("\\", "/").rsplit("/", 1)[-1]):
        return _python_module_start(words, index + 1)
    return None


def _command_index(
    words: list[str],
    start: int = 0,
    variables: bool = False,
    wrapped: bool = False,
    seen: list[int] | None = None,
) -> int | None:
    """The index of a simple command's command word, or None when it has none.

    The command word comes after variable assignments and the wrappers;
    a wrapper's option words and one value after each are skipped, and so is
    the duration of `timeout`, failing closed. One pass (FIX-BATCH-FOUR-AC07).
    With `variables`, a variable expansion stops the scan too, and `doas` and
    `setsid` count too; `wrapped` starts the scan inside a wrapper's
    options, as after `uv ... run` (GUARD-GAPS-TWO-AC05, review
    F9, F10). An expansion where an option value can stand is skipped, but
    is the command word when no expansion, CLI or runner follows, failing
    closed (`sudo -E "$P" approve`). `seen` collects the index of every
    expansion the scan passed or stopped at.
    """
    index = start
    after_option = duration = False
    fallback: int | None = None
    wrappers = VARIABLE_WRAPPERS if variables else WRAPPERS
    while index < len(words):
        word = words[index]
        name = word.replace("\\", "/").rsplit("/", 1)[-1]
        option = wrapped and word.startswith("-") and len(word) > 1
        # in the variable scan an option value (`sudo -u specone "$P"`) is no CLI word (review F11)
        value = variables and wrapped and (after_option or duration) and not option
        variable = variables and _variable_name(word)
        if variable and seen is not None:
            seen.append(index)
        if (variable and not value) or (not value and (_cli_name(word) or PYTHON.fullmatch(name))):
            return index
        if variable and fallback is None:
            fallback = index  # `sudo -u "$U" "$P"`: a value, unless no command word follows
        if fallback == index - 1 and word.split("=", 1)[0] in GLOBAL_FLAGS:
            return fallback  # `stdbuf -oL "$P" --json approve "$ID"`: the CLI's own flag follows
        if option:
            after_option = True
        elif not wrapped and word in KEYWORDS:
            pass  # `then specone ...`, `! specone ...` (final audit, third round)
        elif ASSIGNMENT.fullmatch(word):
            after_option = False
        elif name in wrappers:
            wrapped, after_option, duration = True, False, name == "timeout"
        elif name in RUN_WRAPPERS and index + 1 < len(words) and words[index + 1] == "run":
            wrapped, after_option, duration = True, False, False
            index += 1
        elif wrapped and (after_option or duration):
            duration = duration and after_option  # an option value comes before the duration
            after_option = False
        elif fallback is not None and name not in RUNNER_PREFIXES and name not in RUN_WRAPPERS:
            return fallback
        else:
            return index
        index += 1
    return fallback


# GUARD-GAPS-TWO-AC05: a word that is only a variable expansion (`$P`, `${P}`;
# shlex has dropped the quotes of `"$P"`), a positional or special parameter
# (`$1`, `${10}`, `$@`) or an array element (`${A[0]}`) (review F3), and the
# builtins whose arguments are assignments.
VARIABLE_WORD = re.compile(
    r"\$(?:([A-Za-z_][A-Za-z0-9_]*|[0-9@*])"
    r"|\{([A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*])(?:\[[^\]]*\])?\})"
)
DECLARE_WORDS = frozenset({"export", "declare", "local", "readonly", "typeset"})
VARIABLE_CLI = "the specone CLI kept in a shell variable"


def _variable_name(word: str) -> str | None:
    """The variable a word that is only `$NAME`, `${NAME}`, `$1` or `${A[0]}` expands, or None."""
    found = VARIABLE_WORD.fullmatch(word)
    return (found[1] or found[2]) if found else None


def _cli_assignments(words: list[str]) -> list[str]:
    """The names a simple command assigns the CLI in command position (GUARD-GAPS-TWO-AC05).

    Bare `NAME=value` words at the start (after keywords), or assignments
    after `export`, `declare`, `local`, `readonly` or `typeset`, whose value's
    last path part is exactly `specone`. One pass.
    """
    names: list[str] = []
    index = 0
    while index < len(words) and (words[index] in KEYWORDS or ASSIGNMENT.fullmatch(words[index])):
        name, equals, value = words[index].partition("=")
        if equals and _cli_value(value):
            names.append(name)
        index += 1
    if index < len(words) and words[index] in DECLARE_WORDS:
        for word in words[index + 1 :]:
            name, equals, value = word.partition("=")
            if equals and ASSIGNMENT.fullmatch(word) and _cli_value(value):
                names.append(name)
    return names


def _cli_value(value: str) -> bool:
    """Whether an assigned value's last path part is exactly `specone` (GUARD-GAPS-TWO-AC05)."""
    return value.replace("\\", "/").rsplit("/", 1)[-1] == "specone"


# GUARD-GAPS-AC01 prefixes that run the next word as the command; `flock`
# takes a lock file first, and some of its options take a value.
RUNNER_PREFIXES = frozenset({"eval", "flock"})
FLOCK_VALUE_FLAGS = ("-w", "--wait", "--timeout", "-E", "--conflict-exit-code")


def _variable_command(words: list[str], seen: list[int] | None = None) -> int | None:
    """The index of a command word that is a variable expansion, or None (GUARD-GAPS-TWO-AC05).

    The command word comes after the assignments, keywords and wrappers that
    `_command_index` skips, after `eval` or `flock` with their
    options (and `flock`'s lock file), and after `uv`, `pipx` or `poetry`
    options up to `run` (GUARD-GAPS-AC01); the wrappers count again after
    each of these (review F6, F7, F8). A variable that is an argument of some
    other command (`echo "$X" approve`) is not one (review F5). Each step
    moves forward, so this stays one pass.
    """
    index = _command_index(words, variables=True, seen=seen)
    while index is not None:
        if _variable_name(words[index]):
            return index
        runner = words[index].replace("\\", "/").rsplit("/", 1)[-1]
        in_run = runner in RUN_WRAPPERS
        if in_run:
            try:  # `index` searches forward only, so this stays linear
                index = words.index("run", index + 1) + 1
            except ValueError:
                return None
        elif runner in RUNNER_PREFIXES:
            index += 1
            lock = runner == "flock"
            while index < len(words) and (words[index].startswith("-") or lock):
                if not words[index].startswith("-"):
                    lock = False  # the lock file
                elif runner == "flock" and words[index] in FLOCK_VALUE_FLAGS:
                    index += 1
                index += 1
        else:
            return None
        # run options (`run --frozen "$P"`) are skipped as a wrapper's (review F10)
        index = _command_index(words, index, variables=True, wrapped=in_run, seen=seen)
    return None


def _runs_variable(words: list[str], names: Container[str], prefix: list[str]) -> bool:
    """Tells whether a simple command may run a variable that is one of `names` (review F6).

    A `prefix` name the same command assigns counts only after `eval`, which
    expands its words again with the prefix in effect (review F14).
    """
    seen: list[int] = []
    _variable_command(words, seen)  # every expansion counts, as in `_human_only_words`
    evals = (i for i, w in enumerate(words) if w.replace("\\", "/").rsplit("/", 1)[-1] == "eval")
    first = next(evals, len(words))
    return any(
        (name := _variable_name(words[index])) in names or (name in prefix and first < index)
        for index in seen
        if index == 0 or words[index - 1] not in FOLDER_FLAGS
    )


# The CLI's top-level command names (GUARD-GAPS-AC01). A constant, so the hook
# reads no CLI source file (SECRET-GUARD-AC03); a test keeps it equal to the
# registered commands.
COMMAND_NAMES = frozenset(
    {
        "adopt", "amend", "approve", "audit", "branch", "context", "findings", "guard",
        "handoff", "init", "knowledge", "lane", "map", "metrics", "new", "next", "owner",
        "pr", "stack", "state", "status", "superpowers", "testrun", "trace", "upgrade",
        "validate",
    }
)  # fmt: skip


def _command_names() -> frozenset[str]:
    """The CLI's top-level command names (GUARD-GAPS-AC01)."""
    return COMMAND_NAMES


def _command_words(words: list[str], start: int, end: int) -> list[tuple[int, str]]:
    """The first two words after a CLI start that are not global flags, with their indexes.

    Any number of global flags is skipped (GUARD-GAPS review F1), but the scan
    stops at `end`, the next CLI start, so the whole pass stays linear.
    """
    names: list[tuple[int, str]] = []
    skip = False
    for index in range(start, end):  # the command words come first
        word = words[index]
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = word in VALUE_FLAGS
        else:
            names.append((index, word))
            if len(names) == 2:
                break
    return names


def _human_only_words(words: list[str], named: bool = True) -> str | None:
    """Returns the human-only command one simple command runs, or None."""
    # GUARD-GAPS-TWO-AC05: a command word that is a variable expansion may hold
    # the CLI; its words are read as `specone`'s. Found before the `$` goes.
    # Every expansion the scan passed counts, not only the one it took for the command
    # word: `sudo -u "$U" -E "$P" approve "$ID"` (final review of v0.34).
    seen: list[int] = []
    _variable_command(words, seen)
    # The value of `--root` is not a start: it would split `findings --root "$D" waive`.
    variables = [i + 1 for i in seen if i == 0 or words[i - 1] not in VALUE_FLAGS]
    # Bash reads `$"approve"` as the plain word; shlex keeps the `$` (GUARD-GAPS
    # review F2), so it is dropped before matching. `_ansi_c` already rewrote
    # each closed `$'...'`.
    words = [word[1:] if word.startswith("$") and len(word) > 1 else word for word in words]
    helps = [index for index, word in enumerate(words) if word in HELP_WORDS]
    dashes = [index for index, word in enumerate(words) if word == "--"]

    def help_from(start: int) -> int | None:
        """The first help word at or after `start` and before the next `--`, or None.

        After `--` argparse reads `-h` as a value, not as help (final audit).
        """
        at = bisect.bisect_left(helps, start)
        dash = bisect.bisect_left(dashes, start)
        if at == len(helps) or (dash < len(dashes) and dashes[dash] < helps[at]):
            return None
        return helps[at]

    forces = [i for i, w in enumerate(words) if w == "--force" or w.startswith("--force=")]

    def force_from(start: int) -> int | None:
        """The first `--force` at or after `start` and before the next `--`, or None.

        After `--` it belongs to the command specone runs (`testrun ... -- npm
        test -- --force`; final audit, third round).
        """
        at = bisect.bisect_left(forces, start)
        dash = bisect.bisect_left(dashes, start)
        if at == len(forces) or (dash < len(dashes) and dashes[dash] < forces[at]):
            return None
        return forces[at]

    command = _command_start(words) if forces else None
    if command is not None and force_from(command) is not None and help_from(command) is None:
        return "--force"  # only the specone command's own `--force` (FIX-BATCH-FOUR-AC07)
    starts = _cli_starts(words)
    named_starts = list(starts)
    known = set(starts)
    variables = [start for start in variables if start not in known]
    for start in variables:  # also after a CLI word that was an option value (review F11)
        bisect.insort(starts, start)
    for start in starts:
        # Only a literal CLI word ends the scan: an expansion may be the command itself
        # (`$"waive"`), and it counts as one of the two words, so this stays linear.
        after = bisect.bisect_right(named_starts, start)
        end = named_starts[after] - 1 if after < len(named_starts) else len(words)
        names = _command_words(words, start, end)
        if forces and names and names[0][1] in _command_names():
            # GUARD-GAPS-AC01: `specone <command> ... --force` after any prefix, unless
            # a help word sits between the specone word and the force.
            force = force_from(names[0][0] + 1)
            if force is not None:
                help_at = help_from(start)
                if help_at is None or help_at > force:
                    return "--force"
        if help_from(start) is not None:
            continue
        key = tuple(word for _index, word in names[:2])
        found = HUMAN_ONLY.get(key[:1]) or HUMAN_ONLY.get(key)
        if found == "upgrade" and start in variables and not named:
            continue  # UPGRADE-CMD-AC05: `"$BREW" upgrade`
        if found:
            return found
    return None


def human_only(command: str) -> str | None:
    """Fail-closed wrapper: an error while reading a specone command refuses it."""
    try:
        return _human_only(command)
    except (ValueError, RecursionError, OverflowError, MemoryError):
        if "specone" in command.lower() or _raw_gh_review(command):
            return TOO_COMPLEX  # FIX-BATCH-FIVE-AC01: never let an error allow it
        return None


class _CliNames:
    """The CLI variables a call has set so far, over the ones of its outer call (AC05).

    Only `in`, truth and `named` are read. A substitution gets a view over the live
    set of its call at its own position, so no set is copied (review F15).
    """

    def __init__(self, outer: _CliNames | None = None) -> None:
        self.own: set[str] = set()
        self.outer = outer
        self.named: bool = outer is not None and outer.named  # the call has the word `specone`

    def __contains__(self, name: object) -> bool:
        return name in self.own or (self.outer is not None and name in self.outer)

    def __bool__(self) -> bool:
        return bool(self.own) or bool(self.outer)


def _human_only(command: str, depth: int = 0, outer: _CliNames | None = None) -> str | None:
    """Returns the human-only command a Bash command runs, or None (AC01, AC02).

    Each part (split at `;`, `&&`, `||`, `|`, `&` and newlines) and each
    subshell or substitution in it is checked on its own. A part that cannot
    be split into words is checked on its raw text, so a broken quote does not
    let a command through.

    GUARD-GAPS-TWO-AC05: one pass reads the parts in order and keeps the CLI
    variables set so far; each quoted substitution is checked when its part
    is read, against the variables set by the end of that part, so an
    assignment in a later part does not count for it (review F13) and every
    copy is checked at its own place (review F15, F16). A substitution the
    whole-call scan finds that no part held (an unquoted heredoc body) is
    checked against all of the call's variables, failing closed.
    """
    if _gh_api_approves(command):
        return GH_API
    if len(command) > MAX_COMMAND:
        if "specone" in command.lower() or _raw_gh_review(command):
            return "a command too long to check"
        if _http_approves_text(command):  # GUARD-SHELL review F15: fail closed
            return GH_API
        return _raw_variable_human_only(command)  # GUARD-GAPS-TWO-AC05 by text
    budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]  # shared by the command
    cli_names = _CliNames(outer)  # GUARD-GAPS-TWO-AC05: variables assigned the CLI
    cli_names.named = cli_names.named or SPECONE_WORD.search(command) is not None
    state = [False]  # whether a part runs a CLI variable (AC05)
    checked: dict[str, int] = {}  # substitutions checked in their part, by text
    for part in _parts(_ansi_c(command)):
        found = _part_human_only(part, budget, cli_names, state)
        if found:
            return found
        if "$(" in part or "`" in part:
            for inner in _substitutions(part):
                checked[inner] = checked.get(inner, 0) + 1
                found = _substitution_human_only(inner, depth, cli_names, state)
                if found:
                    return found
    for inner in quoted_substitutions(command):  # `"$(specone approve X)"` (final audit)
        if checked.get(inner, 0):
            checked[inner] -= 1  # this copy was checked at its own place
            continue
        found = _substitution_human_only(inner, depth, cli_names, state)
        if found:
            return found
    # A human-only word anywhere in the call wins over this reason (AC05).
    return VARIABLE_CLI if state[0] else None


def _part_human_only(
    part: str, budget: list[int], cli_names: _CliNames, state: list[bool]
) -> str | None:
    """Checks one part of `_human_only`; adds the CLI variables it sets to `cli_names`."""
    segments = _segments(part)
    specone_part = SPECONE_WORD.search(part) is not None
    if specone_part and RAW_ANSI_C.search(part):
        # FIX-BATCH-FIVE-AC01: a `$'...'` with an escape left unread (its
        # quote was taken for another one, or it cannot be split).
        return TOO_COMPLEX
    if specone_part and QUOTED_BRACE.search(part) and RAW_KEYWORD.search(part):
        # FIX-BATCH-FIVE-AC01: a quoted or escaped `{`, `,` or `}` changes how
        # bash pairs a list; read such a part on its raw text.
        raw = _raw_human_only(part)
        if raw:
            return raw
    if segments is None:
        return (
            _raw_human_only(part)
            or _raw_variable_human_only(part)
            or (
                "upgrade"
                if cli_names.named and RAW_VARIABLE.search(part) and re.search(r"\bupgrade\b", part)
                else None
            )
            or (GH_REVIEW if _raw_gh_review(part) else None)
            or (GH_API if _http_approves_text(part) else None)  # GUARD-SHELL review F15
        )
    gh_in_part = RAW_GH.search(part) is not None
    for split, _writes in segments:
        expanded = _expand_words(split, budget)
        if expanded is None and specone_part:
            return TOO_COMPLEX
        words = split if expanded is None else expanded
        approves = gh_in_part and _gh_review_approves(words, gh_in_part)
        found = _human_only_words(words, cli_names.named) or (GH_REVIEW if approves else None)
        if found:
            return found
        if _raw_http_approves(words):  # GUARD-SHELL-AC04
            return GH_API
        # bash expands `"$P"` before a prefix `P=specone` of the same command applies
        same = _cli_assignments(words)
        if cli_names or same:
            state[0] = state[0] or _runs_variable(words, cli_names, same)
        cli_names.own.update(same)
    return None


def _substitution_human_only(
    inner: str, depth: int, cli_names: _CliNames, state: list[bool]
) -> str | None:
    """Checks one quoted substitution against the CLI variables set before it (AC05)."""
    if depth >= MAX_NESTING:
        return TOO_COMPLEX if "specone" in inner.lower() or _raw_gh_review(inner) else None
    found = _human_only(inner, depth + 1, cli_names)
    if found == VARIABLE_CLI:
        state[0] = True  # a human-only word in a later substitution still wins
        return None
    return found


def _guarded_names(name: str) -> tuple[set[str], set[str]]:
    """The guarded names a base name makes for sure, and those its wildcards may reach.

    Final audit: bash makes `state.{json,x}` whatever exists, so a brace name
    counts as written; `state.jso?` only reaches a file that is there.
    """
    names = {name}
    if "{" in name:
        expanded = _expand_words([name], [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS])
        names.update(expanded or [name.translate(BRACE_MARKS)])
    _folder_work().spend(len(names) - 1)  # each brace name is compared
    globs = [n for n in names if any(char in n for char in GLOB_CHARS)]
    reached = {g for g in WRITE_GUARDED for n in globs if _glob_match(g, n)}
    return names & set(WRITE_GUARDED), reached


def _proof_file(value: str, cwd: str) -> str | None:
    """Returns the path when it names a spec's `state.json` or `review.sarif`.

    The path is resolved against the working folder; it counts when a folder
    on it is named `specs` or a `spec.md` sits next to it. A link is followed,
    so a link of another name to a proof file counts too (final audit).
    """
    if value[:1] in (SELF_ONLY, CHMOD):  # a `chmod` argument or a move source (GUARD-SELF-AC01)
        return _self_file(value[1:], cwd)
    if value.startswith(RESTORED):  # a path git restores from a revision (GUARD-SELF-AC03)
        return _restored_guarded(value[1:], cwd)
    path = value.strip().strip("'\"").replace("\\", "/")
    found = _self_file(path, cwd)
    if found:
        return found
    if _proof_name(path, cwd):
        return path
    raw = _home(_full(path, cwd))
    full = posixpath.normpath(raw)
    if not _absolute(full) or any(char in path for char in "*?[{"):
        return None
    real = _realpath(raw)  # `link/../x`: bash follows the link before `..` (final audit re-check)
    reals = [real]
    if WINDOWS:  # Windows applies `..` before links; bash does not (GUARD-WINDOWS-AC02)
        reals.append(_links_first(raw))
    for one in reals:
        if one and one != full and _proof_name(one.replace("\\", "/"), ""):
            return path
    return None


# GUARD-SELF-AC01: the guard's own files, written only by `specone init`.
SELF_FILES = (".specone/bin/specone", ".specone/bin/specone.cmd", ".github/hooks/specone.json")
SELF_PARTS = tuple(tuple(name.split("/")) for name in SELF_FILES)
SELF_ONLY = "\1"  # marks a target that counts only for SELF_FILES (a move source)
CHMOD = "\5"  # a `chmod` argument: only for SELF_FILES, never a shared hook file
RESTORED = "\2"  # marks a path git restores from a revision (GUARD-SELF-AC03)
# GUARD-HINT-AC03: this text, case-blind, before or in a rollback makes it case-blind;
# anywhere in the call for a rollback in a nested string.
ICASE_NAME = "PATHSPECS"
ICASE_KEY = "\0icase"  # a nested string's input key: the text is in the call (GUARD-HINT-AC03)


def _self_parts(path: str) -> bool:
    """Whether a `/` path is one of SELF_FILES or any file in `.specone/bin/`, in any case.

    Python puts the launcher's folder first on `sys.path`, so a new module
    there runs inside the launcher (review F9). Globs count too.
    """
    every = path.lower().split("/")
    # `.specone/bin/` and any file at any depth below it: a package there shadows a module.
    if any(
        _dot_part(".specone", top) and _dot_part("bin", sub)
        for top, sub in itertools.pairwise(every)
    ):
        return True
    parts = every[-3:]
    if len(parts) != 3:
        return False
    return any(
        all(_dot_part(want, part) for want, part in zip(name, parts, strict=True))
        for name in SELF_PARTS
    )


def _dot_part(name: str, glob: str) -> bool:
    """Whether a path part (glob) reaches a name; as in bash, `*` never matches a leading `.`."""
    return _glob_match(name, glob) and (glob.startswith(".") or not name.startswith("."))


def _self_file(value: str, cwd: str) -> str | None:
    """The full path when a value names the launcher or the specone hook file (GUARD-SELF-AC01).

    Brace lists are expanded and a link is followed, as for proof files.
    """
    path = value.strip().strip("'\"").replace("\\", "/")
    if not path:
        return None
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    names = [full]
    if "{" in full:
        budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]
        names = _expand_words([full], budget) or [full.translate(BRACE_MARKS)]
        _folder_work().spend(len(names))  # each brace name is compared
    if not any(char in path for char in "*?[{"):
        real = _realpath(_home(full))
        if real and real != full:
            names.append(real.replace("\\", "/"))
    return full if any(_self_parts(name) for name in names) else None


# Folder names that hold an AC01 file, with the file below them (GUARD-SELF-AC01).
SELF_FOLDERS = (
    (".specone", "bin/specone"),
    (".github", "hooks/specone.json"),
    (".github/hooks", "specone.json"),
)
REMOVED = "\3"  # a removed folder or move source (GUARD-SELF-AC01)
NAMED = "\4"  # a copy, link or move target folder (GUARD-SELF-AC01)
CLEAR = NAMED + "\6"  # the same for a clear copy: the folder, then a line per name it makes

# A copy is clear only in a call made of these words, strings and separators
# (GUARD-SELF-AC01); a `$`, backslash, backtick, comment or open brace is not.
CALL_TOKEN = re.compile(
    r"""[ \t]+|(?P<end>&&|\|\||[;|\n()])|(?P<out>[12&]?>>?(?:&[12])?)"""
    r"""|(?P<word>(?:[^\s'"\\$`(){}<>#;&|\u2018-\u201f]|\{[\w./+@%=*?-]*,[\w./+,@%=*?-]*\}|'[^'\u2018-\u201f]*'"""
    r"""|"[^"\\$`!\u2018-\u201f]*")+)"""
)
NO_OUTPUT = re.compile(r"(?<=\s)(?:[12&]?>>?[ ]?/dev/null|2>&1)(?=[\s;|&]|$)")
CLEAR_WORD = re.compile(
    r"(?:~/)?[\w.*?/{-][\w.*?/+,@%={}\[\]-]*|'[\w.*?/+,@%=\[\] -]*'|\"[\w.*?/+,@%=\[\] -]*\""
)
CLEAR_SOURCE = re.compile(r"\*\.\w+|(?![*?-])(?:[^*?{\[\]]*/)?(?:[^/{\[\]]|\[\w+\])+")
CLEAR_FLAGS = {
    "cp": re.compile(
        r"-[rRapfinv]+|--(?:recursive|archive|force|interactive|no-clobber|verbose"
        r"|backup=\w+)"
    ),
    "mv": re.compile(r"-[finv]+|--(?:force|interactive|no-clobber|verbose)"),
    "ln": re.compile(r"-[sfnv]+|--(?:symbolic|force|no-dereference|verbose)"),
    "git": re.compile(r"-[fknv]+|--(?:force|dry-run|verbose)"),
}
PS_CLEAR_FLAGS = re.compile(r"-(?:r|recurse|force|verbose|passthru|confirm|whatif)", re.IGNORECASE)
CD_PROGRAMS = frozenset({"cd", "chdir", "sl", "set-location"})
# These run a command given as text or words, repeat or rename one, or move unseen.
UNCLEAR_PROGRAMS = re.compile(
    r"xargs|parallel|find|fd|eval|exec|source|\.|env|sudo|doas|command|builtin|nohup|nice|time"
    r"|timeout|stdbuf|ionice|busybox|su|trap|coproc|for|foreach|while|until|select|case|do|done|if|then|elif"
    r"|else|fi|function|(?:set-)?alias|sal|nal|unalias|pushd|popd|(?:push|pop)-location|iex"
    r"|invoke-expression|cmd|pwsh|powershell"
)
SHELL_WORD = re.compile(r"(?:.*/)?(?:ba|z|da|k|fi|c|tc)?sh(?:\.exe)?", re.IGNORECASE)
# These may make a link or bring one along: no later copy in the call is clear.
LINK_PROGRAMS = re.compile(
    r"ln|link|mklink|new-item|ni|cp|mv|copy|move|cpi|mi|copy-item|move-item|install|rsync|ditto"
    r"|robocopy|tar|bsdtar|cpio|unzip"
)
LINK_TEXT = re.compile(r"\bln\b|symlink|symbolic|junction|hardlink|mklink", re.IGNORECASE)


def _clear_copies(command: str, shell: bool) -> dict[tuple[str, ...], list[str]]:
    """The copies of a call that can be read in one way only, with the names each makes.

    GUARD-SELF-AC01: a strict allowlist. What it does not know is left out, and
    that command is judged by its target folder. `shell` is on for PowerShell.
    """
    steps: list[tuple[str, int, list[str]]] = [("", 0, [])]
    text = NO_OUTPUT.sub(" ", command) if len(command) <= MAX_COMMAND else "$"
    text = text.replace("\\", "/") if shell else text
    at = depth = 0
    while at < len(text):
        token = CALL_TOKEN.match(text, at)
        if token is None or "CDPATH" in token.group():
            return {}
        at = token.end()
        before, _, last = steps[-1]
        if token["end"]:
            mark = token["end"]
            depth += (mark == "(") - (mark == ")")
            if depth < 0 or (mark == "(" and (last or shell or before == ")")):
                return {}  # a function, a `case` or a PowerShell expression
            steps.append((mark, depth, []))
        elif token["word"] or token["out"]:
            if before == ")":
                return {}
            last.append(token.group())
    clear: dict[tuple[str, ...], list[str]] = {}
    brought: dict[str, tuple[str, ...]] = {}  # what a copy made (it may be a link), by the copy
    linked, loops = False, 0
    again = any(raw[:1] == ["do"] for *_, raw in steps)  # a loop runs its copies after each other
    for before, depth, raw in steps * (1 + again):
        words = [re.sub("['\"]", "", word) for word in raw]
        if raw[:1] == ["for"] and raw[2:3] == ["in"] and not shell:
            continue
        if raw[:1] in (["do"], ["while"], ["done"]) and not shell:
            loops += (raw[0] == "do") - (raw[0] == "done")
            raw, words = raw[1:], words[1:]
        while words and ASSIGNMENT.fullmatch(words[0]):
            words = words[1:]
        if not words:
            continue
        key = tuple(words)
        if words[0] == "sudo":
            words = words[2 if words[1:2] == ["-n"] else 1 :]
            if not words or words[0].startswith("-") or ASSIGNMENT.fullmatch(words[0]):
                return {}
        tool = words[0].lower() if shell else words[0]
        paths = [word.casefold() for word in words[1:] if word[:1] != "-"]
        parts = {part for path in paths for part in path.split("/")} - {"", ".", ".."}
        plain = all(map(CLEAR_WORD.fullmatch, raw))
        glob = any(char in word for word in words for char in "*?[")
        if tool in (CD_PROGRAMS if shell else ("cd",)):
            if len(raw) != 2 or not plain or glob or loops or words[1][:1] in ("", "-", "~"):
                return {}
            linked = linked or not brought.keys().isdisjoint(parts)
            continue
        args = words[1:]
        if words[:2] == ["git", "mv"]:
            tool, args = "git", words[2:]
        elif tool not in (PS_COPIES if shell else ("cp", "mv", "ln")):
            if _runs_text(words, before):
                return {}
            program = words[0].rsplit("/", 1)[-1].lower().removesuffix(".exe")
            linked = linked or bool(
                LINK_PROGRAMS.fullmatch(program)
                or LINK_TEXT.search(" ".join(words))
                or (program == "git" and {"-C", "mv"} & set(words))
            )
            continue
        plain = plain and before != "|" and not depth and len(raw) == len(key)
        names = _clear_names(tool, args, shell) if plain else []
        made = brought.values() if glob else map(brought.get, {*parts, *names})
        unsure = any(by and (by != key or not again) for by in made)
        if linked or unsure or not names:
            linked = True
            clear.pop(key, None)
            continue
        clear[key] = names
        if tool != "cp" or shell or any(re.match("-[a-zA-Z]*[aRr]|--[ar]", w) for w in args):
            brought.update(dict.fromkeys((*names, *parts), key))
            linked = tool == "ln" or glob
    return clear


def _runs_text(words: list[str], before: str) -> bool:
    """Whether a command may run others that the call's words do not show."""
    program = words[0].rsplit("/", 1)[-1].lower().removesuffix(".exe")
    if UNCLEAR_PROGRAMS.fullmatch(program) or not re.fullmatch(r"[\w./:+@%=-]+", words[0]):
        return True
    for index, word in enumerate(words):
        if word.lower() in ("xargs", "eval", *CD_PROGRAMS):
            return True
        if SHELL_WORD.fullmatch(word):  # `sh -c <text>`, `| sh`; a script file is fine
            after = "".join(words[index + 1 : index + 2])
            return before == "|" or not after or after[0] in "-+"
    return False


def _clear_names(tool: str, args: list[str], shell: bool) -> list[str]:
    """The names a plain copy makes in its target folder; none when an option or name is unclear."""
    if shell:
        args = [word for word in args if not PS_CLEAR_FLAGS.fullmatch(word)]
    else:  # BSD reads no option after the first file
        while args and CLEAR_FLAGS[tool].fullmatch(args[0]):
            args = args[1:]
        if args[:1] == ["-t"] and tool != "git":
            args = [*args[2:], *args[1:2]]
    if len(args) < 2 or any(word[:1] in ("", "-") for word in args):
        return []
    names: list[str] = []
    for word in _expand_words(args[:-1], [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]) or []:
        for part in {word, *word.split(",")} if shell else [word]:  # PowerShell's `a,b`
            plain = CLEAR_SOURCE.fullmatch(part)
            names.append(_made_name(part.rsplit("/", 1)[-1]) if plain else "")
    _folder_work().spend(len(names))
    exact = [name for name in names if not set(GLOB_CHARS) & set(name)]
    clear = all(names) and len(set(exact)) == len(exact)  # `cp -R a/x b/x .` makes `x` twice
    return names if clear and not set("*?[{") & set(args[-1]) else []


def _made_name(name: str) -> str:
    """A name as a case-blind disk, or Windows, reads it ("" for `.` and `..`)."""
    return name.casefold().rstrip(" .")


def _folder_targets(words: list[str]) -> list[str]:
    """`_marked_folders`, where a clear copy carries the names it makes (CLEAR)."""
    names = _folder_work().clear.get(tuple(words))
    found = _marked_folders(words)
    return ["\n".join([CLEAR + t[1:], *names]) if names and t[:1] == NAMED else t for t in found]


def _marked_folders(words: list[str]) -> list[str]:
    """The folders a command removes, moves, or copies or links onto (GUARD-SELF-AC01).

    `rm`, `rmdir`, `git rm` and PowerShell removals, and move sources, are
    marked REMOVED; the `-t` folder, or else the last word, of `cp`, `ln`
    and a move is marked NAMED.
    """
    words = _unwrap(words)
    if not words:
        return []
    tool = words[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if tool == "git":
        rest = [w for w in words[1:] if not w.startswith("-")]
        if not rest or rest[0] not in ("rm", "mv"):
            return []
        tool, words = rest[0], rest
    args = [word for word in words[1:] if not word.startswith("-")]
    if tool in ("rm", "rmdir") or tool in PS_REMOVES:
        return [REMOVED + arg for arg in args]
    moves = tool == "mv" or tool in PS_MOVES or tool in PS_RENAMES
    folder = _target_folder(words[1:])
    if moves and folder:  # `mv -t <folder> <source>...`: every word may be a source
        return [REMOVED + arg for arg in args] + [NAMED + folder[0]]
    if moves:
        return [REMOVED + arg for arg in args[:-1]] + [NAMED + arg for arg in args[-1:]]
    if tool in ("cp", "ln") or tool in PS_COPIES:
        unsure = "--" in words or any(map(_value_flag, words[1:]))  # F26, F32
        last = args[-1:] if not folder or unsure else []
        return [NAMED + target for target in [*folder, *last]]
    return []


def _target_folder(args: list[str]) -> list[str]:
    """The folders a `-t` target option names (`_target_option`), if any.

    After a word that may take a value (`-S`, `--suf`), both readings count:
    the next word as that value and as a `-t` option (F26, fail closed).
    """
    found: list[str] = []
    for values in (True, False) if any(map(_value_flag, args)) else (False,):
        skip = False
        for index, word in enumerate(args):
            if word == "--" and not skip:  # later words are files (F32)
                break
            if skip or (values and _value_flag(word)):
                skip = not skip
                continue
            folder, _next = _target_option(word, args[index + 1 : index + 2])
            if folder:
                found.append(folder)
                break
    return found


def _self_folder(value: str, cwd: str) -> str | None:
    """The AC01 file a marked folder (or glob) holds, when the command would reach it.

    GUARD-SELF-AC01: `rm -rf .specone`, `mv .github x` or `rm -rf .` remove or
    move the launcher with its folder. A folder (or glob) at or above one of
    the project's AC01 files, or any other folder, counts when it holds one.
    """
    return _held_file(value, cwd, SELF_FILES, SELF_FOLDERS, os.path.lexists)


def _shared_folder(value: str, cwd: str) -> str | None:
    """The shared hook file with the specone hook a marked folder holds (GUARD-SELF-AC02, F21)."""
    folders = tuple((name.split("/")[0], name.split("/")[1]) for name in SHARED_HOOK_NAMES)
    return _held_file(value, cwd, SHARED_HOOK_NAMES, folders, _holds_hook)


def _held_file(
    value: str,
    cwd: str,
    files: tuple[str, ...],
    folders: tuple[tuple[str, str], ...],
    held: Callable[[str], bool],
) -> str | None:
    """The file a REMOVED or NAMED folder (or glob) holds, when `held` says it counts.

    A folder at or above one of the project's `files`, in any letter case, or
    another folder named as in `folders`, with the file below it.
    """
    if value.startswith(CLEAR):
        return _made_file(value, cwd, files, folders, held)
    mark, path = value[:1], value[1:].strip().strip("'\"").replace("\\", "/")
    if mark not in (REMOVED, NAMED) or not path:
        return None
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    parts = full.rstrip("/").lower().split("/")
    root = _project_root(cwd)
    for rel in files if root else ():
        want = f"{root}/{rel}".lower().split("/")
        guarded = f"{root}/{rel}"  # only a folder that holds the file (spec sync)
        if len(parts) < len(want) and all(map(_dot_part, want, parts)) and held(guarded):
            return guarded
    if any(char in path for char in GLOB_CHARS):
        return None
    for folder, below in folders:
        tail = folder.split("/")
        found = f"{full.rstrip('/')}/{below}"
        if parts[-len(tail) :] == tail and held(found):
            return found
    return None


def self_folder_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """The AC01 file a shell or PowerShell write to a folder would reach (GUARD-SELF-AC01)."""
    command = tool_input.get("command")
    if tool not in COMMAND_TOOLS or not isinstance(command, str):
        return None
    if tool == "PowerShell":
        return _bash_writes(
            powershell_command(command),
            cwd,
            _self_folder,
            (),
            _folder_targets,
            targets=_powershell_writes,
            folder=_ps_folder,
        )
    return _bash_writes(command, cwd, _self_folder, (), _folder_targets)


def _made_file(
    value: str,
    cwd: str,
    files: tuple[str, ...],
    folders: tuple[tuple[str, str], ...],
    held: Callable[[str], bool],
) -> str | None:
    """The guarded file that a name of a CLEAR copy is, holds or links to (GUARD-SELF-AC01)."""
    target, *names = value[len(CLEAR) :].split("\n")
    work = _folder_work()
    if (cwd, target, files) not in work.tops:
        found = _held_file(NAMED + target, cwd, files, folders, held)
        place = posixpath.normpath(_join(cwd, target))
        own = [file for file in files if held(f"{place}/{file}")]  # another project's too
        found = found or next((f"{place}/{file}" for file in own), None)
        rels = [file for file in files if found and held(f"{_project_root(cwd)}/{file}")]
        tops: dict[str, str] = {}
        with contextlib.suppress(OSError, ValueError):  # not clear: the folder rule counts
            tops = _guarded_tops(_join(cwd, target), cwd, found, rels) if found else {}
        tops.update({file.split("/")[0]: "" for file in own if tops})
        work.tops[cwd, target, files] = (found, tops)
    found, tops = work.tops[cwd, target, files]
    if not found or not tops:
        return found
    work.spend(len(names) * (1 + len(tops) // 4))
    for name in names:
        glob = any(char in name for char in GLOB_CHARS)
        for top in (
            [top for top in tops if top == name or _glob_match(top, name)] if glob else [name]
        ):
            if top in tops and (not tops[top] or _links_below(tops[top], cwd)):
                return found
            tops.pop(top, None)  # an ordinary folder: read once
    return None


def _guarded_tops(place: str, cwd: str, found: str, rels: list[str]) -> dict[str, str]:
    """The names in the folder `place` that are, hold or link to a guarded file, each with "".

    An ordinary folder is there with its path (`_links_below`). Empty when
    `place` is no plain folder: the copy may not land inside it.
    """
    root, real = _project_root(cwd), _realpath(place)
    if not root or not real or not os.path.isdir(real) or _is_link(place.rstrip("/")):
        return {}
    work = _folder_work()
    paths = [f"{_realpath(root) or root}/{file}" for file in rels]
    for base in {root, _project_root(real)}:  # the project the copy lands in counts too
        files = ["specs/x", *(file[len(base) + 1 :] for file in _guarded_files(base))]
        paths += [f"{_realpath(base) or base}/{file}" for file in files]
    tops: dict[str, str] = {}
    entries = list(os.scandir(real))
    work.spend((len(entries) + len(paths)) // 8)
    for entry in entries:
        if _entry_link(entry):  # a copy may write through it
            if _leads_to_guard(entry.path, cwd):
                tops[_made_name(entry.name)] = ""
        elif entry.is_dir():
            tops[_made_name(entry.name)] = entry.path
    above = real.rstrip("/").casefold() + "/"
    held = [path.casefold()[len(above) :] for path in paths if path.casefold().startswith(above)]
    start = posixpath.normpath(place) + "/"
    held += [found[len(start) :].casefold()] if found.startswith(start) else []
    # bash before 5.2 expands `.?` to `..`
    return {**tops, **{path.split("/")[0]: "" for path in held}, "..": ""}


def _entry_link(entry: os.DirEntry[str]) -> bool:
    """`_is_link` for a folder entry; a junction, one more file read, is on Windows only."""
    return entry.is_symlink() or (WINDOWS and _is_link(entry.path))


def _leads_to_guard(link: str, cwd: str) -> bool:
    """Whether a link ends in a folder with a guarded name, or at or above the project."""
    _folder_work().spend(TARGET_STEPS)
    root = _project_root(cwd)
    home = f"{_realpath(root) or root}/".casefold()
    to = (_realpath(link) or home).casefold().rstrip("/")
    guarded = {file.split("/")[0] for file in (*SELF_FILES, *SHARED_HOOK_NAMES, "specs")}
    return bool(guarded & set(to.split("/"))) or home.startswith(to + "/")


def _links_below(folder: str, cwd: str) -> bool:
    """Whether a link directly in a folder leads to a guarded file, or the folder is unread."""
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return True
    _folder_work().spend(TARGET_STEPS + len(entries) // 8)
    return any(_entry_link(entry) and _leads_to_guard(entry.path, cwd) for entry in entries)


def _guarded_files(cwd: str) -> list[str]:
    """The guarded files of the project around `cwd`, as full `/` paths (GUARD-SELF-AC03).

    The launcher, the hook file and the waiver store count whether or not they
    exist (a restore can create them); proof files are found under `specs/`.
    """
    root = _project_root(cwd)
    if not root:
        return []
    known = _folder_work().guarded  # one walk of `specs/` per hook call
    if root in known:
        return known[root]
    files = [f"{root}/{name}" for name in (*SELF_FILES, f".specone/{WAIVER_STORE}")]
    specs = Path(root) / "specs"
    try:
        for name in PROOF_FILES:
            files += [p.as_posix() for p in itertools.islice(specs.rglob(name), MAX_GUARDED)]
    except (OSError, ValueError):
        pass
    known[root] = files
    return files


MAX_GUARDED = 2000  # proof files of one name read for a restore check


def _project_root(cwd: str) -> str:
    """The project folder around an absolute `cwd` (`cwd` itself without a config), or ""."""
    if not cwd or not _absolute(cwd):
        return ""
    try:
        found = secrets.find_project(cwd, _folder_work().projects)
    except (OSError, ValueError):
        found = None
    return (str(found) if found else cwd).replace("\\", "/").rstrip("/")


def _restored_guarded(value: str, cwd: str) -> str | None:
    """The path when a restored path is a guarded file, a glob or a folder that holds one.

    GUARD-SELF-AC03: `git checkout <rev> -- specs/` or `.` restores every proof
    file below it.
    """
    path = value.strip().strip("'\"").replace("\\", "/")
    if not path:
        return None
    if path.startswith(":"):  # GUARD-GAPS-THREE-AC02: git pathspec magic, fail closed
        return path
    if _self_file(path, cwd) or _proof_name(path, cwd):
        return path
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    glob = any(char in path for char in GLOB_CHARS)
    files, below = _guarded_files(cwd), full.rstrip("/") + "/"
    _folder_work().spend(len(files) // (2 if glob else 8))  # each one is compared
    for guarded in files:
        if guarded == full or guarded.startswith(below):
            return path
        if glob and fnmatch.fnmatchcase(guarded, full):  # git's pathspec `*` spans folders
            return path
    return None


GIT_CHECKOUT_VALUES = ("-b", "-B", "--orphan", "--conflict", "--pathspec-from-file")


def _git_folder(args: list[str]) -> tuple[str, int]:
    """The folder git's `-C` options give, and the index of its subcommand."""
    folders: list[str] = []
    index = 0
    while index < len(args) and args[index].startswith("-"):
        if args[index] in GIT_VALUE_FLAGS and index + 1 < len(args):
            if args[index] == "-C":
                folders.append(args[index + 1])
            index += 1
        index += 1
    return posixpath.join("", *folders), index


def _git_restore_targets(args: list[str], icase: bool = False) -> list[str]:
    """Paths `git checkout <rev> [--] <path>` or `git restore --source <rev>` restores.

    GUARD-SELF-AC03: without a revision (dropping local changes) there are none.
    Each path is marked RESTORED and joined to a `-C` folder. A path with git
    pathspec magic (a leading `:`) is kept as is, and case-blind matching
    (`--icase-pathspecs` or `icase`) adds `:(icase)`, so both are refused
    (GUARD-GAPS-THREE-AC02).
    """
    where, index = _git_folder(args)
    # GUARD-CLOSE-AC03: the list is not read; `.` stands for its paths
    listed = any(word.startswith("--pathspec-f") for word in args)
    icase = icase or "--icase-pathspecs" in args[:index]
    sub, rest = (args[index], args[index + 1 :]) if index < len(args) else ("", [])
    if sub == "checkout":
        paths = _checkout_paths([*rest, "."] if listed else rest)
    elif sub == "restore":
        paths = _restore_paths([".", *rest] if listed else rest)
    else:
        return []
    if listed and paths:
        return [RESTORED + ":(pathspec-from-file)"]
    found = []
    for path in paths:
        magic = path.strip().strip("'\"").startswith(":")
        found.append(":(icase)" + path if icase else path if magic else posixpath.join(where, path))
    return [RESTORED + path for path in found]


def _checkout_paths(rest: list[str]) -> list[str]:
    """The paths of `git checkout <rev> [--] <path>...`, or [] with no revision."""
    before, after, dashes = [], [], False
    skip = False
    for word in rest:
        if skip:
            skip = False
        elif dashes:
            after.append(word)
        elif word == "--":
            dashes = True
        elif word in GIT_CHECKOUT_VALUES:
            skip = True
        elif not word.startswith("-"):
            before.append(word)
    if dashes:
        return after if before else []
    return before[1:]


# A bundle of short `git restore` options with `s`, and the revision joined to it.
SOURCE_BUNDLE = re.compile(r"-[^-s]*s(.*)", re.DOTALL)


def _source_flag(word: str) -> tuple[bool, bool]:
    """Whether a `git restore` option names a source, and whether the next word is its value.

    Bundles (`-Ws <rev>`, `-SWs<rev>`) and the prefixes git takes for `--source`
    count (GUARD-SELF-AC03); `--s` is ambiguous to git (`--staged`).
    """
    if word.startswith("--"):
        name, eq, _value = word.partition("=")
        return len(name) > 3 and "--source".startswith(name), not eq
    bundle = SOURCE_BUNDLE.fullmatch(word)
    return bundle is not None, bundle is not None and not bundle[1]


def _restore_paths(rest: list[str]) -> list[str]:
    """The paths of `git restore` with `--source`/`-s` in any position, or [] without it."""
    paths: list[str] = []
    source = skip = dashes = False
    for word in rest:
        if skip:
            skip = False
        elif dashes or not word.startswith("-"):
            paths.append(word)
        elif word == "--":
            dashes = True
        elif _source_flag(word)[0]:
            source, skip = _source_flag(word)
    return paths if source else []


MODE_TOOLS = ("chmod", "chown", "chgrp", "setfacl", "chflags", "chattr")
NONE = "(?!)"
# GUARD-CLOSE-AC02: a tool's options that name a file or a folder it writes.
# Not in WRITE_TOOLS, where a new name could hide a tool after an unclear option.
PATCH_FOLDER = r"-[\w#]*?[dC]|--dir\w*"  # also git's `-C`
OUTPUT_OPTIONS = {
    "curl": (r"-[\w#]*?o|--output", "--output-dir"),
    "wget": (r"-[\w#]*?O|--output-d\w*", r"-[\w#]*?P|--directory-p\w*"),
    "sort": (r"-[\w#]*?o|--o\w*", NONE),
    "tar": (NONE, r"-[\w#]*?C|--dir\w*"),
    "unzip": (NONE, r"-[\w#]*?d"),
    "mkdir": ("", NONE),  # every argument
    "mktemp": ("", NONE),
    "patch": ("", PATCH_FOLDER),
    "find": ("", NONE),
}
REMOTE_NAME = re.compile(r"-(?:[^\WO]|#)*O[\w#]*|--remote-name")
# what `find` leaves alone
FIND_LEFT = re.compile(r"(?<!\0!)(?<!\0-not)\0(!|-not)\0-i?(path|wholename|name)\0[^\0]*")
FIND_WRITES = frozenset({"-delete", "rm", "mv", "cp", "ln", "tee", "sed", "truncate", "chmod"})


def _option_values(pattern: str, args: list[str]) -> list[str]:
    """The options' values: joined, after `=`, or the next word."""
    option = re.compile(f"(?:{pattern})(?:=(.*)|((?!-).*))", re.DOTALL)
    pairs = zip(map(option.fullmatch, args), [*args[1:], ""], strict=False)
    return [match[1] or match[2] or after for match, after in pairs if match]


def _output_targets(tool: str, args: list[str]) -> list[str]:
    """The paths a tool writes by its options or arguments (GUARD-CLOSE-AC02)."""
    if tool == "find":
        if FIND_WRITES.isdisjoint(word.rsplit("/", 1)[-1] for word in args):
            return []
        args = FIND_LEFT.sub("", "\0".join(["", *args])).split("\0")
    file_options, folder_options = OUTPUT_OPTIONS[tool]
    files = _option_values(file_options or r"-\w*?o|-\w|--[a-z-]+", args)
    files += [] if file_options else args
    folders = _option_values(folder_options, args)
    names = []
    if tool == "wget" or (tool == "curl" and any(map(REMOTE_NAME.fullmatch, args))):
        urls = [word for word in args if "/" in word and word[0] != "-"]
        names = [re.split("[?#]", url)[0].rsplit("/", 1)[-1] for url in urls]
    names += files
    _folder_work().spend(len(folders) * len(names))
    return [
        *files,
        *folders,
        *(posixpath.join(at, name) for at in folders or [""] for name in names),
    ]


def _self_targets(words: list[str]) -> list[str]:
    """Targets that count only for the AC01 files, and git restores (GUARD-SELF-AC01, AC03).

    `chmod`'s file arguments are marked CHMOD and the sources of `mv` and
    `git mv` SELF_ONLY; `git checkout`/`git restore` paths from a revision are marked
    RESTORED. The files `touch` makes or changes count as written (GUARD-PROSE-AC07).
    """
    # every word: a mode such as `-x` or `755` never names a file
    found = [CHMOD + word for tool in MODE_TOOLS for word in _tool_words(words, tool)[1:]]
    for tool in OUTPUT_OPTIONS:
        found += _output_targets(tool, _tool_words(words, tool)[1:])
    command = _unwrap(words)
    icase = any(  # GUARD-GAPS-THREE-AC02: case-blind pathspecs set before the command,
        word.startswith("GIT_ICASE_PATHSPECS=")  # also by `env`/`sudo` (review F1)
        for word in words[: len(words) - len(command)]
    )
    words = command
    if not words:
        return found
    tool = words[0].rsplit("/", 1)[-1].lower()
    if tool == "mv" or tool in PS_MOVES or tool in PS_RENAMES:  # every word: `mv -t` (F12)
        return found + [SELF_ONLY + word for word in words[1:]]
    if tool == "touch":  # not in `_write_targets`: the `[secrets]` config check reads that too
        return found + _touch_targets(words[1:])
    if tool == "git":
        found += _git_restore_targets(words[1:], icase)
        rest = list(itertools.dropwhile(lambda w: w != "mv", words[1:]))
        if rest:
            found += [SELF_ONLY + w for w in [w for w in rest[1:] if not w.startswith("-")][:-1]]
    return found


PATCH_HEADER = re.compile(
    r"(?:^|['\"\s])(?:diff --git \"?a/(\S+) \"?b/(\S+)"
    r"|(?:---|\+\+\+|rename to|copy to|Index:)[ \t]+(\S+))",
    re.MULTILINE,
)
MAX_ROOTS = 16  # folders one call may name for its patches (GUARD-CLOSE-AC04)
PATCH_WORD = re.compile(r"\b(?:patch|apply|am)\b")
PATCH_INPUT = re.compile(r"(?<![<\d])<\s*['\"]?([^\s'\";&|<>()]+)")
MAX_PATCH = 1024 * 1024  # bytes of a named patch file the guard reads (GUARD-SELF-AC03)

MAX_PATCHES = 8 * MAX_PATCH  # bytes of all patch files one hook call names (review F7)


def _patch_header_hit(text: str, roots: list[str], depth: int) -> str | None:
    """The first guarded file a header names from one of `roots`; `depth` is a name's work."""
    work = _folder_work()
    for match in PATCH_HEADER.finditer(text):
        for name in match.groups():
            if not name or name == "/dev/null":
                continue
            name = name.strip('"')
            work.spend(depth)
            for path in (name, name.split("/", 1)[-1]):  # with and without `a/`, `b/`
                for root in roots:
                    full = posixpath.normpath(_join(root, path))
                    if _proof_name(path, root):
                        return path
                    hook = full.lower().endswith(SHARED_HOOK_NAMES) and _holds_hook(full)
                    if hook or _self_parts(full):
                        return full
    return None


def _patch_tool(words: list[str]) -> bool:
    """Whether a simple command is `patch`, `git apply` or `git am`."""
    if _tool_words(words, "patch"):
        return True
    words = _unwrap(words)
    tool = words[0].rsplit("/", 1)[-1].lower() if words else ""
    return tool == "git" and any(w in ("apply", "am") for w in words[1:])


def _patch_files(words: list[str]) -> list[str]:
    """The patch files `patch`, `git apply` or `git am` names by its arguments."""
    files: list[str] = []
    patch = _tool_words(words, "patch")
    for index, word in enumerate(patch[1:], 1):
        if word in ("-i", "--input") and index + 1 < len(patch):
            files.append(patch[index + 1])
        elif word.startswith("--input="):
            files.append(word.split("=", 1)[1])
        elif word.startswith("-i") and len(word) > 2:
            files.append(word[2:])
        elif not word.startswith("-"):
            files.append(word)
    words = _unwrap(words)
    if words and words[0].rsplit("/", 1)[-1].lower() == "git":
        rest = list(itertools.dropwhile(lambda w: w not in ("apply", "am"), words[1:]))
        files += [w for w in rest[1:] if not w.startswith("-")]
    return files


def _patch_write(command: str, cwd: str) -> str | None:
    """The guarded file a readable patch in a `patch`/`git apply`/`git am` call names.

    GUARD-SELF-AC03: the command's own text (a heredoc or here-string) and
    each named patch file inside the project of at most 1 MB are read; a
    patch the guard cannot read is let through. Each folder a `cd` or the patch
    command names counts too (GUARD-CLOSE-AC04).
    """
    if len(command) > MAX_COMMAND or not PATCH_WORD.search(command):  # review F8: linear
        return None
    tools: list[tuple[str, list[str]]] = []
    work = _folder_work()  # shared by every nested command string
    here = root = cwd.replace("\\", "/")
    named, roots = {root: None}, [root]
    for part in _parts(command):
        for split, _ in _segments(part) or []:
            words = list(itertools.dropwhile(KEYWORDS.__contains__, split))
            moved, patch = _bash_folder(words), _patch_tool(words)
            moved = moved or _cd_folder(words) * (words[:1] == ["chdir"])  # zsh
            at = here
            for folder in [moved] if moved else _option_values(PATCH_FOLDER, words) * patch:
                if len(named) <= MAX_ROOTS:
                    at = posixpath.normpath(_join(at, folder))
                    named.update({posixpath.normpath(_join(root, folder)): None, at: None})
                    work.spend(_path_steps(at) + _path_steps(folder))
            here = at if moved else here
            if patch:
                if len(named) > MAX_ROOTS:
                    raise TooComplexError
                tools.append((part, _patch_files(words)))
                roots = [*named]
    if not tools:
        return None
    top = _path_steps(root)
    depth = 3 + sum(1 + max(0, _path_steps(at) - top) for at in roots[1:])
    texts = [command[h[2] : h[3]] for h in _heredoc_scan(command)[2]]
    texts += [text for part, _files in tools for text in _here_strings(part)]
    found = next(filter(None, (_patch_header_hit(text, roots, depth) for text in texts)), None)
    if found or not cwd or not _absolute(cwd):
        return found
    base = _project_base(cwd)
    names = [name for part, files in tools for name in [*files, *PATCH_INPUT.findall(part)]]
    names = list(dict.fromkeys(names))
    work.spend(len(names) * depth * TARGET_STEPS)
    for real in dict.fromkeys(_project_real(name, at) for name in names for at in roots):
        if (real, *roots) in work.patches:
            continue
        work.patches.add((real, *roots))
        work.tick()
        read = _read_project_file(real, base, MAX_PATCH)
        found = _patch_header_hit(read[0], roots, depth) if read else None
        if found:
            return found
        work.patch_left -= read[1] if read else 0
        if work.patch_left < 0:  # one bounded pass (review F7): fail closed
            raise TooComplexError
    return None


def _project_base(cwd: str) -> str:
    """The real path of the project folder `cwd` is in (or of `cwd`)."""
    return os.path.realpath(secrets.find_project(cwd) or cwd)


def _project_real(name: str, cwd: str) -> str:
    """The real path a file name a command gives stands for, from `cwd`."""
    with contextlib.suppress(OSError, ValueError):
        return _real(os.path.join(cwd, _home(name)))
    return ""  # no file: `_read_project_file` gives None


def _read_project_file(real: str, base: str, limit: int) -> tuple[str, int] | None:
    """A regular file's text and byte size when it is inside `base` and at most `limit` bytes.

    None when the file is outside the project (another drive too, review F8),
    not a regular file, too big or unreadable.
    """
    try:
        if os.path.commonpath([real, base]) != base:
            return None
        # end-review F11: open without blocking (a FIFO swapped in), then check the fd
        fd = os.open(real, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    except (OSError, ValueError):
        return None
    try:
        info = os.fstat(fd)  # review F9: the opened file itself
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            os.close(fd)
            return None
        handle = os.fdopen(fd, encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        with contextlib.suppress(OSError):  # a failed fdopen may close it already
            os.close(fd)
        return None
    try:
        with handle:
            return handle.read(limit), info.st_size
    except (OSError, ValueError):
        return None


def _links_first(path: str) -> str | None:
    """A path resolved as bash does: each link is followed before a later `..`.

    Returns None for a loop (more than 40 links) or an error. The result is in
    `/` form (GUARD-WINDOWS-AC02).
    """
    path = path.replace("\\", "/")
    drive = path[:2] if DRIVE.match(path) else ""
    rest = path[len(drive) :]
    if not rest.startswith("/"):
        return None
    current, todo, hops = drive + "/", [p for p in rest.split("/") if p not in ("", ".")], 0
    try:
        while todo:
            part = todo.pop(0)
            if part == "..":  # `..` at a drive root stays there (review F3)
                here = current[:2] if DRIVE.match(current) else ""  # the drive a link reached (F4)
                up = posixpath.dirname(current.rstrip("/"))
                current = here + "/" if up in ("", "/", here) else up
                continue
            step = posixpath.join(current, part)
            if not _is_link(step):
                current = step
                continue
            hops += 1
            if hops > 40:
                return None
            target = os.readlink(step).replace("\\", "/").removeprefix("//?/")
            target_drive = target[:2] if DRIVE.match(target) else ""
            parts = [p for p in target[len(target_drive) :].split("/") if p not in ("", ".")]
            if _absolute(target):
                here = current[:2] if DRIVE.match(current) else ""  # `\\x`: the link's drive (F5)
                current = (target_drive or here) + "/"
            todo = parts + todo
    except (OSError, ValueError):
        return None
    return current


JUNCTION_TAG = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT; `stat` has it on Windows only


def _is_link(path: str) -> bool:
    """Whether a path is a link or a Windows directory junction (review F2).

    `os.path.islink` is False for a junction (`mklink /J`); its reparse tag
    tells it apart.
    """
    if os.path.islink(path):
        return True
    try:
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
    except (OSError, ValueError):
        return False
    return bool(tag == JUNCTION_TAG)


def _proof_name(path: str, cwd: str) -> bool:
    """Whether a path's name and place make it a proof file (no link followed).

    A wildcard name counts only in a spec folder or where the guarded file
    really is, so `rm -rf dist/*` stays allowed (final audit re-check).
    """
    sure, reached = _guarded_names(posixpath.basename(path).lower())
    if WAIVER_STORE in sure:  # WAIVER-STORE-AC05: any folder, any case
        return True
    if not sure and not reached:  # any case (GUARD-GAPS-TWO-AC02)
        return False
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path)) if cwd else path
    folders = full.lower().split("/")[:-1]
    # `spec?/x/state.json` reaches `specs/` too; a bare `*` or `**` folder does
    # only for a sure name: `src/**/*.json` is no spec folder (final audit, third round).
    if "specs" in folders or any(
        _glob_match("specs", part)
        for part in folders
        if any(c in part for c in GLOB_CHARS) and (sure or part.strip("*"))
    ):
        return True
    folder = os.path.dirname(full)
    try:
        if os.path.isfile(os.path.join(folder, "spec.md")):
            return True
        return any(os.path.isfile(os.path.join(folder, name)) for name in reached - sure)
    except (OSError, ValueError):
        return False


# A short-flag bundle with `t` before any letter that takes a value (`-S`, and
# `install`'s `-g`, `-m`, `-o`), which would end the bundle (GUARD-SELF review).
TARGET_BUNDLE = re.compile(r"-[^-Sgmot][^Sgmot]*t|-t")
VALUE_BUNDLE = re.compile(r"-[^-t]*[Sgmo]")  # a bundle that ends in a letter taking a value


# The long options of GNU cp, mv, ln and install that require a value (`-t` aside).
VALUE_LONGS = (
    "--suffix",
    "--mode",
    "--strip-program",
    "--group",
    "--owner",
    "--sparse",
    "--no-preserve",
)


def _value_flag(word: str) -> bool:
    """Whether a word takes the next word as its value (`-S`, `--suffix`, `-bS`, `-m`) (F26)."""
    # Any getopt prefix (`--m`, `--suf`); a wrong guess only adds a reading.
    long = len(word) > 2 and any(option.startswith(word) for option in VALUE_LONGS)
    return long or VALUE_BUNDLE.fullmatch(word) is not None


def _target_option(word: str, after: list[str] | None = None) -> tuple[str | None, bool]:
    """The folder a `-t` target option names, and whether it is the next word.

    Bundled short flags (`-rt <folder>`, `-ft<folder>`) and GNU's shortened
    long option (`--target=<folder>`, `--targ <folder>`) count too (GUARD-SELF
    review). Not an option: `(None, False)`.
    """
    if word.startswith("--"):
        name, eq, value = word.partition("=")
        if len(name) < 3 or not "--target-directory".startswith(name):
            return None, False
        if eq:
            return value, False
    elif TARGET_BUNDLE.match(word):
        rest = word[word.index("t", 1) + 1 :]
        if rest:
            return rest, False
    else:
        return None, False
    return (after[0] if after else None), True


def _copy_targets(
    args: list[str],
    value_flags: tuple[str, ...] = (),
    one_here: bool = False,
    target_flag: bool = True,
) -> list[str]:
    """The files a `cp`, `mv`, `install`, `ln`, `rsync` or `git mv` writes, folder targets included.

    `value_flags` take the next word as their value. With `one_here` (`ln`), a
    single file argument makes a link of the same name in the current folder
    (GUARD-GAPS-TWO-AC03). Without `target_flag` (`rsync`, where `-t` keeps
    times), `-t` is a plain flag, not a target folder.
    """
    if not target_flag:
        return _copy_reading(args, value_flags, one_here, values=False, target_flag=False)
    # Fail closed: `-S -t` read both ways (F26), and options that end at the
    # first file (`--`, POSIXLY_CORRECT) so a later `-t` is a file (F32).
    found = _copy_reading(args, value_flags, one_here, values=False)
    if any(map(_value_flag, args)):
        found += _copy_reading(args, value_flags, one_here, values=True)
    found += _copy_reading(args, value_flags, one_here, values=False, posix=True)
    return list(dict.fromkeys(found))


def _copy_reading(
    args: list[str],
    value_flags: tuple[str, ...],
    one_here: bool,
    values: bool,
    target_flag: bool = True,
    posix: bool = False,
) -> list[str]:
    """One reading of `_copy_targets`: with `values`, `_value_flag` words take a value.

    Words after `--` are files; with `posix`, so are all words after the first file.
    """
    folder: str | None = None
    files: list[str] = []
    skip = ended = False
    for index, word in enumerate(args):
        if ended or (posix and files and not skip):
            files.append(word)
        elif word == "--":
            ended = True
        elif skip:
            skip = False
        elif values and _value_flag(word):  # `-S <suffix>`: its value is no `-t` (F26)
            skip = True
        elif target_flag and _target_option(word)[1]:
            folder, skip = _target_option(word, args[index + 1 : index + 2])
        elif target_flag and _target_option(word)[0] is not None:
            folder = _target_option(word)[0]
        elif word in value_flags:
            skip = True
        elif not word.startswith("-"):
            files.append(word)
    if folder is None:
        if not files:
            return []
        if one_here and len(files) == 1:
            return [posixpath.basename(files[0].rstrip("/"))]
        *sources, last = files
        if posixpath.basename(last.rstrip("/")).lower() in WRITE_GUARDED and not last.endswith("/"):
            return [last]
        # The target is a file or a folder: check it both ways (SECRET-LIST-AC06).
        joined = [posixpath.join(last, posixpath.basename(source)) for source in sources]
        return [*([last] if not last.endswith("/") else []), *joined]
    return [posixpath.join(folder, posixpath.basename(source)) for source in files]


def _git_mv_targets(args: list[str]) -> list[str]:
    """The files `git [-C dir] mv` writes, or [] for another git command (GUARD-GAPS-TWO-AC03)."""
    where, index = _git_folder(args)
    if args[index : index + 1] != ["mv"]:
        return []
    return [posixpath.join(where, target) for target in _copy_targets(args[index + 1 :])]


def _truncate_targets(args: list[str]) -> list[str]:
    """The files `truncate` writes: its file arguments, not `-s`/`-r` values."""
    files: list[str] = []
    skip = False
    for word in args:
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = word in TRUNCATE_VALUE_FLAGS
        else:
            files.append(word)
    return files


# A group of `touch` options that ends in one with a value (GNU and BSD), and that value.
TOUCH_VALUE = re.compile(r"-[^-rtdA]*[rtdA](.*)", re.DOTALL)


def _touch_targets(args: list[str]) -> list[str]:
    """The files `touch` makes or changes, not the one `-r` only reads (GUARD-PROSE-AC07).

    From the first file on every word counts: BSD `touch` reads no option there.
    """
    skip = False
    for index, word in enumerate(args):
        if skip:
            skip = False
        elif word == "--":
            return args[index + 1 :]
        elif not word.startswith("-") or word == "-":
            return args[index:]
        elif word.startswith("--"):  # the value of any other option counts as a file
            skip = "--reference".startswith(word)
        else:
            value = TOUCH_VALUE.fullmatch(word)
            skip = value is not None and not value.group(1)
    return []


# Tools the write checks read; a wrapper word is skipped up to the first of them.
WRITE_TOOLS = frozenset(
    {"tee", "rm", "cp", "mv", "install", "dd", "truncate", "ln", "rsync", "git", "sed", "perl"}
    | {"touch"}
)


# Each wrapper's short options: the plain ones, then the ones that take a value.
WRAPPER_OPTIONS = {
    "busybox": ("", ""),
    "command": ("pvV", ""),
    "doas": ("Lns", "uC"),
    "env": ("i0v", "uCP"),
    "exec": ("cl", "a"),
    "ionice": ("t", "cnpPu"),
    "nice": ("", "n"),
    "nohup": ("", ""),
    "stdbuf": ("", "ioe"),
    "sudo": ("AbBEHiKklnNPsSVv", "ugpCDRTUrtac"),
    "time": ("alpqvV", "fo"),
    "timeout": ("fpv", "ks"),
    "xargs": ("0oprtx", "adEIJLnPRSs"),
}
WRAPPER_FLAGS = frozenset({"--foreground", "--ignore-environment", "--non-interactive", "--null"})
# Programs that run another program named in their words.
RUNNERS = frozenset(
    {"busybox", "caffeinate", "chroot", "find", "flock", "ionice", "parallel", "pipx", "poetry"}
    | {"setsid", "stdbuf", "strace", "unshare", "uv", "watch"}
    | {"arch", "chrt", "direnv", "fakeroot", "gnice", "gtime", "gtimeout", "ltrace", "mise"}
    | {"npx", "nsenter", "numactl", "perf", "prlimit", "runuser", "script", "setarch", "setpriv"}
    | {"systemd-run", "taskset", "unbuffer", "valgrind"}
)
DURATION = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)[smhd]?")


def _past_options(words: list[str], index: int, name: str) -> int | None:
    """The index after a wrapper's own options, or None when one is not known for sure."""
    plain, valued = WRAPPER_OPTIONS[name]
    while index < len(words) and words[index].startswith("-"):
        word = words[index]
        index += 1
        if word == "--":
            break
        if word.startswith("--"):
            split = name == "env" and word.startswith("--s")  # `--split-string=` adds words
            if split or ("=" not in word and word not in WRAPPER_FLAGS):
                return None
            continue
        if name == "nice" and word[1:].isdigit():
            continue
        for at, letter in enumerate(word[1:], 2):
            if letter in valued:
                if at == len(word):  # its value is the next word
                    if index < len(words) and _hidden_program(words[index]):
                        return None
                    index += 1
                break
            if letter not in plain:
                return None
    return index


def _hidden_program(word: str) -> bool:
    """Whether an option's value may be more: `$X` splits, and `nice -n 5 > x rm` loses its 5."""
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    tools = (WRITE_TOOLS, WRAPPERS, RUNNERS, MODE_TOOLS, OUTPUT_OPTIONS)
    return any(char in word for char in "$`") or any(name in group for group in tools)


def _program_index(words: list[str], index: int) -> int | None:
    """The index of the program the wrappers at `index` run, or None when that is not sure."""
    outer = inner = False
    while index < len(words):
        word = words[index]
        name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if word in KEYWORDS or ASSIGNMENT.fullmatch(word):
            index += 1
        elif name in WRAPPER_OPTIONS:
            outer, inner = True, inner or (outer and name in RUNNERS)
            after = _past_options(words, index + 1, name)
            if after is None:
                return None
            index = after
            if name == "timeout" and after < len(words):
                if not DURATION.fullmatch(words[after]):
                    return None
                index += 1
        elif (
            word.startswith("-")
            or name in RUNNERS
            or name in WRAPPERS
            or any(char in word for char in "$`=")
            or (inner and not _hidden_program(word))  # `sudo ionice foo rm x`
        ):
            return None
        else:
            break
    return index


def _keep_unsure(words: list[str], raw: list[str]) -> list[str]:
    """`words` (each leading `$` dropped) with a mark when `raw` hides a wrapper's words.

    `sudo $OPTS rm x` must not read `OPTS` as the program: the unknown option
    `--$` after the wrapper makes `_program_index` unsure.
    """
    at = next((i for i, word in enumerate(words) if not ASSIGNMENT.fullmatch(word)), len(words))
    name = words[at].rsplit("/", 1)[-1].lower() if at < len(words) else ""
    if name not in WRAPPER_OPTIONS or _program_index(raw, 0) is not None:
        return words
    return [*words[: at + 1], "--$", *words[at + 1 :]]


def _unwrap(words: list[str], tools: frozenset[str] = WRITE_TOOLS) -> list[str]:
    """The words from the real command on, past assignments and wrappers.

    After a wrapper (`sudo`, `doas`, `env`, the FIX-BATCH-FOUR-AC07 list) the
    program it runs counts (`_program_index`). When that is not sure, the
    words up to the first of `tools` are taken as options and values, failing
    closed (GUARD-GAPS-TWO review F1).
    """
    index = 0
    while index < len(words) and ASSIGNMENT.fullmatch(words[index]):
        index += 1
    name = words[index].replace("\\", "/").rsplit("/", 1)[-1].lower() if index < len(words) else ""
    if name not in WRAPPERS and name != "doas":
        return words[index:]
    program = _program_index(words, index)
    if program is not None:
        return words[program:]
    rest = words[index + 1 :]
    for place, word in enumerate(rest):
        if word.replace("\\", "/").rsplit("/", 1)[-1].lower() in tools:
            return rest[place:]
    return []


def _tool_words(words: list[str], tool: str) -> list[str]:
    """The words from `tool` on when a simple command runs it, also behind a wrapper.

    Looked for apart from WRITE_TOOLS, so `sudo -u patch rm x` still reads as
    `rm` (GUARD-SELF-AC01, AC03). A text program run by the wrapper takes the
    name as text (`time grep chmod x`), unless it is an option's value.
    """
    found = _unwrap(words, frozenset({tool}))
    if not found or found[0].replace("\\", "/").rsplit("/", 1)[-1].lower() != tool:
        return []
    for before, word in itertools.pairwise(words[: len(words) - len(found)]):
        if word in TEXT_PROGRAMS and not before.startswith("-"):
            return []
    return found


def _write_targets(words: list[str]) -> list[str]:
    """The files one simple command writes by its arguments (HUMAN-ONLY-AC06).

    Wrappers are skipped and the tool name matches in any letter case, as on a
    case-insensitive disk (GUARD-GAPS-TWO review F1).
    """
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    words = _unwrap(words)
    if not words:
        return []
    tool = words[0].rsplit("/", 1)[-1].lower()
    args = [word for word in words[1:] if not word.startswith("-")]
    if tool in ("tee", "rm"):
        return args
    if tool in ("cp", "mv", "install"):
        return _copy_targets(words[1:])
    # GUARD-GAPS-TWO-AC03: more tools that write a file.
    if tool == "dd":
        return [word[3:] for word in words[1:] if word.startswith("of=")]
    if tool == "truncate":
        return _truncate_targets(words[1:])
    if tool == "ln":  # a link to a proof file is a way to write it: sources count (final audit)
        return [*_copy_targets(words[1:], LN_VALUE_FLAGS, one_here=True), *args]
    if tool == "rsync":
        return _copy_targets(words[1:], RSYNC_VALUE_FLAGS, target_flag=False)
    if tool == "git":
        return _git_mv_targets(words[1:])
    if tool in ("sed", "perl") and any(IN_PLACE.match(word) for word in words[1:]):
        return args
    return []


def _link_made(words: list[str], cwd: str) -> tuple[str, str] | None:
    """The link path and the path it points to for an `ln` command, or None.

    A later write under the link in the same command reaches the source:
    `ln -s <spec dir> l && echo x > l/state.json` (final audit re-check).
    """
    words = _unwrap(words)
    if not words or words[0].rsplit("/", 1)[-1].lower() != "ln":
        return None
    files: list[str] = []
    symbolic = skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word in LN_VALUE_FLAGS:
            skip = True
        elif word.startswith("-"):
            symbolic = (
                symbolic or word == "--symbolic" or ("s" in word and not word.startswith("--"))
            )
        else:
            files.append(word)
    if len(files) not in (1, 2):
        return None
    source, link = files[0], files[-1] if len(files) == 2 else posixpath.basename(files[0])
    link = posixpath.normpath(_join(cwd, link.rstrip("/")))
    base = posixpath.dirname(link) if symbolic else cwd
    return link, posixpath.normpath(_join(base, source))


# Folder depth of each target below the call's folder, summed over every write target of one hook
# call (GUARD-SHELL constraint: one bounded pass). A long run of `cd a; cp b c;` makes
# each path longer than the last; past this sum the call is too complex.
MAX_FOLDER_STEPS = 500_000
MAX_CHECK_SECONDS = 6.0  # the hook's own limit is 10 s; past that the call would go through
MAX_HOOK_SECONDS = 7.0  # then `hook_process` refuses, whatever the check is doing
MAX_PARENTS = 6  # parents looked at for one that does not exist
MAX_KEPT_PATH = 4096  # a longer path is not kept, so the memory stays small
TARGET_STEPS = 16  # the least one target costs, so many short names end too (audit N-1)


class TooComplexError(Exception):
    """A call the guard cannot check in one bounded pass; `_decide` refuses it."""


@dataclasses.dataclass
class FolderWork:
    """The folder and patch file work every write check of one hook call shares."""

    left: int = dataclasses.field(default_factory=lambda: MAX_FOLDER_STEPS)
    projects: dict[Path, Path | None] = dataclasses.field(default_factory=dict)
    guarded: dict[str, list[str]] = dataclasses.field(default_factory=dict)  # by project root
    patches: set[tuple[str, ...]] = dataclasses.field(default_factory=set)  # read, no hit
    # the copies of the call that `_clear_copies` can read, with the names they make
    clear: dict[tuple[str, ...], list[str]] = dataclasses.field(default_factory=dict)
    tops: dict[Any, tuple[str | None, dict[str, str]]] = dataclasses.field(default_factory=dict)
    hooks: dict[str, bool] = dataclasses.field(default_factory=dict)  # `_holds_hook` by path
    patch_left: int = dataclasses.field(default_factory=lambda: MAX_PATCHES)
    real: dict[str, str] = dataclasses.field(default_factory=dict)  # `_real` by path
    missing: set[str] = dataclasses.field(default_factory=set)  # paths of `real` not there
    began: float = dataclasses.field(default_factory=time.monotonic)

    def spend(self, steps: int) -> None:
        """Counts `steps` folders; raises `TooComplexError` past the bound."""
        self.left -= max(0, steps)
        if self.left < 0:
            raise TooComplexError
        self.tick()

    def tick(self) -> None:
        """Raises `TooComplexError` before the hook's time limit runs out (GUARD-CLOSE-AC04)."""
        if time.monotonic() - self.began > MAX_CHECK_SECONDS:
            raise TooComplexError


FOLDER_WORK: contextvars.ContextVar[FolderWork | None] = contextvars.ContextVar(
    "FOLDER_WORK", default=None
)


def _folder_work() -> FolderWork:
    """The hook call's folder work, or a fresh one outside a hook call."""
    return FOLDER_WORK.get() or FolderWork()


def _path_steps(path: str) -> int:
    """The work one check of a file in a folder costs: its depth, less for `x/..` and length."""
    return posixpath.normpath(path).count("/") + path.count("/") // 4 + len(path) // 64


# Programs that often make the folder a later `cd` enters, so a missing one is no failed `cd`.
FOLDER_MAKERS = frozenset(
    {"cargo", "cp", "gh", "git", "mkdir", "mv", "npm", "npx", "pnpm", "tar", "unzip", "yarn"}
    | {"bun", "composer", "django-admin", "dotnet", "hg", "poetry", "rails", "rsync", "svn", "uv"}
)
MAX_PLACES = 4  # folders kept at once beside the plain reading; the oldest stay
UNSURE_FOLDER = re.compile(r"[$`*?\[{~]|^-$")  # a folder only the shell knows


class _Folders:
    """The folders a command line may be in, beside a plain reading of each `cd`.

    A `cd` in a group, a pipe or a background list ends with it; after one
    that can fail, both folders count. The plain reading is always checked
    too, so a `)` misread in a string never hides a write (audit N-2).
    """

    def __init__(self, cwd: str) -> None:
        self.here: tuple[str, ...] = (posixpath.normpath(cwd),) if _absolute(cwd) else ()
        self.start: tuple[str, ...] = self.here  # before this and-or list
        self.part: tuple[str, ...] = self.here  # before this part of a pipe
        # `failed`: left by a `cd` of this list; `lost`: left for a missing folder;
        # `passed`: where the list goes on when nothing before its `||` failed
        self.failed: tuple[str, ...] = ()
        self.lost: tuple[str, ...] = ()
        self.passed: tuple[str, ...] = ()
        self.made: set[str] = set()
        self.piped = False  # this part reads a pipe
        self.outer: list[tuple[str, dict[str, Any]]] = []

    def places(self, cwd: str) -> list[str]:
        """The folders to check a target from, `cwd` (the plain reading) first."""
        return [cwd, *(place for place in self.here if place != posixpath.normpath(cwd))]

    def change(self, folder: str) -> None:
        """A `cd` to `folder` (one with a `$` is only known to the shell)."""
        moved = tuple(posixpath.normpath(_join(place, folder)) for place in self.here)
        _folder_work().spend(sum(map(_path_steps, moved)) // 4)
        name = folder.rstrip("/").rsplit("/", 1)[-1]
        if not UNSURE_FOLDER.search(folder) and _stem(name) not in self.made:
            pairs = zip(self.here, moved, strict=True)
            self.lost = _merge(self.lost, *(old for old, new in pairs if not os.path.isdir(new)))
        self.failed = _merge(self.failed, *self.here)
        self.passed = _merge(self.passed, *moved) if self.passed else ()
        self.here = moved

    def command(self, words: list[str]) -> None:
        """A command that is no `cd`: it may make a folder it names; `|| exit` ends the list."""
        words = words[_program_index(words, 0) or 0 :]
        if words and words[0] in FOLDER_MAKERS:
            self.made.update(_stem(part) for word in words[1:] for part in word.split("/"))
        elif words[:1] and words[0] in ("exit", "return", "continue", "break") and self.passed:
            self.lost = ()

    def groups(self, marks: str) -> None:
        """`(` opens a group and `)` ends it, in order; a backtick does either."""
        for mark in marks:
            if mark == "(" or (mark == "`" and (not self.outer or self.outer[-1][0] != "`")):
                scope = ("here", "start", "part", "failed", "lost", "passed", "piped")
                self.outer.append((mark, {name: getattr(self, name) for name in scope}))
                self.start = self.part = self.here
                self.failed, self.lost, self.passed, self.piped = (), (), (), False
            elif self.outer:
                vars(self).update(self.outer.pop()[1])

    def separator(self, sep: str) -> None:
        """The operator after a part: `&&`, `||`, `|`, `&`, or the end of the list."""
        if sep == "|" or self.piped:
            self.here = self.part
        self.piped = sep == "|"
        if sep == "||":
            self.passed = self.passed or self.here
            self.here = _merge(self.failed, *self.here)
        elif sep not in ("&&", "|"):
            self.here = self.start if sep == "&" else _merge(self.lost, *(self.passed or self.here))
            self.start, self.failed, self.lost, self.passed = self.here, (), (), ()
        self.part = self.here


def _stem(name: str) -> str:
    """A file name up to its first dot: `git clone x/app.git` and `tar xf app.tgz` make `app`."""
    return name.lstrip(".").split(".", 1)[0]


def _merge(folders: tuple[str, ...], *more: str) -> tuple[str, ...]:
    """The folders without repeats, at most MAX_PLACES."""
    return tuple(dict.fromkeys(folders + more))[:MAX_PLACES]


def _reached_file(
    reached: list[str],
    cwd: str,
    match: Callable[[str, str], str | None],
    links: dict[str, str],
    below: int,
) -> str | None:
    """The first target `match` picks from `cwd`, also through a link this command made."""
    work = _folder_work()
    for target in reached:
        # a deep target costs as much as a deep folder (review F1)
        work.spend(TARGET_STEPS + below + _path_steps(target))
        found = match(target, cwd)
        if found:
            return found
        place = posixpath.normpath(_join(cwd, target)) if links else ""
        link = place
        while links and link not in ("", "/", "."):  # each folder above: no pair scan
            if link in links:
                work.spend(_path_steps(links[link]))  # a deep source too (review F6)
                found = match(links[link] + place[len(link) :], "")
                if found:
                    return found
            link = posixpath.dirname(link)
    return None


def _steps(command: str) -> Iterator[tuple[str, str]]:
    """Each part of a command with the operator after it (`;` at the end)."""
    seps: list[str] = []
    parts = _parts(command, seps)
    seps += [";", ";"]
    joined = False  # the empty part inside `&&`, `||` or `|&`
    for index, part in enumerate(parts):
        if joined:
            joined = False
            continue
        sep, after = seps[index], seps[index + 1]
        joined = sep in "&|" and after in "&|" and parts[index + 1] == ""
        yield part, sep * 2 if joined and sep == after else "|" if joined else sep


def _bash_writes(
    command: str,
    cwd: str,
    match: Callable[[str, str], str | None] | None = None,
    names: tuple[str, ...] = WRITE_GUARDED,
    more: Callable[[list[str]], list[str]] | None = None,
    depth: int = 0,
    targets: Callable[[list[str]], list[str]] = _write_targets,
    folder: Callable[[list[str]], str] | None = None,
    icase: bool = False,
    top: int | None = None,
) -> str | None:
    """The file a Bash command writes that `match` picks, following `cd`.

    By default the proof files (HUMAN-ONLY-AC06); with `_config_file`, the
    project config (SECRET-LIST-AC06). A command over `MAX_COMMAND` counts
    when it holds one of `names`. `targets` reads the files a command writes
    by its arguments (`_powershell_writes` for PowerShell); `folder` reads a
    folder change (`_ps_folder` for PowerShell, else `cd`/`pushd`). `icase`
    is on when `PATHSPECS` is in an outer call (GUARD-HINT-AC03). `top` is the
    outer call's folder depth (`_path_steps`).
    """
    match = match or _proof_file
    cwd = cwd.replace("\\", "/")  # one form for links, `cd` and targets (GUARD-WINDOWS-AC02)
    if len(command) > MAX_COMMAND:
        plain = command.replace("\\", "/").lower()  # any case (GUARD-GAPS-TWO-AC02)
        return next((name for name in names if name in plain), None)
    top = _path_steps(cwd) if top is None else top
    links: dict[str, str] = {}  # links this command makes: link path -> source
    icase = icase or "GIT_ICASE_PATHSPECS" in os.environ  # GUARD-CLOSE-AC03
    start = icase  # GUARD-HINT-AC03: `PATHSPECS` in an outer call
    folders = _Folders(cwd)
    for part, sep in _steps(_ansi_c(command)):  # `$'...'` read as bash does (final audit)
        # GUARD-HINT-AC03 (review F17, F19, F23): also decoded, in a comment and in a
        # backtick substitution that `_segments` splits off (`PATH``SPECS`), and
        # before this part's own rollback is read
        icase = icase or _names_pathspecs(part)
        marks: list[str] = []
        segments = _segments(part, marks)
        if segments is None:  # bash may accept what shlex cannot split: keep its redirects
            segments = [([], RAW_REDIRECT.findall(part))]
        for (split, split_writes), mark in zip(segments, marks or [""], strict=False):
            folders.groups(mark)
            # GUARD-HINT-AC03: the rollback's own words count too (fail closed)
            icase = icase or any(ICASE_NAME in w.upper() for w in split)
            # Bash reads `$"x"` as `x`; shlex keeps the `$` (as in `_human_only_words`).
            words = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split]
            writes = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split_writes]
            while words and words[0] in KEYWORDS:  # final audit, third round
                words = words[1:]
            words = _keep_unsure(words, split)
            moved = folder(words) if folder else _bash_folder(words)
            if not moved:
                folders.command(words)
            extra = more(words) if more and not moved else []
            if icase:  # GUARD-HINT-AC03: a rollback is case-blind, refused unread (fail closed)
                extra = [RESTORED + ":(icase)" + t[1:] if t[:1] == RESTORED else t for t in extra]
            written = [] if moved else targets(words)
            reached = [t for t in (*writes, *written, *extra) if t != "/dev/null"]
            for here in folders.places(cwd) if reached else ():
                found = _reached_file(reached, here, match, links, _path_steps(here) - top)
                if found:
                    return found
            if moved:  # its own redirect is written before the move
                cwd = _join(cwd, moved) if cwd else moved
                folders.change(moved if words == split[-len(words) :] else "$")
                continue
            made = _link_made(words, cwd)
            if made:
                links[made[0]] = made[1]
        folders.groups(marks[-1] if marks else "")
        folders.separator(sep)
    if depth < MAX_NESTING:  # `"$(echo x > <file>)"`: bash runs it (final audit)
        inners = quoted_substitutions(command)
        # GUARD-HINT-AC03 (review F3): anywhere, also once quotes are gone; read once
        on = bool(inners) and (start or icase or _names_pathspecs(command))
        for inner in inners:
            found = _bash_writes(
                inner, cwd, match, names, more, depth + 1, targets, folder, on, top
            )
            if found:
                return found
    return None


# SECURITY-HARDEN-AC02: PowerShell cmdlets and aliases that write a file, in lower case.
PS_COPIES = frozenset({"copy-item", "move-item", "cpi", "copy", "cp", "mi", "move", "mv"})
PS_MOVES = frozenset({"move-item", "mi", "move", "mv"})
PS_RENAMES = frozenset({"rename-item", "ren", "rni"})
PS_REMOVES = frozenset({"remove-item", "ri", "del", "erase", "rd", "rmdir", "rm"})
PS_WRITES = frozenset(
    {
        "set-content",
        "add-content",
        "clear-content",
        "out-file",
        "tee-object",
        "tee",
        "new-item",
        "sc",
        "ac",
        "clc",
        "ni",
        *PS_RENAMES,
        *PS_REMOVES,
    }
)
PS_FOLDERS = frozenset({"set-location", "sl", "chdir", "push-location", "cd", "pushd"})
PS_WORDS = PS_COPIES | PS_WRITES | PS_FOLDERS
# Flags whose value is no path: their value is consumed, the common parameters included.
PS_SKIPS = frozenset(
    {
        "-exclude",
        "-include",
        "-filter",
        "-credential",
        "-stackname",
        *("-erroraction", "-ea", "-warningaction", "-wa", "-informationaction", "-ia"),
        *("-errorvariable", "-ev", "-warningvariable", "-wv", "-informationvariable", "-iv"),
        *("-outvariable", "-ov", "-outbuffer", "-ob", "-pipelinevariable", "-pv"),
    }
)
# Switches take no value; they are listed so a short prefix (`-D`) stays ambiguous.
PS_SWITCHES = frozenset({"-force", "-confirm", "-whatif", "-debug", "-verbose", "-recurse"})
# The role of each known parameter and alias: a source (never a copy's target), a
# name, the destination, a skipped value or a switch.
PS_PARAMS = {
    **dict.fromkeys(("-path", "-literalpath", "-filepath", "-lp", "-pspath"), "source"),
    **dict.fromkeys(("-name", "-newname"), "name"),
    "-destination": "destination",
    **dict.fromkeys(PS_SKIPS, "skip"),
    **dict.fromkeys(PS_SWITCHES, "switch"),
}


# PowerShell's backtick escapes that make a control character (about_Special_Characters).
# No `e: PowerShell 7 reads it as ESC, which never names a file, but Windows
# PowerShell 5.1 reads it as a plain `e`, which can (GUARD-WINDOWS review F8).
PS_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
}


# PowerShell 7's ``u{hex}`` escape: one to six hex digits.
PS_CODE_POINT = re.compile(r"u\{([0-9A-Fa-f]{1,6})\}")


def _ps_literal(char: str, quote: str) -> str:
    """An escaped character as the POSIX split keeps it literal (GUARD-WINDOWS review F10).

    An escaped quote is a plain character to PowerShell, so it is written in
    the other kind of quotes (closing and reopening a double-quoted part
    around it), and two of them never join the words between them. An
    escaped backslash is a path separator, written as `/` (review F11).
    """
    if char == "\\":  # a separator to PowerShell, never an escape (review F11)
        return "/"
    if char == "'" and not quote:
        return '"\'"'
    if char == '"':
        return "'\"'" if not quote else '"\'"\'"'
    return char


def _code_point(match: re.Match[str]) -> str:
    """The character a ``u{hex}`` escape names; an invalid one stays as is (fail closed).

    The one code-point range check, for `ps_unescape` and `_names_pathspecs`
    (GUARD-HINT-AC03, review F20).
    """
    point = int(match.group(1), 16)
    if point > sys.maxunicode or 0xD800 <= point <= 0xDFFF:
        return match.group(0)
    return chr(point)


def ps_unescape(command: str) -> str:
    """A PowerShell command with its backtick escapes read as PowerShell reads them.

    Outside single quotes a backtick before a line break joins the lines, one
    before `0abfnrtv` makes that control character, ``u{hex}`` makes that
    character (PowerShell 7), and one before any other character leaves just
    that character, so ``.`env`` names `.env` (GUARD-WINDOWS review F8). An
    escaped quote stays a plain character (`_ps_literal`).
    Where the two versions differ, the reading that can name a file is kept:
    `e is a plain `e` (Windows PowerShell 5.1). Inside single quotes a
    backtick is literal.
    """
    out: list[str] = []
    quote = ""
    i = 0
    while i < len(command):
        char = command[i]
        if char == "`" and quote != "'":
            following = command[i + 1 : i + 2]
            if command[i + 1 : i + 3] == "\r\n":
                i += 3
                continue
            code = PS_CODE_POINT.match(command, i + 1)
            named = _code_point(code) if code else ""
            if code and named != code.group(0):
                out.append(_ps_literal(named, quote))
                i = code.end()
                continue
            plain = "" if following == "\n" else PS_ESCAPES.get(following, following)
            out.append(_ps_literal(plain, quote))
            i += 2
            continue
        if char in "'\"" and quote in ("", char):
            quote = "" if quote else char
        out.append(char)
        i += 1
    return "".join(out)


def powershell_command(command: str) -> str:
    """A PowerShell command as the POSIX split should read it (SECURITY-HARDEN-AC01).

    PowerShell escapes with a backtick, so a backslash is a Windows separator
    that the POSIX split would drop: each is read as `/`. Each backtick escape
    is read as PowerShell reads it (`ps_unescape`).
    """
    return ps_unescape(command.replace("\\", "/"))


def _ps_tool(words: list[str]) -> str:
    """The cmdlet or alias in lower case, past a module prefix (`Module/Set-Content`)."""
    return words[0].rsplit("/", 1)[-1].lower() if words else ""


def _ps_role(flag: str) -> str:
    """The role of a lower-case flag as PowerShell binds it ("" when unknown).

    A flag is a known name or alias, or a prefix of known names that all have
    the same role (`-Dest`, `-Pat`, `-NewN`); a prefix of names with different
    roles (`-P`) or of no name stays unknown.
    """
    if flag in PS_PARAMS:
        return PS_PARAMS[flag]
    roles = {role for name, role in PS_PARAMS.items() if name.startswith(flag)}
    return roles.pop() if len(roles) == 1 else ""


def _ps_args(
    args: list[str],
) -> tuple[list[str], list[str], dict[str, list[str]], list[str]]:
    """The plain arguments, the source values, the named values and the extra values.

    A flag takes `-Name value` or `-Name:value` and is resolved by `_ps_role`;
    the named values are keyed by role ("name", "destination"). Each value is
    split on `,`, as a PowerShell list. The value of an unknown `-Flag:value`
    (`-Confirm:$false`) is an extra value, never a plain argument;
    `-Exclude`-like values and the common parameters' values (`-ErrorAction
    Stop`) are skipped.
    """
    plain: list[str] = []
    sources: list[str] = []
    named: dict[str, list[str]] = {}
    extra: list[str] = []
    index = 0
    while index < len(args):
        word = args[index]
        flag, colon, value = word.partition(":")
        role = _ps_role(flag.lower()) if word.startswith("-") else ""
        if not word.startswith("-"):
            plain += _ps_list(word)
        elif role in ("source", "name", "destination", "skip"):
            if not colon:
                index += 1
                value = args[index] if index < len(args) else ""
            if role == "source":
                sources += _ps_list(value)
            elif role != "skip":
                named.setdefault(role, []).extend(_ps_list(value))
        elif colon and role != "switch":
            extra += _ps_list(value)
        index += 1
    return plain, sources, named, extra


def _ps_list(value: str) -> list[str]:
    """The non-empty items of a PowerShell comma list (`a.txt,b.txt`)."""
    return [part for part in value.split(",") if part]


def _ps_folder(words: list[str]) -> str:
    """The folder a PowerShell folder change goes to ("" for another command).

    An unknown `-Flag:value` value counts, failing closed, only when no other
    folder argument is given.
    """
    if _ps_tool(words) not in PS_FOLDERS:
        return ""
    plain, sources, _, extra = _ps_args(words[1:])
    return next(iter([*sources, *plain] or extra), "")


def _powershell_writes(words: list[str]) -> list[str]:
    """The files a non-PowerShell command in a PowerShell line writes by the Bash rules.

    The cmdlets and aliases `_powershell_targets` reads are skipped here, so
    the Bash `cp`/`mv` last-argument rule never meets a PowerShell flag.
    """
    return [] if _ps_tool(words) in PS_WORDS else _write_targets(words)


def _powershell_targets(words: list[str]) -> list[str]:
    """The files one PowerShell command writes by a cmdlet or alias (SECURITY-HARDEN-AC02).

    A copy or move writes its `-Destination` value, else, failing closed,
    every plain argument after the first source (every one when `-Path` is
    given), and `<target>/<name>` for each source, as Bash `cp` counts a
    folder target. A rename writes each plain argument after the source as a
    new name in the source's folder, and New-Item its `-Name` in each `-Path`;
    the other write words count every argument. Extra `-Flag:value` values
    always count as targets too, and as names in each folder.
    """
    tool = _ps_tool(words)
    plain, sources, named, extra = _ps_args(words[1:])
    if tool in PS_COPIES:
        targets = named.get("destination") or (plain if sources else plain[1:])
        froms = [*sources, *plain]
        _folder_work().spend(len(targets) * len(froms))  # before the join (final review)
        joined = [
            posixpath.join(t, posixpath.basename(f)) for t in targets for f in froms if f != t
        ]
        return [*targets, *joined, *extra]
    if tool not in PS_WRITES:
        return []
    files = [*sources, *plain]
    names = [*named.get("name", []), *extra]
    if tool in PS_RENAMES:
        names += files[1:]
        files = files[:1]
        folders = [posixpath.dirname(file) for file in files]
    else:
        folders = files
    _folder_work().spend(len(folders) * len(names))  # before the join (final review)
    joined = [posixpath.join(f, n) for f in folders for n in names]
    return [*files, *names, *joined]


def _powershell_changes(words: list[str]) -> list[str]:
    """The config arguments a PowerShell command changes (SECURITY-HARDEN-AC01/AC02).

    A move or rename counts every argument, as Bash `mv` does, and a remove as
    Bash `rm` does, `-Flag:value` values too.
    """
    tool = _ps_tool(words)
    args = [*words[1:], *(w.partition(":")[2] for w in words[1:] if w.startswith("-"))]
    as_bash = "mv" if tool in PS_MOVES | PS_RENAMES else "rm" if tool in PS_REMOVES else ""
    moved = _config_changes([as_bash, *args] if as_bash else words)
    return [*moved, *_powershell_targets(words)]


def _bash_folder(words: list[str]) -> str:
    """The folder a Bash `cd` or `pushd` goes to ("" for another command)."""
    return _cd_folder(words) if words[:1] in (["cd"], ["pushd"]) else ""


def _cd_folder(words: list[str]) -> str:
    """The folder a `cd` or `pushd` goes to, past `-P`, `-L` and `--` ("" when none)."""
    for index, word in enumerate(words[1:], 1):
        if word == "--":
            return words[index + 1] if index + 1 < len(words) else ""
        if not word.startswith("-") or word == "-":
            return word
    return ""


SECRETS_WORD = re.compile(r"secrets", re.IGNORECASE)
# Commands that change or remove a file named anywhere in their arguments.
CONFIG_CHANGERS = frozenset({"ln", "mv", "rm", "truncate", "dd", "chmod", "unlink", "shred"})
HOLDS = "\0"  # marks an argument that also counts when it is a folder above the config
GIT_RESTORES = frozenset({"checkout", "restore", "mv", "rm", "reset", "stash"})


def _config_changes(words: list[str]) -> list[str]:
    """Every argument of a command that may link, move, empty or restore the config.

    A link of any name to the config, a move of it and an emptied or restored
    config all change `[secrets]` (SECRET-LIST-AC06), so their arguments count
    as written, sources too.
    """
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    if not words:
        return []
    tool = words[0].rsplit("/", 1)[-1]
    args = [word.split("=", 1)[-1] for word in words[1:]]
    if tool in CONFIG_CHANGERS:
        return [HOLDS + arg for arg in args]
    if tool == "git" and any(word in GIT_RESTORES for word in words[1:]):
        # `git -C <dir> restore config.toml`: a path is taken from that folder too, each
        # `-C` from the one before it (one join, not one per folder: audit review F2).
        where = _git_folder(words[1:])[0]
        _folder_work().spend(len(args) * _path_steps(where))  # before the join (audit N-7)
        return [HOLDS + a for a in (*args, *(posixpath.join(where, a) for a in args if where))]
    return []


def _config_file(value: str, cwd: str) -> str | None:
    """Returns the path when it names a project's `.specone/config.toml` (SECRET-LIST-AC06)."""
    path = value.strip().strip("'\"").replace("\\", "/")
    full = posixpath.normpath(_full(path, cwd)).lower()
    if full == secrets.CONFIG_FILE or full.endswith("/" + secrets.CONFIG_FILE):
        return path
    return None


def setting_write(
    tool: str, tool_input: dict[str, Any], cwd: str = "", rules: SecretRules | None = None
) -> str | None:
    """Returns the config path when a call would change `[secrets]` (SECRET-LIST-AC06).

    `[secrets]` is the user's setting, so an agent can never allow itself a
    secret file. Refused: an Edit, MultiEdit or Write of a
    `.specone/config.toml` whose new text names `secrets`, or whose result
    would read a different `[secrets]` value (the edit is applied to the
    config text the hook read; however the TOML spells the key), or that
    the hook cannot read (another project's config is read the same safe
    way, review F15); and any Bash command that writes one.
    """
    rules = _rules(rules)
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None

        def config(value: str, where: str) -> str | None:
            # By name, a link of any name that resolves to the project config, or
            # its `.specone` folder or a folder above it (linked, moved, removed).
            holds = value.startswith(HOLDS)
            value = value.removeprefix(HOLDS)
            plain = value.strip("'\"")
            if _config_file(value, where) or _own_config(plain, where, rules):
                return value
            return value if holds and _holds_config(plain, where, rules) else None

        if tool == "PowerShell":
            return _bash_writes(
                powershell_command(command),
                cwd,
                config,
                (secrets.CONFIG_FILE,),
                _powershell_changes,
                targets=_powershell_writes,
                folder=_ps_folder,
            )
        return _bash_writes(command, cwd, config, (secrets.CONFIG_FILE,), _config_changes)
    if tool not in ("Edit", "Write", "MultiEdit"):
        return None
    value = tool_input.get("file_path")
    if not isinstance(value, str) or not value:
        return None
    # By name, or a link of any name that resolves to the project config.
    path = _config_file(value, cwd) or (value if _own_config(value, cwd, rules) else None)
    if path is None:
        return None
    read = rules
    if not read.text or not _own_config(path, cwd, read):
        read = _other_config(path, cwd)  # another project's config (review F15)
        if not read.text or not _own_config(path, cwd, read):
            return path  # a config the hook cannot read: its `[secrets]` is unknown
    after = _after_write(tool, tool_input, read.text)
    if after is None or SECRETS_WORD.search(after[1]):
        return path
    before = _secrets_value(read.text)
    changed = _secrets_value(after[0])
    return path if before is _BROKEN or changed != before else None


_BROKEN = object()


def _other_config(path: str, cwd: str) -> SecretRules:
    """The rules of the project whose config an Edit or Write names (review F15).

    Read as the hook reads its own: a regular file (no link) of at most
    1 MB that is valid TOML; otherwise the rules carry no text.
    """
    full = posixpath.normpath(_home(_full(path.replace("\\", "/"), cwd)))
    root = posixpath.dirname(posixpath.dirname(full))
    return secrets.load_rules(root) if _absolute(root) else secrets.BUILT_IN


def _secrets_value(text: str) -> object:
    """The parsed `secrets` value of a config text, or `_BROKEN` when it is not TOML."""
    try:
        return tomllib.loads(text).get("secrets")
    except (ValueError, RecursionError):
        return _BROKEN


def _holds_config(path: str, cwd: str, rules: SecretRules) -> bool:
    """Whether a path (or a glob) is the `.specone` folder of the config the hook read.

    Only with a config: a project without one has no `[secrets]` to change
    (SECRET-LIST-AC05). Folders above it, such as `.`, are not counted, so
    `git restore .` or `mv x .` stay allowed.
    """
    if not path or not rules.text:
        return False
    glob = any(char in path for char in GLOB_CHARS)
    real = _full(path, cwd) if glob else _realpath(_full(path, cwd))
    if real is None:
        return False
    target = posixpath.normpath(real)
    for root in rules.roots:
        folder = posixpath.normpath(_realpath(posixpath.join(root, ".specone")) or root)
        if folder == target or (glob and _dot_glob_match(folder, target)):
            return True
    return False


def _dot_glob_match(path: str, glob: str) -> bool:
    """Whether a glob reaches a path part by part, as bash does.

    A `*` never matches a leading `.`: `rm -rf ./*` leaves `.specone`
    (final audit, third round).
    """
    names, parts = path.split("/"), glob.split("/")
    return len(names) == len(parts) and all(
        _glob_match(name, part) and (part.startswith(".") or not name.startswith("."))
        for name, part in zip(names, parts, strict=True)
    )


def _own_config(path: str, cwd: str, rules: SecretRules) -> bool:
    """Whether a path is the project config the hook read (links followed, no read)."""
    target = _realpath(_full(path, cwd))
    return target is not None and any(
        target == _realpath(posixpath.join(root, secrets.CONFIG_FILE)) for root in rules.roots
    )


def _after_write(tool: str, tool_input: dict[str, Any], text: str) -> tuple[str, str] | None:
    """The config text after an Edit, MultiEdit or Write, and all new text; None if unclear."""
    if tool == "Write":
        content = tool_input.get("content")
        return (content, content) if isinstance(content, str) else None
    raw = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    if not isinstance(raw, list):
        return None
    added: list[str] = []
    for edit in raw:
        if not isinstance(edit, dict):
            return None
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str):
            return None
        added.append(new)
        if old and old not in text:
            return None  # the tool may match more loosely than this check: refuse
        if old:
            text = text.replace(old, new, -1 if edit.get("replace_all") is True else 1)
        else:
            text = new + text
    return text, "\n".join(added)


def proof_file_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """Returns the proof file a tool call writes, or None (HUMAN-ONLY-AC06)."""
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None
        # A long command is read by name only (F7): the launcher folder and hook file
        # names count however a `cd` reached them.
        names = (*WRITE_GUARDED, *SELF_FILES, ".specone/bin", "specone.json")
        icase = tool_input.get(ICASE_KEY) is True  # GUARD-HINT-AC03 (review F3)
        if tool == "PowerShell":  # review F11: the same restore, patch and move forms
            plain = powershell_command(command)
            found = _bash_writes(
                plain,
                cwd,
                names=names,
                more=lambda words: [*_powershell_targets(words), *_self_targets(words)],
                targets=_powershell_writes,
                folder=_ps_folder,
                icase=icase,
            )
            found = found or _patch_write(plain, cwd)
            if found is None and len(command) <= MAX_COMMAND:
                found = _dotnet_writes(command.replace("\\", "/"), cwd)  # GUARD-SHELL-AC03
            return found
        # GUARD-SELF-AC01, AC03: `chmod`, move sources, git restores and readable patches.
        found = _bash_writes(command, cwd, names=names, more=_self_targets, icase=icase)
        return found or _patch_write(command, cwd)
    if tool not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return None
    for key in PATH_KEYS[tool]:
        value = tool_input.get(key)
        if isinstance(value, str):
            found = _proof_file(value, cwd)
            if found:
                return found
    return None


# GUARD-SELF-AC02: hook files that also hold the user's own settings.
SHARED_HOOK_FILES = (("codex", "hooks.json"), ("gemini", "settings.json"))
GUARD_COMMAND = "guard --host"
SHARED_HOOK_NAMES = (".codex/hooks.json", ".gemini/settings.json")


def _shared_hook_file(value: str, cwd: str) -> str | None:
    """The full path when a value names `.codex/hooks.json` or `.gemini/settings.json`."""
    path = value.strip().strip("'\"").replace("\\", "/")
    if not path:
        return None
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    names = [full]
    real = _realpath(_home(full))
    if real and real != full:
        names.append(real.replace("\\", "/"))
    for name in names:
        folder, base = name.lower().split("/")[-2:] if "/" in name else ("", name.lower())
        if (folder.lstrip("."), base) in SHARED_HOOK_FILES and folder.startswith("."):
            return full
    return None


MAX_HOOK_FILE = 8 * 1024 * 1024  # a larger file with the hook text counts as holding it (F10)


def _specone_events(data: object, path: str) -> dict[str, Any]:
    """The hook events whose list holds the specone guard hook, with that list.

    Uses init's own test for the specone hook entry (review F2).
    """
    from specone.init import _has_guard_hook

    tool = "codex" if path.lower().endswith("hooks.json") else "gemini"
    hooks = data.get("hooks") if isinstance(data, dict) else None
    if not isinstance(hooks, dict):
        return {}
    return {
        event: entries
        for event, entries in hooks.items()
        if isinstance(entries, list) and _has_guard_hook(tool, entries)
    }


def _hook_events(path: str) -> tuple[str | None, dict[str, Any] | None]:
    """A shared hook file's text and its specone hook events.

    No file, or a file without the hook, gives no events (`{}`). Events are
    None when the file holds the hook text but cannot be read or parsed, or is
    over `MAX_HOOK_FILE`: the guard then fails closed (review F10).
    """
    try:
        if not os.path.isfile(path):
            return None, {}
        if os.path.getsize(path) > MAX_HOOK_FILE:
            return None, None if _has_hook_text(path) else {}
        with open(path, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8")
    except OSError:  # its text is unknown: only a file whose text holds the hook counts
        return None, {}
    except UnicodeError:  # counts only when its text holds the hook (GUARD-SELF-AC02)
        held = GUARD_COMMAND.encode() in raw and b"specone" in raw
        return None, None if held else {}
    try:
        return text, _specone_events(json.loads(text), path)
    except (ValueError, RecursionError):
        held = GUARD_COMMAND in text and "specone" in text
        return text, None if held else {}


def _has_hook_text(path: str) -> bool:
    """Whether a file holds the guard command text, read in parts (unreadable: False)."""
    word = GUARD_COMMAND.encode()
    tail = b""
    try:
        with open(path, "rb") as handle:
            while part := handle.read(1024 * 1024):
                if word in tail + part:
                    return True
                tail = part[-len(word) :]
    except OSError:  # its text is unknown
        return False
    return False


def _kept_hook_event(before: list[Any], after: object, tool: str) -> bool:
    """Whether a specone hook event list keeps its specone entries and gains or changes none.

    Removing the user's own entries is allowed (GUARD-SELF-AC02).
    """
    from specone.init import _has_guard_hook

    if not isinstance(after, list):
        return False
    ours = [entry for entry in before if _has_guard_hook(tool, [entry])]
    return all(entry in after for entry in ours) and all(entry in before for entry in after)


def _holds_hook(path: str) -> bool:
    """Whether a shared hook file holds the specone guard hook (or may: F10)."""
    known = _folder_work().hooks  # a large file is read once per hook call
    if path not in known:
        events = _hook_events(path)[1]
        known[path] = events is None or bool(events)
    return known[path]


def hook_file_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """Returns the shared hook file a call would change the specone hook in (GUARD-SELF-AC02).

    Only a file that holds the specone hook is checked. Refused: an Edit or
    MultiEdit whose old text holds `guard --host`; an Edit, MultiEdit or Write
    after which a hook event that holds the specone hook lost a specone entry or
    gained or changed any entry (removing the user's own entries is allowed; the
    edit is applied to the file's text; an edit that cannot be applied, or a
    result that is not JSON, counts as a change); any change to a file that
    holds the hook but cannot be read or parsed; a result over `MAX_HOOK_FILE`
    UTF-8 bytes, or one that keeps the hook entry without the plain texts
    `guard --host` and `specone` (review F18); and any shell or PowerShell
    write to the file, whose result the guard cannot see.
    """
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None

        def shared(value: str, where: str) -> str | None:
            if value.startswith(CHMOD):  # AC01's `chmod` rule is for the AC01 files only
                return None
            if value[:1] in (REMOVED, NAMED):  # a folder that holds the file (F21)
                return _shared_folder(value, where)
            plain = value.lstrip(SELF_ONLY + RESTORED)
            found = _shared_hook_file(plain, where)
            return found if found and _holds_hook(found) else None

        if tool == "PowerShell":
            return _bash_writes(
                powershell_command(command),
                cwd,
                shared,
                SHARED_HOOK_NAMES,
                lambda words: [
                    *_powershell_targets(words),
                    *_self_targets(words),
                    *_folder_targets(words),
                ],
                targets=_powershell_writes,
                folder=_ps_folder,
            )
        more = lambda words: [*_self_targets(words), *_folder_targets(words)]  # noqa: E731
        return _bash_writes(command, cwd, shared, SHARED_HOOK_NAMES, more)
    if tool not in ("Edit", "Write", "MultiEdit"):
        return None
    value = tool_input.get("file_path")
    full = _shared_hook_file(value, cwd) if isinstance(value, str) else None
    if full is None:
        return None
    text, before = _hook_events(full)
    if before is None or text is None:
        return full if before is None else None
    if not before:
        return None
    edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    for edit in edits if isinstance(edits, list) else []:
        old = edit.get("old_string") if isinstance(edit, dict) else None
        if isinstance(old, str) and GUARD_COMMAND in old:
            return full
    after = _after_write(tool, tool_input, text)
    result = after[0] if after else ""
    # F18: a result too large to read, or one that hides the hook text, would
    # make the next change look like a change to a file without the hook.
    if len(result.encode("utf-8", "surrogatepass")) > MAX_HOOK_FILE:
        return full
    try:
        data = json.loads(result) if after else None
    except (ValueError, RecursionError):
        return full
    hooks = data.get("hooks") if isinstance(data, dict) else None
    host = "codex" if full.lower().endswith("hooks.json") else "gemini"
    if not isinstance(hooks, dict) or not all(
        _kept_hook_event(entries, hooks.get(event), host) for event, entries in before.items()
    ):
        return full
    if GUARD_COMMAND not in result or "specone" not in result:  # JSON escapes (F18)
        return full
    return None


def deny(reason: str) -> dict[str, Any]:
    """A PreToolUse `deny` decision with a reason."""
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def human_only_reason(name: str, command: str, host: str | None = None, cwd: str = "") -> str:
    """The refusal reason for a human-only command (HUMAN-ONLY-AC01).

    With a `host` (OWNER-INPUT-AC06) the owner command is the launcher form
    the owner types in that tool, never a slash command.
    """
    if name == VARIABLE_CLI:  # GUARD-GAPS-TWO-AC05
        return (
            "specone: this call keeps the specone CLI in a shell variable and runs it "
            "(GUARD-GAPS-TWO-AC05); write the specone CLI path in full; the guard cannot "
            "read a shell variable."
        )
    if name.startswith("state"):  # `state merge`, also from a line that cannot be split
        return (
            f"specone: `{MERGE_DRIVER}` is git's merge driver for state.json; git runs it "
            "during a merge, an agent never does (HUMAN-ONLY-AC01, STATE-MERGE). Run "
            "`git merge` and let git call it."
        )
    shown = command.strip()
    shown = shown if len(shown) <= 500 else shown[:500] + " ..."
    if name == "waive" and RAW_AUDIT_WAIVE.search(command):
        name = "audit waive"  # WAIVER-HUMAN-AC04: an unsplit line names the advisory form
    head = (
        f"specone: `{name}` is a human-only command (approve, findings waive, audit waive, "
        "owner, upgrade, --force, approving a pull request with gh); an agent never runs it."
    )
    if name == "upgrade":  # UPGRADE-CMD-AC05: no slash command
        form = _host_ask(host or BANG_HOSTS[0], _owner_commands(name, command, cwd))
        return f"{head} Show the owner the command on the `Next:` line. {form}"
    sub = OWNER_SUB.search(command) if name == "owner" else None
    if sub:  # OWNER-COMMANDS-AC04: `owner <x>` names only its own slash command
        name = sub.group(1) if sub.group(1) == "approve" else f"findings {sub.group(1)}"
    if host is not None and name not in ("--force", GH_REVIEW, GH_API):  # OWNER-INPUT-AC06
        return f"{head} {_host_ask(host, _owner_commands(name, command, cwd))}"
    typed = command.strip()
    if (
        host in BANG_HOSTS
        and name in ("--force", GH_REVIEW, GH_API)
        and len(typed) <= MAX_SHOWN
        and not any(char in typed for char in BANG_BREAKS)
        and not any(sub in typed for sub in ("$(", "<(", ">("))
    ):  # MINOR-CLEANUP-AC09, GUARD-HINT-AC02: the `!` form only for one simple command
        return f"{head} {_host_ask(str(host), [typed])}"
    if name in SLASH_COMMANDS:  # OWNER-COMMANDS-AC04: the owner types the slash command
        return f"{head} Ask the owner to type {SLASH_COMMANDS[name]}, then check the result."
    if name in ("--force", GH_REVIEW, GH_API):
        return (
            f"{head} Ask the owner to run it themselves in a terminal: `{shown}`, "
            "then check the result."
        )
    return f"{head} Ask the owner to type {ALL_SLASH}, then check the result."


# OWNER-INPUT-AC06: the hosts `guard --host` reads, and the ones whose prompt runs
# a line starting with `!` as a shell command (checked in their docs 2026-12-27).
HOSTS = ("codex", "copilot", "gemini")
BANG_HOSTS = ("codex", "copilot")
# GUARD-HINT-AC02: characters that chain or substitute commands; a typed line
# holding one gets the terminal form, not the `!` form.
BANG_BREAKS = ";&|`\n\r"
OWNER_CLI = ".specone/bin/specone"
# The words that start each owner command, and the CLI words the owner types.
OWNER_WORDS = {
    "approve": (("approve",), ("owner", "approve")),
    "findings waive": (("findings", "waive"), ("owner", "waive")),
    "findings accept": (("findings", "accept"), ("owner", "accept")),
    "audit waive": (("audit", "waive"),),
    "upgrade": (("upgrade",),),
}
OWNER_TYPED = {
    "approve": ("approve",),
    "findings waive": ("findings", "waive"),
    "findings accept": ("findings", "waive"),  # WAIVE-ONE-AC07: the waive command
    "audit waive": ("audit", "waive"),
    "upgrade": ("upgrade",),
}
MAX_SHOWN = 500


def _owner_name(name: str, command: str) -> str | None:
    """The owner command (`approve`, `findings waive`, `audit waive`) a refusal names."""
    if name == "waive":  # an unsplit line; `owner <x>` is mapped by the caller
        return "audit waive" if RAW_AUDIT_WAIVE.search(command) else "findings waive"
    if name == "accept":
        return "findings accept"
    return name if name in OWNER_WORDS else None


def _owner_args(owner: str, command: str) -> list[str]:
    """The words after the owner command in the refused call, or [] when unreadable."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()")
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        return []
    for start in range(len(words)):
        for lead in OWNER_WORDS[owner]:
            if tuple(words[start : start + len(lead)]) != lead:
                continue
            if not any("specone" in word.lower() for word in words[:start]):
                continue
            rest = words[start + len(lead) :]
            return list(itertools.takewhile(lambda w: w.strip(";&|<>()"), rest))
    return []


def _owner_commands(name: str, command: str, cwd: str) -> list[str]:
    """The launcher commands the owner types for a refused call (OWNER-INPUT-AC06)."""
    launcher = "specone" if name == "upgrade" else OWNER_CLI
    # The hook process can run elsewhere. Use the host session's working
    # directory, and keep a lookup failure from suppressing the refusal.
    if cwd and os.path.isabs(cwd):
        try:
            root = secrets.find_project(cwd)
            if root and (root / OWNER_CLI).is_file():
                depth = len(Path(os.path.abspath(cwd)).relative_to(root).parts)
                launcher = "../" * depth + OWNER_CLI
        except (OSError, ValueError):
            pass
    owner = _owner_name(name, command)
    if owner is None:
        return [f"{launcher} approve", f"{launcher} findings waive"]
    shown = shlex.join([launcher, *OWNER_TYPED[owner], *_owner_args(owner, command)])
    return [shown if len(shown) <= MAX_SHOWN else shown[:MAX_SHOWN] + " ..."]


def _host_ask(host: str, commands: list[str]) -> str:
    """Asks the owner to type the commands in `host`: `! ...` only where verified."""
    terminal = " or ".join(f"`{cmd}`" for cmd in commands)
    if host in BANG_HOSTS:
        typed = " or ".join(f"`! {cmd}`" for cmd in commands)
        return (
            f"Ask the owner to type {typed} in the prompt (in a terminal: {terminal}), "
            "then check the result."
        )
    return f"Ask the owner to run {terminal} in a terminal, then check the result."


def proof_file_reason(path: str) -> str:
    """The refusal reason for a write to a proof file (HUMAN-ONLY-AC06)."""
    plain = posixpath.normpath(path.replace("\\", "/"))
    if plain.lower().endswith(SHARED_HOOK_NAMES):  # a patch of it (GUARD-CLOSE-AC04)
        return hook_file_reason(path)
    if _self_parts(plain) or plain.lower() in (".specone/bin", "specone.json"):  # GUARD-SELF-AC01
        return (
            f"specone: {path} is part of the specone guard (its launcher, a file in "
            "`.specone/bin/` the launcher could load, or its hook file); only `specone init` "
            "writes this file, so an agent never writes, moves or removes it. If it must "
            "change, the owner may run `specone init` to rewrite it."
        )
    if posixpath.basename(path.replace("\\", "/")).lower() == WAIVER_STORE:  # WAIVER-STORE-AC05
        return (
            f"specone: {path} holds the stored audit waivers; only the specone CLI writes "
            "this file (`specone audit waive`, which the owner stores with "
            f"`{ADVISORY_USAGE}`) and the owner edits it by hand. An agent never writes it."
        )
    return (
        f"specone: {path} holds the approval or the findings and is written only by the "
        "specone CLI; an agent never edits it by hand. Use the specone command that "
        "records the change, or ask the owner."
    )


def hook_file_reason(path: str) -> str:
    """The refusal reason for a change to a shared hook file's specone hook (GUARD-SELF-AC02)."""
    return (
        f"specone: {path} holds the specone guard hook; an agent never removes or changes "
        "it, nor the other entries of its hook event, and never writes this file from a "
        "shell. Other settings in it may be edited with Edit or Write. The owner may run "
        "`specone init` to add the hook again."
    )


def setting_reason(path: str) -> str:
    """The refusal reason for an agent write to `[secrets]` (SECRET-LIST-AC06)."""
    return (
        f"specone: {path} holds `[secrets]`, the user's secret file setting; an agent "
        "never changes it, so it can never allow itself a secret file. Ask the user to "
        "change `[secrets]` themselves."
    )


def decision(name: str) -> dict[str, Any]:
    """The PreToolUse `deny` output for a secret file."""
    reason = (
        f"specone blocks secret files: {name} matches the secret list (.env, keys, "
        "credentials). It is never read or changed by an agent; ask the user to "
        "handle it themselves, or do it yourself without the agent."
    )
    return deny(reason)


# GUARD-SHELL: commands run through a shell string, `eval`, a pipe or a
# here-string into a shell, and PowerShell string code.
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
SHELL_VALUE_FLAGS = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
MAX_INNER = 32  # inner command strings one call may hand on, in all
STDIN_NAMES = ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0")
PS_RUNNERS = re.compile(
    r"(?i)(?<![\w-])(?:iex|invoke-expression)(?![\w-])"
    r"|(?<![\w&])&(?![&>])"
    r"|(?<![\w-])(?:powershell|pwsh)(?:\.exe)?\s+"
    # an option that ends in another runner is that one's start, so this stays linear
    r"(?:-(?!\S*(?<![\w-])(?:powershell|pwsh)(?:\.exe)?\s)\S+\s+)*?-(?:command|c)(?![\w-])"
)
PS_PIECE = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"`]|`.)*\"|[+()]|[^'\"+()]+", re.DOTALL)
PS_END = re.compile(r"[;|\n]")


def _shell_options(words: list[str], index: int) -> tuple[bool, bool, int]:
    """Whether a shell's options hold `-c` and `-s`, and the index of its first operand.

    A short group holding `o` or `O` takes the next word as its value
    (`-eo pipefail`, review F12).
    """
    has_c = has_s = False
    while index < len(words):
        word = words[index]
        if word == "--":
            return has_c, has_s, index + 1
        if word in SHELL_VALUE_FLAGS:
            index += 2
            continue
        if word.startswith("--"):
            index += 1
            continue
        if word[:1] in "-+" and len(word) > 1:
            has_c = has_c or (word[0] == "-" and "c" in word[1:])
            has_s = has_s or (word[0] == "-" and "s" in word[1:])
            index += 2 if ("o" in word[1:] or "O" in word[1:]) else 1
            continue
        break
    return has_c, has_s, index


def _shell_string(words: list[str]) -> tuple[str | None, bool]:
    """A simple command's shell `-c` string or `eval` words, and whether it is a bare shell.

    A bare shell (`bash`, `sh -s`) reads its commands from stdin.
    """
    index = _command_index(words)
    name = None if index is None else words[index].replace("\\", "/").rsplit("/", 1)[-1]
    if name == "eval" and index is not None:
        return (" ".join(words[index + 1 :]) or None), False
    if index is None or name not in SHELLS:
        index = _shell_after_option(words)  # spec sync: `env -i bash -c ...`
        if index is None:
            return None, False
    has_c, has_s, operand = _shell_options(words, index + 1)
    if has_c:
        return (words[operand] if operand < len(words) else None), False
    # review F13: `-s`, `-` and /dev/stdin read stdin too; AC02: a first operand
    # with `$` or a backtick may be empty, so it counts too (strict on purpose)
    stdin = operand >= len(words) or words[operand] in STDIN_NAMES
    stdin = stdin or any(mark in words[operand] for mark in "$`")
    return None, has_s or stdin


def _shell_after_option(words: list[str]) -> int | None:
    """The index of a shell word right after an option behind a wrapper, else None.

    `_command_index` reads that word as the option's value; as a shell it is
    read too, failing closed (GUARD-SHELL-AC01), as in `sudo foo -x bash`.
    """
    wrapped = after_option = False
    for index, word in enumerate(words):
        name = word.replace("\\", "/").rsplit("/", 1)[-1]
        if name in VARIABLE_WRAPPERS:
            wrapped, after_option = True, False
        elif word.startswith("-") and wrapped:
            after_option = True
        elif after_option and name in SHELLS:
            return index
        else:
            after_option = False
    return None


ECHO_FLAG = re.compile(r"-[neE]+")


def _echo_text(words: list[str]) -> str | None:
    """The literal text an `echo` or `printf` writes, or None when the guard cannot see it."""
    index = _command_index(words)
    if index is None:
        return None
    name, rest = words[index].rsplit("/", 1)[-1], words[index + 1 :]  # spec sync: /bin/echo
    if name == "echo":
        # bash's echo reads options (`-n`, `-e`, `-E`) only before the first operand
        count = next((n for n, word in enumerate(rest) if not ECHO_FLAG.fullmatch(word)), len(rest))
        if any("e" in flag for flag in rest[:count]):
            return None
        return " ".join(rest[count:])
    if name == "printf" and rest and "%" not in rest[0] and "\\" not in rest[0]:
        return rest[0]
    return None


def _here_strings(part: str) -> list[str]:
    """The words given to `<<<` in one part."""
    try:
        tokens = shlex.split(OPERATOR.sub(lambda m: f" {m.group(0)} ", part), posix=True)
    except ValueError:
        return []
    return [after for word, after in itertools.pairwise(tokens) if word == "<<<"]


GROUP_WORD_START = ("", " ", "\t", ";", "(", "&", "|")


def _group_depth(part: str) -> int:
    """How many `{` groups and `(` subshells a part opens, less those it closes.

    Quotes, backslash pairs and a `#` comment are skipped (review F28).
    """
    depth = 0
    quote = ""
    index = 0
    while index < len(part):
        char = part[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "#" and part[index - 1 : index] in GROUP_WORD_START:
            break
        elif char in "()":
            depth += 1 if char == "(" else -1
        elif char in "{}" and part[index - 1 : index] in GROUP_WORD_START:  # a `{` word
            ends = part[index + 1 : index + 2] in ("", " ", "\t", ";", ")")
            depth += (1 if char == "{" else -1) if ends else 0
        index += 1
    return depth


def _bash_inner(command: str) -> list[str]:
    """The literal command text a Bash call hands to a shell (GUARD-SHELL-AC01, AC02)."""
    found: list[str] = []
    piped: str | None = None
    group: str | None = None  # review F24: echo text piped into a `{ ...; }` or `( ... )`
    depth = 0
    seps: list[str] = []
    parts = _parts(_ansi_c(command), seps)
    joins = ""  # the separators since the last part with words
    for number, part in enumerate(parts):
        if number:
            joins += seps[number - 1]
        if not part.strip():
            continue
        segments = _segments(part) or []
        first = segments[0][0] if segments else []
        text, bare = _shell_string(first) if first else (None, False)
        if text:
            found.append(text)
        pipe = joins.rstrip("\n")  # bash carries a pipe over a line break (review F13)
        fed = piped if piped and pipe in ("|", "|&") else None  # review F5: not `;` or `||`
        if fed and part.lstrip()[:1] in ("{", "("):
            group, depth = fed, 0
        if bare:
            found.extend(_here_strings(part))
            if fed or group:
                found.append(fed or group or "")
                group = None  # read once
        if group is not None:
            depth += _group_depth(part)
            group = group if depth > 0 else None
        for words, _writes in segments[1:]:
            more = _shell_string(words)[0]
            if more:
                found.append(more)
        piped = _echo_text(first) if first else None
        joins = ""
    found.extend(_shell_heredocs(command))
    return found


def _redirect_mark(char: str, before: str, after: str) -> bool:
    """Whether a `&` or `|` is part of a redirect: `2>&1`, `&>`, `<&0`, `>|`."""
    if char == "&":
        return before in ("<", ">") or after == ">"
    return char == "|" and before == ">"


def _segment_breaks(command: str, bodies: dict[int, int]) -> list[int]:
    """Where each simple command starts, in one pass (review F19, F20).

    A `;`, `|`, `&`, `(` or line break outside quotes starts one; the `&` of
    `2>&1`, `&>` and `<&` and the `|` of `>|` are redirects, and heredoc
    bodies (start to end in `bodies`) are skipped.
    """
    breaks: list[int] = []
    quote = ""
    index = 0
    while index < len(command):
        if not quote and index in bodies:
            index = max(bodies[index], index + 1)
            continue
        char = command[index]
        before, after = command[index - 1 : index], command[index + 1 : index + 2]
        if quote:
            if char == "\\" and quote == '"':
                index += 2
                continue
            if quote == '"' and command[index : index + 2] == "$(":
                breaks.append(index + 2)  # `"$(cat <<EOF ...)"`: a command inside the quotes
                index += 2
                continue
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "\\":
            index += 2
            continue
        elif char in ";&|(\n" and not _redirect_mark(char, before, after):
            breaks.append(index + 1)
        index += 1
    return breaks


def _shell_heredocs(command: str) -> list[str]:
    """The heredoc bodies given to a shell that reads stdin (GUARD-SHELL-AC02, review F21).

    A heredoc counts when any simple command on its command line, before its
    `<<`, is such a shell, also one inside `$(...)`, `{ ...; }` or `( ... )`,
    or cannot be split. Each simple command is read once (review F10).
    """
    if "<<" not in command:
        return []
    bodies: list[str] = []
    heredocs = _heredoc_scan(command)[2]
    starts = [0, *_segment_breaks(command, {h[2]: h[3] for h in heredocs})]
    read = 0  # the next simple command to read
    shell = False  # whether the command line so far holds such a shell
    for start, _eol, body_start, body_end, _exact in heredocs:
        while read < len(starts) and starts[read] <= start:
            segment = starts[read]
            if segment == 0 or command[segment - 1] == "\n":
                shell = False  # a new command line
            if not shell:
                # a break comes after its `;`, `|`, `&`, `(` or line break: leave it out
                end = starts[read + 1] - 1 if read + 1 < len(starts) else len(command)
                cut = command.find("<<", segment, end)
                # review F19: redirects (`2>&1`, `&>`, `>|`) are not words of the command
                head = command[segment:end] if cut < 0 else command[segment:cut] + " <<_"
                # review F22, F23: backslash line breaks joined; `<<` kept so `0<<` drops the fd
                head = CLOBBER.sub(">", head.replace("\\\n", ""))
                split = _segments(head)
                if split is None and command.startswith("$(", end - 1):
                    # `git commit -m "$(cat <<EOF`: the quote the `$(` opened in is closed
                    split = _segments(head + '"')
                # review F20: a command it cannot split fails closed
                shell = split is None or any(_shell_string(words)[1] for words, _ in split)
            read += 1
        if shell:
            bodies.append(command[body_start:body_end])
    return bodies


def _ps_join(text: str) -> str:
    """PowerShell literal string pieces joined, with `+` and parentheses gone (AC03)."""
    out: list[str] = []
    for piece in PS_PIECE.findall(text.translate(PS_CURLY_QUOTES)):  # review F37
        if piece[:1] == "'":
            out.append(piece[1:-1].replace("''", "'"))
        elif piece[:1] == '"':
            out.append(ps_unescape(piece[1:-1]))
        elif piece in "()":
            out.append(" ")
        elif piece != "+":
            out.append(piece)
    return "".join(out)


def _ps_statement_end(command: str, start: int) -> int:
    """Where the statement that starts at `start` ends: `;`, `|` or a line break outside quotes."""
    quote = ""
    index = start
    while index < len(command):
        char = command[index].translate(PS_CURLY_QUOTES)  # review F42
        if quote:
            if char == "`" and quote == '"':
                index += 1
            elif char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif PS_END.match(char):
            return index
        index += 1
    return index


PS_WORD_BREAKS = " \t\r\n;(){},|&"


def _ps_comment_start(command: str, index: int) -> bool:
    """Whether a `#` at `index` starts a comment: at a word break.

    A `#` right after `=` is read as code (GUARD-HINT-AC01): `--opt=#x` is one
    word, and in `$x =# y` or `$x=# y` the text after it is code.
    """
    return command[index - 1 : index] in ("", *PS_WORD_BREAKS)


def _ps_unclear_hash(command: str) -> int:
    """The index of the first `#` right after a character that is not a word break, else -1.

    GUARD-HINT-AC05 (round 7, review F16, F18): PowerShell may start a comment
    there (`$x = 1 +# '`) while the guard reads on. Every such `#` counts, also
    the `#` of `<#` and `#>` and one inside a string or comment: no block tracking
    (fail closed).
    """
    return next(
        (i for i, char in enumerate(command) if char == "#" and not _ps_comment_start(command, i)),
        -1,
    )


def _ps_skip(command: str, index: int) -> int:
    """The end of a here-string or comment that starts at `index` in code, else `index`."""
    if command.startswith(("@'\n", "@'\r\n"), index):
        end = command.find("\n'@", index + 2)
        return len(command) if end < 0 else end + 3
    if command.startswith("<#", index):
        end = command.find("#>", index + 2)
        return len(command) if end < 0 else end + 2
    # review F40, F41
    if command[index] == "#" and _ps_comment_start(command, index):
        end = command.find("\n", index)
        return len(command) if end < 0 else end
    return index


PS_CURLY_QUOTES = str.maketrans("\u2018\u2019\u201a\u201b\u201c\u201d\u201e", "''''\"\"\"")


def _ps_quoted(command: str) -> list[bool]:
    """For each character, whether it is text inside a PowerShell quoted string, in one pass.

    A backtick escapes the next character outside single quotes (review F34),
    and a `$(...)` inside double quotes is code again (review F32). Here-strings,
    comments and curly quotes are known (review F35).
    """
    command = command.translate(PS_CURLY_QUOTES)  # review F35: curly quotes are quotes
    inside: list[bool] = []
    stack = [
        "c"
    ]  # c: code, s: '...', d: "...", h: @"..."@, p: `$(...)` (code) inside "..." or @"..."@
    depth = [0]  # open parentheses in each code level
    index = 0
    while index < len(command):
        char, top = command[index], stack[-1]
        text = top in "sdh"
        if char == "`" and top != "s":
            inside += [text, text][: len(command) - index]
            index += 2
            continue
        if top == "s":
            if char == "'":
                stack.pop()
        elif top in "dh":
            if top == "h" and command.startswith('\n"@', index):  # review F39
                inside += [True] * 3
                stack.pop()
                index += 3
                continue
            if top == "d" and char == '"':
                stack.pop()
            elif command.startswith("$(", index):
                inside += [True, False]
                stack.append("p")
                depth.append(0)
                index += 2
                continue
        elif command.startswith(('@"\n', '@"\r\n'), index):  # review F39
            stack.append("h")
            inside += [True, True]
            index += 2
            continue
        elif (end := _ps_skip(command, index)) > index:  # here-string, comment
            inside += [True] * (end - index)
            index = end
            continue
        elif char in "'\"":
            stack.append("s" if char == "'" else "d")
            text = True
        elif char == "(":
            depth[-1] += 1
        elif char == ")":
            if depth[-1]:
                depth[-1] -= 1
            elif top == "p":
                stack.pop()
                depth.pop()
                text = True
        inside.append(text)
        index += 1
    return inside


def _powershell_inner(command: str) -> list[str]:
    """The joined literal code `iex`, `&` and `powershell -Command` get (GUARD-SHELL-AC03)."""
    found: list[str] = []
    quoted = _ps_quoted(command)
    # GUARD-HINT-AC01, AC05, fail closed: a runner after an unclear `#` (`=#`, `+#`,
    # `'a'#`) is code, since PowerShell may read that `#` as a comment start.
    unclear = _ps_unclear_hash(command)
    for match in PS_RUNNERS.finditer(command):
        if quoted[match.start()] and not 0 <= unclear < match.start():
            continue  # spec sync: `&` or `iex` inside a quoted string is text
        rest = command[match.end() : _ps_statement_end(command, match.end())]
        joined = _ps_join(rest).strip()
        if joined:
            found.append(joined)
    return found


def inner_commands(tool: str, command: str) -> list[tuple[str, str]]:
    """The literal command strings a call hands on, each with the tool it is checked as.

    A PowerShell call's string code is checked as PowerShell (AC03); a shell
    string, `eval` words or text piped into a shell is checked as Bash, also
    in a PowerShell call (AC01, spec sync).
    """
    if len(command) > MAX_COMMAND:
        return []
    if tool == "PowerShell":
        found = [("PowerShell", text) for text in _powershell_inner(command)]
        return found + [("Bash", text) for text in _bash_inner(powershell_command(command))]
    return [("Bash", text) for text in _bash_inner(command)]


DOLLAR_QUOTE = re.compile(r"\$(?=['\"])")


def _decoded(text: str) -> str:
    """The text once ANSI-C escapes, `$` before a quote and quotes are gone (review F13)."""
    return RAW_QUOTES.sub("", DOLLAR_QUOTE.sub("", _ansi_c(text)))  # review F14: `spec$'o'ne`


def _names_specone(text: str) -> bool:
    """Whether text names specone once quotes and backslashes are gone (review F14)."""
    return "specone" in _decoded(text).lower()


PS_CODE_ESCAPE = re.compile("`" + PS_CODE_POINT.pattern)


def _names_pathspecs(text: str) -> bool:
    r"""Whether text names `PATHSPECS` as is or once decoded (GUARD-HINT-AC03, review F3).

    Round 7 (review F17, F19), in every call: each `` `u{hex} `` becomes its
    character, then every backtick goes, then `_decoded` (`$'...'`, quotes).
    `_decoded(text)` with backticks kept is a form too, so bash `$'\c`'` still
    ends the `$'...'` text (review F22); extra forms only add matches.
    """
    decoded = _decoded(PS_CODE_ESCAPE.sub(_code_point, text).replace("`", ""))
    forms = (text, _decoded(text), decoded)
    return any(ICASE_NAME in form.upper() for form in forms)


DOTNET_WRITE = re.compile(
    r"(?i)\[\s*(?:system\.)?io\.file\s*\]\s*::\s*"
    r"(writealltext|writealllines|writeallbytes|appendalltext|appendalllines|delete|copy|move)"
    r"\s*\("
)


def _dotnet_writes(command: str, cwd: str) -> str | None:
    """The proof file a `[IO.File]::` write names (GUARD-SHELL-AC03).

    `Copy` and `Move` count only their second argument, the target.
    """
    for match in DOTNET_WRITE.finditer(command):
        end = _ps_statement_end(command, match.end())
        args = _ps_arguments(command[match.end() : end])
        index = 1 if match.group(1).lower() in ("copy", "move") else 0
        if index < len(args):
            found = _proof_file(_ps_join(args[index]).strip(), cwd)
            if found:
                return found
    return None


def _ps_arguments(text: str) -> list[str]:
    """A method call's arguments, split at commas outside quotes and inner parentheses.

    `text` starts after the opening parenthesis; the matching `)` ends it (review F16).
    """
    args: list[str] = []
    current: list[str] = []
    quote = ""
    depth = 0
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            if char == "`" and quote == '"' and index + 1 < len(text):
                current.append(text[index : index + 2])
                index += 2
                continue
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                break
            depth -= 1
        elif char == "," and depth == 0:
            args.append("".join(current))
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    args.append("".join(current))
    return args


TEXT_PROGRAMS = frozenset({"grep", "rg", "echo", "printf"})


def _http_approves_text(text: str) -> bool:
    """Whether text holds a pull request review target with the event APPROVE.

    Uses APPROVE-PR-AC06's own patterns on the text without quotes (review F2).
    """
    plain = RAW_QUOTES.sub("", text)
    return REVIEW_TARGET.search(plain) is not None and EVENT_APPROVE.search(plain) is not None


def _raw_http_approves(words: list[str]) -> bool:
    """Whether a program's words approve a pull request through raw HTTP (GUARD-SHELL-AC04)."""
    words = list(itertools.dropwhile(ASSIGNMENT.fullmatch, words))
    if not words:
        return False
    index = _command_index(words) or 0  # None: read as an option's value
    name = words[index].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name in TEXT_PROGRAMS or (
        name == "git" and _subcommand("git", words[index + 1 :]) in ("commit", "tag")
    ):
        return False
    return _http_approves_text(" ".join(words))


RAW_HTTP_TOOL = re.compile(r"curl|wget", re.IGNORECASE)
CURL_DATA = ("-d", "--data", "--data-ascii", "--data-binary", "--json")
CURL_SHORT_DATA = re.compile(r"-[A-Za-z]*?d(.*)", re.DOTALL)  # `-d@x`, `-sSd@x`, `-sd`
WGET_DATA = ("--post-file", "--body-file")


def _http_body_names(words: list[str]) -> list[str]:
    """The body files a curl or wget simple command names; `-` is standard input."""
    index = _command_index(words)
    if index is None:
        return []
    name = words[index].replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    rest = words[index + 1 :]
    found: list[str] = []
    for at, word in enumerate(rest):
        follows = rest[at + 1] if at + 1 < len(rest) else ""
        if name == "curl":
            short = None if word.startswith("--") else CURL_SHORT_DATA.fullmatch(word)
            value = follows if word in CURL_DATA else (short[1] or follows) if short else ""
            if value.startswith("@"):
                found.append(value[1:])
        elif name == "wget":
            key, eq, value = word.partition("=")
            if key in WGET_DATA:
                found.append(value if eq else follows)
    return [n for n in found if n]


SPACES = re.compile(r"\s+")
EDGE = 32  # longer than any EVENT_APPROVE match that crosses a piece boundary
BodyFacts = tuple[bool, bool, str]


def _body_facts(text: str, cache: dict[str, BodyFacts]) -> BodyFacts:
    """A body piece's review target, event APPROVE and edges, scanned once per text.

    The edges keep the piece's start and end (whitespace runs made one space),
    so an event split across two joined pieces is still found (review F2).
    """
    if text not in cache:
        plain = RAW_QUOTES.sub("", text)
        short = SPACES.sub(" ", plain)
        edge = short if len(short) <= 2 * EDGE else short[:EDGE] + "\0" + short[-EDGE:]
        found = (REVIEW_TARGET.search(plain) is not None, EVENT_APPROVE.search(plain) is not None)
        cache[text] = (*found, edge)
    return cache[text]


def _event_spans(facts: list[BodyFacts]) -> bool:
    """Whether the event APPROVE crosses a space that joins two body pieces."""
    joints: list[int] = []
    edges = ""
    for at, fact in enumerate(facts):
        if at:
            joints.append(len(edges))
            edges += " "
        edges += fact[2]
    return any(any(m.start() <= j < m.end() for j in joints) for m in EVENT_APPROVE.finditer(edges))


@dataclasses.dataclass
class BodyBudget:
    """Body file reads shared by every `_decide` of one hook call (end-review F3)."""

    left: int = MAX_PATCH  # bytes still to read, 1 MB in total
    texts: dict[str, str] = dataclasses.field(default_factory=dict)  # real path to text


BODY_MARK = re.compile(
    r"(?<![\w-])(?:-[A-Za-z]*d|--data|--data-ascii|--data-binary|--json)\s*@"
    r"|--post-file|--body-file"
)


def _http_body_approves(
    command: str, cwd: str, rules: SecretRules, budget: BodyBudget | None = None
) -> bool:
    """Whether a curl or wget body file approves a pull request (GUARD-GAPS-THREE-AC04).

    Each distinct body file inside the project, a regular file of at most
    1 MB, is read once, 1 MB in total per hook call; a secret file is never
    read and an unreadable one is let through. With a body file or `@-` and a
    review target, the event APPROVE anywhere in the raw call refuses it too.
    A call over MAX_COMMAND with a body file mark is refused unread, as the
    review target may be only in the body file (end-review F6).
    """
    if not RAW_HTTP_TOOL.search(command):
        return False
    if len(command) > MAX_COMMAND:  # one linear scan each, fail closed
        plain = RAW_QUOTES.sub("", command)
        return all(rx.search(plain) for rx in (RAW_HTTP_TOOL, BODY_MARK))
    programs: list[tuple[str, list[str]]] = []
    for part in _parts(command):
        for words, _ in _segments(part) or []:
            names = _http_body_names(words)
            if names:
                programs.append((" ".join(words), list(dict.fromkeys(names))))
    if not programs:
        return False
    budget = budget or BodyBudget()
    texts: dict[str, str] = {}  # body file name to its text ("" when not read)
    readable = bool(cwd) and _absolute(cwd)
    base = _project_base(cwd) if readable else ""
    target = False
    cache: dict[str, BodyFacts] = {}
    for words_text, names in programs:
        for name in names:
            if name in texts or name == "-":
                continue
            texts[name] = ""
            if not readable or secret_name(name, cwd, rules) is not None:
                continue
            real = _project_real(name, cwd)
            if real not in budget.texts:
                budget.texts[real] = ""
                read = None
                if secret_name(real, cwd, rules) is None:
                    read = _read_project_file(real, base, budget.left)
                if read:
                    budget.texts[real] = read[0]
                    budget.left -= read[1]
            texts[name] = budget.texts[real]
        pieces = [words_text, *dict.fromkeys(texts.get(n, "") for n in names)]
        facts = [_body_facts(p, cache) for p in pieces]
        has_target = any(f[0] for f in facts)
        if has_target and (any(f[1] for f in facts) or _event_spans(facts)):
            return True
        target = target or has_target
    return target and EVENT_APPROVE.search(RAW_QUOTES.sub("", command)) is not None


def _decide(
    tool: str,
    tool_input: dict[str, Any],
    where: str,
    rules: SecretRules,
    host: str | None,
    budget: BodyBudget | None = None,
) -> dict[str, Any] | None:
    """Every check on one call: the first refusal, or None.

    `budget` is the hook call's shared body file reads; a fresh one when None.
    """
    budget = budget or BodyBudget()
    command = tool_input.get("command")
    _folder_work().clear = {}  # a nested string (it has ICASE_KEY) has no clear copy
    if tool in COMMAND_TOOLS and isinstance(command, str) and ICASE_KEY not in tool_input:
        try:
            _folder_work().clear = _clear_copies(command, tool == "PowerShell")
        except Exception:  # no copy is clear: the folder rule counts
            _folder_work().clear = {}
    checks: list[Callable[[], dict[str, Any] | None]] = [
        lambda: _maybe(named_secret(tool, tool_input, where, rules), decision),
        lambda: _maybe(proof_file_write(tool, tool_input, where), _proof_file_deny),
        lambda: _maybe(setting_write(tool, tool_input, where, rules), _setting_deny),
        lambda: _maybe(hook_file_write(tool, tool_input, where), _hook_file_deny),
        lambda: _maybe(self_folder_write(tool, tool_input, where), _proof_file_deny),
    ]
    if tool in COMMAND_TOOLS and isinstance(command, str):
        plain = powershell_command(command) if tool == "PowerShell" else command
        checks.append(lambda: _maybe(human_only(plain), _human_only_deny(command, host, where)))
        checks.append(
            lambda: _maybe(
                GH_API if _http_body_approves(plain, where, rules, budget) else None,
                _human_only_deny(command, host, where),
            )
        )
    for check in checks:
        try:  # an error in one check never skips the others (final audit)
            found = check()
        except TooComplexError:  # past MAX_FOLDER_STEPS: fail closed
            return _human_only_deny(str(command), host, where)(TOO_COMPLEX)
        except Exception:  # the hook must never break the session (AC03)
            found = None
        if found:
            return found
    return None


def _decide_nested(
    tool: str,
    tool_input: dict[str, Any],
    where: str,
    rules: SecretRules,
    host: str | None,
) -> dict[str, Any] | None:
    """`_decide` on the call, then on each inner command string, breadth first (GUARD-SHELL).

    A string found below `MAX_NESTING` levels is refused as too complex when
    it holds `specone`; at most `MAX_INNER` strings are read in all.
    """
    level: list[tuple[str, dict[str, Any]]] = [(tool, tool_input)]
    seen = 0
    budget = BodyBudget()  # end-review F3: one body file budget for every string
    for depth in range(MAX_NESTING + 2):
        deeper: list[tuple[str, dict[str, Any]]] = []
        for kind, data in level:
            if depth > MAX_NESTING:
                text = str(data.get("command", ""))
                if _names_specone(text):
                    return _human_only_deny(text, host, where)(TOO_COMPLEX)
                continue
            found = _decide(kind, data, where, rules, host, budget)
            if found:
                return found
            command = data.get("command")
            if kind not in COMMAND_TOOLS or not isinstance(command, str):
                continue
            try:
                inner = inner_commands(kind, command)
            except Exception:  # the hook must never break the session (AC03)
                inner = []
            room = max(0, MAX_INNER - seen)
            if any(text.strip() for _, text in inner[room:]):  # review F1, F11: fail closed
                return _human_only_deny(command, host, where)(TOO_COMPLEX)
            for inner_tool, text in inner[:room]:
                # GUARD-HINT-AC03: the text anywhere in the call reaches the nested string.
                # review F3: also once quotes and backslashes are gone
                icase = data.get(ICASE_KEY) is True or _names_pathspecs(command)
                deeper.append((inner_tool, {"command": text, ICASE_KEY: icase}))
            seen += len(inner)
        level = deeper
        if not level:
            break
    return None


def hook_main(stdin: IO[str], stdout: IO[str], host: str | None = None) -> int:
    """Reads one hook payload and prints a decision when the call is refused.

    Args:
        stdin: The hook's input.
        stdout: Where the decision goes.
        host: `codex`, `copilot` or `gemini` for that tool's payload and deny
            form (OWNER-INPUT-AC06); None for Claude Code, as before.

    Returns:
        Always 0 (AC03): a refusal is the JSON decision, never an exit code.
    """
    began = time.monotonic()  # every payload of the call shares one time limit
    try:
        payload = json.loads(stdin.read() or "null")
        if not isinstance(payload, dict):
            return 0
        # HOST-FILE-TOOLS-AC01: one host call may stand for several Claude Code calls.
        for one in host_payloads(host, payload) if host is not None else [payload]:
            found = _decision(one, host, began)
            if found:
                if host is not None:
                    found = host_deny(host, found)
                stdout.write(json.dumps(found) + "\n")
                return 0
    except Exception:  # a hook must never break the session (AC03)
        return 0
    return 0


def hook_process(stdin: IO[str], stdout: IO[str], host: str | None = None) -> int:
    """`hook_main` as the hook's own process, with a refusal before the hook's time limit.

    Past that limit the call would go through. So an alarm refuses it and ends the
    process, whatever loop the check is in (GUARD-CLOSE-AC04). The alarm signal also
    stops one long regular expression; Windows has only a timer thread, which cannot.
    """
    try:
        text = io.StringIO(stdin.read())
    except ValueError:  # not UTF-8: a hook must never break the session (AC03)
        return 0
    answered: list[bool] = []
    out, lock = io.StringIO(), threading.RLock()

    def refuse(*_signal: object) -> None:
        with lock:  # held to the end of the process, so only one answer is written
            if answered:
                return
            found = deny(human_only_reason(TOO_COMPLEX, "", host, ""))
            stdout.write(json.dumps(host_deny(host, found) if host else found) + "\n")
            stdout.flush()
            os._exit(0)

    stop = _start_alarm(refuse)
    code = hook_main(text, out, host)
    with lock:
        answered.append(True)
        stdout.write(out.getvalue())
    stop()
    return code


def _start_alarm(refuse: Callable[..., None]) -> Callable[[], object]:
    """Calls `refuse` after `MAX_HOOK_SECONDS`; returns what stops the alarm."""
    if sys.platform != "win32" and threading.current_thread() is threading.main_thread():
        before = signal.signal(signal.SIGALRM, refuse)
        signal.setitimer(signal.ITIMER_REAL, MAX_HOOK_SECONDS)

        def stop() -> None:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, before)

        return stop
    timer = threading.Timer(MAX_HOOK_SECONDS, refuse)
    timer.daemon = True
    timer.start()
    return timer.cancel


def _decision(payload: dict[str, Any], host: str | None, began: float) -> dict[str, Any] | None:
    """The Claude Code deny decision for one payload, or None when the call goes on."""
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        return None
    cwd = payload.get("cwd")
    where = cwd if isinstance(cwd, str) else ""
    # SECRET-LIST-AC06: the project's rules, from the one config found from `cwd`.
    rules = secrets.load_rules(where) if where else secrets.BUILT_IN
    token = FOLDER_WORK.set(FolderWork(began=began))
    try:
        with secrets.active(rules):
            return _decide_nested(tool, tool_input, where, rules, host)  # GUARD-SHELL
    finally:
        FOLDER_WORK.reset(token)


# OWNER-INPUT-AC06: each host's shell tool, as the Claude Code tool the checks read.
# HOST-FILE-TOOLS-AC01 to AC03: and the file tools each host's docs confirm
# (checked 2026-12-27). Copilot CLI's camelCase `edit`, `create` and `view`
# have no documented argument names, so they are not mapped; its PascalCase
# `PreToolUse` form reports Claude names with `tool_input`.
HOST_SHELLS = {
    "codex": {"Bash": "Bash", "apply_patch": "apply_patch"},
    "copilot": {"bash": "Bash", "Bash": "Bash"},
    "gemini": {
        "run_shell_command": "Bash",
        "write_file": "Write",
        "replace": "Edit",
        "read_file": "Read",
        "glob": "Glob",
        "grep_search": "Grep",
    },
}
COPILOT_CLAUDE = {"Bash": "Bash", "Read": "Read", "Write": "Write", "Edit": "Edit"}


def host_payloads(host: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Maps a host's documented hook payload to Claude Code payloads.

    Codex `PreToolUse` sends `tool_name` `Bash` or `apply_patch` with
    `tool_input.command` and `cwd`; a patch gives one payload per file it
    touches (HOST-FILE-TOOLS-AC01). Copilot CLI `preToolUse` sends `toolName`
    `bash` (the hook has no `powershell` command, so PowerShell calls never
    reach it) and `toolArgs`, a JSON text or object with `command`; its
    `PreToolUse` form sends Claude names (`Bash`, `Read`, `Write`, `Edit`)
    with `tool_input` (HOST-FILE-TOOLS-AC03). Gemini CLI `BeforeTool` sends
    `tool_name` and `tool_input`: `run_shell_command` runs in `dir_path` below
    `cwd`; its file tools take `file_path`, and `glob` and `grep_search`
    `pattern` and `path` (or `dir_path`) (HOST-FILE-TOOLS-AC02). Any other
    call gives no payload: let through.
    """
    pascal = "tool_name" in payload
    tool = payload.get("tool_name", payload.get("toolName"))
    tool_input = payload.get("tool_input", payload.get("toolArgs"))
    if isinstance(tool_input, str):
        tool_input = json.loads(tool_input)
    names = COPILOT_CLAUDE if host == "copilot" and pascal else HOST_SHELLS[host]
    mapped = names.get(tool) if isinstance(tool, str) else None
    if mapped is None or not isinstance(tool_input, dict):
        return []
    cwd = payload.get("cwd")
    where = cwd if isinstance(cwd, str) else ""
    if mapped == "apply_patch":
        command = tool_input.get("command")
        return _patch_payloads(command, where) if isinstance(command, str) else []
    sub = tool_input.get("dir_path")
    if tool == "run_shell_command" and where and isinstance(sub, str) and sub:
        where = _join(where, sub)
    if host == "gemini" and mapped in ("Glob", "Grep"):
        tool_input = {**tool_input, "path": tool_input.get("path", sub)}
        # grep_search's file filter: `include` on the file-system tools page,
        # `include_pattern` in the tool reference table (review F13).
        include = tool_input.get("include", tool_input.get("include_pattern"))
        if mapped == "Grep" and include is not None:
            tool_input["glob"] = include
    if host == "gemini" and mapped == "Edit":
        # `replace` may change every match (review F8): check it as `replace_all`.
        many = tool_input.get("allow_multiple") is True
        count = tool_input.get("expected_replacements", 1)
        tool_input = {**tool_input, "replace_all": many or count != 1}
    return [{"tool_name": mapped, "tool_input": tool_input, "cwd": where}]


APPLY_PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.*\S)\s*$")
APPLY_PATCH_MOVE = re.compile(r"^\*\*\* Move to: (.*\S)\s*$")
TOML_TABLE = re.compile(r"^\s*\[\[?\s*([^\]\s](?:[^\]]*[^\]\s])?)\s*\]\]?\s*(?:#.*)?$")


def _apply_patch_files(patch: str, padded: bool) -> list[dict[str, Any]]:
    """The files a Codex patch touches: kind, path, move target, added lines and hunks.

    Each hunk is its optional `@@` anchor and its ` `, `-` and `+` lines.
    With `padded`, a header line may have spaces around it (review F7);
    without, a line starting with a space is a hunk line (review F10).
    """
    files: list[dict[str, Any]] = []
    for line in patch.splitlines():
        header = APPLY_PATCH_FILE.match(line.strip() if padded else line)
        if header:
            files.append({"kind": header[1], "path": header[2], "move": None, "hunks": []})
            continue
        marker = line.strip() if padded else line
        if not files or marker.startswith("*** "):
            move = APPLY_PATCH_MOVE.match(marker)
            if move and files:
                files[-1]["move"] = move[1]
            continue
        hunks = files[-1]["hunks"]
        if line.startswith("@@"):
            hunks.append((line[2:].strip(), []))
        elif line[:1] in (" ", "-", "+"):
            if not hunks:
                hunks.append(("", []))
            hunks[-1][1].append(line)
    return files


def _secrets_hunk(lines: list[str]) -> bool:
    """Whether a config hunk changes a line in `[secrets]`, or does not show its table.

    HOST-FILE-TOOLS-AC01: the table comes from a table line the hunk shows
    above the changed line. The `@@` anchor is not used: Codex applies the
    hunk somewhere after it, which may be inside `[secrets]` (review F6). An
    added or removed table line moves the keys below it, lines the hunk may
    not show, into another table, so the hunk does not show which table they
    are in: it is always refused (review F12).
    """
    table: str | None = None
    for line in lines:
        header = TOML_TABLE.match(line[1:])
        if header and line[:1] != " ":
            return True
        if header:
            table = header[1]
        if line[:1] == " ":
            continue
        name = table.strip("'\" ").lower() if table is not None else None
        if name is None or name == "secrets" or name.startswith("secrets."):
            return True
    return False


def _patch_payloads(patch: str, cwd: str) -> list[dict[str, Any]]:
    """A Codex patch as the Claude Code calls it makes (HOST-FILE-TOOLS-AC01).

    `*** Add File:` is a Write of its added lines, `*** Delete File:` a Write
    of nothing, `*** Update File:` a MultiEdit with one edit per hunk (shown
    and removed lines to shown and added lines), and `*** Move to:` a Write of
    the new path plus the delete of the old one. A `.specone/config.toml`
    hunk that changes `[secrets]`, or does not show its table, is a Write with
    no known result, which the `[secrets]` check refuses. Paths are read
    against `cwd`, as a Claude Code `file_path` is.
    """

    def call(tool: str, **tool_input: Any) -> dict[str, Any]:
        return {"tool_name": tool, "tool_input": tool_input, "cwd": cwd}

    calls: list[dict[str, Any]] = []
    # A line such as ` *** Update File: x` is a header or a context line,
    # depending on how the host reads it: check the patch both ways (review F10).
    items = [*_apply_patch_files(patch, False), *_apply_patch_files(patch, True)]
    for item in items:
        path, hunks = item["path"], item["hunks"]
        new_text = ["\n".join(ln[1:] for ln in lines if ln[:1] in " +") for _, lines in hunks]
        if item["kind"] == "Add":
            calls.append(call("Write", file_path=path, content="\n".join(new_text) + "\n"))
            continue
        if item["kind"] == "Delete" or item["move"]:
            calls.append(call("Write", file_path=path, content=""))
        if item["kind"] == "Delete":
            continue
        edits = [
            {
                "old_string": "\n".join(ln[1:] for ln in lines if ln[:1] in " -"),
                "new_string": new,
            }
            for (_, lines), new in zip(hunks, new_text, strict=True)
        ]
        calls.append(call("MultiEdit", file_path=path, edits=edits))
        if item["move"]:
            calls.append(call("Write", file_path=item["move"], content="\n".join(new_text)))
        if _config_file(path, cwd) and any(_secrets_hunk(lines) for _, lines in hunks):
            calls.append(call("Write", file_path=path))
    return calls


def host_deny(host: str, found: dict[str, Any]) -> dict[str, Any]:
    """Writes a Claude Code deny decision in the host's documented deny form.

    Codex reads the same `hookSpecificOutput` object; Copilot CLI reads
    `permissionDecision` and `permissionDecisionReason` at the top level;
    Gemini CLI reads `decision` and `reason` (OWNER-INPUT-AC06).
    """
    reason = found["hookSpecificOutput"]["permissionDecisionReason"]
    if host == "copilot":
        return {"permissionDecision": "deny", "permissionDecisionReason": reason}
    if host == "gemini":
        return {"decision": "deny", "reason": reason}
    return deny(reason)


def _maybe(value: str | None, make: Callable[[str], dict[str, Any]]) -> dict[str, Any] | None:
    """The decision `make` builds for a check's finding, or None when it found nothing."""
    return make(value) if value else None


def _proof_file_deny(path: str) -> dict[str, Any]:
    return deny(proof_file_reason(path))


def _setting_deny(path: str) -> dict[str, Any]:
    return deny(setting_reason(path))


def _hook_file_deny(path: str) -> dict[str, Any]:
    return deny(hook_file_reason(path))


def _human_only_deny(
    command: str, host: str | None = None, cwd: str = ""
) -> Callable[[str], dict[str, Any]]:
    return lambda name: deny(human_only_reason(name, command, host, cwd))


def run(args: Any, project: Any) -> Result:
    """`specone guard` through the normal command path (not used by the hook).

    GUARD-GAPS-TWO-AC04: the hook's output is captured, so `--json` prints one
    document with the deny object as `decision` (null when the call goes on).
    """
    del project
    out = io.StringIO()
    hook_main(sys.stdin, out, getattr(args, "host", None))
    text = out.getvalue()
    found = json.loads(text) if text.strip() else None
    return Result("specone.guard/1", {"decision": found}, 0, text.rstrip("\n"))


def register(subparsers: Subparsers) -> None:
    """Adds `specone guard` (reads a Claude Code PreToolUse payload on stdin)."""
    parser = add_command(
        subparsers,
        "guard",
        (
            "PreToolUse hook: refuse secret files, human-only commands, proof-file "
            "writes and writes to the guard's own launcher and hook files, also git "
            "restores of proof-file and guard files from a revision (`git checkout <rev> --`, "
            "`git restore --source`) and readable patches (reads hook JSON on stdin)"
        ),
        needs_config=False,
    )
    # OWNER-INPUT-AC06: read this tool's hook payload and write its deny form.
    parser.add_argument("--host", choices=HOSTS, help="the tool that runs the hook")
    parser.set_defaults(run=run)
