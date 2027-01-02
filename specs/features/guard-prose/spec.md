---
id: GUARD-PROSE
title: The guard reads text as text, not as secret file names
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, docs/security.md, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/guard_text.py]
tests: [plugin/cli/tests/]
depends_on: [E2E-FIXES, SECRET-GUARD, SECRET-LIST, GUARD-SHELL, GUARD-GAPS-THREE, GUARD-SELF, HUMAN-ONLY]
last_reviewed: 2027-01-02
---

# The guard reads text as text, not as secret file names

## Purpose

The specone guard reads each shell command an agent wants to run. It refuses a
command that names a secret file, such as `.env` or `credentials.json`. Today
it reads almost every word as a possible file name. So it also refuses a
search for the word `credentials`, a commit message that ends in `.env`, and
notes that mention secrets. In the v0.34.0 release audit it refused 64 of 381
ordinary commands, many for this reason. Agents then lose time or stop.

This spec lets a secret-like word through in five places where the program
reads it as text and never opens it as a file. Every word that a program can
open stays checked. When the guard cannot read a command for sure, it checks
every word, as today.

The audit also found a small gap in the other direction: `touch` can create a
file in the launcher's folder. This spec refuses it. AUDIT-FIXES-AC05 makes
the launcher ignore such files.

## Users and scenarios

- An agent runs `grep -rn credentials src`. The guard allows it.
- An agent runs `grep -rn password .env`. The guard refuses it, as today.
- An agent commits with a message that mentions `.env`, in the multi-line
  form Claude Code uses. The guard allows it.
- An agent writes notes about secrets to `/tmp/notes.md` with a heredoc.
  The guard allows it.
- A reviewer reports a tracked secret file by its path, and the agent sends
  that report to `specone findings add`. The guard allows it.
- An agent runs `touch .specone/bin/json.py`. The guard refuses it.

## Requirements

- When a word is only the search pattern, filter, test selector, message or
  title of a listed command, the system shall not read it as a file name.
- When a heredoc writes notes with `cat` or `tee`, or feeds the specone CLI,
  the system shall read its body as text under the limits of AC05.
- If the guard cannot tell for sure that a word is such text, then the system
  shall check it as today.
- When an agent runs `touch` on a file the guard protects, the system shall
  refuse it.
- When a star stands before a name in Python code or arithmetic, the system
  shall not read it as a file wildcard (AC08).

## Acceptance criteria

In AC01 to AC04, "exempt" means that the secret-file check does not look at
that word. The word must be plain text and the call must be clear, as AC06
defines both. A word is exempt by its place in one simple command, never by
its text: every other word of the call, also an equal one, is checked as
today.

The guard reads options as the program does:

- Redirects and their targets are taken out first. A target is always checked.
- After `--` every word is an operand.
- In a short flag group, the first letter that takes a value takes the rest
  of the group, or else the next word. An option whose value is optional
  (`--color`, `-S` of `git commit`) takes the rest of its group and never the
  next word, so `git commit -Sm .env` stays refused.
- A value that is the next word and starts with `-` makes the call unclear
  (AC06).
- "No `-f`" means that option in no form: alone, joined, in a group (`-rf`) or
  as `--file=<f>`.

### GUARD-PROSE-AC01: A search pattern is not a file

- **Given** a Bash call
- **When** `grep`, `egrep`, `rg` or `git grep` gets a pattern with `-e` or
  `--regexp` (as the next word, joined, or after a short flag group such as
  `-rne`), or, when none of these, no `-f` or `--file`, and no `rg` option
  that takes no pattern (`--files`, `--type-list`) is anywhere in the command,
  as its first operand; or `git log` gets a value with `--grep`, `-S` or `-G`
  (as the next word or joined)
- **Then** that pattern is exempt: `grep -rn credentials src`,
  `grep -rnE 'credentials|token' src`, `grep -rn '\.env' .gitignore`,
  `rg -l credentials src`, `git grep credentials`,
  `git log --grep=credentials` and `git log -S credentials` are allowed
