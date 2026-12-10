"""`specone guard`: the plugin's PreToolUse hook (specs: SECRET-GUARD, HUMAN-ONLY).

Claude Code sends each tool call's JSON on stdin. A `deny` decision, with a
reason Claude sees, goes to a call that names a secret file (the CLI's own
list, `secrets.DENYLIST`; SECRET-GUARD AC01, AC02), a Bash call that runs a
human-only command (`specone approve`, also with `--pr`, `findings waive`,
`findings accept`, `--force`; HUMAN-ONLY-AC01, APPROVE-PR-AC03) or approves a
pull request with `gh` (APPROVE-PR-AC06), or a call
that writes a spec's `state.json` or `review.sarif` (HUMAN-ONLY-AC06).
Everything else, and any input this module does not understand, is let
through without output (SECRET-GUARD-AC03): a hook that crashed or exited 2
would block the user's session.

`cli.main` runs this before the normal project loading, so a broken
`.specone/config.toml` can never turn into exit 2 ("block").
"""

from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import shlex
import sys
from collections import deque
from collections.abc import Iterable
from typing import IO, Any

from specone.command import Result, Subparsers, add_command
from specone.secrets import DENYLIST, is_secret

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
SECRET_SAMPLES = tuple(pattern.replace("*", "x") for pattern in DENYLIST)
ORDINARY_SAMPLES = ("readme.md", "main.py", "notes.txt", "src", ".gitignore")
SHELL_SPLIT = re.compile(r"[;&|<>()]+")
UNQUOTE = str.maketrans("", "", "'\"")
# Literal pieces of the secret patterns (`.env`, `id_rsa`, `.pem`, ...) and
# the glob characters: a word without any of them names no secret file.
CANDIDATE = re.compile(
    "|".join(
        sorted(
            {re.escape(piece) for pattern in DENYLIST for piece in pattern.split("*") if piece}
            | {r"[*?\[]"}
        )
    ),
    re.IGNORECASE,
)


def secret_name(value: str) -> str | None:
    """Returns the secret file name a path, glob or shell word names, or None.

    The last path part is checked against the secret list as it is, and with
    trailing glob characters removed (`.env*` names `.env`).
    """
    word = value.strip().strip("'\"")
    for piece in (word, *word.split("=")[1:]):  # `X=.env` names `.env`
        name = piece.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if not name:
            continue
        for candidate in (name, name.rstrip(GLOB_TAIL)):
            if candidate and is_secret(candidate):
                return name
        if any(char in name for char in GLOB_CHARS):
            glob = name.lower()
            hit = next((s for s in SECRET_SAMPLES if fnmatch.fnmatchcase(s, glob)), None)
            if hit and not any(fnmatch.fnmatchcase(s, glob) for s in ORDINARY_SAMPLES):
                return name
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
        # Only a word with a literal piece of a secret pattern, or a glob
        # character, can name a secret file (SECRET-GUARD-AC03: stays fast).
        return [w for w in dict.fromkeys(both) if CANDIDATE.search(w)]
    try:
        words = shlex.split(spaced, posix=True)
    except ValueError:  # unbalanced quotes: a plain split is good enough here
        words = [w.strip("'\"") for w in spaced.split()]
    return [w for w in words if w and not SHELL_SPLIT.fullmatch(w)]


