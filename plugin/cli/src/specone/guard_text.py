"""The words of a Bash call that a program reads as text, never as a file (spec: GUARD-PROSE).

`without_text` proves that a call is clear (GUARD-PROSE-AC06) and gives it back
with each text word (a search pattern, a filter, a test selector, a message;
AC01 to AC04) replaced by a plain one. When anything is in doubt it gives
None, and the guard checks every word as before. `split` is the reading of
simple commands both use; the heredoc rules (AC05) use it too.

The tables say what each program does with its options. An option that is not
listed makes the call unclear, so a table only ever allows what it names. A
listed option means the same in every version of the program we know (GNU and
BSD grep, also ugrep, which Claude Code runs as `grep`). Sources, read
2026-12-29: jest `packages/jest-cli/src/args.ts`; vitest
`packages/vitest/src/node/cli/cli-config.ts` with its option readers cac and
mri; mikefarah/yq `cmd/root.go`, `cmd/utils.go` and `pkg/yqlib/lexer_participle.go`;
jq `src/main.c`; ripgrep `crates/core/flags/defs.rs`; pytest `argparsing.py`;
`gh <command> --help` 2.108; the manual pages of git 2.54 and BSD grep.
"""

from __future__ import annotations

import dataclasses
import os
import re

BLANKS = " \t"
SOFT = "*?[]~^"  # what the shell may expand in an unquoted word (`^`: zsh)
RUN = re.compile(r"[^\s'\"\\$`(){}<>|&;*?\[\]~^#]+")  # plain unquoted characters
DIGITS = re.compile(r"[0-9]+")  # `isdigit` also takes digits that no shell reads as a number
QUOTED_RUN = re.compile(r'[^"\\$`]+')
NEVER = re.compile(r"[\r\0\v\f]")  # shells differ on these, or stop at them
REDIRECT = re.compile(r"&>>?|<<<|<<-?|<>|<&|>>|>\||>&|<|>")
# AC04's heredoc value: `"$(cat <<'EOF'`, up to its line break.
VALUE_START = re.compile(r"\"\$\(cat <<(['\"])([A-Za-z0-9_]+)\1\n")
AFTER_VALUE = re.compile(r"['\"()]")
QUOTE_LIKE = re.compile(r"[\"$`]")
STAND_IN = "x"


@dataclasses.dataclass(slots=True)
class Word:
    """One shell word: its place in the call, its text unquoted, and how sure that text is."""

    start: int
    end: int
    text: str
    raw: bool  # written without a quote, a backslash or a character the shell expands
    soft: int  # the first place in `text` the shell may change (-1: none, plain text)
    heredoc: bool = False  # it ends in AC04's heredoc value


@dataclasses.dataclass(slots=True)
class Command:
    """One simple command: its words, its redirects and the separators around it."""

    words: list[Word] = dataclasses.field(default_factory=list)
    redirects: list[tuple[str, Word]] = dataclasses.field(default_factory=list)
    before: str = ""
    after: str = ""
    start: int = -1
    end: int = -1


