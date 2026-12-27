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
import fnmatch
import functools
import io
import itertools
import json
import os
import posixpath
import re
import shlex
import sys
import tomllib
from collections.abc import Callable, Container, Iterable
from typing import IO, Any

from specone import secrets
from specone.command import Result, Subparsers, add_command
from specone.owner import ADVISORY_USAGE, SLASH, USAGES
from specone.secrets import DENYLIST, SecretRules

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
    "package.json", "ci.yml", "setup.ini", "app.conf",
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
        real = os.path.realpath(os.path.join(cwd, path))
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


GLOB_LIST = re.compile(r"\s+|,(?![^{]*\})")  # white space, or a comma outside braces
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


def shell_words(command: str) -> list[str]:
    """Splits a shell command into words, redirect targets included.

    A command over `MAX_COMMAND` characters is split on white space only:
    `shlex` builds each word one character at a time, which on a very long
    word would pass the hook's time limit (SECRET-GUARD-AC03).
    """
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


def _bash_secret_words(command: str, rules: SecretRules, depth: int = 0) -> list[str]:
    """The words a Bash command can open a file by, as bash reads them (SECRET-GUARD-AC02).

    Each `$'...'` is decoded, the `$` of `$"..."` dropped and each brace list
    expanded (`.{a,b}`). Past the brace limits, or in a very long command, a
    braced word is matched as a pattern instead: the secret sample it can
    make is added as a word.
    """
    plain, named = _text_heredocs(command)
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


# E2E-FIXES-AC01: programs that read a heredoc body as text, not as a command.
TEXT_READERS = ("cat", "tee", "git", "gh", "specone")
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


def _plain_target(target: str) -> bool:
    """Whether a write target is a plain relative name, stdout or `/dev/null`."""
    if target in ("-", "/dev/null") or FD_TARGET.fullmatch(target):
        return True
    return bool(PLAIN_TARGET.fullmatch(target)) and "/." not in target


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
    rest = iter(words[1:])
    for word in rest:
        if first == "git" and word == "-C":  # `git -C <dir> commit`
            next(rest, None)
        elif first == "git" and word in GIT_PLAIN_FLAGS:
            continue
        elif word.startswith("--") and "=" in word and not word.startswith(CHANGES_PROGRAM):
            continue  # `git --git-dir=<dir> commit`
        elif word.startswith("-"):  # `-c alias.x='!sh'`, `--namespace commit x`, `gh -R`
            return False
        else:
            return word in TEXT_SUBCOMMANDS[first]
    return False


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