def named_secret(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """Returns the secret file a tool call names, or None (AC01, AC02).

    A file tool's path is also checked after following links, so a link with
    a harmless name that points at a secret file is refused too.
    """
    values: Iterable[Any]
    if tool == "Bash":
        command = tool_input.get("command")
        values = shell_words(command) if isinstance(command, str) else ()
    else:
        paths = [tool_input.get(key) for key in PATH_KEYS.get(tool, ())]
        real = [
            os.path.realpath(os.path.join(cwd, p))
            for p in paths
            if isinstance(p, str) and p and not any(c in p for c in GLOB_CHARS)
        ]
        values = [*paths, *real]
    for value in values:
        if isinstance(value, str):
            found = secret_name(value)
            if found:
                return found
    return None


# HUMAN-ONLY: the commands only the owner runs, and the files only the CLI writes.
HUMAN_ONLY = {
    ("approve",): "approve",
    ("findings", "waive"): "findings waive",
    ("findings", "accept"): "findings accept",
}
VALUE_FLAGS = ("--root",)  # global flags that take a value (command.global_flags)
HELP_WORDS = ("-h", "--help")
PROOF_FILES = ("state.json", "review.sarif")
# Shell operators inside one command: subshells, substitutions and redirects.
OPERATOR = re.compile(r"<<<|<<|>>|\$\(|[()`<>]")
REDIRECTS = ("<<<", "<<", ">>", "<", ">")
WRITES = (">>", ">")
SPECONE_WORD = re.compile(r"\bspecone\b")
RAW_KEYWORD = re.compile(r"\b(approve|waive|accept)\b|--force(?![\w-])")
RAW_QUOTES = re.compile(r"[\\\"']")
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
RAW_REDIRECT = re.compile(r">>?\s*['\"]?([^\s'\";&|<>()]+)")


HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def _drop_heredocs(command: str) -> str:
    """Removes heredoc bodies: their lines are data, not commands."""
    lines = command.split("\n")
    kept: list[str] = []
    ends: deque[str] = deque()
    for line in lines:
        if ends:
            if line.strip() == ends[0]:
                ends.popleft()
            continue
        kept.append(line)
        ends.extend(match.group(2) for match in HEREDOC.finditer(line))
    return "\n".join(kept)


def _parts(command: str) -> list[str]:
    """Splits a command at `;`, `&&`, `||`, `|`, `&` and newlines outside quotes.

    Heredoc bodies are dropped first, backslash line breaks joined, and
    `>|`, `>&file` and `&>` read as `>`. Text inside quotes stays in its part,
    so a multi-line message is not read as commands.
    """
    text = CLOBBER.sub(">", _drop_heredocs(command).replace("\\\n", " "))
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
        elif char in ";|&\n":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def _segments(part: str) -> list[tuple[list[str], list[str]]] | None:
    """Splits one command part into simple commands and their write targets.

    Subshells, substitutions and backticks start a new simple command; a
    redirect's target is taken out of the words (and kept when it is written),
    and comments are dropped. Returns None when the part cannot be split.
    """
    spaced = OPERATOR.sub(lambda m: f" {m.group(0)} ", part)
    try:
        tokens = shlex.split(spaced, comments=True, posix=True)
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
            if pending in WRITES:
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


def _cli_starts(words: list[str]) -> list[int]:
    """The indexes where the specone CLI's own words start (HUMAN-ONLY-AC01).

    The CLI is a word named `specone` (a path to it, or the module name in
    `python -m specone`) or python's joined `-mspecone`. One pass, so the hook
    stays linear in the command's length.
    """
    starts: list[int] = []
    for index, word in enumerate(words):
        name = word.replace("\\", "/").rsplit("/", 1)[-1]
        if name == "specone" or word == "-mspecone":
            starts.append(index + 1)
    return starts


def _human_only_words(words: list[str]) -> str | None:
    """Returns the human-only command one simple command runs, or None."""
    helps = [index for index, word in enumerate(words) if word in HELP_WORDS]
    last_help = helps[-1] if helps else -1
    forces = [i for i, w in enumerate(words) if w == "--force" or w.startswith("--force=")]
    last_force = forces[-1] if forces else -1
    for start in _cli_starts(words):
        if last_help >= start:
            continue
        if last_force >= start:
            return "--force"
        rest = words[start : start + 8]  # the command words come first
        names: list[str] = []
        skip = False
        for word in rest:
            if skip:
                skip = False
            elif word.startswith("-"):
                skip = word in VALUE_FLAGS
            else:
                names.append(word)
        found = HUMAN_ONLY.get(tuple(names[:1])) or HUMAN_ONLY.get(tuple(names[:2]))
        if found:
            return found
    return None


def human_only(command: str) -> str | None:
    """Returns the human-only command a Bash command runs, or None (AC01, AC02).

    Each part (split at `;`, `&&`, `||`, `|`, `&` and newlines) and each
    subshell or substitution in it is checked on its own. A part that cannot
    be split into words is checked on its raw text, so a broken quote does not
    let a command through.
    """
    if _gh_api_approves(command):
        return GH_API
    if len(command) > MAX_COMMAND:
        if "specone" in command or _raw_gh_review(command):
            return "a command too long to check"
        return None
    for part in _parts(command):
        segments = _segments(part)
        if segments is None:
            raw = _raw_human_only(part) or (GH_REVIEW if _raw_gh_review(part) else None)
            if raw:
                return raw
            continue
        gh_in_part = RAW_GH.search(part) is not None
        for words, _writes in segments:
            approves = gh_in_part and _gh_review_approves(words, gh_in_part)
            found = _human_only_words(words) or (GH_REVIEW if approves else None)
            if found:
                return found
    return None


def _proof_file(value: str, cwd: str) -> str | None:
    """Returns the path when it names a spec's `state.json` or `review.sarif`.

    The path is resolved against the working folder; it counts when a folder
    on it is named `specs` or a `spec.md` sits next to it.
    """
    path = value.strip().strip("'\"").replace("\\", "/")
    if posixpath.basename(path) not in PROOF_FILES:
        return None
    full = posixpath.normpath(posixpath.join(cwd.replace("\\", "/"), path)) if cwd else path
    if "specs" in full.split("/")[:-1]:
        return path
    try:
        beside = os.path.isfile(os.path.join(os.path.dirname(full), "spec.md"))
    except (OSError, ValueError):
        beside = False
    return path if beside else None


def _copy_targets(args: list[str]) -> list[str]:
    """The files a `cp`, `mv` or `install` writes, folder targets included."""
    folder: str | None = None
    files: list[str] = []
    skip = False
    for index, word in enumerate(args):
        if skip:
            skip = False
        elif word in ("-t", "--target-directory"):
            folder = args[index + 1] if index + 1 < len(args) else None
            skip = True
        elif word.startswith("--target-directory="):
            folder = word.split("=", 1)[1]
        elif not word.startswith("-"):
            files.append(word)
    if folder is None:
        if not files:
            return []
        *sources, last = files
        if posixpath.basename(last.rstrip("/")) in PROOF_FILES and not last.endswith("/"):
            return [last]
        folder, files = last, sources
    return [posixpath.join(folder, posixpath.basename(source)) for source in files]


def _write_targets(words: list[str]) -> list[str]:
    """The files one simple command writes by its arguments (HUMAN-ONLY-AC06)."""
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    if not words:
        return []
    tool = words[0].rsplit("/", 1)[-1]
    args = [word for word in words[1:] if not word.startswith("-")]
    if tool in ("tee", "rm"):
        return args
    if tool in ("cp", "mv", "install"):
        return _copy_targets(words[1:])
    if tool in ("sed", "perl") and any(IN_PLACE.match(word) for word in words[1:]):
        return args
    return []


def _bash_writes(command: str, cwd: str) -> str | None:
    """The proof file a Bash command writes, following `cd` (HUMAN-ONLY-AC06)."""
    if len(command) > MAX_COMMAND:
        return next((name for name in PROOF_FILES if name in command), None)
    for part in _parts(command):
        segments = _segments(part)
        if segments is None:  # bash may accept what shlex cannot split: keep its redirects
            segments = [([], RAW_REDIRECT.findall(part))]
        for words, writes in segments:
            if words[:1] == ["cd"] and len(words) > 1:
                cwd = posixpath.join(cwd.replace("\\", "/"), words[1]) if cwd else words[1]
                continue
            for target in [*writes, *_write_targets(words)]:
                found = _proof_file(target, cwd)
                if found:
                    return found
    return None


def proof_file_write(tool: str, tool_input: dict[str, Any], cwd: str = "") -> str | None:
    """Returns the proof file a tool call writes, or None (HUMAN-ONLY-AC06)."""
    if tool == "Bash":
        command = tool_input.get("command")
        return _bash_writes(command, cwd) if isinstance(command, str) else None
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
    shown = command.strip()
    shown = shown if len(shown) <= 500 else shown[:500] + " ..."
    return (
        f"specone: `{name}` is a human-only command (approve, findings waive, findings "
        "accept, --force, approving a pull request with gh); an agent never runs it. Ask the owner "
        f"to run it themselves at the prompt: `! {shown}`, then check the result."
    )


def proof_file_reason(path: str) -> str:
    """The refusal reason for a write to a proof file (HUMAN-ONLY-AC06)."""
    return (
        f"specone: {path} holds the approval or the findings and is written only by the "
        "specone CLI; an agent never edits it by hand. Use the specone command that "
        "records the change, or ask the owner."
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
        found = named_secret(tool, tool_input, where)
        if found:
            stdout.write(json.dumps(decision(found)) + "\n")
            return 0
        written = proof_file_write(tool, tool_input, where)
        if written:
            stdout.write(json.dumps(deny(proof_file_reason(written))) + "\n")
            return 0
        command = tool_input.get("command")
        if tool != "Bash" or not isinstance(command, str):
            return 0
        name = human_only(command)
        if name:
            stdout.write(json.dumps(deny(human_only_reason(name, command))) + "\n")
    except Exception:  # a hook must never break the session (AC03)
        return 0
    return 0


def run(args: Any, project: Any) -> Result:
    """`specone guard` through the normal command path (not used by the hook)."""
    del args, project
    hook_main(sys.stdin, sys.stdout)
    return Result("specone.guard/1", {}, 0, "")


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
