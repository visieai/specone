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


COMMAND_TOOLS = ("Bash", "Monitor", "PowerShell")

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



SECRET_SAMPLES = tuple(pattern.replace("*", "x") for pattern in DENYLIST if "/" not in pattern)



ORDINARY_SAMPLES = (
    "readme.md", "main.py", "notes.txt", "src", ".gitignore",
    "package.json", "ci.yml", "setup.ini", "app.conf", "app-config.json",
)
SHELL_SPLIT = re.compile(r"[;&|<>()]+")
UNQUOTE = str.maketrans("", "", "'\"")
DRIVE = re.compile(r"[A-Za-z]:[\\/]")



NOT_DRIVE_COLON = re.compile(r":(?![\\/])|(?<![A-Za-z]):|(?<=[^=@<:][A-Za-z]):")
WINDOWS = os.name == "nt"
CHANGES_FOLDER = re.compile(r"(?:^|[\s;&|(`])(?:cd|pushd)(?=[\s;&|)]|$)")

PS_CHANGES_FOLDER = re.compile(
    r"(?:^|[\s;&|(`])(?:[\w.-]+[/\\])?(?:set-location|sl|chdir|push-location|cd|pushd)"
    r"(?=[\s;&|)]|$)",
    re.IGNORECASE,
)


@functools.lru_cache(maxsize=8)
def _samples(adding: tuple[str, ...]) -> tuple[str, ...]:
    "."
    extra = (entry.replace("*", "x") for entry in adding if "/" not in entry)
    return tuple(dict.fromkeys((*SECRET_SAMPLES, *(e.lower() for e in extra))))


@functools.lru_cache(maxsize=8)
def _candidate(adding: tuple[str, ...]) -> re.Pattern[str]:
    "."




    pieces = {
        re.escape(piece.lstrip("/"))
        for pattern in (*DENYLIST, *adding)
        for piece in re.split(r"[*?\[\]]+", pattern)
        if piece.lstrip("/")
    }
    return re.compile("|".join(sorted(pieces | {r"[*?\[]"})), re.IGNORECASE)


def _rules(rules: SecretRules | None) -> SecretRules:
    "."
    return rules if rules is not None else secrets.current_rules()


def _absolute(path: str) -> bool:
    "."
    return path.startswith("/") or bool(DRIVE.match(path))


def _join(base: str, path: str) -> str:
    "."
    return path.replace("\\", "/") if DRIVE.match(path) else posixpath.join(base, path)


def _full(path: str, cwd: str) -> str:
    "."
    if DRIVE.match(path):
        return path.replace("\\", "/")
    if not cwd or path.startswith(("/", "~")):
        return path
    return posixpath.join(cwd.replace("\\", "/"), path)


def _home(path: str) -> str:
    "."
    with contextlib.suppress(OSError, ValueError):
        return os.path.expanduser(path)
    return path


def _real(path: str) -> str:
    "."
    work = FOLDER_WORK.get()
    if work is None:
        return os.path.realpath(path)
    work.tick()
    if len(path) > MAX_KEPT_PATH:
        return os.path.realpath(path)
    if path not in work.real:
        slashes = path.replace("\\", "/") if WINDOWS else path
        if not os.path.isabs(path) or posixpath.normpath(slashes) != slashes:

            work.real[path] = os.path.realpath(path)
            return work.real[path]
        work.real[path] = _below_missing(path, work) or os.path.realpath(path)
        at, real = path, work.real[path]
        for _ in range(MAX_PARENTS):
            if at in work.missing or not _is_missing(at, real):
                break
            work.missing.add(at)
            work.real[at] = real
            at, real = os.path.dirname(at), os.path.dirname(real)
    return work.real[path]


def _is_missing(path: str, real: str) -> bool:
    "."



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
    "."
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
    "."









    try:
        if not WINDOWS:
            if DRIVE.match(cwd) and not _absolute(path):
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
    "."
    base = path.rstrip("/")
    trimmed = base.rstrip(GLOB_TAIL)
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
    "."




    if not any(char in glob for char in GLOB_CHARS):
        return name == glob
    glob = glob.replace("[^", "[!")
    last = glob.rfind("]")
    if "[" in glob[last + 1 :]:
        glob = glob[: last + 1] + glob[last + 1 :].replace("[", "[[]")
    return fnmatch.fnmatchcase(name, glob)


def _glob_hits(glob: str, sample: str) -> bool:
    "."
    glob = glob.lower()
    return _glob_match(sample, glob) and not any(_glob_match(s, glob) for s in ORDINARY_SAMPLES)


def _folder_glob(base: str, rules: SecretRules) -> str | None:
    "."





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
    "."




    parts, end, closing = [], len(value), False
    for mark in reversed(list(GLOB_MARKS.finditer(value))):
        if mark[0] in "{}":
            closing = mark[0] == "}"
        elif mark[0] != "," or not closing:
            parts.append(value[mark.end() : end])
            end = mark.start()
    return [value[:end], *reversed(parts)]


JOINED_FLAG = re.compile(r"-[A-Za-z]")


def secret_name(
    value: str,
    cwd: str = "",
    rules: SecretRules | None = None,
    allow: bool = True,
    folder: bool = False,
) -> str | None:
    "."













    rules = _rules(rules)
    word = value.strip().strip("'\"")
    pieces = [word, *word.split("=")[1:]]


    if ":" in word:
        pieces += _colon_pieces(word)
    if JOINED_FLAG.match(word):
        pieces.append(word[2:])
    glued = [piece.strip()[1:] for piece in pieces if piece.strip().startswith(("@", "<"))]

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
    "."





    out: list[str] = []
    quote = ""
    breaks = set(_segment_breaks(command, {}))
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
    "."





    if not WINDOWS and len(command) <= MAX_COMMAND and SEARCH_PROGRAM.search(command):

        command = _search_alternation(command)
    spaced = SHELL_SPLIT.sub(lambda m: f" {m.group(0)} ", command)
    if len(spaced) > MAX_COMMAND:




        plain = spaced.translate(UNQUOTE)
        both = plain.replace("\\", "").split() + plain.replace("\\", "/").split()



        candidate = _candidate(secrets.current_rules().adding)
        return [w for w in dict.fromkeys(both) if candidate.search(w)]
    try:
        words = shlex.split(spaced, posix=True)
    except ValueError:
        words = [w.strip("'\"") for w in spaced.split()]
    if "\\" in spaced:
        words += [w.strip("'\"").replace("\\", "/") for w in spaced.split() if "\\" in w]
    return [w for w in words if w and not SHELL_SPLIT.fullmatch(w)]


def _bash_secret_words(
    command: str, rules: SecretRules, depth: int = 0, notes: str | None = None
) -> list[str]:
    "."






    plain, named = _text_heredocs(command, notes)
    text = _ansi_c(plain)
    words = [*shell_words(text), *named]
    words += [word[1:] for word in words if word.startswith("$") and len(word) > 1]
    if '$"' in text:
        words += shell_words(text.replace('$"', '"'))
    if depth < MAX_NESTING:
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





TEXT_SUBCOMMANDS = {
    "git": ("commit", "tag", "notes", "interpret-trailers", "stripspace"),
    "gh": ("pr", "issue", "release", "gist", "api"),
}
PIPE_PIECES = re.compile(r"\|\||&&|[;&|\n]")

PATH_NAME = re.compile(r"""[/'"`]([^\s/'"`()\[\],;]+)""")

NOT_PLAIN = re.compile(r"[(){}`]")

REDIRECT = re.compile(r">>?\|?\s*(\S*)")



PLAIN_TARGET = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]*")
FD_TARGET = re.compile(r"&(?:\d+|-)")

PATH_FLAGS = ("--stdin-paths", "--pathspec-from-file")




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

READER_NAMES = ("cat", "tee")
NOTES_ENDINGS = (".md", ".txt")
JOINS_NOTES = ("", "&&", ";", "\n")
NOT_IN_TARGET = re.compile(r"[$`\\*?\[\]{}\x00-\x1f\x7f]")
PLAIN_NOTES = "notes.md"
TEE_OPTIONS = ("-a", "-i", "--append")
LAUNCHER_ENDINGS = ("/specone", "/specone.cmd")


def _plain_target(target: str) -> bool:
    "."
    if target in ("-", "/dev/null") or FD_TARGET.fullmatch(target):
        return True
    if _reader_name(target):
        return False
    return bool(PLAIN_TARGET.fullmatch(target)) and "/." not in target


def _reader_name(target: str) -> bool:
    "."
    return posixpath.basename(target).lower().split(".", 1)[0] in READER_NAMES


def _path_flag(word: str) -> bool:
    "."
    name = word.split("=", 1)[0]
    return name.startswith("--") and len(name) > 2 and any(f.startswith(name) for f in PATH_FLAGS)


def _words(piece: str) -> list[str] | None:
    "."




    try:
        return shlex.split(REDIRECT.sub(" ", piece))
    except ValueError:
        return None


def _text_reader(piece: str) -> bool:
    "."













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
    "."
    rest = iter(words)
    for word in rest:
        if first == "git" and word == "-C":
            next(rest, None)
        elif first == "git" and word in GIT_PLAIN_FLAGS:
            continue
        elif word.startswith("--") and "=" in word and not word.startswith(CHANGES_PROGRAM):
            continue
        elif word.startswith("-"):
            return None
        else:
            return word
    return None


def _writes_file(piece: str) -> bool:
    "."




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
    "."
    path = word.text
    if word.raw and not _absolute(path):
        return False
    if not word.raw and call[word.start + 1 : word.end - 1] != path:
        return False
    if not path or path.startswith(("~", "-")) or NOT_IN_TARGET.search(path):
        return False
    hidden = any(part.startswith(".") for part in path.split("/"))
    return not (hidden or path.endswith("/") or _reader_name(path))


def _cli_launchers(words: Iterable[guard_text.Word], cwd: str) -> set[str]:
    "."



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
    "."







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
    for word in filter(lambda word: _notes_target(word, call), targets):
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
    "."
    return (
        guard_text.known_options(command, guard_text.BESIDE_NOTES)
        and command.before in JOINS_NOTES
        and command.after in JOINS_NOTES
        and all(mark == "<" for mark, _ in command.redirects)
    )


def _text_heredocs(command: str, notes: str | None = None) -> tuple[str, list[str]]:
    "."


















    if "<<" not in command or len(command) > MAX_COMMAND:
        return command, []
    text, _, docs = _heredoc_scan(command)


    checked = [w for _, _, a, b, _ in docs for w in re.split(r"[\s'\"]+", command[a:b]) if w]
    if "\r" in command or not all(exact for *_, exact in docs):
        return command, checked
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
    ):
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
    "."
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
            if depth or len(cuts) == 1:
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


MAX_BRACE_PART = 4096
MAX_BRACE_FREE = 4
FOLDER_SAMPLES = tuple(
    dict.fromkeys(
        p.strip("/").split("/")[0] for p in DENYLIST if "/" in p.strip("/") or p.endswith("/")
    )
)


def _brace_parts(word: str) -> list[str]:
    "."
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
    "."
    samples = (*_samples(rules.adding), *FOLDER_SAMPLES)
    for part in _brace_parts(word.strip("'\"").replace("\\", "/").lower()):
        if "{" not in part:
            continue
        free = part.count("*") + part.count("{")
        if len(part) > MAX_BRACE_PART or free > MAX_BRACE_FREE:

            flat = INNER_BRACES.sub(_range_star, part).translate(BRACE_MARKS)
            hit = next((s for s in samples if _in_order(s, flat)), None)
        else:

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
DIGITS_MARK = "\0"


def _range_star(braces: re.Match[str]) -> str:
    "."
    if NUMBER_RANGE.fullmatch(braces[0]):
        return DIGITS_MARK
    return "*" if ".." in braces[0] else braces[0]


def _in_order(sample: str, text: str) -> bool:
    "."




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
    "."




    return NOT_DRIVE_COLON.split(word)




