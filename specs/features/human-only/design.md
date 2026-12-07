# Design: Only the owner approves, waives, accepts or forces (HUMAN-ONLY)

## Host plan

None.

## Approach

`guard.py` gets two pure-text checks next to the secret check, run on the
same hook payload, with no new import (the hook runs before every tool
call). `human_only(command)` splits the Bash command at `;`, `&&`, `||`,
`|` and newlines, then looks in each part for the CLI word (last path part
`specone`, or a `python*` word followed by `-m specone`), skips global
flags (`--json`, `--root <path>`, ...) and returns the command name when
the next words are `approve`, `findings waive` or `findings accept`, or
when any later word is `--force` or `--force=...`; a `-h` or `--help` word
allows it. When `shlex` cannot split the command, a regex on the raw text
(`specone` followed later by `approve|waive|accept|--force`) decides
(AC01, AC02). `proof_file_write(tool, input)` refuses file tools on
`state.json` or `review.sarif` under the specs folder, and Bash write
targets: redirect targets, `tee` arguments, the last argument of `cp`,
`mv` and `install`, and the file arguments of `sed -i`, `perl -i` and `rm`
(AC06). The path is resolved against the hook's `cwd` (and a `cd` in the
command); it counts when a folder on it is named `specs` or a `spec.md` sits
beside it (a project whose specs folder has another name), without loading
the project. A command over 64 KB is not parsed: it is refused when it names
the CLI or a proof file, so the hook stays far inside its timeout.

`cli._Parser` sets `allow_abbrev=False`; subparsers inherit the class, so
every command rejects shortened options (AC03).

`approve.py`'s validate check adds `waived_blocker` for each blocker with
status `waived` in `load_findings(spec)` (lazy import of `findings`, which
imports `state`; a `SpeconeError` from a broken file is skipped) (AC04).

The spec, fix and review skills show the owner the exact command, wait and
check the result; the review skill stops accepting findings; `make
skills` refreshes the portable copies; each skill says to show the
command without `! ` when it is named `specone-<name>` (AC05).

Rejected: a CLI-side check (TTY or token): agents can run a pseudo-TTY,
and a token needs setup; D0051 chose the hook.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/guard.py | human-only and proof-file checks | HUMAN-ONLY-AC01, HUMAN-ONLY-AC02, HUMAN-ONLY-AC06 |
| plugin/cli/src/specone/cli.py | `allow_abbrev=False` | HUMAN-ONLY-AC03 |
| plugin/cli/src/specone/approve.py | `waived_blocker` warning | HUMAN-ONLY-AC04 |
| plugin/skills/spec/review-and-approval.md, plugin/skills/fix/SKILL.md, plugin/skills/review/SKILL.md (+ portable copies) | ask the owner | HUMAN-ONLY-AC05 |
| docs/cli-json.md, docs/troubleshooting.md | warning code, hook refusals | HUMAN-ONLY-AC04, HUMAN-ONLY-AC01 |
| plugin/cli/tests/test_human_only.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`argparse` `allow_abbrev`, `shlex`) | 3.11+ | plugin/cli/pyproject.toml |
| Claude Code PreToolUse hook (`tool_input.command`, `permissionDecision: "deny"`) | current | https://code.claude.com/docs/en/hooks, checked 2026-12-07 |

## New dependencies

None.

## Tasks

### Phase 1: CLI
- [x] 1.1 Write failing tests for the hook, shortened options and waived_blocker (covers: HUMAN-ONLY-AC01, HUMAN-ONLY-AC02, HUMAN-ONLY-AC03, HUMAN-ONLY-AC04, HUMAN-ONLY-AC06)
- [x] 1.2 Implement the checks in guard.py, allow_abbrev in cli.py and the warning in approve.py; docs (covers: HUMAN-ONLY-AC01, HUMAN-ONLY-AC02, HUMAN-ONLY-AC03, HUMAN-ONLY-AC04, HUMAN-ONLY-AC06; reuse: `shell_words` (plugin/cli/src/specone/guard.py:69), `forced_move` check (plugin/cli/src/specone/approve.py:466), `load_findings` (plugin/cli/src/specone/findings.py:408))

### Phase 2: skills
- [x] 2.1 Write failing skill tests and change the spec, fix and review skills; run `make skills` (covers: HUMAN-ONLY-AC05; reuse: the "If this skill is named `specone-spec`" rule (plugin/skills/spec/SKILL.md:18))
