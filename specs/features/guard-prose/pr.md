fix(GUARD-PROSE): a star before a name in Python code or arithmetic is not a file

## What changed

- The guard no longer refuses a star before a name in Python code, when a `python3` or `python` heredoc is the whole call: `def f(*args, **k):`.
- The same in plain arithmetic: `echo $((a *x))`.
- Only the star is ignored. The name after it is still checked, and so is every other word of the call.
- In any doubt the guard checks the word as before: a second command, a docstring, an apostrophe, a quote on the same line, or a backslash, `#`, `<<` or another `$(` beside the arithmetic.

Known limits:

- A Python program can still build a file name, or hand its own text to a shell, in other ways. The guard is best effort there, as before.
- No shell runs in the tests. That shells do not expand a star in such arithmetic was seen on macOS in bash, zsh, dash, sh and ksh; Git Bash was not tried.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| GUARD-PROSE-AC08 | A star before a name in Python code or arithmetic is not a file | `plugin/cli/tests/test_guard_prose.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=GUARD-PROSE` | 2 | 2027-01-02T10:48:26Z |
| green | `make -C ../.. test-spec SPEC=GUARD-PROSE` | 0 | 2027-01-02T10:48:34Z |
| verify | `make -C ../.. check` | 0 | 2027-01-02T10:49:32Z |

## Review

Review: 26 findings in all rounds since 2026-12-29 (4 in this change: 2 major, 2 minor); open 0, fixed 26, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-02-star-words.md](changes/2027-01-02-star-words.md)