def _text_heredocs(command: str) -> tuple[str, list[str]]:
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
    """
    if "<<" not in command or len(command) > MAX_COMMAND:
        return command, []
    text, _, docs = _heredoc_scan(command)
    # Bash reads no quotes in a body: a checked body is also split on quotes
    # (`os.system('cat <name>')`, task review F4).
    checked = [w for _, _, a, b, _ in docs for w in re.split(r"[\s'\"]+", command[a:b]) if w]
    if "\r" in command or not all(exact for *_, exact in docs):  # gap audit: bash ends a
        return command, checked  # body only at an exact line; a trimmed compare is unsafe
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
    for _, _, body_start, body_end, _ in docs:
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
            out.append("(?:" + "|".join(_brace_regex(item) for item in items) + ")")
            index = end
        elif char in "*?":
            out.append(".*" if char == "*" else ".")
            index += 1
        else:
            out.append(re.escape(char))
            index += 1
    return "".join(out)


MAX_BRACE_PART = 4096  # characters of one braced path part matched as a pattern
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
        if len(part) > MAX_BRACE_PART:  # SECRET-GUARD-AC03: no regex; over-match instead
            flat = part.translate(BRACE_MARKS)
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


def _in_order(sample: str, text: str) -> bool:
    """Whether a text can make a sample with its characters in order (linear over-match).

    A `?` or `[` in the text stands for one sample character and a `*` for
    the rest, as the glob bash applies after brace expansion would.
    """
    index = 0
    for char in text:
        if index == len(sample) or char == "*":
            return True
        if char in "?[" or char == sample[index]:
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
        full = os.path.expanduser(_full(path, cwd))
        try:
            real = os.path.realpath(full)
        except (OSError, ValueError):
            continue
        if real != os.path.normpath(os.path.abspath(full)):
            found.append(real)
    return found


def named_secret(
    tool: str, tool_input: dict[str, Any], cwd: str = "", rules: SecretRules | None = None
) -> str | None:
    """Returns the secret file a tool call names, or None (AC01, AC02; SECRET-LIST-AC06).

    A file tool's path is also checked after following links, so a link with
    a harmless name that points at a secret file is refused too.
    """
    rules = _rules(rules)
    values: Iterable[tuple[Any, bool, bool]]
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        words = _bash_secret_words(command, rules) if isinstance(command, str) else []
        if tool == "PowerShell" and isinstance(command, str):
            # The backtick escapes as PowerShell reads them (GUARD-WINDOWS review F8),
            # and a backslash as a separator, never an escape (review F11), so
            # `Get-Content x\ .env` names `.env` and is refused: the safer reading,
            # described in the spec's Constraints (review F12).
            words += _bash_secret_words(powershell_command(command), rules)
        words = list(dict.fromkeys(words))  # nested substitutions repeat words
        # After `cd` a word may name another folder's file: no `!` entry applies.
        # PowerShell also changes folder by Set-Location and its aliases, any case.
        changes = PS_CHANGES_FOLDER if tool == "PowerShell" else CHANGES_FOLDER
        allow = not (isinstance(command, str) and changes.search(command))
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
                parts = GLOB_LIST.split(value)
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
RAW_KEYWORD = re.compile(r"\b(approve|waive|accept|owner|state\s+merge)\b|--force(?![\w-])")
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


def _parts(command: str) -> list[str]:
    """Splits a command at `;`, `&&`, `||`, `|`, `&` and newlines outside quotes.

    Heredoc bodies are dropped first, backslash line breaks joined, and
    `>|`, `>&file` and `&>` read as `>`. Text inside quotes stays in its part,
    so a multi-line message is not read as commands.
    """
    text = CLOBBER.sub(">", _heredocs(command)[0].replace("\\\n", " "))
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


def _segments(part: str) -> list[tuple[list[str], list[str]]] | None:
    """Splits one command part into simple commands and their write targets.

    Subshells, substitutions and backticks start a new simple command; a
    redirect's target is taken out of the words (and kept when it is written),
    and comments are dropped. Returns None when the part cannot be split.
    """
    part = PWD_WORD.sub("$PWD", _drop_comment(part))
    spaced = OPERATOR.sub(lambda m: f" {m.group(0)} ", part)
    try:
        tokens = shlex.split(spaced, posix=True)
    except ValueError:
        return None
    segments: list[tuple[list[str], list[str]]] = [([], [])]
    pending: str | None = None
    for token in tokens:
        words, writes = segments[-1]
        if pending is not None and token in ("(", ")", "`", "$("):
            pending = None  # a substitution as the target: its words are its own command
            segments.append(([], []))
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
        else:
            words.append(token)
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
    }
)  # fmt: skip
# GUARD-GAPS-TWO-AC05: more runners, counted as wrappers only in the variable scan (review F9).
VARIABLE_WRAPPERS = WRAPPERS | {"doas", "setsid", "ionice"}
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
    words: list[str], start: int = 0, variables: bool = False, wrapped: bool = False
) -> int | None:
    """The index of a simple command's command word, or None when it has none.

    The command word comes after variable assignments and the wrappers;
    a wrapper's option words and one value after each are skipped, and so is
    the duration of `timeout`, failing closed. One pass (FIX-BATCH-FOUR-AC07).
    With `variables`, a variable expansion stops the scan too, and `doas`,
    `setsid` and `ionice` are wrappers too; `wrapped` starts the scan inside
    a wrapper's options, as after `uv ... run` (GUARD-GAPS-TWO-AC05, review
    F9, F10). An expansion where an option value can stand is skipped, but
    is the command word when no expansion, CLI or runner follows, failing
    closed (`sudo -E "$P" approve`).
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
        if (variable and not value) or (not value and (_cli_name(word) or PYTHON.fullmatch(name))):
            return index
        if variable and fallback is None:
            fallback = index  # `sudo -u "$U" "$P"`: a value, unless no command word follows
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
RUNNER_PREFIXES = frozenset({"eval", "stdbuf", "flock"})
RUNNER_VALUE_FLAGS = {
    "flock": frozenset({"-w", "--wait", "--timeout", "-E", "--conflict-exit-code"}),
    "stdbuf": frozenset({"-i", "-o", "-e", "--input", "--output", "--error"}),  # spec sync
}