PATTERN_KEYS = {("Grep", "glob"), ("Glob", "pattern")}
FOLDER_KEYS = {("Grep", "path"), ("Glob", "path")}


MAX_RESOLVED_WORDS = 200


def _resolved(words: list[str], cwd: str) -> list[str]:
    "."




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



CODE_NAMES = frozenset({"process.env", "import.meta.env", "Deno.env", "Bun.env"})


def _entry_names(full: str, rules: SecretRules) -> bool:
    "."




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
    "."






    plain = word.strip().strip("'\"")
    for piece in dict.fromkeys([plain, plain.split("=", 1)[-1]]):


        dot = dots and piece.endswith("\\.") and not piece.endswith("\\.\\.")
        stem = piece[:-2] if dot else piece
        bare = plain[: len(plain) - len(piece)] + stem
        parts = stem.split()
        name = parts[-1] if parts else ""
        code = windows_name(name)
        if name[len(code) :].strip(". :"):
            continue
        if code not in CODE_NAMES or any(
            os.path.lexists(_full(path, cwd)) for path in (code, name, piece, plain, stem, bare)
        ):
            continue
        if any(_entry_names(_full(path, cwd), rules) for path in {code, name}):
            continue
        rest = bare[: len(bare) - len(name)] + "x"
        if secret_name(rest, cwd, rules) is None:
            return True
    return False


def named_secret(
    tool: str, tool_input: dict[str, Any], cwd: str = "", rules: SecretRules | None = None
) -> str | None:
    "."








    rules = _rules(rules)
    command = tool_input.get("command")
    direct = tool in COMMAND_TOOLS and tool != "PowerShell" and ICASE_KEY not in tool_input
    found = _named_secret(tool, tool_input, cwd, rules, cwd if direct else None)
    if found and direct and isinstance(command, str):
        rest = guard_text.without_text(command, cwd, MAX_COMMAND)
        if rest is not None:
            return _named_secret(tool, {"command": rest}, cwd, rules, cwd)
    return found


def _named_secret(
    tool: str, tool_input: dict[str, Any], cwd: str, rules: SecretRules, notes: str | None
) -> str | None:
    "."
    values: Iterable[tuple[Any, bool, bool]]
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        words: list[str] = []
        if isinstance(command, str):
            words = _bash_secret_words(command, rules, notes=notes)
        if tool == "PowerShell" and isinstance(command, str):




            words += _bash_secret_words(powershell_command(command), rules)
        if isinstance(command, str) and "release" in command.partition("gh")[2]:

            words += [word.split("#", 1)[0] for word in words if "#" in word]
        words = list(dict.fromkeys(words))


        changes = PS_CHANGES_FOLDER if tool == "PowerShell" else CHANGES_FOLDER
        allow = not (isinstance(command, str) and changes.search(command))
        if allow:
            bash = tool != "PowerShell"
            exempt = {word for word in words if _code_name_word(word, cwd, rules, bash)}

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

                parts = _glob_list(value)
                paths += [(part, allow, is_folder) for part in parts if part and part != value]
            if not isinstance(value, str) or "{" not in value or allow:
                continue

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



MERGE_DRIVER = "state merge"
HUMAN_ONLY = {
    ("approve",): "approve",
    ("findings", "waive"): "findings waive",
    ("findings", "accept"): "findings accept",
    ("audit", "waive"): "audit waive",
    ("owner",): "owner",

    ("state", "merge"): MERGE_DRIVER,
    ("upgrade",): "upgrade",
}

SLASH_COMMANDS = {
    "approve": f"`{USAGES['approve']}`",
    "findings waive": f"`{USAGES['waive']}`",
    "findings accept": f"`{USAGES['waive']}`",
    "audit waive": f"`{ADVISORY_USAGE}`",
}

RAW_AUDIT_WAIVE = re.compile(r"\baudit\s+waive\b")
ALL_SLASH = f"`{SLASH['approve']}` or `{SLASH['waive']}`"
OWNER_SUB = re.compile(r"\bowner\s+(approve|waive|accept)\b")
VALUE_FLAGS = ("--root",)
GLOBAL_FLAGS = (*VALUE_FLAGS, "--json")
HELP_WORDS = ("-h", "--help")
PROOF_FILES = ("state.json", "review.sarif")

WAIVER_STORE = "audit-waivers.toml"
WRITE_GUARDED = (*PROOF_FILES, WAIVER_STORE)

OPERATOR = re.compile(r"<<<|<<|>>|\$\(|[()`<>]")
REDIRECTS = ("<<<", "<<", ">>", "<", ">")
WRITES = (">>", ">")
SPECONE_WORD = re.compile(r"\bspecone\b", re.IGNORECASE)
RAW_KEYWORD = re.compile(r"\b(approve|waive|accept|owner|upgrade|state\s+merge)\b|--force(?![\w-])")
RAW_QUOTES = re.compile(r"[\\\"']")
RAW_VARIABLE = re.compile(r"\$(?:[A-Za-z_0-9@*]|\{[A-Za-z_0-9@*])")
RAW_HUMAN_WORD = re.compile(r"\b(approve|waive|accept|owner|state\s+merge)\b")


GH_REVIEW = "gh pr review --approve"
GH_API = "gh api review event APPROVE"
GH_VALUE_FLAGS = ("-R", "--repo", "-b", "--body", "-F", "--body-file")
GH_VALUE_LETTERS = "bFR"


RAW_GH = re.compile(r"(?<![\w.-])gh(?:\.exe)?(?![\w.-])", re.IGNORECASE)
RAW_PR = re.compile(r"\bpr\b")
RAW_REVIEW = re.compile(r"\breview\b")
RAW_APPROVE_FLAG = re.compile(r"(?<!\S)-(?:-approve\b|[A-Za-z]*a)")
RAW_API = re.compile(r"\bapi\b")

EVENT_APPROVE = re.compile(r"\bevent\s*[:=]\s*approve\b", re.IGNORECASE)




REVIEW_TARGET = re.compile(
    r"pulls/[^/\s]+/reviews\b|\b(?:add|submit)PullRequestReview\b", re.IGNORECASE
)
API_WRITE = re.compile(
    r"(?<!\S)-(?:[fF]|-field|-raw-field|-input)|\bPOST\b|\bmutation\b", re.IGNORECASE
)
EVENT_OTHER = re.compile(r"\bevent\s*[:=]\s*(?:comment|request_changes)\b", re.IGNORECASE)


TOO_COMPLEX = "a command too complex to check"

ANSI_C_ESCAPE = re.compile(
    r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|c.|.)", re.DOTALL
)
ANSI_C_LETTERS = {
    "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n",
    "r": "\r", "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?",
}
LINE_BREAK = re.compile(r"[\n\r\v\f\x85\u2028\u2029]")
QUOTED_BRACE = re.compile(r"['\"\\\\][{},]|[{},]['\"]")
RAW_ANSI_C = re.compile(r"\$'[^']*\\")
MAX_BRACE_WORDS = 256
MAX_BRACE_MARKS = 2048
MAX_BRACE_STEPS = 1024
MAX_DIGITS = 18
BRACE_MARK = re.compile(r"[{},]")
SEQUENCE = re.compile(
    r"(?P<a>-?\d+)\.\.(?P<b>-?\d+)(?:\.\.(?P<s>-?\d+))?"
    r"|(?P<x>[A-Za-z])\.\.(?P<y>[A-Za-z])(?:\.\.(?P<t>-?\d+))?"
)
CLI_SUFFIXES = (".cmd", ".exe", ".bat", ".py")


def _ansi_c_char(match: re.Match[str]) -> str:
    "."
    code = match.group(1)
    head = code[0]
    if head in "xuU" and len(code) > 1:
        value = int(code[1:], 16)
        return chr(value) if value <= 0x10FFFF else match.group(0)
    if head in "01234567":
        return chr(int(code, 8) & 0xFF)
    if head == "c" and len(code) == 2:
        return chr(ord(code[1]) & 0x1F)
    return ANSI_C_LETTERS.get(code, match.group(0))


def _ansi_c(command: str) -> str:
    "."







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
    "."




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
    "."
    found = SEQUENCE.fullmatch(inner)
    if found is None:
        return None
    if max(len(found[k] or "") for k in ("a", "b", "s", "t")) > MAX_DIGITS:
        return [""] * (MAX_BRACE_WORDS + 1)
    if found["a"] is not None:
        first, last, step = int(found["a"]), int(found["b"]), int(found["s"] or 1)
        render: Callable[[int], str] = str
    else:
        first, last, step = ord(found["x"]), ord(found["y"]), int(found["t"] or 1)
        render = chr
    step = abs(step) or 1
    direction = 1 if last >= first else -1
    count = abs(last - first) // step + 1
    count = min(count, MAX_BRACE_WORDS + 1)
    return [render(first + direction * step * i) for i in range(count)]


def _expand(word: str, budget: list[int]) -> list[str] | None:
    "."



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
    "."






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
    "."





    name = word.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    for suffix in CLI_SUFFIXES:
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return name == "specone"


def _raw_human_only(part: str) -> str | None:
    "."




    for raw in part.split("\n"):

        line = RAW_QUOTES.sub("", raw)
        first = SPECONE_WORD.search(line)
        if first is None:
            continue
        found = RAW_KEYWORD.search(line, first.end())
        if found:
            return found.group(0)
    return None


def _raw_variable_human_only(part: str) -> str | None:
    "."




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
    "."
    for raw in part.split("\n"):
        line = RAW_QUOTES.sub("", raw)
        gh = RAW_GH.search(line)
        pr = RAW_PR.search(line, gh.end()) if gh else None
        review = RAW_REVIEW.search(line, pr.end()) if pr else None
        if review and RAW_APPROVE_FLAG.search(line, review.end()):
            return True
    return False


def _gh_api_approves(command: str) -> bool:
    "."





    text = RAW_QUOTES.sub("", command)
    gh = RAW_GH.search(text)
    if gh is None or RAW_API.search(text, gh.end()) is None:
        return False
    if EVENT_APPROVE.search(text) is not None:
        return True
    writes_review = REVIEW_TARGET.search(text) is not None and API_WRITE.search(text) is not None
    return writes_review and EVENT_OTHER.search(text) is None


def _approve_flag(flag: str) -> bool:
    "."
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
            return False
    return False


def _gh_alias_approves(expansion: str) -> bool:
    "."
    if human_only(expansion.removeprefix("!")) is not None:
        return True
    try:
        return _gh_review_approves(["gh", *shlex.split(expansion)])
    except ValueError:
        return _raw_gh_review("gh " + expansion)


def _is_gh(word: str) -> bool:
    "."
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(".exe") == "gh"


def _gh_review_approves(words: list[str], gh_in_part: bool = False) -> bool:
    "."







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



IN_PLACE = re.compile(r"^-[nrsEplae0]*i|^--in-place")

CLOBBER = re.compile(r">\||>&(?![0-9-])|&>")


MAX_COMMAND = 64_000

TRUNCATE_VALUE_FLAGS = ("-s", "--size", "-r", "--reference")
LN_VALUE_FLAGS = ("-S", "--suffix")
RSYNC_VALUE_FLAGS = ("-e", "--rsh", "-f", "--filter", "--exclude", "--include")
GIT_VALUE_FLAGS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace")
RAW_REDIRECT = re.compile(r">>?\s*['\"]?([^\s'\";&|<>()]+)")


HEREDOC_WORD_END = " \t\n;&|<>()"
PLAIN_DELIMITER = re.compile(r"[A-Za-z0-9_]+")


def _heredocs(command: str) -> tuple[str, tuple[str, ...]]:
    "."
    text, bodies, _ = _heredoc_scan(command)
    return text, bodies


@functools.lru_cache(maxsize=32)
def _heredoc_scan(
    command: str,
) -> tuple[str, tuple[str, ...], tuple[tuple[int, int, int, int, bool], ...]]:
    "."













    if "<<" not in command:
        return command, (), ()
    kept: list[str] = []
    bodies: list[str] = []
    docs: list[tuple[int, int, int, int, bool]] = []
    starts: list[int] = []
    stack = ["c"]
    pending: list[tuple[str, bool, bool]] = []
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
            stop = command.find("\n", index)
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
    "."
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
    "."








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
            current.append(char)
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