- **And** these stay refused with the secret-file reason, because the program
  opens that word as a file or uses it to pick files:
  - an operand: `grep -rn password .env`, `grep credentials credentials`,
    `grep -v .env .env`, `rg credentials; cat credentials`;
  - an operand next to `-e` or `-f`: `grep -e x .env`, `grep .env -e x`,
    `grep -- -e .env`, `grep --color -- -e .env`, `git grep -e x -- .env`;
  - a pattern file: `grep -fe .env`, `grep -rnf .env src/a.py`;
  - a file list or glob: `rg --files .env`, `rg .env --files`,
    `grep -r --include=.env password .`, `rg -g '.env*' password`,
    `git log -S x -- .env`;
  - a redirect: `grep password < .env`, `grep -e < .env .`

### GUARD-PROSE-AC02: A jq or yq filter is not a file

- **Given** a Bash call
- **When** `jq`, or `yq` (also `yq eval`, `yq e`, `yq eval-all` and `yq ea`),
  gets its filter as its first operand, with no `-f`, `--from-file` or
  `--expression` anywhere in the command
- **Then** the filter is exempt: `jq '.credentials' config.json`,
  `jq -r .env package.json` and `yq '.services.app.env' compose.yml` are
  allowed
- **And** a filter of either program stays checked when it holds the word
  `import`, `include` or `modulemeta` (a word is a run of letters, digits and
  `_`)
- **And** a `yq` filter stays checked when it holds a quote, a parenthesis,
  `$` or `@`, or when a path of that name exists from the call's working
  folder, because `yq` then opens it (`yq .env compose.yml` in a folder with a
  `.env` file is refused)
- **And** `jq . .env`, `jq -rf .env a.json`, `jq --slurpfile a .env . b.json`,
  `jq --rawfile a .env . b.json`, `jq -n 'import "./credentials" as $c; $c'`
  and `yq '.a' .env` stay refused

### GUARD-PROSE-AC03: A test selector is not a file

- **Given** a Bash call
- **When** `pytest`, `python -m pytest` or `python3 -m pytest` gets a value
  with `-k` (as the next word or joined), or `jest`, `vitest` or `vitest run`,
  also after `npx`, gets one with `-t` as the next word, or with
  `--testNamePattern` as the next word or after `=`
- **Then** that value is exempt: `pytest -k credentials`,
  `pytest -k 'not credentials' tests` and
  `npx jest -t 'reads credentials'` are allowed
- **And** test files, folders and every other option value stay checked:
  `pytest -k x .env`, `pytest -c .env`, `pytest -k @.env`,
  `npx jest --config .env -t x` and `npx jest -t --config=credentials.json`
  stay refused
- **And** `jest` and `vitest` split a one-dash word letter by letter, so one
  with more than one letter or with a joined value makes the call unclear:
  `npx jest -tc=.env`, `npx jest -tc.env` and `npx vitest -tc=.env` stay
  refused

### GUARD-PROSE-AC04: Commit and pull request text is not a file

- **Given** a Bash call
- **When** `git commit` or `git tag` gets a message with `-m` or `--message`
  (also after a short flag group such as `-am`), or `gh pr`, `gh issue` or
  `gh release` gets a text with `--title`, `--subject`, `--body` or
  `--notes`, or with a short form of one (`-t` and `-b`; `-n` only for
  `gh release`)
- **Then** the text is exempt, also when it names a path:
  `git commit -am 'chore: ignore .env'`,
  `git tag -a v1 -m 'docs for config/.env'` and
  `gh pr create --title 'credentials' --body 'reads .env'` are allowed
- **And** the value may also be exactly this form, the heredoc value:
  `"$(cat <<'EOF'`, a line break, the text, a line `EOF`, and `)"`, where the
  delimiter is any plain word (`[A-Za-z0-9_]+`) in single or double quotes and
  the text ends at the first line equal to it; the whole text is then exempt