def _variable_command(words: list[str]) -> int | None:
    """The index of a command word that is a variable expansion, or None (GUARD-GAPS-TWO-AC05).

    The command word comes after the assignments, keywords and wrappers that
    `_command_index` skips, after `eval`, `stdbuf` or `flock` with their
    options (and `flock`'s lock file), and after `uv`, `pipx` or `poetry`
    options up to `run` (GUARD-GAPS-AC01); the wrappers count again after
    each of these (review F6, F7, F8). A variable that is an argument of some
    other command (`echo "$X" approve`) is not one (review F5). Each step
    moves forward, so this stays one pass.
    """
    index = _command_index(words, variables=True)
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
                elif words[index] in RUNNER_VALUE_FLAGS.get(runner, ()):
                    index += 1
                index += 1
        else:
            return None
        # run options (`run --frozen "$P"`) are skipped as a wrapper's (review F10)
        index = _command_index(words, index, variables=True, wrapped=in_run)
    return None


def _runs_variable(words: list[str], names: Container[str], prefix: list[str]) -> bool:
    """Tells whether a simple command's command word expands one of `names` (review F6).

    A `prefix` name the same command assigns counts only after `eval`, which
    expands its words again with the prefix in effect (review F14).
    """
    index = _variable_command(words)
    if index is None:
        return False
    name = _variable_name(words[index])
    if name in names:
        return True
    return name in prefix and any(
        word.replace("\\", "/").rsplit("/", 1)[-1] == "eval" for word in words[:index]
    )