MAX_NESTING = 3


def _close_paren(text: str, index: int) -> int:
    "."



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
    "."








    if "$(" not in command and "`" not in command:
        return []
    text, bodies = _heredocs(command)
    found = _substitutions(text)
    for body in bodies:
        found += _substitutions(body, body=True)
    return found


def _substitutions(command: str, body: bool = False) -> list[str]:
    "."
    found: list[str] = []
    index = 0
    size = len(command)
    double = body
    while index < size:
        char = command[index]
        if char == "\\":
            index += 2
            continue
        if not double and command.startswith("$'", index):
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
            closing = command.find("\n", index)
            index = size if closing < 0 else closing
            continue
        if char == '"' and not body:
            double = not double
        elif double and command.startswith("$(", index):
            end = _close_paren(command, index + 2)
            inner = command[index + 2 : end]
            if CASE_WORD.search(inner):
                found.append(command[index + 2 :])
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
    "."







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
            pending = None
            segments.append(([], []))
            groups.append(token[-1])
        elif pending is not None:
            if pending in WRITES and not token.startswith("&"):
                writes.append(token)
            pending = None
        elif token in REDIRECTS:
            if words and words[-1].isdigit():
                words.pop()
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



PWD_WORD = re.compile(r"\$\(\s*pwd\s*\)|`\s*pwd\s*`")


def _drop_comment(part: str) -> str:
    "."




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
    "."
    return name == "specone" or name.startswith("specone.")


def _main_file(word: str) -> bool:
    "."
    return word.replace("\\", "/").lower().split("/")[-2:] == ["specone", "__main__.py"]


def _cli_starts(words: list[str]) -> list[int]:
    "."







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

        python = python or word.replace("\\", "/").rsplit("/", 1)[-1].lower().startswith("py")
    return starts


def _module_word(name: str, python: bool) -> bool:
    "."




    return name == "specone" or (python and _specone_module(name))



WRAPPERS = frozenset(
    {
        "env", "command", "exec", "sudo", "nohup", "time", "timeout", "nice", "xargs", "uvx",
        "stdbuf", "ionice", "busybox",
    }
)

VARIABLE_WRAPPERS = WRAPPERS | {"doas", "setsid"}
FOLDER_FLAGS = ("-C", "--chdir")
RUN_WRAPPERS = frozenset({"uv", "pipx", "poetry"})

KEYWORDS = frozenset({"if", "then", "else", "elif", "while", "until", "do", "!", "{", "builtin"})
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*", re.DOTALL)
PYTHON = re.compile(r"python(?:3(?:\.\d+)?)?")
PYTHON_VALUE_FLAGS = ("-X", "-W")
PYTHON_MODULE_FLAG = re.compile(r"-[bBdEhiIOPqRsSuvVx]*m(.*)", re.DOTALL)


def _python_module_start(words: list[str], index: int) -> int | None:
    "."



    while index < len(words):
        word = words[index]
        module = PYTHON_MODULE_FLAG.fullmatch(word)
        if module:
            if module[1]:
                return index + 1 if _specone_module(module[1]) else None
            follows = words[index + 1] if index + 1 < len(words) else ""
            return index + 2 if _specone_module(follows) else None
        if not word.startswith("-"):
            return index + 1 if _main_file(word) or _cli_name(word) else None
        index += 2 if word in PYTHON_VALUE_FLAGS else 1
    return None


def _command_start(words: list[str]) -> int | None:
    "."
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
    "."












    index = start
    after_option = duration = False
    fallback: int | None = None
    wrappers = VARIABLE_WRAPPERS if variables else WRAPPERS
    while index < len(words):
        word = words[index]
        name = word.replace("\\", "/").rsplit("/", 1)[-1]
        option = wrapped and word.startswith("-") and len(word) > 1

        value = variables and wrapped and (after_option or duration) and not option
        variable = variables and _variable_name(word)
        if variable and seen is not None:
            seen.append(index)
        if (variable and not value) or (not value and (_cli_name(word) or PYTHON.fullmatch(name))):
            return index
        if variable and fallback is None:
            fallback = index
        if fallback == index - 1 and word.split("=", 1)[0] in GLOBAL_FLAGS:
            return fallback
        if option:
            after_option = True
        elif not wrapped and word in KEYWORDS:
            pass
        elif ASSIGNMENT.fullmatch(word):
            after_option = False
        elif name in wrappers:
            wrapped, after_option, duration = True, False, name == "timeout"
        elif name in RUN_WRAPPERS and index + 1 < len(words) and words[index + 1] == "run":
            wrapped, after_option, duration = True, False, False
            index += 1
        elif wrapped and (after_option or duration):
            duration = duration and after_option
            after_option = False
        elif fallback is not None and name not in RUNNER_PREFIXES and name not in RUN_WRAPPERS:
            return fallback
        else:
            return index
        index += 1
    return fallback






VARIABLE_WORD = re.compile(
    r"\$(?:([A-Za-z_][A-Za-z0-9_]*|[0-9@*])"
    r"|\{([A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*])(?:\[[^\]]*\])?\})"
)
DECLARE_WORDS = frozenset({"export", "declare", "local", "readonly", "typeset"})
VARIABLE_CLI = "the specone CLI kept in a shell variable"


def _variable_name(word: str) -> str | None:
    "."
    found = VARIABLE_WORD.fullmatch(word)
    return (found[1] or found[2]) if found else None


def _cli_assignments(words: list[str]) -> list[str]:
    "."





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
    "."
    return value.replace("\\", "/").rsplit("/", 1)[-1] == "specone"




RUNNER_PREFIXES = frozenset({"eval", "flock"})
FLOCK_VALUE_FLAGS = ("-w", "--wait", "--timeout", "-E", "--conflict-exit-code")


def _variable_command(words: list[str], seen: list[int] | None = None) -> int | None:
    "."









    index = _command_index(words, variables=True, seen=seen)
    while index is not None:
        if _variable_name(words[index]):
            return index
        runner = words[index].replace("\\", "/").rsplit("/", 1)[-1]
        in_run = runner in RUN_WRAPPERS
        if in_run:
            try:
                index = words.index("run", index + 1) + 1
            except ValueError:
                return None
        elif runner in RUNNER_PREFIXES:
            index += 1
            lock = runner == "flock"
            while index < len(words) and (words[index].startswith("-") or lock):
                if not words[index].startswith("-"):
                    lock = False
                elif runner == "flock" and words[index] in FLOCK_VALUE_FLAGS:
                    index += 1
                index += 1
        else:
            return None

        index = _command_index(words, index, variables=True, wrapped=in_run, seen=seen)
    return None


def _runs_variable(words: list[str], names: Container[str], prefix: list[str]) -> bool:
    "."




    seen: list[int] = []
    _variable_command(words, seen)
    evals = (i for i, w in enumerate(words) if w.replace("\\", "/").rsplit("/", 1)[-1] == "eval")
    first = next(evals, len(words))
    return any(
        (name := _variable_name(words[index])) in names or (name in prefix and first < index)
        for index in seen
        if index == 0 or words[index - 1] not in FOLDER_FLAGS
    )





COMMAND_NAMES = frozenset(
    {
        "adopt", "amend", "approve", "audit", "branch", "context", "findings", "guard",
        "handoff", "init", "knowledge", "lane", "map", "metrics", "new", "next", "owner",
        "pr", "stack", "state", "status", "superpowers", "testrun", "trace", "upgrade",
        "validate",
    }
)


def _command_names() -> frozenset[str]:
    "."
    return COMMAND_NAMES


def _command_words(words: list[str], start: int, end: int) -> list[tuple[int, str]]:
    "."




    names: list[tuple[int, str]] = []
    skip = False
    for index in range(start, end):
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
    "."




    seen: list[int] = []
    _variable_command(words, seen)

    variables = [i + 1 for i in seen if i == 0 or words[i - 1] not in VALUE_FLAGS]



    words = [word[1:] if word.startswith("$") and len(word) > 1 else word for word in words]
    helps = [index for index, word in enumerate(words) if word in HELP_WORDS]
    dashes = [index for index, word in enumerate(words) if word == "--"]

    def help_from(start: int) -> int | None:
        "."



        at = bisect.bisect_left(helps, start)
        dash = bisect.bisect_left(dashes, start)
        if at == len(helps) or (dash < len(dashes) and dashes[dash] < helps[at]):
            return None
        return helps[at]

    forces = [i for i, w in enumerate(words) if w == "--force" or w.startswith("--force=")]

    def force_from(start: int) -> int | None:
        "."




        at = bisect.bisect_left(forces, start)
        dash = bisect.bisect_left(dashes, start)
        if at == len(forces) or (dash < len(dashes) and dashes[dash] < forces[at]):
            return None
        return forces[at]

    command = _command_start(words) if forces else None
    if command is not None and force_from(command) is not None and help_from(command) is None:
        return "--force"
    starts = _cli_starts(words)
    named_starts = list(starts)
    known = set(starts)
    variables = [start for start in variables if start not in known]
    for start in variables:
        bisect.insort(starts, start)
    for start in starts:


        after = bisect.bisect_right(named_starts, start)
        end = named_starts[after] - 1 if after < len(named_starts) else len(words)
        names = _command_words(words, start, end)
        if forces and names and names[0][1] in _command_names():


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
            continue
        if found:
            return found
    return None


def human_only(command: str) -> str | None:
    "."
    try:
        return _human_only(command)
    except (ValueError, RecursionError, OverflowError, MemoryError):
        if "specone" in command.lower() or _raw_gh_review(command):
            return TOO_COMPLEX
        return None


class _CliNames:
    "."





    def __init__(self, outer: _CliNames | None = None) -> None:
        self.own: set[str] = set()
        self.outer = outer
        self.named: bool = outer is not None and outer.named

    def __contains__(self, name: object) -> bool:
        return name in self.own or (self.outer is not None and name in self.outer)

    def __bool__(self) -> bool:
        return bool(self.own) or bool(self.outer)


def _human_only(command: str, depth: int = 0, outer: _CliNames | None = None) -> str | None:
    "."














    if _gh_api_approves(command):
        return GH_API
    if len(command) > MAX_COMMAND:
        if "specone" in command.lower() or _raw_gh_review(command):
            return "a command too long to check"
        if _http_approves_text(command):
            return GH_API
        return _raw_variable_human_only(command)
    budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]
    cli_names = _CliNames(outer)
    cli_names.named = cli_names.named or SPECONE_WORD.search(command) is not None
    state = [False]
    checked: dict[str, int] = {}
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
    for inner in quoted_substitutions(command):
        if checked.get(inner, 0):
            checked[inner] -= 1
            continue
        found = _substitution_human_only(inner, depth, cli_names, state)
        if found:
            return found

    return VARIABLE_CLI if state[0] else None


def _part_human_only(
    part: str, budget: list[int], cli_names: _CliNames, state: list[bool]
) -> str | None:
    "."
    segments = _segments(part)
    specone_part = SPECONE_WORD.search(part) is not None
    if specone_part and RAW_ANSI_C.search(part):


        return TOO_COMPLEX
    if specone_part and QUOTED_BRACE.search(part) and RAW_KEYWORD.search(part):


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
            or (GH_API if _http_approves_text(part) else None)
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
        if _raw_http_approves(words):
            return GH_API

        same = _cli_assignments(words)
        if cli_names or same:
            state[0] = state[0] or _runs_variable(words, cli_names, same)
        cli_names.own.update(same)
    return None


def _substitution_human_only(
    inner: str, depth: int, cli_names: _CliNames, state: list[bool]
) -> str | None:
    "."
    if depth >= MAX_NESTING:
        return TOO_COMPLEX if "specone" in inner.lower() or _raw_gh_review(inner) else None
    found = _human_only(inner, depth + 1, cli_names)
    if found == VARIABLE_CLI:
        state[0] = True
        return None
    return found


