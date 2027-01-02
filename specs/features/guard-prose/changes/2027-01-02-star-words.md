# Change note: a star before a name in code is not a file (GUARD-PROSE)

- Type: fix
- Date: 2027-01-02
- Spec: `specs/features/guard-prose/spec.md`
- Commit range: 838937ef..HEAD (branch `feat/v037`)
- Review: 26 findings in all rounds since 2026-12-29 (4 in this change: 2 major, 2 minor); open 0, fixed 26, waived 0.

## What changed

- The guard no longer refuses a star before a name in Python code, when a `python3` or `python` heredoc is the whole call: `def f(*args, **k):`.
- The same in plain arithmetic: `echo $((a *x))`.
- Only the star is ignored. The name after it is still checked, and so is every other word of the call.
- In any doubt the guard checks the word as before: a second command, a docstring, an apostrophe, a quote on the same line, or a backslash, `#`, `<<` or another `$(` beside the arithmetic.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| GUARD-PROSE-AC08 | new | `plugin/cli/tests/test_guard_prose.py` |

AC01 to AC07 are unchanged.

## Decisions made during the work

- Approval: akmamun chose the narrow option and approved GUARD-PROSE-AC08 on 2027-01-02.
- Two earlier drafts also covered compilers, Node and written files. The spec review found calls that could reach a secret file, so the AC was cut down. A C file with such a word can already be written when `cat > <file>` is the only command of the call.
- The security review found two holes in the code (a body line that became the end marker, a `<<` split by a line break). Both were proven with a failing test and fixed.
- Amended by History lines: E2E-FIXES-AC01 and SECRET-GUARD-AC02, for a star word only.
- Waivers: none. Forced moves: none.

## Follow-ups

- A Python program can still build a file name, or hand its own text to a shell, in other ways. The guard is best effort there, as before.
- No shell runs in the tests. That shells do not expand a star in such arithmetic was seen on macOS in bash, zsh, dash, sh and ksh; Git Bash was not tried.