- **And** some shells can end that value at another place, so no word of the
  call is exempt, the text included, when one of these holds:
  - a line of the text starts, after spaces or tabs, with the delimiter
    followed by `)`: the text line `EOF)"; cat .env #`;
  - a `)` in the text has a `"`, `$` or backtick anywhere after it in the
    text: the text line `x)"; cat .env #`;
  - after the value's closing `"`, the rest of the call, later lines included,
    holds a quote or a parenthesis: the text line `it's` followed by
    `-m 'x)"' -m '; cat ./credentials #'`, the text line `x)" '` followed by
    `-m '; cat ./credentials #'`, or a second heredoc value
- **And** a message `don't commit .env` in the heredoc value is allowed when
  nothing, or only plain words such as `&& git status`, follow it
- **And** any other command substitution in the value, an unquoted delimiter
  (`<<EOF`) or any other word inside the `$(...)` keeps the call checked as
  today: `git commit -m "$(cat .env)"`, `gh pr create --body "$(cat .env)"`
  and a heredoc value that starts `"$(cat .env <<'EOF'` stay refused; so does
  the heredoc value as the value of any other option, such as `-F`
- **And** what these commands open stays checked: `git commit -F .env`,
  `git commit -m x .env`, `git commit -m x -- -m .env`, `git commit -t .env`,
  `gh pr create --title x --body-file .env`,
  `gh release create v1 .env --notes x`, `gh issue create --template .env`
  and `gh api x -F body=@.env` stay refused

### GUARD-PROSE-AC05: Heredoc notes to any plain path are prose

- **Given** a Bash call that meets every condition of E2E-FIXES-AC01, with
  only the changes below
- **When** the guard checks a heredoc body
- **Then** the write target of `cat` or `tee` may also be an absolute path,
  and may be in single or double quotes (then with spaces too), as long as it
  has no `$`, backtick, backslash, glob or brace character and no part that
  starts with `.`; with the body line "Never commit credentials to the
  repo.", `cat > /tmp/notes.md <<'EOF'`, `cat > "notes.md" <<'EOF'` and
  `tee "/tmp/my notes.md" <<'EOF'` are allowed
- **And** a target file named `cat` or `tee`, in any letter case and with any
  ending, keeps the body checked, because the same call could then run it
- **And** when a piece writes the body to a file, the call may also hold
  `mkdir`, `wc`, `ls` and `git add`, joined by `&&`, `;` or a line break and
  never by a pipe, with no option, in full or shortened, that reads file names
  from a file (`--files0-from`, `--pathspec-from-file`), with no word between
  `git` and `add`, and only when the name of every write target ends in `.md`
  or `.txt`: `mkdir -p out && cat > out/notes.md <<'EOF'`, and the same
  heredoc followed by `wc -l notes.md` or `git add notes.md`, are allowed
- **And** in such a call a target with any other name keeps the body checked,
  because `git add` or a later program could read or run it: git's own files
  (`config`, `config.worktree`, `commondir`, `HEAD`, `gitconfig`), a script
  that a git filter runs (`clean.sh`) or a program (`wc`); any other added
  program (`sh`, `python3`, `make`, `git commit`) keeps the body checked, as
  today
- **And** the bare word `specone` may also be a path, plain or in quotes, when
  its real path (links followed) is the project's own `.specone/bin/specone`,
  the `bin/specone` of the CLI that runs the guard, or `specone.cmd` next to
  one of them; a path to any other `specone`, a launcher that is itself a
  link, or a folder change (`cd`) in the call keeps the body checked
- **And** a secret name written as a path in a body still counts, as in
  E2E-FIXES-AC01 (`cat > /tmp/notes.md <<'EOF'` with `see config/.env` stays
  refused), except in a heredoc whose `<<` is on the `specone findings add`
  command itself, called by the bare word or the launcher path: a report
  with `"file": "config/.env"` is allowed there