def split(call: str) -> list[Command] | None:
    """The simple commands of a call as the shell reads them, or None when that is not sure.

    One pass. None for an open quote, a comment, a CR, a `$` or backtick
    outside single quotes (AC04's heredoc value aside), a parenthesis or brace
    outside quotes, and a redirect without a clear target. Heredoc bodies must
    be taken out before: `<<` is a redirect here, its delimiter the target.
    A backslash and line break may stand only between two words, after a
    blank: anywhere else it could join what looks like two words here.
    """
    if NEVER.search(call):
        return None
    commands: list[Command] = []
    current = Command()
    index, size = 0, len(call)
    while index < size:
        char = call[index]
        if char in BLANKS:
            index += 1
            continue
        if call.startswith("\\\n", index) and call[index - 1 : index] in (" ", "\t", "\n"):
            index += 2
            continue
        redirect = REDIRECT.match(call, index)
        if redirect is None and char in ";&|\n":
            mark = char * 2 if char in "&|" and call.startswith(char * 2, index) else char
            index += len(mark)
            if mark != "\n" and call[index : index + 1] in (";", "&", "|"):
                return None  # `;;`, `|&`, `&&&`
            current.after = mark
            commands.append(current)
            current = Command(before=mark)
            continue
        begin = index
        word: Word | None
        if redirect is None:
            if char in "#(){}":
                return None
            word = _word(call, index)
            if word is None:
                return None
            index = word.end
            fd = word.raw and DIGITS.fullmatch(word.text) and call[index : index + 1] in ("<", ">")
            if not fd:
                current.words.append(word)
                current.start = begin if current.start < 0 else current.start
                current.end = index
                continue
            redirect = REDIRECT.match(call, index)
            if redirect is None or len(word.text) > 1:  # zsh reads one digit only
                return None
        mark = redirect.group(0)
        index = redirect.end()
        while mark[-1] != "&" and call[index : index + 1] in (" ", "\t"):
            index += 1
        if index >= size or call[index] in " \t\n;&|<>#(){}":
            return None
        word = _word(call, index)
        if word is None or word.heredoc:
            return None
        index = word.end
        # GUARD-CLOSE-AC05: `<<'EOF'>x` is clear, as a quote ends the delimiter
        joined = mark in ("<<", "<<-") and call[index - 1] in "'\""
        if call[index : index + 1] in ("<", ">") and not joined:
            return None  # `<1-5>` is a glob in zsh
        current.redirects.append((mark, word))
        current.start = begin if current.start < 0 else current.start
        current.end = index
    commands.append(current)
    return commands


def _word(call: str, start: int) -> Word | None:
    """The shell word at `start`, or None when its text is not sure."""
    parts: list[str] = []
    length = 0  # characters in `parts`
    soft = -1
    raw = True
    index, size = start, len(call)
    while index < size:
        run = RUN.match(call, index)
        if run:
            text, index = run.group(0), run.end()
        elif call[index] in SOFT:
            text, index = call[index], index + 1
            soft = length if soft < 0 else soft
        elif call[index] == "'":
            closing = call.find("'", index + 1)
            if closing < 0:
                return None
            text, index, raw = call[index + 1 : closing], closing + 1, False
        elif call[index] == '"':
            if VALUE_START.match(call, index):
                end = _value_end(call, index) if raw and soft < 0 else None
                if end is None:
                    return None
                return Word(start, end, "".join(parts), False, -1, heredoc=True)
            found = _double_quoted(call, index + 1)
            if found is None:
                return None
            text, at, index = found
            raw = False
            if at >= 0 and soft < 0:
                soft = length + at
        elif call[index] == "\\":
            if call[index + 1 : index + 2] in ("", "\n", *"$`(){}"):
                return None
            text, index, raw = call[index + 1], index + 2, False
            soft = length if soft < 0 else soft
        elif call[index] in "$`(){}#":  # zsh may read `x#` as a glob for no `x` at all
            return None
        elif call[index] in " \t\n;&|<>":
            break
        else:  # another kind of space
            return None
        parts.append(text)
        length += len(text)
    return Word(start, index, "".join(parts), raw and soft < 0, soft)


def _double_quoted(call: str, index: int) -> tuple[str, int, int] | None:
    """The text of a `"..."` part, its first backslash (-1: none) and where it ends."""
    parts: list[str] = []
    length = 0
    soft = -1
    while index < len(call):
        run = QUOTED_RUN.match(call, index)
        if run:
            parts.append(run.group(0))
            length += len(parts[-1])
            index = run.end()
        elif call[index] == '"':
            return "".join(parts), soft, index + 1
        elif call[index] == "\\":
            if call[index + 1 : index + 2] in ("", "\n", "$", "`"):
                return None  # the shell takes a line break out: an option could start there
            soft = length if soft < 0 else soft
            parts.append(call[index : index + 2])
            length += len(parts[-1])
            index += 2
        else:  # `$` or a backtick
            return None
    return None