def _guarded_names(name: str) -> tuple[set[str], set[str]]:
    "."




    names = {name}
    if "{" in name:
        expanded = _expand_words([name], [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS])
        names.update(expanded or [name.translate(BRACE_MARKS)])
    _folder_work().spend(len(names) - 1)
    globs = [n for n in names if any(char in n for char in GLOB_CHARS)]
    reached = {g for g in WRITE_GUARDED for n in globs if _glob_match(g, n)}
    return names & set(WRITE_GUARDED), reached


def _proof_file(value: str, cwd: str) -> str | None:
    "."





    if value[:1] in (SELF_ONLY, CHMOD):
        return _self_file(value[1:], cwd)
    if value.startswith(RESTORED):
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
    real = _realpath(raw)
    reals = [real]
    if WINDOWS:
        reals.append(_links_first(raw))
    for one in reals:
        if one and one != full and _proof_name(one.replace("\\", "/"), ""):
            return path
    return None



SELF_FILES = (".specone/bin/specone", ".specone/bin/specone.cmd", ".github/hooks/specone.json")
SELF_PARTS = tuple(tuple(name.split("/")) for name in SELF_FILES)
SELF_ONLY = "\1"
CHMOD = "\5"
RESTORED = "\2"


ICASE_NAME = "PATHSPECS"
ICASE_KEY = "\0icase"


def _self_parts(path: str) -> bool:
    "."




    every = path.lower().split("/")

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
    "."
    return _glob_match(name, glob) and (glob.startswith(".") or not name.startswith("."))


def _self_file(value: str, cwd: str) -> str | None:
    "."



    path = value.strip().strip("'\"").replace("\\", "/")
    if not path:
        return None
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    names = [full]
    if "{" in full:
        budget = [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]
        names = _expand_words([full], budget) or [full.translate(BRACE_MARKS)]
        _folder_work().spend(len(names))
    if not any(char in path for char in "*?[{"):
        real = _realpath(_home(full))
        if real and real != full:
            names.append(real.replace("\\", "/"))
    return full if any(_self_parts(name) for name in names) else None



SELF_FOLDERS = (
    (".specone", "bin/specone"),
    (".github", "hooks/specone.json"),
    (".github/hooks", "specone.json"),
)
REMOVED = "\3"
NAMED = "\4"
CLEAR = NAMED + "\6"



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

UNCLEAR_PROGRAMS = re.compile(
    r"xargs|parallel|find|fd|eval|exec|source|\.|env|sudo|doas|command|builtin|nohup|nice|time"
    r"|timeout|stdbuf|ionice|busybox|su|trap|coproc|for|foreach|while|until|select|case|do|done|if|then|elif"
    r"|else|fi|function|(?:set-)?alias|sal|nal|unalias|pushd|popd|(?:push|pop)-location|iex"
    r"|invoke-expression|cmd|pwsh|powershell"
)
SHELL_WORD = re.compile(r"(?:.*/)?(?:ba|z|da|k|fi|c|tc)?sh(?:\.exe)?", re.IGNORECASE)

LINK_PROGRAMS = re.compile(
    r"ln|link|mklink|new-item|ni|cp|mv|copy|move|cpi|mi|copy-item|move-item|install|rsync|ditto"
    r"|robocopy|tar|bsdtar|cpio|unzip"
)
LINK_TEXT = re.compile(r"\bln\b|symlink|symbolic|junction|hardlink|mklink", re.IGNORECASE)


def _clear_copies(command: str, shell: bool) -> dict[tuple[str, ...], list[str]]:
    "."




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
                return {}
            steps.append((mark, depth, []))
        elif token["word"] or token["out"]:
            if before == ")":
                return {}
            last.append(token.group())
    clear: dict[tuple[str, ...], list[str]] = {}
    brought: dict[str, tuple[str, ...]] = {}
    linked, loops = False, 0
    again = any(raw[:1] == ["do"] for *_, raw in steps)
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
    "."
    program = words[0].rsplit("/", 1)[-1].lower().removesuffix(".exe")
    if UNCLEAR_PROGRAMS.fullmatch(program) or not re.fullmatch(r"[\w./:+@%=-]+", words[0]):
        return True
    for index, word in enumerate(words):
        if word.lower() in ("xargs", "eval", *CD_PROGRAMS):
            return True
        if SHELL_WORD.fullmatch(word):
            after = "".join(words[index + 1 : index + 2])
            return before == "|" or not after or after[0] in "-+"
    return False


def _clear_names(tool: str, args: list[str], shell: bool) -> list[str]:
    "."
    if shell:
        args = [word for word in args if not PS_CLEAR_FLAGS.fullmatch(word)]
    else:
        while args and CLEAR_FLAGS[tool].fullmatch(args[0]):
            args = args[1:]
        if args[:1] == ["-t"] and tool != "git":
            args = [*args[2:], *args[1:2]]
    if len(args) < 2 or any(word[:1] in ("", "-") for word in args):
        return []
    names: list[str] = []
    for word in _expand_words(args[:-1], [MAX_BRACE_WORDS, MAX_BRACE_STEPS, MAX_BRACE_MARKS]) or []:
        for part in {word, *word.split(",")} if shell else [word]:
            plain = CLEAR_SOURCE.fullmatch(part)
            names.append(_made_name(part.rsplit("/", 1)[-1]) if plain else "")
    _folder_work().spend(len(names))
    exact = [name for name in names if not set(GLOB_CHARS) & set(name)]
    clear = all(names) and len(set(exact)) == len(exact)
    return names if clear and not set("*?[{") & set(args[-1]) else []


def _made_name(name: str) -> str:
    "."
    return name.casefold().rstrip(" .")


def _folder_targets(words: list[str]) -> list[str]:
    "."
    names = _folder_work().clear.get(tuple(words))
    found = _marked_folders(words)
    return ["\n".join([CLEAR + t[1:], *names]) if names and t[:1] == NAMED else t for t in found]


def _marked_folders(words: list[str]) -> list[str]:
    "."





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
    if moves and folder:
        return [REMOVED + arg for arg in args] + [NAMED + folder[0]]
    if moves:
        return [REMOVED + arg for arg in args[:-1]] + [NAMED + arg for arg in args[-1:]]
    if tool in ("cp", "ln") or tool in PS_COPIES:
        unsure = "--" in words or any(map(_value_flag, words[1:]))
        last = args[-1:] if not folder or unsure else []
        return [NAMED + target for target in [*folder, *last]]
    return []


def _target_folder(args: list[str]) -> list[str]:
    "."




    found: list[str] = []
    for values in (True, False) if any(map(_value_flag, args)) else (False,):
        skip = False
        for index, word in enumerate(args):
            if word == "--" and not skip:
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
    "."





    return _held_file(value, cwd, SELF_FILES, SELF_FOLDERS, os.path.lexists)


def _shared_folder(value: str, cwd: str) -> str | None:
    "."
    folders = tuple((name.split("/")[0], name.split("/")[1]) for name in SHARED_HOOK_NAMES)
    return _held_file(value, cwd, SHARED_HOOK_NAMES, folders, _holds_hook)


def _held_file(
    value: str,
    cwd: str,
    files: tuple[str, ...],
    folders: tuple[tuple[str, str], ...],
    held: Callable[[str], bool],
) -> str | None:
    "."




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
        guarded = f"{root}/{rel}"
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
    "."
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
    "."
    target, *names = value[len(CLEAR) :].split("\n")
    work = _folder_work()
    if (cwd, target, files) not in work.tops:
        found = _held_file(NAMED + target, cwd, files, folders, held)
        place = posixpath.normpath(_join(cwd, target))
        own = [file for file in files if held(f"{place}/{file}")]
        found = found or next((f"{place}/{file}" for file in own), None)
        rels = [file for file in files if found and held(f"{_project_root(cwd)}/{file}")]
        tops: dict[str, str] = {}
        with contextlib.suppress(OSError, ValueError):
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
            tops.pop(top, None)
    return None