- **And** these stay refused: `cat > .env <<'EOF'`, `cat > /srv/.env <<'EOF'`,
  `cat .env > /tmp/x <<'EOF'`, and `cat > /tmp/x.sh <<'EOF'` with the body
  line `cat .env`, followed by `sh /tmp/x.sh`; a body line
  `fsmonitor = cat .env` written to `g/config`, followed by
  `git --git-dir=g --work-tree=. add .`; and the same line written to
  `config` or `/opt/homebrew/etc/gitconfig`, or `cat .env` written to
  `clean.sh`, each followed by `git add .`

### GUARD-PROSE-AC06: When in doubt, the guard checks every word

- **Given** a Bash call with a word that AC01 to AC04 could exempt
- **When** that word is not plain text, or the call is not clear
- **Then** no word of the call is exempt, and the call is checked as today
- **And** a word is plain text when each part of it is in single quotes; in
  double quotes with no `$`, backtick or backslash; or unquoted with no `$`,
  backtick, backslash, `~`, glob or brace character. AC04's heredoc value is
  the only exception. So `grep .en* src/a.py` stays refused, because the shell
  can turn `.en*` into several file names
- **And** a call is clear only when all of these hold:
  - its quotes and heredocs close, it has no CR and no comment (an unquoted
    `#` that starts a word), and it has at most `MAX_COMMAND` characters;
  - besides AC04's heredoc value, it has no `$` or backtick outside single
    quotes, and no `(`, `)`, `{` or `}` outside quotes;
  - each simple command starts with its program as a plain, unquoted,
    lower-case name, with no assignment, wrapper (`sudo`, `env`, `xargs`) or
    folder in front of it;
  - each program is one of `grep`, `egrep`, `rg`, `jq`, `yq`, `pytest`,
    `python -m pytest`, `python3 -m pytest`, `jest`, `vitest`, `npx jest`,
    `npx vitest`, `cat`, `mkdir`, `wc`, `ls`, `head`, `tail`, `sort`, `uniq`,
    `cut`, `echo`, `true`; `git` followed directly by `grep`, `log`, `commit`,
    `tag`, `add`, `status` or `diff`; or `gh` followed directly by `pr`,
    `issue` or `release`;
  - no command, with or without such a word, has an option, in full or
    shortened, that reads arguments, revisions or file names from a file or
    from standard input (such as `--files0-from`, `--pathspec-from-file` or
    `git log --stdin`), or that names a program to run (such as
    `--compress-program`, or `-O` of `git grep`); and no word of a `pytest`
    call starts with `@`;
  - no `jq` or `yq` command has `-f` or `--from-file`, or a filter with the
    word `import`, `include` or `modulemeta`; and no `yq` command has
    `--expression`, `--split-exp-file` or a filter with a parenthesis;
  - no command writes a file: no redirect that holds a `>`, with or without a
    number (`>`, `>>`, `>|`, `&>`, `>&`, `<>`), other than to `/dev/null` or
    `&N`, no second operand of `uniq`, and no option that writes one (such as
    `sort -o`, `--output` or `yq -i`);
  - in every command, with or without such a word, the guard knows each option
    and whether it takes a value; an unknown or shortened option, `git -c`, or an
    option that takes the next word in only some versions of the program (such
    as `--context` without `=` in `grep`) makes the call unclear
- **And** a test shows these stay refused: `echo x | xargs grep credentials`,
  `grep -o '.env' .gitignore | xargs cat`,
  `grep -o '.env' .gitignore | yq 'load_str(.)'`,
  `grep -ho 'cat .env' notes.md | sh`,
  `grep -oz '.env' .gitignore | sort --files0-f=-`,
  `jq -nr '".env"' | git log -p --stdin`,
  `grep -ho 'import "./credentials" as $c; $c' notes.md | jq -nf /dev/stdin`,
  `grep -ho '"./credentials"' notes.md | jq modulemeta`,
  `jq -nr '"cat .env"' > .husky/pre-commit && git commit -m x`,
  `jq -nr '"cat .env"' 1<> .husky/pre-commit && git commit -m x`,
  `grep -c x a.py # -e '` with a next line `cat ./credentials #'`,
  `cat $(grep -o '.env' .gitignore)`, `grep x {a,.env}`,
  `grep --context 3 credentials src`, `cd sub && grep credentials .`,
  `sudo grep credentials src`, `bash -c "cat .env"`,
  `npx -c 'cat .env' jest`, `grep --unknown credentials src` and
  `git -c alias.log=x log -S credentials`