def _value_end(call: str, start: int) -> int | None:
    """The end of AC04's heredoc value at `start`, or None when a shell may end it elsewhere."""
    opened = VALUE_START.match(call, start)
    if opened is None:
        return None
    delimiter = opened.group(2)
    line = opened.end() - 1  # the line break before the text
    closing = call.find(f"\n{delimiter}\n", line)
    if closing < 0 or not call.startswith(')"', closing + len(delimiter) + 2):
        return None
    end = closing + len(delimiter) + 4
    if call[end : end + 1] not in ("", " ", "\t", "\n", ";", "&", "|"):
        return None
    text = call[line : closing + 1]
    if "\\\n" in text or re.search(rf"\n[ \t]*{delimiter}\)", text):
        return None  # bash 3.2 joins a line that ends in a backslash with the next one
    parenthesis = text.find(")")
    if parenthesis >= 0 and QUOTE_LIKE.search(text, parenthesis):
        return None
    return None if AFTER_VALUE.search(call, end) else end


def _names(text: str) -> frozenset[str]:
    return frozenset(text.split())


@dataclasses.dataclass(frozen=True, slots=True)
class Rules:
    """What one program does with its options and which of its words are text.

    Short options are single letters; a `long` set holds names without `--`.
    """

    flags: str = ""  # letters that take no value
    values: str = ""  # letters that take the rest of the group, else the next word
    optional: str = ""  # letters that take the rest of the group, never the next word
    long: frozenset[str] = frozenset()  # no value
    long_values: frozenset[str] = frozenset()  # `--name=v` or the next word
    long_joined: frozenset[str] = frozenset()  # `--name=v` only
    long_optional: frozenset[str] = frozenset()  # `--name` or `--name=v`
    long_pairs: frozenset[str] = frozenset()  # the next two words
    text: frozenset[str] = frozenset()  # options whose value is text
    first: bool = False  # the first operand is text ...
    unless: frozenset[str] = frozenset()  # ... when none of these options is there
    numbers: bool = False  # `-5` is an option
    groups: bool = True  # `-ab` is `-a -b`
    joined: bool = True  # `-kVALUE` is `-k VALUE`
    stops: bool = False  # an option after an operand is unclear (git stops with an error)
    early: bool = False  # a text option after an operand is unclear (some versions stop there)
    message: bool = False  # a text option may have AC04's heredoc value
    language: str = ""  # `jq` or `yq`: the first operand is a program that may load a file
    at_files: bool = False  # a word that starts with `@` names a file of arguments
    through_shell: bool = False  # `npx` of older npm hands the words to a shell in double quotes
    loads: bool = False  # it may run a file of the project (a test, a config, a filter file)
    most: int = -1  # the most operands (-1: any)
    any: bool = False  # it opens nothing, whatever its words are