def _guarded_tops(place: str, cwd: str, found: str, rels: list[str]) -> dict[str, str]:
    "."




    root, real = _project_root(cwd), _realpath(place)
    if not root or not real or not os.path.isdir(real) or _is_link(place.rstrip("/")):
        return {}
    work = _folder_work()
    paths = [f"{_realpath(root) or root}/{file}" for file in rels]
    for base in {root, _project_root(real)}:
        files = ["specs/x", *(file[len(base) + 1 :] for file in _guarded_files(base))]
        paths += [f"{_realpath(base) or base}/{file}" for file in files]
    tops: dict[str, str] = {}
    entries = list(os.scandir(real))
    work.spend((len(entries) + len(paths)) // 8)
    for entry in entries:
        if _entry_link(entry):
            if _leads_to_guard(entry.path, cwd):
                tops[_made_name(entry.name)] = ""
        elif entry.is_dir():
            tops[_made_name(entry.name)] = entry.path
    above = real.rstrip("/").casefold() + "/"
    held = [path.casefold()[len(above) :] for path in paths if path.casefold().startswith(above)]
    start = posixpath.normpath(place) + "/"
    held += [found[len(start) :].casefold()] if found.startswith(start) else []

    return {**tops, **{path.split("/")[0]: "" for path in held}, "..": ""}


def _entry_link(entry: os.DirEntry[str]) -> bool:
    "."
    return entry.is_symlink() or (WINDOWS and _is_link(entry.path))


def _leads_to_guard(link: str, cwd: str) -> bool:
    "."
    _folder_work().spend(TARGET_STEPS)
    root = _project_root(cwd)
    home = f"{_realpath(root) or root}/".casefold()
    to = (_realpath(link) or home).casefold().rstrip("/")
    guarded = {file.split("/")[0] for file in (*SELF_FILES, *SHARED_HOOK_NAMES, "specs")}
    return bool(guarded & set(to.split("/"))) or home.startswith(to + "/")


def _links_below(folder: str, cwd: str) -> bool:
    "."
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return True
    _folder_work().spend(TARGET_STEPS + len(entries) // 8)
    return any(_entry_link(entry) and _leads_to_guard(entry.path, cwd) for entry in entries)


def _guarded_files(cwd: str) -> list[str]:
    "."




    root = _project_root(cwd)
    if not root:
        return []
    known = _folder_work().guarded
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


MAX_GUARDED = 2000


def _project_root(cwd: str) -> str:
    "."
    if not cwd or not _absolute(cwd):
        return ""
    try:
        found = secrets.find_project(cwd, _folder_work().projects)
    except (OSError, ValueError):
        found = None
    return (str(found) if found else cwd).replace("\\", "/").rstrip("/")


def _restored_guarded(value: str, cwd: str) -> str | None:
    "."




    path = value.strip().strip("'\"").replace("\\", "/")
    if not path:
        return None
    if path.startswith(":"):
        return path
    if _self_file(path, cwd) or _proof_name(path, cwd):
        return path
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path) if cwd else path)
    glob = any(char in path for char in GLOB_CHARS)
    files, below = _guarded_files(cwd), full.rstrip("/") + "/"
    _folder_work().spend(len(files) // (2 if glob else 8))
    for guarded in files:
        if guarded == full or guarded.startswith(below):
            return path
        if glob and fnmatch.fnmatchcase(guarded, full):
            return path
    return None


GIT_CHECKOUT_VALUES = ("-b", "-B", "--orphan", "--conflict", "--pathspec-from-file")


def _git_folder(args: list[str]) -> tuple[str, int]:
    "."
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
    "."







    where, index = _git_folder(args)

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
    "."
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



SOURCE_BUNDLE = re.compile(r"-[^-s]*s(.*)", re.DOTALL)


def _source_flag(word: str) -> tuple[bool, bool]:
    "."




    if word.startswith("--"):
        name, eq, _value = word.partition("=")
        return len(name) > 3 and "--source".startswith(name), not eq
    bundle = SOURCE_BUNDLE.fullmatch(word)
    return bundle is not None, bundle is not None and not bundle[1]


def _restore_paths(rest: list[str]) -> list[str]:
    "."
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


PATCH_FOLDER = r"-[\w#]*?[dC]|--dir\w*"
OUTPUT_OPTIONS = {
    "curl": (r"-[\w#]*?o|--output", "--output-dir"),
    "wget": (r"-[\w#]*?O|--output-d\w*", r"-[\w#]*?P|--directory-p\w*"),
    "sort": (r"-[\w#]*?o|--o\w*", NONE),
    "tar": (NONE, r"-[\w#]*?C|--dir\w*"),
    "unzip": (NONE, r"-[\w#]*?d"),
    "mkdir": ("", NONE),
    "mktemp": ("", NONE),
    "patch": ("", PATCH_FOLDER),
    "find": ("", NONE),
}
REMOTE_NAME = re.compile(r"-(?:[^\WO]|#)*O[\w#]*|--remote-name")

FIND_LEFT = re.compile(r"(?<!\0!)(?<!\0-not)\0(!|-not)\0-i?(path|wholename|name)\0[^\0]*")
FIND_WRITES = frozenset({"-delete", "rm", "mv", "cp", "ln", "tee", "sed", "truncate", "chmod"})


def _option_values(pattern: str, args: list[str]) -> list[str]:
    "."
    option = re.compile(f"(?:{pattern})(?:=(.*)|((?!-).*))", re.DOTALL)
    pairs = zip(map(option.fullmatch, args), [*args[1:], ""], strict=False)
    return [match[1] or match[2] or after for match, after in pairs if match]


def _output_targets(tool: str, args: list[str]) -> list[str]:
    "."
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
    "."






    found = [CHMOD + word for tool in MODE_TOOLS for word in _tool_words(words, tool)[1:]]
    for tool in OUTPUT_OPTIONS:
        found += _output_targets(tool, _tool_words(words, tool)[1:])
    command = _unwrap(words)
    icase = any(
        word.startswith("GIT_ICASE_PATHSPECS=")
        for word in words[: len(words) - len(command)]
    )
    words = command
    if not words:
        return found
    tool = words[0].rsplit("/", 1)[-1].lower()
    if tool == "mv" or tool in PS_MOVES or tool in PS_RENAMES:
        return found + [SELF_ONLY + word for word in words[1:]]
    if tool == "touch":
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
MAX_ROOTS = 16
PATCH_WORD = re.compile(r"\b(?:patch|apply|am)\b")
PATCH_INPUT = re.compile(r"(?<![<\d])<\s*['\"]?([^\s'\";&|<>()]+)")
MAX_PATCH = 1024 * 1024

MAX_PATCHES = 8 * MAX_PATCH


def _patch_header_hit(text: str, roots: list[str], depth: int) -> str | None:
    "."
    work = _folder_work()
    for match in PATCH_HEADER.finditer(text):
        for name in match.groups():
            if not name or name == "/dev/null":
                continue
            name = name.strip('"')
            work.spend(depth)
            for path in (name, name.split("/", 1)[-1]):
                for root in roots:
                    full = posixpath.normpath(_join(root, path))
                    if _proof_name(path, root):
                        return path
                    hook = full.lower().endswith(SHARED_HOOK_NAMES) and _holds_hook(full)
                    if hook or _self_parts(full):
                        return full
    return None


def _patch_tool(words: list[str]) -> bool:
    "."
    if _tool_words(words, "patch"):
        return True
    words = _unwrap(words)
    tool = words[0].rsplit("/", 1)[-1].lower() if words else ""
    return tool == "git" and any(w in ("apply", "am") for w in words[1:])


def _patch_files(words: list[str]) -> list[str]:
    "."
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
    "."






    if len(command) > MAX_COMMAND or not PATCH_WORD.search(command):
        return None
    tools: list[tuple[str, list[str]]] = []
    work = _folder_work()
    here = root = cwd.replace("\\", "/")
    named, roots = {root: None}, [root]
    for part in _parts(command):
        for split, _ in _segments(part) or []:
            words = list(itertools.dropwhile(KEYWORDS.__contains__, split))
            moved, patch = _bash_folder(words), _patch_tool(words)
            moved = moved or _cd_folder(words) * (words[:1] == ["chdir"])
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
        if work.patch_left < 0:
            raise TooComplexError
    return None


def _project_base(cwd: str) -> str:
    "."
    return os.path.realpath(secrets.find_project(cwd) or cwd)


def _project_real(name: str, cwd: str) -> str:
    "."
    with contextlib.suppress(OSError, ValueError):
        return _real(os.path.join(cwd, _home(name)))
    return ""


def _read_project_file(real: str, base: str, limit: int) -> tuple[str, int] | None:
    "."




    try:
        if os.path.commonpath([real, base]) != base:
            return None

        fd = os.open(real, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    except (OSError, ValueError):
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            os.close(fd)
            return None
        handle = os.fdopen(fd, encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        with contextlib.suppress(OSError):
            os.close(fd)
        return None
    try:
        with handle:
            return handle.read(limit), info.st_size
    except (OSError, ValueError):
        return None


def _links_first(path: str) -> str | None:
    "."




    path = path.replace("\\", "/")
    drive = path[:2] if DRIVE.match(path) else ""
    rest = path[len(drive) :]
    if not rest.startswith("/"):
        return None
    current, todo, hops = drive + "/", [p for p in rest.split("/") if p not in ("", ".")], 0
    try:
        while todo:
            part = todo.pop(0)
            if part == "..":
                here = current[:2] if DRIVE.match(current) else ""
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
                here = current[:2] if DRIVE.match(current) else ""
                current = (target_drive or here) + "/"
            todo = parts + todo
    except (OSError, ValueError):
        return None
    return current


JUNCTION_TAG = 0xA0000003


def _is_link(path: str) -> bool:
    "."




    if os.path.islink(path):
        return True
    try:
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
    except (OSError, ValueError):
        return False
    return bool(tag == JUNCTION_TAG)


def _proof_name(path: str, cwd: str) -> bool:
    "."




    sure, reached = _guarded_names(posixpath.basename(path).lower())
    if WAIVER_STORE in sure:
        return True
    if not sure and not reached:
        return False
    full = posixpath.normpath(_join(cwd.replace("\\", "/"), path)) if cwd else path
    folders = full.lower().split("/")[:-1]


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




TARGET_BUNDLE = re.compile(r"-[^-Sgmot][^Sgmot]*t|-t")
VALUE_BUNDLE = re.compile(r"-[^-t]*[Sgmo]")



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
    "."

    long = len(word) > 2 and any(option.startswith(word) for option in VALUE_LONGS)
    return long or VALUE_BUNDLE.fullmatch(word) is not None


def _target_option(word: str, after: list[str] | None = None) -> tuple[str | None, bool]:
    "."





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
    "."






    if not target_flag:
        return _copy_reading(args, value_flags, one_here, values=False, target_flag=False)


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
    "."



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
        elif values and _value_flag(word):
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

        joined = [posixpath.join(last, posixpath.basename(source)) for source in sources]
        return [*([last] if not last.endswith("/") else []), *joined]
    return [posixpath.join(folder, posixpath.basename(source)) for source in files]


def _git_mv_targets(args: list[str]) -> list[str]:
    "."
    where, index = _git_folder(args)
    if args[index : index + 1] != ["mv"]:
        return []
    return [posixpath.join(where, target) for target in _copy_targets(args[index + 1 :])]


def _truncate_targets(args: list[str]) -> list[str]:
    "."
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



TOUCH_VALUE = re.compile(r"-[^-rtdA]*[rtdA](.*)", re.DOTALL)


def _touch_targets(args: list[str]) -> list[str]:
    "."



    skip = False
    for index, word in enumerate(args):
        if skip:
            skip = False
        elif word == "--":
            return args[index + 1 :]
        elif not word.startswith("-") or word == "-":
            return args[index:]
        elif word.startswith("--"):
            skip = "--reference".startswith(word)
        else:
            value = TOUCH_VALUE.fullmatch(word)
            skip = value is not None and not value.group(1)
    return []



WRITE_TOOLS = frozenset(
    {"tee", "rm", "cp", "mv", "install", "dd", "truncate", "ln", "rsync", "git", "sed", "perl"}
    | {"touch"}
)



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

RUNNERS = frozenset(
    {"busybox", "caffeinate", "chroot", "find", "flock", "ionice", "parallel", "pipx", "poetry"}
    | {"setsid", "stdbuf", "strace", "unshare", "uv", "watch"}
    | {"arch", "chrt", "direnv", "fakeroot", "gnice", "gtime", "gtimeout", "ltrace", "mise"}
    | {"npx", "nsenter", "numactl", "perf", "prlimit", "runuser", "script", "setarch", "setpriv"}
    | {"systemd-run", "taskset", "unbuffer", "valgrind"}
)
DURATION = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)[smhd]?")


def _past_options(words: list[str], index: int, name: str) -> int | None:
    "."
    plain, valued = WRAPPER_OPTIONS[name]
    while index < len(words) and words[index].startswith("-"):
        word = words[index]
        index += 1
        if word == "--":
            break
        if word.startswith("--"):
            split = name == "env" and word.startswith("--s")
            if split or ("=" not in word and word not in WRAPPER_FLAGS):
                return None
            continue
        if name == "nice" and word[1:].isdigit():
            continue
        for at, letter in enumerate(word[1:], 2):
            if letter in valued:
                if at == len(word):
                    if index < len(words) and _hidden_program(words[index]):
                        return None
                    index += 1
                break
            if letter not in plain:
                return None
    return index


def _hidden_program(word: str) -> bool:
    "."
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    tools = (WRITE_TOOLS, WRAPPERS, RUNNERS, MODE_TOOLS, OUTPUT_OPTIONS)
    return any(char in word for char in "$`") or any(name in group for group in tools)


def _program_index(words: list[str], index: int) -> int | None:
    "."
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
            or (inner and not _hidden_program(word))
        ):
            return None
        else:
            break
    return index


def _keep_unsure(words: list[str], raw: list[str]) -> list[str]:
    "."




    at = next((i for i, word in enumerate(words) if not ASSIGNMENT.fullmatch(word)), len(words))
    name = words[at].rsplit("/", 1)[-1].lower() if at < len(words) else ""
    if name not in WRAPPER_OPTIONS or _program_index(raw, 0) is not None:
        return words
    return [*words[: at + 1], "--$", *words[at + 1 :]]


def _unwrap(words: list[str], tools: frozenset[str] = WRITE_TOOLS) -> list[str]:
    "."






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
    "."





    found = _unwrap(words, frozenset({tool}))
    if not found or found[0].replace("\\", "/").rsplit("/", 1)[-1].lower() != tool:
        return []
    for before, word in itertools.pairwise(words[: len(words) - len(found)]):
        if word in TEXT_PROGRAMS and not before.startswith("-"):
            return []
    return found


def _write_targets(words: list[str]) -> list[str]:
    "."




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

    if tool == "dd":
        return [word[3:] for word in words[1:] if word.startswith("of=")]
    if tool == "truncate":
        return _truncate_targets(words[1:])
    if tool == "ln":
        return [*_copy_targets(words[1:], LN_VALUE_FLAGS, one_here=True), *args]
    if tool == "rsync":
        return _copy_targets(words[1:], RSYNC_VALUE_FLAGS, target_flag=False)
    if tool == "git":
        return _git_mv_targets(words[1:])
    if tool in ("sed", "perl") and any(IN_PLACE.match(word) for word in words[1:]):
        return args
    return []


def _link_made(words: list[str], cwd: str) -> tuple[str, str] | None:
    "."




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





MAX_FOLDER_STEPS = 500_000
MAX_CHECK_SECONDS = 6.0
MAX_HOOK_SECONDS = 7.0
MAX_PARENTS = 6
MAX_KEPT_PATH = 4096
TARGET_STEPS = 16


class TooComplexError(Exception):
    "."


@dataclasses.dataclass
class FolderWork:
    "."

    left: int = dataclasses.field(default_factory=lambda: MAX_FOLDER_STEPS)
    projects: dict[Path, Path | None] = dataclasses.field(default_factory=dict)
    guarded: dict[str, list[str]] = dataclasses.field(default_factory=dict)
    patches: set[tuple[str, ...]] = dataclasses.field(default_factory=set)

    clear: dict[tuple[str, ...], list[str]] = dataclasses.field(default_factory=dict)
    tops: dict[Any, tuple[str | None, dict[str, str]]] = dataclasses.field(default_factory=dict)
    hooks: dict[str, bool] = dataclasses.field(default_factory=dict)
    patch_left: int = dataclasses.field(default_factory=lambda: MAX_PATCHES)
    real: dict[str, str] = dataclasses.field(default_factory=dict)
    missing: set[str] = dataclasses.field(default_factory=set)
    began: float = dataclasses.field(default_factory=time.monotonic)

    def spend(self, steps: int) -> None:
        "."
        self.left -= max(0, steps)
        if self.left < 0:
            raise TooComplexError
        self.tick()

    def tick(self) -> None:
        "."
        if time.monotonic() - self.began > MAX_CHECK_SECONDS:
            raise TooComplexError


FOLDER_WORK: contextvars.ContextVar[FolderWork | None] = contextvars.ContextVar(
    "FOLDER_WORK", default=None
)


def _folder_work() -> FolderWork:
    "."
    return FOLDER_WORK.get() or FolderWork()


def _path_steps(path: str) -> int:
    "."
    return posixpath.normpath(path).count("/") + path.count("/") // 4 + len(path) // 64



FOLDER_MAKERS = frozenset(
    {"cargo", "cp", "gh", "git", "mkdir", "mv", "npm", "npx", "pnpm", "tar", "unzip", "yarn"}
    | {"bun", "composer", "django-admin", "dotnet", "hg", "poetry", "rails", "rsync", "svn", "uv"}
)
MAX_PLACES = 4
UNSURE_FOLDER = re.compile(r"[$`*?\[{~]|^-$")


class _Folders:
    "."






    def __init__(self, cwd: str) -> None:
        self.here: tuple[str, ...] = (posixpath.normpath(cwd),) if _absolute(cwd) else ()
        self.start: tuple[str, ...] = self.here
        self.part: tuple[str, ...] = self.here


        self.failed: tuple[str, ...] = ()
        self.lost: tuple[str, ...] = ()
        self.passed: tuple[str, ...] = ()
        self.made: set[str] = set()
        self.piped = False
        self.outer: list[tuple[str, dict[str, Any]]] = []

    def places(self, cwd: str) -> list[str]:
        "."
        return [cwd, *(place for place in self.here if place != posixpath.normpath(cwd))]

    def change(self, folder: str) -> None:
        "."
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
        "."
        words = words[_program_index(words, 0) or 0 :]
        if words and words[0] in FOLDER_MAKERS:
            self.made.update(_stem(part) for word in words[1:] for part in word.split("/"))
        elif words[:1] and words[0] in ("exit", "return", "continue", "break") and self.passed:
            self.lost = ()

    def groups(self, marks: str) -> None:
        "."
        for mark in marks:
            if mark == "(" or (mark == "`" and (not self.outer or self.outer[-1][0] != "`")):
                scope = ("here", "start", "part", "failed", "lost", "passed", "piped")
                self.outer.append((mark, {name: getattr(self, name) for name in scope}))
                self.start = self.part = self.here
                self.failed, self.lost, self.passed, self.piped = (), (), (), False
            elif self.outer:
                vars(self).update(self.outer.pop()[1])

    def separator(self, sep: str) -> None:
        "."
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
    "."
    return name.lstrip(".").split(".", 1)[0]


def _merge(folders: tuple[str, ...], *more: str) -> tuple[str, ...]:
    "."
    return tuple(dict.fromkeys(folders + more))[:MAX_PLACES]


def _reached_file(
    reached: list[str],
    cwd: str,
    match: Callable[[str, str], str | None],
    links: dict[str, str],
    below: int,
) -> str | None:
    "."
    work = _folder_work()
    for target in reached:

        work.spend(TARGET_STEPS + below + _path_steps(target))
        found = match(target, cwd)
        if found:
            return found
        place = posixpath.normpath(_join(cwd, target)) if links else ""
        link = place
        while links and link not in ("", "/", "."):
            if link in links:
                work.spend(_path_steps(links[link]))
                found = match(links[link] + place[len(link) :], "")
                if found:
                    return found
            link = posixpath.dirname(link)
    return None


def _steps(command: str) -> Iterator[tuple[str, str]]:
    "."
    seps: list[str] = []
    parts = _parts(command, seps)
    seps += [";", ";"]
    joined = False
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
    "."









    match = match or _proof_file
    cwd = cwd.replace("\\", "/")
    if len(command) > MAX_COMMAND:
        plain = command.replace("\\", "/").lower()
        return next((name for name in names if name in plain), None)
    top = _path_steps(cwd) if top is None else top
    links: dict[str, str] = {}
    icase = icase or "GIT_ICASE_PATHSPECS" in os.environ
    start = icase
    folders = _Folders(cwd)
    for part, sep in _steps(_ansi_c(command)):



        icase = icase or _names_pathspecs(part)
        marks: list[str] = []
        segments = _segments(part, marks)
        if segments is None:
            segments = [([], RAW_REDIRECT.findall(part))]
        for (split, split_writes), mark in zip(segments, marks or [""], strict=False):
            folders.groups(mark)

            icase = icase or any(ICASE_NAME in w.upper() for w in split)

            words = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split]
            writes = [w[1:] if w.startswith("$") and len(w) > 1 else w for w in split_writes]
            while words and words[0] in KEYWORDS:
                words = words[1:]
            words = _keep_unsure(words, split)
            moved = folder(words) if folder else _bash_folder(words)
            if not moved:
                folders.command(words)
            extra = more(words) if more and not moved else []
            if icase:
                extra = [RESTORED + ":(icase)" + t[1:] if t[:1] == RESTORED else t for t in extra]
            written = [] if moved else targets(words)
            reached = [t for t in (*writes, *written, *extra) if t != "/dev/null"]
            for here in folders.places(cwd) if reached else ():
                found = _reached_file(reached, here, match, links, _path_steps(here) - top)
                if found:
                    return found
            if moved:
                cwd = _join(cwd, moved) if cwd else moved
                folders.change(moved if words == split[-len(words) :] else "$")
                continue
            made = _link_made(words, cwd)
            if made:
                links[made[0]] = made[1]
        folders.groups(marks[-1] if marks else "")
        folders.separator(sep)
    if depth < MAX_NESTING:
        inners = quoted_substitutions(command)

        on = bool(inners) and (start or icase or _names_pathspecs(command))
        for inner in inners:
            found = _bash_writes(
                inner, cwd, match, names, more, depth + 1, targets, folder, on, top
            )
            if found:
                return found
    return None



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

