# Design: The guard reads text as text, not as secret file names (GUARD-PROSE)

## Host plan

None.

## Approach

- One new module, `guard_text.py`, with one job: prove that a Bash call is clear (AC06) and give it back with each text word (AC01 to AC04) replaced by the plain word `x`; else give None. It never judges a file name.
- `named_secret` (guard.py:884) first checks the call as today. Only when that refuses, and the call is a Bash call the agent makes itself (not PowerShell, not a nested string), it asks `guard_text` for the call without its text words and checks that the same way. So an unclear call gets today's verdict by construction, and every other word meets today's checks.
- `split`: one pass over the characters gives simple commands, words (place, unquoted text, first place the shell may change) and redirects. Anything it is not sure of gives None.
- Options: one `Rules` row of data per program (or per `gh` and `git` subcommand). One generic reader uses all rows. An option that is not in the row makes the call unclear. The jest, vitest, yq, jq, rg, pytest and gh rows were checked against their source or `--help` on 2026-12-29.
- Stricter than the AC list where a program can still open a file (AC06: in doubt, every word): a `yq` filter with the operator `load`, `eval` or `system` (they need no parenthesis; a key such as `.system` is fine); `$`, a backtick, `"` or another shell character in an `npx` call (older npm hands the words to `sh` or `cmd.exe` in double quotes); an unquoted word that starts with a glob, or a short option with one or with a backslash (it may become an option); a redirect whose target runs into another `<` or `>` (zsh: `<1-5>` is a glob); an unquoted `^` in the exempt word and an unquoted `#` anywhere (zsh may expand them); a `grep -e` after an operand (with `POSIXLY_CORRECT` set, GNU `grep` reads no option there and opens the pattern); a backslash and line break anywhere but after a blank, and at a line end in the heredoc value (bash 3.2 joins the lines); `git commit` or `git tag` with a program that may run a project file (`.git/COMMIT_EDITMSG`); a heredoc other than AC04's value; and `gh` commands with no text option.
- AC05: `_text_heredocs` (guard.py:635) keeps its rules. Before them, `_notes_call` writes the new forms as the old plain ones: an accepted target as `notes.md`, the launcher path as `specone`, and `mkdir`, `wc`, `ls` and `git add` taken out when they may stand there.
- AC07: `_self_targets` (guard.py:2613) gives the files of `touch`, and `WRITE_TOOLS` (guard.py:3026) lists it for wrappers. Not in `_write_targets`, which the `[secrets]` config check also reads: AC07 does not name the config.
- Rejected: exempting words by value (`grep -v .env .env`); teaching `_bash_secret_words` each exemption (scattered cases).
- Risks: a shell or program version that reads a word in another way. Covered by the AC06 table, a differential test, a fuzz check against the local shells while building, and the attacker review.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/tests/test_guard_prose.py | New table tests | AC01-AC08 |
| plugin/cli/src/specone/guard_text.py | New parser and option tables; `without_stars` | AC01-AC06, AC08 |
| plugin/cli/src/specone/guard.py | Second check without text words; heredoc forms; `touch`; a check without star words | AC01-AC08 |
| docs/security.md | What is text, what stays refused and the workaround; `touch`; star words | AC01-AC08 |
| plugin/cli/ARCHITECTURE.md | The new module | AC06 |
| .specone/knowledge/apps/cli/patterns.md | Moved citations | AC06 |
| .specone/knowledge/apps/cli/architecture.md | Moved citations | AC06 |
| .specone/knowledge/apps/cli/patterns/guard-hint.md | Moved citations | AC06 |
| .specone/knowledge/apps/cli/patterns/guard-gaps-three.md | Moved citations | AC06 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`re`, `dataclasses`, `os.path`) | 3.11+ | stack.md; already used in guard.py |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing table tests for every AC, all refused examples, the differential and the speed test (covers: GUARD-PROSE-AC01, GUARD-PROSE-AC02, GUARD-PROSE-AC03, GUARD-PROSE-AC04, GUARD-PROSE-AC05, GUARD-PROSE-AC06, GUARD-PROSE-AC07)
- [x] 1.2 `guard_text.py` and the second check in `named_secret` (covers: GUARD-PROSE-AC01, GUARD-PROSE-AC02, GUARD-PROSE-AC03, GUARD-PROSE-AC04, GUARD-PROSE-AC06; new pattern: a parser that proves or gives None)
- [x] 1.3 The wider heredoc forms (covers: GUARD-PROSE-AC05; reuse: `_text_heredocs` (plugin/cli/src/specone/guard.py:635))
- [x] 1.4 `touch` as a write form (covers: GUARD-PROSE-AC07; reuse: `_self_targets` (plugin/cli/src/specone/guard.py:2613))
- [x] 1.5 `docs/security.md`, `ARCHITECTURE.md` and the moved citations (covers: GUARD-PROSE-AC06, GUARD-PROSE-AC07; new pattern: docs only)
- [x] 2.1 Failing table tests for both places and every refused example (covers: GUARD-PROSE-AC08)
- [ ] 2.2 `without_stars` in `guard_text.py`, used by `named_secret`, and `docs/security.md` (covers: GUARD-PROSE-AC08; reuse: `without_text` (plugin/cli/src/specone/guard_text.py:546))