- **And** the guard may treat more calls as unclear than this list, and check
  more bodies than AC05 lists, when a shell or a version of a program could
  read a word in another way than the guard; this only ever refuses more, every
  example in AC01 to AC05 keeps its verdict, and `docs/security.md` lists the
  common cases
- **And** a PowerShell call, a string handed to a shell (`bash -c "..."`) and
  the Grep and Glob tools are checked as today

### GUARD-PROSE-AC07: `touch` on a guarded file is refused

- **Given** the guard, in Claude Code and with `--host codex|copilot|gemini`
- **When** a shell or PowerShell call runs `touch` with a file operand that
  is a proof file (HUMAN-ONLY-AC06), a file of GUARD-SELF-AC01 (any file at
  any depth below `.specone/bin/`, that folder itself, or
  `.github/hooks/specone.json`), or a shared hook file that holds the specone
  hook (GUARD-SELF-AC02)
- **Then** the guard refuses it with the reason that file has today for other
  write commands; `touch .specone/bin/json.py`,
  `touch specs/features/x/state.json` and `touch .github/hooks/specone.json`
  are refused, also when the file does not exist yet
- **And** the file is found as for `rm`: in any letter case, by a glob, a
  brace list or a link, after a `cd` in the same call, after `--`, and after
  a wrapper (`sudo touch ...`, `env touch ...`)
- **And** `touch src/a.py`, `touch specs/features/x/spec.md` and
  `touch -r .specone/bin/specone src/a.py` (which only reads the first file)
  are allowed; so is `touch` on a folder above a guarded file, such as
  `.specone`, because it changes no file

### GUARD-PROSE-AC08: A star before a name in Python code or arithmetic is not a file

A "star word" is `*` or `**` directly before a plain name: letters, digits and
`_`, not starting with a digit, with no dot or slash (`*s`, `**k`, `*args`).
Today the guard reads it as a wildcard and refuses it, because `*s` could mean
a file that ends in `.jks`.

- **Given** a call of the Bash tool
- **When** a star word stands in Python code in a heredoc or in arithmetic, as
  the next two clauses define them
- **Then** the guard does not read the star word as a wildcard:
  `python3 - <<'EOF'` with the line `def f(*args, **k):`, and
  `echo $((a *x))` are allowed
- **And** Python code in a heredoc needs all of these:
  - the whole call is one command: `python3` or `python`, then nothing or `-`,
    then one heredoc, with no other redirect and nothing after the body;
  - the delimiter is a plain word (`[A-Za-z0-9_]+`) in quotes, and a line equal
    to it closes the body; the call has no CR;
  - the line with the star word has no quote, backtick or backslash;
  - the body has no triple quote, no line that ends in a backslash, and no line
    with an odd number of `'` or of `"`
- **And** arithmetic is `$((...))` in the command text, outside single quotes
  and heredoc bodies and with no backslash before the `$`, that holds only
  letters, digits, `_`, spaces and `+`, `-`, `*`, `/`, `%` between `$((` and
  the first `))`
- **And** these stay refused: `cat *m`, `ls src/*s`, `find . -name '*s'`,
  `bash -c 'cat *m'`, `echo $((a)) *m`, `echo $((cat *m) )`; with the body line
  `cat *m`, the heredocs of `bash`, `pwsh -Command -`, `cat <<'EOF' | sh`,
  `python3 -c 'import os,sys; os.system(sys.stdin.read())'` and
  `cat > /tmp/t.c` followed by `sh /tmp/t.c`; and the bodies of
  `python3 - <<'EOF'` with `glob.glob('*m')`, `os.system('cat *m')`,
  `os.system(f'{'cat *m'}')`, or a triple-quoted text with the line `cat *m`
- **And** every other rule still reads the whole call: the same heredoc with
  `def f(*args):` and `open('.env')` stays refused