CONTEXT = "after-context before-context"
GREP = Rules(
    flags="EFGPinrRlLcvwxosqhHaIb",
    values="efABCm",
    long=_names(
        "ignore-case line-number recursive files-with-matches files-without-match count "
        "invert-match word-regexp line-regexp only-matching quiet silent no-messages no-filename "
        "with-filename fixed-strings extended-regexp basic-regexp perl-regexp text line-buffered"
    ),
    long_values=_names(f"regexp file include exclude exclude-dir {CONTEXT}"),
    long_joined=_names("context max-count binary-files"),
    long_optional=_names("color colour"),
    text=_names("-e --regexp"),
    first=True,
    unless=_names("-e --regexp -f --file"),
    numbers=True,
    early=True,
)
RG = Rules(
    flags="bsclFL.ixNUoPpqSauHIwvn0",
    values="ABCEefgMmrtTj",
    long=_names(
        "hidden ignore-case smart-case case-sensitive files-with-matches files-without-match "
        "count count-matches fixed-strings line-number no-line-number heading no-heading multiline "
        "multiline-dotall only-matching pcre2 no-ignore no-ignore-vcs follow word-regexp "
        "line-regexp invert-match json text trim vimgrep column no-filename with-filename "
        "no-messages quiet stats unrestricted null pretty passthru files type-list no-config crlf"
    ),
    long_values=_names(
        f"regexp file glob iglob {CONTEXT} context max-count max-columns max-depth replace type "
        "type-not threads color sort sortr encoding"
    ),
    text=_names("-e --regexp"),
    first=True,
    unless=_names("-e --regexp -f --file --files --type-list"),
)
GIT_GREP = Rules(
    flags="nilLcwvEGFPIahHqWopr",
    values="efABCm",
    long=_names(
        "cached untracked and or not all-match ignore-case line-number name-only "
        "files-with-matches files-without-match fixed-strings extended-regexp basic-regexp "
        "perl-regexp word-regexp invert-match count only-matching heading break no-color "
        "show-function function-context column quiet text"
    ),
    long_joined=_names(f"max-depth max-count threads context {CONTEXT}"),
    long_optional=_names("color"),
    text=_names("-e"),
    first=True,
    unless=_names("-e -f"),
    numbers=True,
    stops=True,
)
GIT_LOG = Rules(
    flags="pisuzEFPwbg",
    values="nSG",
    long=_names(
        "oneline patch no-patch stat shortstat numstat name-only name-status summary all branches "
        "tags remotes reverse graph no-merges merges first-parent follow regexp-ignore-case "
        "extended-regexp fixed-strings perl-regexp basic-regexp all-match invert-grep pickaxe-all "
        "pickaxe-regex abbrev-commit no-color topo-order date-order full-history raw"
    ),
    long_values=_names("grep author committer since until after before max-count"),
    long_joined=_names("skip format date diff-filter unified"),
    long_optional=_names("pretty decorate color abbrev"),
    text=_names("--grep -S -G"),
    numbers=True,
    groups=False,
)
GIT_COMMIT = Rules(
    flags="asqvn",
    values="mFtC",
    optional="Su",
    long=_names(
        "all signoff no-signoff quiet verbose amend no-edit allow-empty allow-empty-message "
        "no-verify no-gpg-sign"
    ),
    long_values=_names("message file template author date reuse-message"),
    long_joined=_names("cleanup"),
    long_optional=_names("gpg-sign untracked-files"),
    text=_names("-m --message"),
    message=True,
)
GIT_TAG = Rules(
    flags="asfdlv",
    values="mFu",
    optional="n",
    long=_names("annotate sign no-sign force delete list verify"),
    long_values=_names("message file local-user"),
    long_joined=_names("sort format cleanup"),
    text=_names("-m --message"),
    message=True,
)
JQ = Rules(
    flags="rcnseSCMajR",
    long=_names(
        "raw-output compact-output null-input slurp exit-status sort-keys color-output "
        "monochrome-output ascii-output join-output raw-input tab stream stream-errors seq "
        "unbuffered raw-output0"
    ),
    long_values=_names("indent"),
    long_pairs=_names("arg argjson"),
    first=True,
    language="jq",
)
YQ = Rules(
    flags="rneCMPNjv",
    values="opI",
    long=_names(
        "unwrapScalar null-input exit-status colors no-colors prettyPrint no-doc tojson raw-output"
    ),
    long_values=_names("output-format input-format indent"),
    loads=True,
    first=True,
    language="yq",
)
PYTEST = Rules(
    flags="xqvsl",
    values="kmrn",
    long=_names(
        "exitfirst quiet verbose showlocals lf last-failed ff failed-first nf new-first co "
        "collect-only no-header no-summary disable-warnings strict-markers strict-config"
    ),
    long_values=_names("tb maxfail durations color capture"),
    text=_names("-k"),
    loads=True,
    at_files=True,
)
# jest reads its options with yargs, vitest with cac and mri. mri gives an option
# a version does not know the next word, so only long-known switches are listed.
JEST = Rules(
    flags="i",
    values="tcw",
    long=_names(
        "runInBand ci silent verbose forceExit detectOpenHandles passWithNoTests colors no-cache "
        "no-coverage no-watchman expand"
    ),
    long_values=_names("testNamePattern config maxWorkers testTimeout rootDir"),
    long_optional=_names("bail watchAll"),
    text=_names("-t --testNamePattern"),
    loads=True,
    groups=False,
    joined=False,
)
VITEST = Rules(
    values="tcr",
    long=_names("run passWithNoTests no-watch no-coverage no-color"),
    long_values=_names("testNamePattern config root"),
    long_joined=_names(
        "reporter project environment pool maxWorkers bail silent testTimeout retry"
    ),
    text=_names("-t --testNamePattern"),
    loads=True,
    groups=False,
    joined=False,
)