PS_SWITCHES = frozenset({"-force", "-confirm", "-whatif", "-debug", "-verbose", "-recurse"})


PS_PARAMS = {
    **dict.fromkeys(("-path", "-literalpath", "-filepath", "-lp", "-pspath"), "source"),
    **dict.fromkeys(("-name", "-newname"), "name"),
    "-destination": "destination",
    **dict.fromkeys(PS_SKIPS, "skip"),
    **dict.fromkeys(PS_SWITCHES, "switch"),
}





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



PS_CODE_POINT = re.compile(r"u\{([0-9A-Fa-f]{1,6})\}")


def _ps_literal(char: str, quote: str) -> str:
    "."






    if char == "\\":
        return "/"
    if char == "'" and not quote:
        return '"\'"'
    if char == '"':
        return "'\"'" if not quote else '"\'"\'"'
    return char


def _code_point(match: re.Match[str]) -> str:
    "."




    point = int(match.group(1), 16)
    if point > sys.maxunicode or 0xD800 <= point <= 0xDFFF:
        return match.group(0)
    return chr(point)


def ps_unescape(command: str) -> str:
    "."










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
    "."





    return ps_unescape(command.replace("\\", "/"))


def _ps_tool(words: list[str]) -> str:
    "."
    return words[0].rsplit("/", 1)[-1].lower() if words else ""


def _ps_role(flag: str) -> str:
    "."





    if flag in PS_PARAMS:
        return PS_PARAMS[flag]
    roles = {role for name, role in PS_PARAMS.items() if name.startswith(flag)}
    return roles.pop() if len(roles) == 1 else ""


def _ps_args(
    args: list[str],
) -> tuple[list[str], list[str], dict[str, list[str]], list[str]]:
    "."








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
    "."
    return [part for part in value.split(",") if part]


def _ps_folder(words: list[str]) -> str:
    "."




    if _ps_tool(words) not in PS_FOLDERS:
        return ""
    plain, sources, _, extra = _ps_args(words[1:])
    return next(iter([*sources, *plain] or extra), "")


def _powershell_writes(words: list[str]) -> list[str]:
    "."




    return [] if _ps_tool(words) in PS_WORDS else _write_targets(words)


def _powershell_targets(words: list[str]) -> list[str]:
    "."









    tool = _ps_tool(words)
    plain, sources, named, extra = _ps_args(words[1:])
    if tool in PS_COPIES:
        targets = named.get("destination") or (plain if sources else plain[1:])
        froms = [*sources, *plain]
        _folder_work().spend(len(targets) * len(froms))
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
    _folder_work().spend(len(folders) * len(names))
    joined = [posixpath.join(f, n) for f in folders for n in names]
    return [*files, *names, *joined]


def _powershell_changes(words: list[str]) -> list[str]:
    "."




    tool = _ps_tool(words)
    args = [*words[1:], *(w.partition(":")[2] for w in words[1:] if w.startswith("-"))]
    as_bash = "mv" if tool in PS_MOVES | PS_RENAMES else "rm" if tool in PS_REMOVES else ""
    moved = _config_changes([as_bash, *args] if as_bash else words)
    return [*moved, *_powershell_targets(words)]


def _bash_folder(words: list[str]) -> str:
    "."
    return _cd_folder(words) if words[:1] in (["cd"], ["pushd"]) else ""


def _cd_folder(words: list[str]) -> str:
    "."
    for index, word in enumerate(words[1:], 1):
        if word == "--":
            return words[index + 1] if index + 1 < len(words) else ""
        if not word.startswith("-") or word == "-":
            return word
    return ""


SECRETS_WORD = re.compile(r"secrets", re.IGNORECASE)

CONFIG_CHANGERS = frozenset({"ln", "mv", "rm", "truncate", "dd", "chmod", "unlink", "shred"})
HOLDS = "\0"
GIT_RESTORES = frozenset({"checkout", "restore", "mv", "rm", "reset", "stash"})


def _config_changes(words: list[str]) -> list[str]:
    "."





    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    if not words:
        return []
    tool = words[0].rsplit("/", 1)[-1]
    args = [word.split("=", 1)[-1] for word in words[1:]]
    if tool in CONFIG_CHANGERS:
        return [HOLDS + arg for arg in args]
    if tool == "git" and any(word in GIT_RESTORES for word in words[1:]):


        where = _git_folder(words[1:])[0]
        _folder_work().spend(len(args) * _path_steps(where))
        return [HOLDS + a for a in (*args, *(posixpath.join(where, a) for a in args if where))]
    return []


def _config_file(value: str, cwd: str) -> str | None:
    "."
    path = value.strip().strip("'\"").replace("\\", "/")
    full = posixpath.normpath(_full(path, cwd)).lower()
    if full == secrets.CONFIG_FILE or full.endswith("/" + secrets.CONFIG_FILE):
        return path
    return None


def setting_write(
    tool: str, tool_input: dict[str, Any], cwd: str = "", rules: SecretRules | None = None
) -> str | None:
    "."









    rules = _rules(rules)
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None

        def config(value: str, where: str) -> str | None:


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

    path = _config_file(value, cwd) or (value if _own_config(value, cwd, rules) else None)
    if path is None:
        return None
    read = rules
    if not read.text or not _own_config(path, cwd, read):
        read = _other_config(path, cwd)
        if not read.text or not _own_config(path, cwd, read):
            return path
    after = _after_write(tool, tool_input, read.text)
    if after is None or SECRETS_WORD.search(after[1]):
        return path
    before = _secrets_value(read.text)
    changed = _secrets_value(after[0])
    return path if before is _BROKEN or changed != before else None