- **And** when the guard cannot tell one of these places for sure, it checks
  the word as today

## Constraints and non-goals

- Amends these approved ACs, each by an `Amended by GUARD-PROSE` History line
  written now, with no AC text change (D0034):
  - SECRET-GUARD-AC02: "a Bash command names a secret file as an argument or
    redirect target": a word that AC01 to AC04 exempt is text, not a file.
  - E2E-FIXES-AC01: "write target other than a plain relative name", "when a
    piece writes a file, every piece is `cat` or `tee`", "every simple command
    of the call is such a reader", "quoted or escaped program name" and "the
    bare word `specone`" get AC05's additions (four more programs, and the
    launcher path, also in quotes); "every word still counts ... in a body of
    a call outside the Given limits" no longer holds for AC04's heredoc value
    and for a body that AC05 reads as prose; and "a secret name in such a body
    counts only when it is written as a path" no longer holds for a body that
    `specone findings add` reads: no name counts there.
  - GUARD-SHELL-AC06 and GUARD-GAPS-THREE-AC01: their conditions for a code
    name (such as "no file of that name exists") no longer matter for a word
    that AC01 to AC04 exempt. They still hold for every other word. The
    GUARD-GAPS-THREE constraint that `grep '\.env' README.md` and
    `rg "process\.env"` stay refused changes: the first is now allowed as a
    pattern (AC01); the second stays refused, for its backslash in double
    quotes (AC06).
  - GUARD-SELF-AC01, GUARD-SELF-AC02 and HUMAN-ONLY-AC06: the write forms on
    one of these files also include `touch` (AC07). The folder clauses of
    GUARD-SELF-AC01 and GUARD-SELF-AC02 do not apply to `touch`, except on
    `.specone/bin/` itself.
- No weaker protection for a real read of a secret file. A word that a
  program opens stays checked: file operands, `-f <file>`, `-F <file>`,
  `--include` and `-g` globs, redirects, and every command substitution other
  than AC04's heredoc value.
- AC01 to AC06 change only the secret-file check. The checks for human-only
  commands, proof files, `[secrets]` and pull request approvals still read the
  whole call, exempt words included.
- GUARD-HINT (building now) also changes `guard.py` and merges first; this
  build starts from the merged file. Nothing here changes GUARD-HINT:
  PowerShell calls get no exemption (GUARD-HINT-AC01, AC05), the `!` form is
  not touched (AC02), and `PATHSPECS` in a commit message or a pattern still
  counts for a rollback in the same call (AC03).
- The programs of a clear call are a list of what is allowed, not of what is
  refused, so a program nobody thought of keeps today's check. `cd` is left
  out, so `cd sub && grep -rn 'process.env\.' .` stays refused, as
  GUARD-GAPS-THREE-AC01 says.
- A clear call writes no file, because a later program in the same call could
  run it (a git hook, a test file). So `grep -rn credentials src > out.txt`
  stays refused; run it without the redirect.
- AC04's rule for an early or late end is needed on macOS: its bash 3.2 can end
  the value at a `)` in the text, or, after an open quote in the text, at a
  `)` in a later word, and then runs what follows (seen 2026-12-29; zsh does
  not). So a message with a secret-like word and a `)` before a code span in
  backticks stays refused, and so does one with a quoted word after the value;
  put `--title '...'` before `--body`. The tests run no shell.
- AC05's `.md` and `.txt` rule is only for a call with one of the four added
  programs. A call with only `cat` or `tee` may write any plain name.
- A positional name after `jest` or `vitest` (`npx jest credentials`) picks
  the test files to open, so it stays checked. Use `-t`.
- AC05 compares the launcher's place, not its content: other rules guard the
  file (GUARD-SELF). Only `findings add` accepts names written as a path,
  because a reviewer must name a tracked secret file. The CLI applies its own
  secret rules to such a path.
- AC05's absolute target opens nothing new, because the file tool `Write`
  already accepts any body text.