def _gh(flags: str, values: str, long: str, long_values: str, text: str) -> Rules:
    return Rules(
        flags=flags,
        values=values + "R",
        long=_names(long),
        long_values=_names(long_values + " repo"),
        text=_names(text),
        message=True,
    )


TITLE = "-t --title -b --body"
PR_FLAGS = "draft fill fill-first fill-verbose no-maintainer-edit dry-run"
EDITS = (
    "title body body-file milestone add-assignee add-label add-project "
    "remove-assignee remove-label remove-project"
)
RELEASE = "title notes notes-file target discussion-category"
GH = {
    ("pr", "create"): _gh(
        "df", "abBFHlmprtT", PR_FLAGS,
        "assignee base body body-file head label milestone project reviewer title template", TITLE,
    ),
    ("pr", "edit"): _gh(
        "", "bBFmt", "remove-milestone", f"{EDITS} base add-reviewer remove-reviewer", TITLE
    ),
    ("pr", "comment"): _gh("", "bF", "edit-last create-if-none", "body body-file", "-b --body"),
    ("pr", "review"): _gh(
        "acr", "bF", "approve comment request-changes", "body body-file", "-b --body"
    ),
    ("pr", "merge"): _gh(
        "dmrs", "AbFt", "admin auto delete-branch disable-auto merge rebase squash",
        "author-email body body-file match-head-commit subject", "-t --subject -b --body",
    ),
    ("issue", "create"): _gh(
        "", "abFlmptT", "",
        "assignee body body-file label milestone project title template type", TITLE,
    ),
    ("issue", "edit"): _gh("", "bFmt", "remove-milestone", EDITS, TITLE),
    ("issue", "comment"): _gh("", "bF", "edit-last create-if-none", "body body-file", "-b --body"),
    ("release", "create"): _gh(
        "dp", "Fnt", "draft generate-notes latest notes-from-tag prerelease verify-tag",
        f"{RELEASE} notes-start-tag", "-t --title -n --notes",
    ),
    ("release", "edit"): _gh(
        "", "Fnt", "draft latest prerelease verify-tag", f"{RELEASE} tag", "-t --title -n --notes"
    ),
}  # fmt: skip
MKDIR = Rules(flags="pv", values="m", long=_names("parents verbose"), long_values=_names("mode"))
WC = Rules(flags="lwcmL", long=_names("lines words bytes chars"))
LS = Rules(flags="1AaCcdFfGghiklmnopqRrSstux", long_optional=_names("color"))
GIT_ADD = Rules(
    flags="AuvnfN", long=_names("all update verbose dry-run force intent-to-add no-all")
)
ANY = Rules(any=True)