# The CLI's top-level command names (GUARD-GAPS-AC01). A constant, so the hook
# reads no CLI source file (SECRET-GUARD-AC03); a test keeps it equal to the
# registered commands.
COMMAND_NAMES = frozenset(
    {
        "adopt", "amend", "approve", "audit", "branch", "context", "findings", "guard",
        "handoff", "init", "knowledge", "lane", "map", "metrics", "new", "next", "owner",
        "pr", "stack", "state", "status", "superpowers", "testrun", "trace", "validate",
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


def _human_only_words(words: list[str]) -> str | None:
    """Returns the human-only command one simple command runs, or None."""
    # GUARD-GAPS-TWO-AC05: a command word that is a variable expansion may hold
    # the CLI; its words are read as `specone`'s. Found before the `$` goes.
    variable = _variable_command(words)
    variables = [] if variable is None else [variable + 1]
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
    for start in variables:  # also after a CLI word that was an option value (review F11)
        if start not in starts:
            bisect.insort(starts, start)
    for position, start in enumerate(starts):
        end = starts[position + 1] - 1 if position + 1 < len(starts) else len(words)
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

    Only `in` and truth are read. A substitution gets a view over the live
    set of its call at its own position, so no set is copied (review F15).
    """

    def __init__(self, outer: _CliNames | None = None) -> None:
        self.own: set[str] = set()
        self.outer = outer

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
        return _raw_variable_human_only(command)  # GUARD-GAPS-TWO-AC05 by text
    budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]  # shared by the command
    cli_names = _CliNames(outer)  # GUARD-GAPS-TWO-AC05: variables assigned the CLI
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
            or (GH_REVIEW if _raw_gh_review(part) else None)
        )
    gh_in_part = RAW_GH.search(part) is not None
    for split, _writes in segments:
        expanded = _expand_words(split, budget)
        if expanded is None and specone_part:
            return TOO_COMPLEX
        words = split if expanded is None else expanded
        approves = gh_in_part and _gh_review_approves(words, gh_in_part)
        found = _human_only_words(words) or (GH_REVIEW if approves else None)
        if found:
            return found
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
    globs = [n for n in names if any(char in n for char in GLOB_CHARS)]
    reached = {g for g in WRITE_GUARDED for n in globs if _glob_match(g, n)}
    return names & set(WRITE_GUARDED), reached


def _proof_file(value: str, cwd: str) -> str | None:
    """Returns the path when it names a spec's `state.json` or `review.sarif`.

    The path is resolved against the working folder; it counts when a folder
    on it is named `specs` or a `spec.md` sits next to it. A link is followed,
    so a link of another name to a proof file counts too (final audit).
    """
    path = value.strip().strip("'\"").replace("\\", "/")
    if _proof_name(path, cwd):
        return path
    raw = os.path.expanduser(_full(path, cwd))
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
    folder: str | None = None
    files: list[str] = []
    skip = False
    for index, word in enumerate(args):
        if skip:
            skip = False
        elif target_flag and word in ("-t", "--target-directory"):
            folder = args[index + 1] if index + 1 < len(args) else None
            skip = True
        elif target_flag and word.startswith("--target-directory="):
            folder = word.split("=", 1)[1]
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
    where = ""
    index = 0
    while index < len(args) and args[index].startswith("-"):
        if args[index] in GIT_VALUE_FLAGS and index + 1 < len(args):
            if args[index] == "-C":
                where = posixpath.join(where, args[index + 1])
            index += 1
        index += 1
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


# Tools `_write_targets` reads; a wrapper word is skipped up to the first of them.
WRITE_TOOLS = frozenset(
    {"tee", "rm", "cp", "mv", "install", "dd", "truncate", "ln", "rsync", "git", "sed", "perl"}
)


def _unwrap(words: list[str]) -> list[str]:
    """The words from the real command on, past assignments and wrappers.

    After a wrapper (`sudo`, `doas`, `env`, the FIX-BATCH-FOUR-AC07 list) the
    words up to the first write tool are its options and values, so they are
    skipped, failing closed (GUARD-GAPS-TWO review F1).
    """
    index = 0
    while index < len(words) and ASSIGNMENT.fullmatch(words[index]):
        index += 1
    name = words[index].replace("\\", "/").rsplit("/", 1)[-1].lower() if index < len(words) else ""
    if name not in WRAPPERS and name != "doas":
        return words[index:]
    rest = words[index + 1 :]
    for place, word in enumerate(rest):
        if word.replace("\\", "/").rsplit("/", 1)[-1].lower() in WRITE_TOOLS:
            return rest[place:]
    return []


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


def _bash_writes(
    command: str,
    cwd: str,
    match: Callable[[str, str], str | None] | None = None,
    names: tuple[str, ...] = WRITE_GUARDED,
    more: Callable[[list[str]], list[str]] | None = None,
    depth: int = 0,
    targets: Callable[[list[str]], list[str]] = _write_targets,
    folder: Callable[[list[str]], str] | None = None,
) -> str | None:
    """The file a Bash command writes that `match` picks, following `cd`.

    By default the proof files (HUMAN-ONLY-AC06); with `_config_file`, the
    project config (SECRET-LIST-AC06). A command over `MAX_COMMAND` counts
    when it holds one of `names`. `targets` reads the files a command writes
    by its arguments (`_powershell_writes` for PowerShell); `folder` reads a
    folder change (`_ps_folder` for PowerShell, else `cd`/`pushd`).
    """
    match = match or _proof_file
    cwd = cwd.replace("\\", "/")  # one form for links, `cd` and targets (GUARD-WINDOWS-AC02)
    if len(command) > MAX_COMMAND:
        plain = command.replace("\\", "/").lower()  # any case (GUARD-GAPS-TWO-AC02)
        return next((name for name in names if name in plain), None)
    links: dict[str, str] = {}  # links this command makes: link path -> source
    for part in _parts(_ansi_c(command)):  # `$'...'` read as bash does (final audit)
        segments = _segments(part)
        if segments is None:  # bash may accept what shlex cannot split: keep its redirects
            segments = [([], RAW_REDIRECT.findall(part))]
        for split, split_writes in segments:
            # Bash reads `$"x"` as `x`; shlex keeps the `$` (as in `_human_only_words`).
            words = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split]
            writes = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split_writes]
            while words and words[0] in KEYWORDS:  # final audit, third round
                words = words[1:]
            moved = folder(words) if folder else _bash_folder(words)
            if moved:
                cwd = _join(cwd, moved) if cwd else moved
                continue
            extra = more(words) if more else []
            for target in [*writes, *targets(words), *extra]:
                found = match(target, cwd)
                if found:
                    return found
                place = posixpath.normpath(_join(cwd, target)) if links else ""
                link = place
                while links and link not in ("", "/", "."):  # each folder above: no pair scan
                    if link in links:
                        found = match(links[link] + place[len(link) :], "")
                        if found:
                            return found
                    link = posixpath.dirname(link)
            made = _link_made(words, cwd)
            if made:
                links[made[0]] = made[1]
    if depth < MAX_NESTING:  # `"$(echo x > <file>)"`: bash runs it (final audit)
        for inner in quoted_substitutions(command):
            found = _bash_writes(inner, cwd, match, names, more, depth + 1, targets, folder)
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
            point = int(code.group(1), 16) if code else -1
            if code and point <= sys.maxunicode and not 0xD800 <= point <= 0xDFFF:
                out.append(_ps_literal(chr(point), quote))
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
        # `git -C <dir> restore config.toml`: a path is taken from that folder too.
        folders = [words[i + 1] for i in range(1, len(words) - 1) if words[i] == "-C"]
        return [HOLDS + a for a in (*args, *(posixpath.join(f, a) for f in folders for a in args))]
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
    full = posixpath.normpath(os.path.expanduser(_full(path.replace("\\", "/"), cwd)))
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
        if tool == "PowerShell":
            return _bash_writes(
                powershell_command(command),
                cwd,
                more=_powershell_targets,
                targets=_powershell_writes,
                folder=_ps_folder,
            )
        return _bash_writes(command, cwd)
    if tool not in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        return None
    for key in PATH_KEYS[tool]:
        value = tool_input.get(key)
        if isinstance(value, str):
            found = _proof_file(value, cwd)
            if found:
                return found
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


def human_only_reason(name: str, command: str) -> str:
    """The refusal reason for a human-only command (HUMAN-ONLY-AC01)."""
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
        "owner, --force, approving a pull request with gh); an agent never runs it."
    )
    sub = OWNER_SUB.search(command) if name == "owner" else None
    if sub:  # OWNER-COMMANDS-AC04: `owner <x>` names only its own slash command
        name = sub.group(1) if sub.group(1) == "approve" else f"findings {sub.group(1)}"
    if name in SLASH_COMMANDS:  # OWNER-COMMANDS-AC04: the owner types the slash command
        return f"{head} Ask the owner to type {SLASH_COMMANDS[name]}, then check the result."
    if name in ("--force", GH_REVIEW, GH_API):
        return (
            f"{head} Ask the owner to run it themselves in a terminal: `{shown}`, "
            "then check the result."
        )
    return f"{head} Ask the owner to type {ALL_SLASH}, then check the result."


def proof_file_reason(path: str) -> str:
    """The refusal reason for a write to a proof file (HUMAN-ONLY-AC06)."""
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


def hook_main(stdin: IO[str], stdout: IO[str]) -> int:
    """Reads one hook payload and prints a decision when the call is refused.

    Args:
        stdin: The hook's input.
        stdout: Where the decision goes.

    Returns:
        Always 0 (AC03): a refusal is the JSON decision, never an exit code.
    """
    try:
        payload = json.loads(stdin.read() or "null")
        if not isinstance(payload, dict):
            return 0
        tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
        if not isinstance(tool, str) or not isinstance(tool_input, dict):
            return 0
        cwd = payload.get("cwd")
        where = cwd if isinstance(cwd, str) else ""
        # SECRET-LIST-AC06: the project's rules, from the one config found from `cwd`.
        rules = secrets.load_rules(where) if where else secrets.BUILT_IN
        command = tool_input.get("command")
        checks: list[Callable[[], dict[str, Any] | None]] = [
            lambda: _maybe(named_secret(tool, tool_input, where, rules), decision),
            lambda: _maybe(proof_file_write(tool, tool_input, where), _proof_file_deny),
            lambda: _maybe(setting_write(tool, tool_input, where, rules), _setting_deny),
        ]
        if tool in COMMAND_TOOLS and isinstance(command, str):
            plain = powershell_command(command) if tool == "PowerShell" else command
            checks.append(lambda: _maybe(human_only(plain), _human_only_deny(command)))
        with secrets.active(rules):
            for check in checks:
                try:  # an error in one check never skips the others (final audit)
                    found = check()
                except Exception:  # the hook must never break the session (AC03)
                    found = None
                if found:
                    stdout.write(json.dumps(found) + "\n")
                    return 0
    except Exception:  # a hook must never break the session (AC03)
        return 0
    return 0


def _maybe(value: str | None, make: Callable[[str], dict[str, Any]]) -> dict[str, Any] | None:
    """The decision `make` builds for a check's finding, or None when it found nothing."""
    return make(value) if value else None


def _proof_file_deny(path: str) -> dict[str, Any]:
    return deny(proof_file_reason(path))


def _setting_deny(path: str) -> dict[str, Any]:
    return deny(setting_reason(path))


def _human_only_deny(command: str) -> Callable[[str], dict[str, Any]]:
    return lambda name: deny(human_only_reason(name, command))


def run(args: Any, project: Any) -> Result:
    """`specone guard` through the normal command path (not used by the hook).

    GUARD-GAPS-TWO-AC04: the hook's output is captured, so `--json` prints one
    document with the deny object as `decision` (null when the call goes on).
    """
    del args, project
    out = io.StringIO()
    hook_main(sys.stdin, out)
    text = out.getvalue()
    found = json.loads(text) if text.strip() else None
    return Result("specone.guard/1", {"decision": found}, 0, text.rstrip("\n"))


def register(subparsers: Subparsers) -> None:
    """Adds `specone guard` (reads a Claude Code PreToolUse payload on stdin)."""
    parser = add_command(
        subparsers,
        "guard",
        (
            "PreToolUse hook: refuse secret files, human-only commands and proof-file "
            "writes (reads hook JSON on stdin)"
        ),
        needs_config=False,
    )
    parser.set_defaults(run=run)