- AC08 amends, for a star word only: SECRET-GUARD-AC02 in effect (its
  constraint on wildcards) and the E2E-FIXES-AC01 clause "every word still
  counts ... read by any other program".
- No shell expands a star inside AC08's arithmetic: seen 2027-01-02 in bash,
  zsh, dash, sh and ksh; with a parenthesis inside, some shells do. A Python
  program can still build a file name, or hand its own text to a shell, in
  other ways; the guard is best effort there, as it is for Python today.
- Left out of AC08 on purpose, so checked as today: a body with a docstring or
  an apostrophe such as `don't`, a line with both a quote and a star word, and
  a call with a second command. A C or other code file with a star word can
  already be written when `cat > <file>` is the only command of the call.
- Two calls in a row are not tied together: a first call can write names to a
  file, and a second one can read them. That gap exists today with the file
  tools; the guard is best effort (`docs/security.md`).
- Not in scope, checked as today: URLs, branch names, `kubectl`,
  `echo '.env' >> .gitignore`, source files named like a secret file
  (SEC-11), a target with a part that starts with `.` (`.github/notes.md`), a
  delimiter with a hyphen, `fgrep`, `ag`, `sed` and `awk`, messages in
  `$'...'`, and other `git` or `gh` commands.
- The guard stays one bounded pass: its work grows in line with the call's
  length. A test feeds a call of about 64,000 characters made of many
  `grep -e x a;` commands, and one `git commit` with a heredoc value of that
  size, and the guard decides each in under 1 second of CPU time.
- Tests are safe on Linux, macOS and Windows: they give the hook its JSON in
  process and run no shell, use a temporary folder as the working folder, and
  skip a link check where the system cannot make one.
- `docs/security.md` says in plain words which words the guard reads as text,
  and lists `touch` with the refused write forms. Docs only, with no test of
  its own.
- Tests: 1 to 2 per Then or And clause; no repeated cases. Every example
  marked refused is one row of a table in the tests.
- No new dependency, command, flag or JSON field.

## Glossary

- **Guard:** the `specone guard` hook that checks an agent's tool call before
  it runs.
- **Secret-like word:** a word that matches the secret file list, such as
  `.env` or `credentials`.
- **Operand:** a word after the program name that is not an option or an
  option's value.
- **Simple command:** one program with its words, between `;`, `&&`, `||`,
  `|`, `&` and line breaks.
- **Heredoc:** text given to a program between `<<'EOF'` and a line `EOF`.
- **Prose:** a heredoc body that is read as text (E2E-FIXES-AC01).
- **Command substitution:** `$(...)` or backticks; the shell runs what is
  inside.
- **`MAX_COMMAND`:** the longest command the guard splits into words, 64,000
  characters.
- **Launcher:** `.specone/bin/specone`, the small script that starts the
  specone CLI.
- **Proof file:** a file that records a spec's approval or review, such as
  `state.json` or `review.sarif`.
- **Shared hook file:** a tool's settings file that also holds the user's own
  entries (GUARD-SELF).

## Open questions

## History

- 2026-12-29: Created from the v0.34.0 release audit (SEC-01, SEC-02, SEC-03,
  SEC-06, PL-06) and its re-audit; the owner approved the narrow forms in
  principle on 2026-12-29.
- 2026-12-29: Amended by GUARD-PROSE: GUARD-PROSE-AC06 amended: AC06: the guard may refuse more unclear calls than listed; the build is stricter in rare forms (spec sync)
- 2026-12-29: Done (full lane); change note changes/2026-12-29-guard-prose.md.
- 2026-12-29: Constraints: "in under 1 second of CPU time" is now tested as growth, not as a fixed time: `plugin/cli/tests/speed.py` compares a call of about 64,000 characters with one a quarter as long, because a fixed limit measured the CI machine. Constraints and AC text unchanged.
- 2027-01-02: GUARD-PROSE-AC08 amended: fix: the guard refuses ordinary code such as a star before a name in a heredoc or in arithmetic as a secret file (AC08)
- 2027-01-02: Done (full lane); change note changes/2027-01-02-star-words.md.