# The programs of a clear call, by their first words: the longest match counts.
PROGRAMS: dict[tuple[str, ...], Rules] = {
    ("grep",): GREP,
    ("egrep",): GREP,
    ("rg",): RG,
    ("jq",): JQ,
    ("yq",): YQ,
    **{("yq", name): YQ for name in ("eval", "e", "eval-all", "ea")},
    ("pytest",): PYTEST,
    ("python", "-m", "pytest"): PYTEST,
    ("python3", "-m", "pytest"): PYTEST,
    ("jest",): JEST,
    ("vitest",): VITEST,
    ("vitest", "run"): VITEST,
    ("npx", "jest"): dataclasses.replace(JEST, through_shell=True),
    ("npx", "vitest"): dataclasses.replace(VITEST, through_shell=True),
    ("npx", "vitest", "run"): dataclasses.replace(VITEST, through_shell=True),
    ("git", "grep"): GIT_GREP,
    ("git", "log"): GIT_LOG,
    ("git", "commit"): GIT_COMMIT,
    ("git", "tag"): GIT_TAG,
    ("git", "add"): GIT_ADD,
    ("git", "status"): Rules(
        flags="sbvz",
        long=_names("short branch long verbose"),
        long_optional=_names("porcelain ignored untracked-files"),
    ),
    ("git", "diff"): Rules(
        flags="pwbsz",
        long=_names(
            "cached staged patch no-patch name-only name-status shortstat numstat summary "
            "no-color check minimal ignore-all-space ignore-space-change"
        ),
        long_joined=_names("unified diff-filter"),
        long_optional=_names("stat color"),
        groups=False,
    ),
    **{("gh", *name): rules for name, rules in GH.items()},
    ("cat",): Rules(flags="benstuvAET"),
    ("mkdir",): MKDIR,
    ("wc",): WC,
    ("ls",): LS,
    ("head",): Rules(flags="qv", values="nc", numbers=True),
    ("tail",): Rules(flags="fFqvr", values="nc", numbers=True),
    ("sort",): Rules(flags="bdfgiMhnRrVucsz", values="kt"),
    ("uniq",): Rules(flags="cdui", values="fs", most=1),
    ("cut",): Rules(flags="s", values="dfcb"),
    ("echo",): ANY,
    ("true",): ANY,
}  # fmt: skip
LONGEST = max(map(len, PROGRAMS))
# AC05: the programs that may stand next to a `cat` or `tee` that writes notes.
BESIDE_NOTES = {("mkdir",): MKDIR, ("wc",): WC, ("ls",): LS, ("git", "add"): GIT_ADD}

FILTER_WORD = re.compile(r"\w+", re.ASCII)
LOADS_MODULE = frozenset({"import", "include", "modulemeta"})
# yq's operators that open a file or run a text the input holds, also with no
# parenthesis (`load_str .name`): `lexer_participle.go`. A key after one dot is none.
YQ_OPENS = re.compile(r"[()]|load|eval|system", re.IGNORECASE)
YQ_KEY = re.compile(r"(?<!\.)\.[A-Za-z_]\w*", re.ASCII)
YQ_UNSURE = re.compile(r"['\"$@]")
# What `sh` or `cmd.exe` reads inside double quotes, or ends them with.
NOT_THROUGH_SHELL = re.compile(r"[\"$`%^&|<>!\\\n]")


# GUARD-PROSE-AC08: a `*` or `**` before a plain name, with no path or wildcard around it.
STAR = re.compile(r"(?<![./*?\\])\*{1,2}(?=[A-Za-z_][A-Za-z0-9_]*(?![\w./*?{\\]))")
# One whole call: `python3 - <<'EOF'`, a body, and a last line equal to the delimiter.
PYTHON_CALL = re.compile(
    r"(?P<head>[ \t]*python3?(?:[ \t]+-)?[ \t]*<<[ \t]*"
    r"(?P<quote>['\"])(?P<end>[A-Za-z0-9_]+)(?P=quote)[ \t]*\n)(?P<body>.*\n)(?P<tail>(?P=end)\n*)",
    re.DOTALL,
)
ARITHMETIC = re.compile(r"\$\(\([A-Za-z0-9_ +*/%-]*\)\)")
# With one of these beside the arithmetic, the place of a quote is not sure.
UNSURE = re.compile(r"\$[({'\"]|[`\\#]|<<")


def without_stars(call: str, most: int) -> str:
    """A Bash call without the star of each star word in code (GUARD-PROSE-AC08).

    `*args` in a Python heredoc that is the whole call, and `*x` in a plain
    `$((...))`, are no file wildcards: no shell expands them. The name after the
    star stays, so `*credentials` is still checked as `credentials`. A call that
    is not surely one of these comes back as it is.
    """
    if "*" not in call or len(call) > most or "\r" in call:
        return call
    python = PYTHON_CALL.fullmatch(call)
    if python:
        return python["head"] + _python_body(python["body"], python["end"]) + python["tail"]
    if "$((" not in call or UNSURE.search(ARITHMETIC.sub("", call)):
        return call
    kept: list[str] = []
    quote = ""
    index = 0
    while index < len(call):
        char = call[index]
        sums = ARITHMETIC.match(call, index) if char == "$" and quote != "'" else None
        if sums:
            kept.append(STAR.sub("", sums[0]))
            index = sums.end()
            continue
        if char in "'\"" and quote in ("", char):
            quote = "" if quote else char
        kept.append(char)
        index += 1
    return "".join(kept)