_BROKEN = object()


def _other_config(path: str, cwd: str) -> SecretRules:
    "."




    full = posixpath.normpath(_home(_full(path.replace("\\", "/"), cwd)))
    root = posixpath.dirname(posixpath.dirname(full))
    return secrets.load_rules(root) if _absolute(root) else secrets.BUILT_IN


def _secrets_value(text: str) -> object:
    "."
    try:
        return tomllib.loads(text).get("secrets")
    except (ValueError, RecursionError):
        return _BROKEN


def _holds_config(path: str, cwd: str, rules: SecretRules) -> bool:
    "."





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
    "."




    names, parts = path.split("/"), glob.split("/")
    return len(names) == len(parts) and all(
        _glob_match(name, part) and (part.startswith(".") or not name.startswith("."))
        for name, part in zip(names, parts, strict=True)
    )


def _own_config(path: str, cwd: str, rules: SecretRules) -> bool:
    "."
    target = _realpath(_full(path, cwd))
    return target is not None and any(
        target == _realpath(posixpath.join(root, secrets.CONFIG_FILE)) for root in rules.roots
    )


def _after_write(tool: str, tool_input: dict[str, Any], text: str) -> tuple[str, str] | None:
    "."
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
            return None
        if old:
            text = text.replace(old, new, -1 if edit.get("replace_all") is True else 1)
        else:
            text = new + text
    return text, "\n".join(added)


def proof_file_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    "."
    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None


        names = (*WRITE_GUARDED, *SELF_FILES, ".specone/bin", "specone.json")
        icase = tool_input.get(ICASE_KEY) is True
        if tool == "PowerShell":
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
                found = _dotnet_writes(command.replace("\\", "/"), cwd)
            return found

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



SHARED_HOOK_FILES = (("codex", "hooks.json"), ("gemini", "settings.json"))
GUARD_COMMAND = "guard --host"
SHARED_HOOK_NAMES = (".codex/hooks.json", ".gemini/settings.json")


def _shared_hook_file(value: str, cwd: str) -> str | None:
    "."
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


MAX_HOOK_FILE = 8 * 1024 * 1024


def _specone_events(data: object, path: str) -> dict[str, Any]:
    "."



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
    "."





    try:
        if not os.path.isfile(path):
            return None, {}
        if os.path.getsize(path) > MAX_HOOK_FILE:
            return None, None if _has_hook_text(path) else {}
        with open(path, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8")
    except OSError:
        return None, {}
    except UnicodeError:
        held = GUARD_COMMAND.encode() in raw and b"specone" in raw
        return None, None if held else {}
    try:
        return text, _specone_events(json.loads(text), path)
    except (ValueError, RecursionError):
        held = GUARD_COMMAND in text and "specone" in text
        return text, None if held else {}


def _has_hook_text(path: str) -> bool:
    "."
    word = GUARD_COMMAND.encode()
    tail = b""
    try:
        with open(path, "rb") as handle:
            while part := handle.read(1024 * 1024):
                if word in tail + part:
                    return True
                tail = part[-len(word) :]
    except OSError:
        return False
    return False


def _kept_hook_event(before: list[Any], after: object, tool: str) -> bool:
    "."



    from specone.init import _has_guard_hook

    if not isinstance(after, list):
        return False
    ours = [entry for entry in before if _has_guard_hook(tool, [entry])]
    return all(entry in after for entry in ours) and all(entry in before for entry in after)


def _holds_hook(path: str) -> bool:
    "."
    known = _folder_work().hooks
    if path not in known:
        events = _hook_events(path)[1]
        known[path] = events is None or bool(events)
    return known[path]


def hook_file_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    "."












    if tool in COMMAND_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None

        def shared(value: str, where: str) -> str | None:
            if value.startswith(CHMOD):
                return None
            if value[:1] in (REMOVED, NAMED):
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
        more = lambda words: [*_self_targets(words), *_folder_targets(words)]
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
    if GUARD_COMMAND not in result or "specone" not in result:
        return full
    return None


def deny(reason: str) -> dict[str, Any]:
    "."
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def human_only_reason(name: str, command: str, host: str | None = None, cwd: str = "") -> str:
    "."




    if name == VARIABLE_CLI:
        return (
            "specone: this call keeps the specone CLI in a shell variable and runs it "
            "(GUARD-GAPS-TWO-AC05); write the specone CLI path in full; the guard cannot "
            "read a shell variable."
        )
    if name.startswith("state"):
        return (
            f"specone: `{MERGE_DRIVER}` is git's merge driver for state.json; git runs it "
            "during a merge, an agent never does (HUMAN-ONLY-AC01, STATE-MERGE). Run "
            "`git merge` and let git call it."
        )
    shown = command.strip()
    shown = shown if len(shown) <= 500 else shown[:500] + " ..."
    if name == "waive" and RAW_AUDIT_WAIVE.search(command):
        name = "audit waive"
    head = (
        f"specone: `{name}` is a human-only command (approve, findings waive, audit waive, "
        "owner, upgrade, --force, approving a pull request with gh); an agent never runs it."
    )
    if name == "upgrade":
        form = _host_ask(host or BANG_HOSTS[0], _owner_commands(name, command, cwd))
        return f"{head} Show the owner the command on the `Next:` line. {form}"
    sub = OWNER_SUB.search(command) if name == "owner" else None
    if sub:
        name = sub.group(1) if sub.group(1) == "approve" else f"findings {sub.group(1)}"
    if host is not None and name not in ("--force", GH_REVIEW, GH_API):
        return f"{head} {_host_ask(host, _owner_commands(name, command, cwd))}"
    typed = command.strip()
    if (
        host in BANG_HOSTS
        and name in ("--force", GH_REVIEW, GH_API)
        and len(typed) <= MAX_SHOWN
        and not any(char in typed for char in BANG_BREAKS)
        and not any(sub in typed for sub in ("$(", "<(", ">("))
    ):
        return f"{head} {_host_ask(str(host), [typed])}"
    if name in SLASH_COMMANDS:
        return f"{head} Ask the owner to type {SLASH_COMMANDS[name]}, then check the result."
    if name in ("--force", GH_REVIEW, GH_API):
        return (
            f"{head} Ask the owner to run it themselves in a terminal: `{shown}`, "
            "then check the result."
        )
    return f"{head} Ask the owner to type {ALL_SLASH}, then check the result."




HOSTS = ("codex", "copilot", "gemini")
BANG_HOSTS = ("codex", "copilot")


BANG_BREAKS = ";&|`\n\r"
OWNER_CLI = ".specone/bin/specone"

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
    "findings accept": ("findings", "waive"),
    "audit waive": ("audit", "waive"),
    "upgrade": ("upgrade",),
}
MAX_SHOWN = 500


def _owner_name(name: str, command: str) -> str | None:
    "."
    if name == "waive":
        return "audit waive" if RAW_AUDIT_WAIVE.search(command) else "findings waive"
    if name == "accept":
        return "findings accept"
    return name if name in OWNER_WORDS else None


def _owner_args(owner: str, command: str) -> list[str]:
    "."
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
    "."
    launcher = "specone" if name == "upgrade" else OWNER_CLI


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
    "."
    terminal = " or ".join(f"`{cmd}`" for cmd in commands)
    if host in BANG_HOSTS:
        typed = " or ".join(f"`! {cmd}`" for cmd in commands)
        return (
            f"Ask the owner to type {typed} in the prompt (in a terminal: {terminal}), "
            "then check the result."
        )
    return f"Ask the owner to run {terminal} in a terminal, then check the result."


def proof_file_reason(path: str) -> str:
    "."
    plain = posixpath.normpath(path.replace("\\", "/"))
    if plain.lower().endswith(SHARED_HOOK_NAMES):
        return hook_file_reason(path)
    if _self_parts(plain) or plain.lower() in (".specone/bin", "specone.json"):
        return (
            f"specone: {path} is part of the specone guard (its launcher, a file in "
            "`.specone/bin/` the launcher could load, or its hook file); only `specone init` "
            "writes this file, so an agent never writes, moves or removes it. If it must "
            "change, the owner may run `specone init` to rewrite it."
        )
    if posixpath.basename(path.replace("\\", "/")).lower() == WAIVER_STORE:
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
    "."
    return (
        f"specone: {path} holds the specone guard hook; an agent never removes or changes "
        "it, nor the other entries of its hook event, and never writes this file from a "
        "shell. Other settings in it may be edited with Edit or Write. The owner may run "
        "`specone init` to add the hook again."
    )


def setting_reason(path: str) -> str:
    "."
    return (
        f"specone: {path} holds `[secrets]`, the user's secret file setting; an agent "
        "never changes it, so it can never allow itself a secret file. Ask the user to "
        "change `[secrets]` themselves."
    )


def decision(name: str) -> dict[str, Any]:
    "."
    reason = (
        f"specone blocks secret files: {name} matches the secret list (.env, keys, "
        "credentials). It is never read or changed by an agent; ask the user to "
        "handle it themselves, or do it yourself without the agent."
    )
    return deny(reason)




SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh"})
SHELL_VALUE_FLAGS = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
MAX_INNER = 32
STDIN_NAMES = ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0")
PS_RUNNERS = re.compile(
    r"(?i)(?<![\w-])(?:iex|invoke-expression)(?![\w-])"
    r"|(?<![\w&])&(?![&>])"
    r"|(?<![\w-])(?:powershell|pwsh)(?:\.exe)?\s+"

    r"(?:-(?!\S*(?<![\w-])(?:powershell|pwsh)(?:\.exe)?\s)\S+\s+)*?-(?:command|c)(?![\w-])"
)
PS_PIECE = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"`]|`.)*\"|[+()]|[^'\"+()]+", re.DOTALL)
PS_END = re.compile(r"[;|\n]")


def _shell_options(words: list[str], index: int) -> tuple[bool, bool, int]:
    "."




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
    "."



    index = _command_index(words)
    name = None if index is None else words[index].replace("\\", "/").rsplit("/", 1)[-1]
    if name == "eval" and index is not None:
        return (" ".join(words[index + 1 :]) or None), False
    if index is None or name not in SHELLS:
        index = _shell_after_option(words)
        if index is None:
            return None, False
    has_c, has_s, operand = _shell_options(words, index + 1)
    if has_c:
        return (words[operand] if operand < len(words) else None), False


    stdin = operand >= len(words) or words[operand] in STDIN_NAMES
    stdin = stdin or any(mark in words[operand] for mark in "$`")
    return None, has_s or stdin


def _shell_after_option(words: list[str]) -> int | None:
    "."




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
    "."
    index = _command_index(words)
    if index is None:
        return None
    name, rest = words[index].rsplit("/", 1)[-1], words[index + 1 :]
    if name == "echo":

        count = next((n for n, word in enumerate(rest) if not ECHO_FLAG.fullmatch(word)), len(rest))
        if any("e" in flag for flag in rest[:count]):
            return None
        return " ".join(rest[count:])
    if name == "printf" and rest and "%" not in rest[0] and "\\" not in rest[0]:
        return rest[0]
    return None


def _here_strings(part: str) -> list[str]:
    "."
    try:
        tokens = shlex.split(OPERATOR.sub(lambda m: f" {m.group(0)} ", part), posix=True)
    except ValueError:
        return []
    return [after for word, after in itertools.pairwise(tokens) if word == "<<<"]


GROUP_WORD_START = ("", " ", "\t", ";", "(", "&", "|")


def _group_depth(part: str) -> int:
    "."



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
        elif char in "{}" and part[index - 1 : index] in GROUP_WORD_START:
            ends = part[index + 1 : index + 2] in ("", " ", "\t", ";", ")")
            depth += (1 if char == "{" else -1) if ends else 0
        index += 1
    return depth


def _bash_inner(command: str) -> list[str]:
    "."
    found: list[str] = []
    piped: str | None = None
    group: str | None = None
    depth = 0
    seps: list[str] = []
    parts = _parts(_ansi_c(command), seps)
    joins = ""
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
        pipe = joins.rstrip("\n")
        fed = piped if piped and pipe in ("|", "|&") else None
        if fed and part.lstrip()[:1] in ("{", "("):
            group, depth = fed, 0
        if bare:
            found.extend(_here_strings(part))
            if fed or group:
                found.append(fed or group or "")
                group = None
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
    "."
    if char == "&":
        return before in ("<", ">") or after == ">"
    return char == "|" and before == ">"


def _segment_breaks(command: str, bodies: dict[int, int]) -> list[int]:
    "."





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
                breaks.append(index + 2)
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
    "."





    if "<<" not in command:
        return []
    bodies: list[str] = []
    heredocs = _heredoc_scan(command)[2]
    starts = [0, *_segment_breaks(command, {h[2]: h[3] for h in heredocs})]
    read = 0
    shell = False
    for start, _eol, body_start, body_end, _exact in heredocs:
        while read < len(starts) and starts[read] <= start:
            segment = starts[read]
            if segment == 0 or command[segment - 1] == "\n":
                shell = False
            if not shell:

                end = starts[read + 1] - 1 if read + 1 < len(starts) else len(command)
                cut = command.find("<<", segment, end)

                head = command[segment:end] if cut < 0 else command[segment:cut] + " <<_"

                head = CLOBBER.sub(">", head.replace("\\\n", ""))
                split = _segments(head)
                if split is None and command.startswith("$(", end - 1):

                    split = _segments(head + '"')

                shell = split is None or any(_shell_string(words)[1] for words, _ in split)
            read += 1
        if shell:
            bodies.append(command[body_start:body_end])
    return bodies


def _ps_join(text: str) -> str:
    "."
    out: list[str] = []
    for piece in PS_PIECE.findall(text.translate(PS_CURLY_QUOTES)):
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
    "."
    quote = ""
    index = start
    while index < len(command):
        char = command[index].translate(PS_CURLY_QUOTES)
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
    "."




    return command[index - 1 : index] in ("", *PS_WORD_BREAKS)


def _ps_unclear_hash(command: str) -> int:
    "."






    return next(
        (i for i, char in enumerate(command) if char == "#" and not _ps_comment_start(command, i)),
        -1,
    )


def _ps_skip(command: str, index: int) -> int:
    "."
    if command.startswith(("@'\n", "@'\r\n"), index):
        end = command.find("\n'@", index + 2)
        return len(command) if end < 0 else end + 3
    if command.startswith("<#", index):
        end = command.find("#>", index + 2)
        return len(command) if end < 0 else end + 2

    if command[index] == "#" and _ps_comment_start(command, index):
        end = command.find("\n", index)
        return len(command) if end < 0 else end
    return index


PS_CURLY_QUOTES = str.maketrans("\u2018\u2019\u201a\u201b\u201c\u201d\u201e", "''''\"\"\"")


def _ps_quoted(command: str) -> list[bool]:
    "."





    command = command.translate(PS_CURLY_QUOTES)
    inside: list[bool] = []
    stack = [
        "c"
    ]
    depth = [0]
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
            if top == "h" and command.startswith('\n"@', index):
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
        elif command.startswith(('@"\n', '@"\r\n'), index):
            stack.append("h")
            inside += [True, True]
            index += 2
            continue
        elif (end := _ps_skip(command, index)) > index:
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
    "."
    found: list[str] = []
    quoted = _ps_quoted(command)


    unclear = _ps_unclear_hash(command)
    for match in PS_RUNNERS.finditer(command):
        if quoted[match.start()] and not 0 <= unclear < match.start():
            continue
        rest = command[match.end() : _ps_statement_end(command, match.end())]
        joined = _ps_join(rest).strip()
        if joined:
            found.append(joined)
    return found


def inner_commands(tool: str, command: str) -> list[tuple[str, str]]:
    "."





    if len(command) > MAX_COMMAND:
        return []
    if tool == "PowerShell":
        found = [("PowerShell", text) for text in _powershell_inner(command)]
        return found + [("Bash", text) for text in _bash_inner(powershell_command(command))]
    return [("Bash", text) for text in _bash_inner(command)]


DOLLAR_QUOTE = re.compile(r"\$(?=['\"])")


def _decoded(text: str) -> str:
    "."
    return RAW_QUOTES.sub("", DOLLAR_QUOTE.sub("", _ansi_c(text)))


def _names_specone(text: str) -> bool:
    "."
    return "specone" in _decoded(text).lower()


PS_CODE_ESCAPE = re.compile("`" + PS_CODE_POINT.pattern)


def _names_pathspecs(text: str) -> bool:
    "."






    decoded = _decoded(PS_CODE_ESCAPE.sub(_code_point, text).replace("`", ""))
    forms = (text, _decoded(text), decoded)
    return any(ICASE_NAME in form.upper() for form in forms)


DOTNET_WRITE = re.compile(
    r"(?i)\[\s*(?:system\.)?io\.file\s*\]\s*::\s*"
    r"(writealltext|writealllines|writeallbytes|appendalltext|appendalllines|delete|copy|move)"
    r"\s*\("
)


def _dotnet_writes(command: str, cwd: str) -> str | None:
    "."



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
    "."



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
    "."



    plain = RAW_QUOTES.sub("", text)
    return REVIEW_TARGET.search(plain) is not None and EVENT_APPROVE.search(plain) is not None


def _raw_http_approves(words: list[str]) -> bool:
    "."
    words = list(itertools.dropwhile(ASSIGNMENT.fullmatch, words))
    if not words:
        return False
    index = _command_index(words) or 0
    name = words[index].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name in TEXT_PROGRAMS or (
        name == "git" and _subcommand("git", words[index + 1 :]) in ("commit", "tag")
    ):
        return False
    return _http_approves_text(" ".join(words))


RAW_HTTP_TOOL = re.compile(r"curl|wget", re.IGNORECASE)
CURL_DATA = ("-d", "--data", "--data-ascii", "--data-binary", "--json")
CURL_SHORT_DATA = re.compile(r"-[A-Za-z]*?d(.*)", re.DOTALL)
WGET_DATA = ("--post-file", "--body-file")


def _http_body_names(words: list[str]) -> list[str]:
    "."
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
EDGE = 32
BodyFacts = tuple[bool, bool, str]


def _body_facts(text: str, cache: dict[str, BodyFacts]) -> BodyFacts:
    "."




    if text not in cache:
        plain = RAW_QUOTES.sub("", text)
        short = SPACES.sub(" ", plain)
        edge = short if len(short) <= 2 * EDGE else short[:EDGE] + "\0" + short[-EDGE:]
        found = (REVIEW_TARGET.search(plain) is not None, EVENT_APPROVE.search(plain) is not None)
        cache[text] = (*found, edge)
    return cache[text]


def _event_spans(facts: list[BodyFacts]) -> bool:
    "."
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
    "."

    left: int = MAX_PATCH
    texts: dict[str, str] = dataclasses.field(default_factory=dict)


BODY_MARK = re.compile(
    r"(?<![\w-])(?:-[A-Za-z]*d|--data|--data-ascii|--data-binary|--json)\s*@"
    r"|--post-file|--body-file"
)


def _http_body_approves(
    command: str, cwd: str, rules: SecretRules, budget: BodyBudget | None = None
) -> bool:
    "."








    if not RAW_HTTP_TOOL.search(command):
        return False
    if len(command) > MAX_COMMAND:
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
    texts: dict[str, str] = {}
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
    "."



    budget = budget or BodyBudget()
    command = tool_input.get("command")
    _folder_work().clear = {}
    if tool in COMMAND_TOOLS and isinstance(command, str) and ICASE_KEY not in tool_input:
        try:
            _folder_work().clear = _clear_copies(command, tool == "PowerShell")
        except Exception:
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
        try:
            found = check()
        except TooComplexError:
            return _human_only_deny(str(command), host, where)(TOO_COMPLEX)
        except Exception:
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
    "."




    level: list[tuple[str, dict[str, Any]]] = [(tool, tool_input)]
    seen = 0
    budget = BodyBudget()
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
            except Exception:
                inner = []
            room = max(0, MAX_INNER - seen)
            if any(text.strip() for _, text in inner[room:]):
                return _human_only_deny(command, host, where)(TOO_COMPLEX)
            for inner_tool, text in inner[:room]:


                icase = data.get(ICASE_KEY) is True or _names_pathspecs(command)
                deeper.append((inner_tool, {"command": text, ICASE_KEY: icase}))
            seen += len(inner)
        level = deeper
        if not level:
            break
    return None


def hook_main(stdin: IO[str], stdout: IO[str], host: str | None = None) -> int:
    "."










    began = time.monotonic()
    try:
        payload = json.loads(stdin.read() or "null")
        if not isinstance(payload, dict):
            return 0

        for one in host_payloads(host, payload) if host is not None else [payload]:
            found = _decision(one, host, began)
            if found:
                if host is not None:
                    found = host_deny(host, found)
                stdout.write(json.dumps(found) + "\n")
                return 0
    except Exception:
        return 0
    return 0


def hook_process(stdin: IO[str], stdout: IO[str], host: str | None = None) -> int:
    "."





    try:
        text = io.StringIO(stdin.read())
    except ValueError:
        return 0
    answered: list[bool] = []
    out, lock = io.StringIO(), threading.RLock()

    def refuse(*_signal: object) -> None:
        with lock:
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
    "."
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
    "."
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        return None
    cwd = payload.get("cwd")
    where = cwd if isinstance(cwd, str) else ""

    rules = secrets.load_rules(where) if where else secrets.BUILT_IN
    token = FOLDER_WORK.set(FolderWork(began=began))
    try:
        with secrets.active(rules):
            return _decide_nested(tool, tool_input, where, rules, host)
    finally:
        FOLDER_WORK.reset(token)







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
    "."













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


        include = tool_input.get("include", tool_input.get("include_pattern"))
        if mapped == "Grep" and include is not None:
            tool_input["glob"] = include
    if host == "gemini" and mapped == "Edit":

        many = tool_input.get("allow_multiple") is True
        count = tool_input.get("expected_replacements", 1)
        tool_input = {**tool_input, "replace_all": many or count != 1}
    return [{"tool_name": mapped, "tool_input": tool_input, "cwd": where}]


APPLY_PATCH_FILE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.*\S)\s*$")
APPLY_PATCH_MOVE = re.compile(r"^\*\*\* Move to: (.*\S)\s*$")
TOML_TABLE = re.compile(r"^\s*\[\[?\s*([^\]\s](?:[^\]]*[^\]\s])?)\s*\]\]?\s*(?:#.*)?$")


def _apply_patch_files(patch: str, padded: bool) -> list[dict[str, Any]]:
    "."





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
    "."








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
    "."










    def call(tool: str, **tool_input: Any) -> dict[str, Any]:
        return {"tool_name": tool, "tool_input": tool_input, "cwd": cwd}

    calls: list[dict[str, Any]] = []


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
    "."





    reason = found["hookSpecificOutput"]["permissionDecisionReason"]
    if host == "copilot":
        return {"permissionDecision": "deny", "permissionDecisionReason": reason}
    if host == "gemini":
        return {"decision": "deny", "reason": reason}
    return deny(reason)


def _maybe(value: str | None, make: Callable[[str], dict[str, Any]]) -> dict[str, Any] | None:
    "."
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
    "."




    del project
    out = io.StringIO()
    hook_main(sys.stdin, out, getattr(args, "host", None))
    text = out.getvalue()
    found = json.loads(text) if text.strip() else None
    return Result("specone.guard/1", {"decision": found}, 0, text.rstrip("\n"))


def register(subparsers: Subparsers) -> None:
    "."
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

    parser.add_argument("--host", choices=HOSTS, help="the tool that runs the hook")
    parser.set_defaults(run=run)