def _python_body(body: str, end: str) -> str:
    """The body without stars on its lines with no quote; whole when a text may span lines."""
    lines = body.split("\n")
    if '"""' in body or "'''" in body or end in lines:
        return body
    if any(x.endswith("\\") or x.count("'") % 2 or x.count('"') % 2 for x in lines):
        return body
    plain = [x if any(c in x for c in "'\"`\\") else STAR.sub("", x) for x in lines]
    if any(x.strip() == end for x in plain):  # `*EOF` would end the heredoc for the guard
        return body
    return "\n".join(plain)


def without_text(call: str, cwd: str, most: int) -> str | None:
    """The call with each word AC01 to AC04 exempt replaced by a plain one, or None.

    None when the call has no such word, or is not clear (AC06).

    Args:
        call: The Bash command as the agent wrote it.
        cwd: The call's working folder ("" when unknown).
        most: The longest call that is read.
    """
    commands = split(call) if len(call) <= most else None
    if commands is None:
        return None
    exempt: list[tuple[Word, str]] = []
    stores = loads = False
    for command in commands:
        found = _text_words(command, cwd)
        if found is None:
            return None
        exempt += found
        names = [word.text for word in command.words[:2]]
        stores = stores or names in (["git", "commit"], ["git", "tag"])
        program = _program(command.words, PROGRAMS)
        loads = loads or (program is not None and program[0].loads)
    if not exempt or (stores and loads):  # git keeps a message in `.git/COMMIT_EDITMSG`
        return None
    out: list[str] = []
    copied = 0
    for word, option in sorted(exempt, key=lambda one: one[0].start):
        out += (call[copied : word.start], option, STAND_IN)
        copied = word.end
    return "".join([*out, call[copied:]])


def known_options(command: Command, programs: dict[tuple[str, ...], Rules]) -> bool:
    """Whether a simple command is one of `programs` with only options its table lists."""
    found = _program(command.words, programs)
    return found is not None and _read(command.words[found[1] :], found[0]) is not None


def _program(words: list[Word], programs: dict[tuple[str, ...], Rules]) -> tuple[Rules, int] | None:
    """The rules of a command's program and where its arguments start; names are plain words."""
    names: list[str] = []
    for word in words[:LONGEST]:
        if not word.raw:
            break
        names.append(word.text)
    for count in range(len(names), 0, -1):
        rules = programs.get(tuple(names[:count]))
        if rules is not None:
            return rules, count
    return None


def _no_write(mark: str, target: Word) -> bool:
    """Whether a redirect writes no file and gives the program no heredoc."""
    if mark == "<":
        return True
    if mark == ">&":
        return target.raw and DIGITS.fullmatch(target.text) is not None
    return ">" in mark and mark != "<>" and target.raw and target.text == "/dev/null"


def _text_words(command: Command, cwd: str) -> list[tuple[Word, str]] | None:
    """The text words of one simple command, each with the option it is joined to.

    None when the command makes the whole call unclear (AC06).
    """
    if not command.words:
        return None if command.redirects else []
    if not all(_no_write(mark, target) for mark, target in command.redirects):
        return None
    found = _program(command.words, PROGRAMS)
    if found is None:
        return None
    rules, start = found
    words = command.words[start:]
    if rules.any:
        return None if any(word.heredoc for word in words) else []
    if rules.at_files and any(word.text.startswith("@") for word in words):
        return None
    if rules.through_shell and any(NOT_THROUGH_SHELL.search(word.text) for word in words):
        return None
    read = _read(words, rules)
    if read is None:
        return None
    options, operands, exempt = read
    if rules.first and operands and not options & rules.unless:
        first = operands[0]
        if first.soft >= 0:
            return None
        if rules.language:
            if _opens_file(first.text, rules.language):
                return None
            if rules.language == "yq" and _maybe_file(first.text, cwd):
                return exempt
        exempt.append((first, ""))
    return exempt


def _opens_file(program: str, language: str) -> bool:
    """Whether a jq or yq program may load a file or run a text that does."""
    if not LOADS_MODULE.isdisjoint(FILTER_WORD.findall(program)):
        return True
    return language == "yq" and YQ_OPENS.search(YQ_KEY.sub(" ", program)) is not None


def _maybe_file(program: str, cwd: str) -> bool:
    """Whether a yq filter may name a file: yq opens a first word that exists as a path."""
    if not cwd or YQ_UNSURE.search(program):
        return True
    try:
        return os.path.lexists(os.path.join(cwd, program))
    except ValueError:
        return True


Read = tuple[set[str], list[Word], list[tuple[Word, str]]]


def _read(words: list[Word], rules: Rules) -> Read | None:
    """The options, the operands and the text option values of a command, or None.

    None for an option the table does not list, a value that is missing, starts
    with `-` or may become several words, and a word that may become an option.
    """
    options: set[str] = set()
    operands: list[Word] = []
    exempt: list[tuple[Word, str]] = []
    ended = False
    index = 0
    while index < len(words):
        word = words[index]
        text = word.text
        index += 1
        if ended or not text.startswith("-") or text == "-":
            if word.heredoc or (not ended and word.soft == 0 and text[0] in "*?[^"):
                return None  # `*` may become a file name that starts with `-`
            operands.append(word)
            continue
        if text == "--":
            if word.soft >= 0:
                return None
            ended = True
            continue
        if rules.stops and operands:
            return None
        if rules.numbers and word.raw and DIGITS.fullmatch(text, 1):
            continue
        found = _long(text, rules) if text.startswith("--") else _short(text, rules)
        if found is None:
            return None
        names, value, wanted = found
        options.update(names)
        if word.heredoc and wanted == 1 and not text.startswith("--"):
            value = len(text)  # `-m"$(cat ...)"`: the heredoc value is joined
        if value < 0:  # no joined value
            if word.soft >= 0 or word.heredoc:
                return None
            following = words[index : index + wanted]
            index += wanted
            if len(following) < wanted:
                return None
            if any(one.text.startswith("-") or one.soft >= 0 for one in following):
                return None
            joined = ""
        else:
            if word.soft >= 0 and (word.soft < value or not text.startswith("--")):
                return None  # `-g*` may become `-g`, which takes the next word
            following, joined = [word], text[:value]
        if names[-1] in rules.text:
            one = following[0]
            if one.soft >= 0 or (rules.early and operands):
                return None
            if one.heredoc and (not rules.message or one.text != joined):
                return None
            exempt.append((one, joined))
        elif any(one.heredoc for one in following):
            return None
    if rules.most >= 0 and (len(operands) > rules.most or any(w.soft >= 0 for w in operands)):
        return None
    return options, operands, exempt


# The options a word holds, where a joined value starts (-1: none) and how many next words it takes.
Option = tuple[list[str], int, int]


def _long(text: str, rules: Rules) -> Option | None:
    """Reads a `--name` or `--name=value` word."""
    name, equals, _ = text[2:].partition("=")
    if equals:
        takes = name in rules.long_values | rules.long_joined | rules.long_optional
        return (["--" + name], len(name) + 3, 0) if takes else None
    if name in rules.long or name in rules.long_optional:
        return ["--" + name], -1, 0
    if name in rules.long_values:
        return ["--" + name], -1, 1
    return (["--" + name], -1, 2) if name in rules.long_pairs else None


def _short(text: str, rules: Rules) -> Option | None:
    """Reads a group of short options; the first that takes a value takes the rest."""
    names: list[str] = []
    for at, letter in enumerate(text[1:], 2):
        names.append("-" + letter)
        more = at < len(text)
        if letter in rules.values:
            if more and not rules.joined:
                return None
            return (names, at, 0) if more else (names, -1, 1)
        if letter in rules.optional:
            return names, at if more else -1, 0
        if letter not in rules.flags or (more and not rules.groups):
            return None
    return names, -1, 0
