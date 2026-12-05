# Design: verify step: checks, spec sync and the failure loop (SKILL-VERIFY)

Scope: the internal `verify` skill run by `/specone:build` for a spec in
`verifying` (SKILL-VERIFY-AC01 to AC03), its eval scenarios in
`evals/verify/` and the seeds they need. Verify runs no helper agent.
Nothing here changes approved AC text or an accepted decision (D0034).

Accepted items that land in this spec (owner, 2026-12-01, "accept
recommendations and continue with workflow"; list in the session file
`accepted-for-1-6.md`):

- **P14-20 (skill part):** leaving `blocked` needs `--note "<answer>"`
  (exit 2 without). Any verify text that moves a spec out of `blocked`
  passes the user's answer as `--note`.
- **P14-15 (skill part):** a green run counts only with the same `--cmd`
  as the red run, or the app's configured `test`. Verify's no-behavior fix
  runs `specone testrun <ID> --phase green` with no `--cmd` (the configured
  test), so the `red_green_missing` refusal never fires for the wrong
  reason, and the forced move is the only override.
- **P14-17 (skill part):** verify keeps `specone validate <ID>
  --require-tests` for the one spec; `--from-state implementing` is the CI
  form (README) and is not used here.
- **P14-19 (built in CLI):** `specone validate` warns `forced_move` for each
  forced move since the last approval. Verify shows these warnings to the
  user and does not count them as a failed check (they are warnings).
- **P15-15:** `maxTurns` on agent files: verify has no agent, nothing to
  add.

Sources checked on 2026-12-01: https://code.claude.com/docs/en/skills
(frontmatter, `user-invocable: false`, `${CLAUDE_PLUGIN_ROOT}`) through
`docs/research/plugin-formats.md` sections 1d and 5a; the alongside
research (`docs/research/alongside.md`: F10 "verify gate" and F21 "living
spec kept in sync" are gaps no other tool closes by code; OpenSpec's verify
"does not block archive"). Read the docs again right before writing the
skill file (CLAUDE.md rule 8).

CLI behaviour this design relies on, checked on a scratch project
(fixture `node-npm-next` plus seed `todo-important-spec`, session
scratchpad, 2026-12-01):

- `specone context <ID> --json` gives `app: {name, path, test, lint,
  typecheck}`, each command a string or null.
- `specone testrun <ID> --phase verify --cmd "<c>" --json` records a run
  (`phase`, `command`, `exit_code`, `matched`, `output_tail`, ...); exit 0
  on pass, 1 on fail. A command that cannot start is recorded with exit
  code 127 and the shell message in `output_tail`. With no `--cmd` and no
  configured `test` it exits 2 with `specone.error/1` "no test command for
  app 'proj': set [[apps]].test ..." and records nothing.
- `state set <ID> implementing` from `verifying` is allowed and logged as
  `rework: true`. Back to `verifying` without a new red then green is
  refused with `red_green_missing` (`forceable: true`); with `--force
  --note "verify fix lint, no behavior change"` it moves, `forced: true`,
  and `specone validate` then warns `forced_move` naming the note.
- `validate <ID> --require-tests --json` reports `untested_ac` errors per
  AC with file and line.

## Host plan

None.

## Approach

The skill is a thin conductor (brief section 4). The CLI runs and records
every check and guards every move; the skill only reads the CLI JSON,
compares the diff with the ACs (the one reasoning task), asks, and
reports.

1. **Read the commands** (AC01). `specone context <ID> --json`, then
   `app.test`, `app.lint`, `app.typecheck`.
   - `test` null: verify fails at once with the CLI's reason (the missing
     `[[apps]].test`) and names the fix `specone stack detect --app <app>
     --test-command "<cmd>"` (CLI-STACK-AC07; no `--write --confirmed`, which
     would also rewrite and confirm `stack.md`). No other
     check runs, so nothing half-verified is recorded.
   - `lint` or `typecheck` null: that check is `skipped`; the report says
     so, naming the config key.
2. **Run each check once, through the CLI** (AC01). In order test, lint,
   typecheck: `specone testrun <ID> --phase verify --cmd "<command>"
   --json`. The test check passes the configured command explicitly with
   `--cmd`, so all three calls look the same and the eval regex can count
   exactly 3. The skill never runs a command itself as well. Then `specone
   validate <ID> --require-tests --json` (P14-17). A check passes only on
   exit 0; a command that cannot start (exit 127, or the CLI's own error)
   is a failure with the reason from `output_tail`. All checks run even if
   one fails, so one round shows every failure.
3. **Spec sync** (AC02). Only when every check passes (a failing build
   makes the comparison noise).
   - Diff base: the commit the branch `specone/<id-lower>` started from,
     `git merge-base <base branch> HEAD`, the same base rule as the review
     skill's first review (ask for the base branch only when it is
     unclear). Verify always checks the whole final diff, not only the
     part since the last review (spec Constraints: "Verify checks the final
     diff again").
   - Inputs: the spec's ACs (`specone context <ID> --json`, `acs`) and `git
     diff <base>...HEAD`, leaving out `specs/` and `.specone/`.
   - Two kinds of mismatch, each listed on its own line: behavior in the
     diff no AC describes, as `<file>:<line>: <what it does>`; an AC whose
     Then clause the code does not do, as `<AC ID>: <what is missing>`.
   - For each mismatch, one question: change the code or change the spec,
     with a suggested answer. Up to 4 per message (D0023). When the same
     code was already a review finding the user accepted or waived
     (read from `review.sarif` next to `spec.md`; the CLI has no findings
     list command), the
     suggestion is that earlier decision; it is still asked, because AC02
     makes the user choose.
   - Change the code: `specone state set <ID> implementing --by specone
     --note "spec sync: <AC ID or file:line>" --json` (rework), then the
     implement step in fix mode; a behavior change, so a red test first.
   - Change the spec: hand over to `/specone:spec <ID>`; its reopen route
     (SKILL-SPEC-REVIEW-AC03) moves `verifying` to `spec_review` and clears
     the approval. Verify never edits the spec itself.
   - No answer now: `specone state set <ID> blocked --question "<text>"
     --json` and stop. The way back out of `blocked` passes the user's
     answer as `--note` (P14-20). There is no "leave it": every mismatch
     ends in one of the two choices or in `blocked`.
4. **Pass** (AC01). Every check passed or was skipped (lint, typecheck
   only) and there is no mismatch: the spec stays in `verifying`. Report
   one line per check (`pass` or `skipped`) and the `forced_move`
   warnings, if any. Return `{"step": "verify", "status": "ok", ...,
   "next": "done"}` to `/specone:build`.
5. **Fail** (AC03).
   - Print each failed check from the recorded run: `command`,
     `exit_code`, the last lines of `output_tail`. Never re-run a command
     to get its output.
   - `specone state set <ID> implementing --by specone --note "verify failed:
     <check>[, <check>]" --json` (rework). The note prefix `verify failed:`
     is what the round count reads (step 6).
   - Hand the failed checks to the implement step in fix mode (contract
     owned by SKILL-IMPLEMENT). Two fix kinds:
     - **Behavior fix** (a failing test, a wrong result): a test that
       fails without the fix, red and green runs recorded as usual, then
       the implement step's normal move (`reviewing` in the full lane, so
       review sees the fix; `verifying` in the quick lane).
     - **No-behavior fix** (lint, typecheck): change the code, run `specone
       testrun <ID> --phase green --json` with no `--cmd` (the configured
       test; P14-15), then `specone state set <ID> verifying --by specone
       --force --note "verify fix <check>, no behavior change" --json`
       (CLI-APPROVE-AC04). Verify owns this command, because the note
       format is verify's; `<check>` is one word (`lint`, `typecheck`).
       If the green run fails, the fix did change behavior: go the
       behavior-fix way.
   - Run verify again.
6. **Three rounds** (AC03). A round is one `verifying -> implementing`
   move whose note starts `verify failed:`. Before each new round the
   skill counts those moves in `specone state get <ID> --json` history
   since the last user decision. The last decision is the latest
   `question` entry with `step: "verify"` in `<spec folder>/metrics.json`
   (written with `specone metrics add <ID> --question "<text>" --step
   verify --json` whenever verify asks the three-way question), else the
   last move into `verifying` that was not forced by a verify fix and not
   a rework. At 3, stop and offer, with one suggested: keep fixing (record
   the question, which resets the count), change the AC (`/specone:spec
   <ID>`, to `spec_review`), or cancel (`specone state set <ID> cancelled
   --json`). Spec sync questions are not rounds. This count is
   deterministic and belongs in the CLI (owner question 1); until then the
   rule is written once in the skill and pinned by a unit test that runs it
   on real CLI output.
7. **Finish** with the shared `finish-command` block: under `/specone:build`
   return the envelope `{step, status: ok|failed|blocked|stopped, summary
   (at most 300 words), next: done|implement|spec}`; alone, exactly one
   next step from `specone next --json`.

Shared blocks `find-cli`, `python-check` and `secret-files`
(PLUGIN-BASE-AC06) stay word for word. The frontmatter keeps
`user-invocable: false` (Claude Code; other tools ignore unknown keys per
the docs) and `metadata: {spec: SKILL-VERIFY}`.

Rejected: running the checks with Bash and recording afterwards (two
runs, two results; AC01 says once, through the CLI); stopping at the first
failed check (the user then fixes one thing per round and hits the
3-round stop sooner); spec sync before the checks (a red build makes every
AC look unimplemented); letting verify edit `spec.md` (the reopen route
and its approval rules live in `/specone:spec`); a subagent for spec sync
(the main session already has the diff and the ACs; one more agent adds a
handoff and no fresh-context benefit, since the reviewers already gave the
fresh view).

## Architecture

```text
/specone:build ──(state verifying)──> verify
  context --json ─> commands ─┬─ test null ─> FAIL (reason, fix command)
                              └─ testrun --phase verify --cmd  x3 (lint/type may be skipped)
                                 validate --require-tests
         any failed ──> print (command, exit_code, tail) ─> state implementing "verify failed: ..."
                        ─> implement fix ─┬─ behavior: red, green ─> reviewing|verifying
                                          └─ no behavior: green (configured test)
                                             ─> state verifying --force "verify fix <check>, no behavior change"
                        ─> round count from history (3 ─> ask: keep fixing / change AC / cancel)
         all pass ──> spec sync (diff base...HEAD vs ACs)
                        ├─ none ─> stays verifying, "next": "done"
                        └─ each mismatch ─> ask ─┬─ code ─> implementing "spec sync: ..."
                                                 ├─ spec ─> /specone:spec <ID> reopen ─> spec_review
                                                 └─ no answer ─> blocked --question
```

## Interfaces

Skill frontmatter (fields from the official docs):

```yaml
# plugin/skills/verify/SKILL.md
name: verify                 # /specone:verify, hidden from the menu
description: <what and when, under 1,024 chars>
user-invocable: false
license: MIT
metadata: {spec: SKILL-VERIFY}
```

CLI calls (all exist; `--json` everywhere). Earlier review decisions are
read from `specs/features/<id-lower>/review.sarif` (CLI-FINDINGS format).

```text
specone --version
specone context <ID> --json                        # app.test|lint|typecheck, acs
specone testrun <ID> --phase verify --cmd "<c>" --json
specone validate <ID> --require-tests --json
specone state get <ID> --json                      # runs, history (round count)
specone state set <ID> implementing --by specone --note "verify failed: <checks>" --json
specone state set <ID> implementing --by specone --note "spec sync: <ref>" --json
specone testrun <ID> --phase green --json          # no --cmd (P14-15)
specone state set <ID> verifying --by specone --force --note "verify fix <check>, no behavior change" --json
specone state set <ID> blocked --question "<text>" --json
specone state set <ID> <state> --note "<answer>" --json   # out of blocked (P14-20)
specone state set <ID> cancelled --json
specone metrics add <ID> --question "<text>" --step verify --json
specone next --json
```

Envelope to `/specone:build` (unchanged from the draft): `{"step":
"verify", "status": "ok" | "failed" | "blocked" | "stopped", "summary":
"<= 300 words", "next": "done" | "implement" | "spec"}`.

Reference rule for the round count, written in the test file only (the
CLI version is owner question 1):

```python
def verify_rounds(state: dict[str, Any], metrics: dict[str, Any]) -> int
# counts history moves verifying->implementing with note "verify failed:*"
# after the latest metrics question entry with step "verify" (else all
# since the last non-forced, non-rework move into verifying)
```

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/verify/SKILL.md` | Finish the draft: steps above, `--cmd` for the test check too, run all checks per round, spec sync only after all pass, diff base rule, suggestion from earlier review decisions, no-behavior fix command and P14-15 green rule, round count rule, `--note` out of `blocked`, `forced_move` warnings shown; remove the DRAFT note | SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03 |
| `plugin/cli/src/specone/templates/skills/specone-verify/` | Regenerated with `make skills` (portable copy) | SKILL-VERIFY-AC01 |
| `plugin/cli/tests/test_skill_verify.py` | New: skill text, CLI contract and eval/seed tests (Test plan) | SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03 |
| `evals/verify/01-05*.toml` | Remove DRAFT notes; set the test command with `--test-command`; lint `node scripts/lint-todos.mjs`, typecheck `node --check src/todos/todos.js`; 02 moves to `node-npm-next` (the seeds are JavaScript) | SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03 |
| `evals/verify/06-missing-test-command.toml` | New: no `[[apps]].test`; verify fails naming it and the `--test-command` fix; no verify run recorded | SKILL-VERIFY-AC01 |
| `evals/verify/07-spec-sync-change-code.toml` | New: drift seed, answer "change the code"; `verifying -> implementing` rework with note `spec sync:` | SKILL-VERIFY-AC02 |
| `evals/verify/08-then-not-implemented.toml` | New: seed where AC02's ordering is missing; `TODO-IMPORTANT-AC02` listed | SKILL-VERIFY-AC02 |
| `evals/seeds/todo-important-drift/`, `todo-important-lint-error/`, `todo-important-partial/` | New verify seeds: `src/todos/todos.js`, `src/todos/todos.test.js` (`node --test`, comments cite the AC IDs), `scripts/lint-todos.mjs` (stdlib: flags a `const`/`let` name never used again) | SKILL-VERIFY-AC02, SKILL-VERIFY-AC03 |
| `evals/seeds/todo-important-design/`, `todo-important-code/` | Shared with plan, implement, review, build evals: built once by the first Step 1.6 builder; verify adds them only if still missing | SKILL-VERIFY-AC01, SKILL-VERIFY-AC03 |
| `evals/agent/runner.py`, `evals/agent/tests/` | Shared: implement `[setup] branch` (today it is reported as skipped). With `branch`, the fixture is committed on `main`, then the branch is created and the seeds are copied and committed there, so `git diff main...HEAD` holds the seeded code. Built once by the first Step 1.6 builder | SKILL-VERIFY-AC02 |
| `evals/README.md` | `branch` meaning as above; seed rows for `todo-important-partial` and the lint script | SKILL-VERIFY-AC02, SKILL-VERIFY-AC03 |
| `CHANGELOG.md`, `docs/PROGRESS.md` | Step notes | SKILL-VERIFY-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter (`user-invocable`, `metadata`) | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/skills via `docs/research/plugin-formats.md` 1d, 5a (re-read before writing) |
| `specone testrun`, `state`, `validate`, `context`, `metrics`, `next`; `review.sarif` | this repo | scratch run 2026-12-01 (above) |
| `node --test`, `node --check` | Node 22+ (seeds and evals only) | Node docs; the eval host must have Node; unit tests skip with a reason when `node` is missing |
| `unittest`, `subprocess`, `tempfile`, `tomllib`, `json`, `re` | Python 3.11+ stdlib | Python docs |

## New dependencies

None. The seeds' lint script is plain Node with no package; no npm
install anywhere.

## Tasks

### Phase 1: Tests and evals first

- [x] 1.1 Write `test_skill_verify.py` AC01 tests: context gives the three commands (null when unset); `testrun --phase verify --cmd` records once, exit 0 pass, 1 fail, 127 recorded for a command that cannot start; no test command exits 2 naming `[[apps]].test` and records nothing; verify runs leave the state in `verifying`; `validate --require-tests` stays exit 0 with only `forced_move` warnings; skill text: each check through `testrun --phase verify --cmd`, `validate <ID> --require-tests` (no `--from-state`), "skipped" for lint and typecheck, never runs commands itself. Red on the draft (covers: SKILL-VERIFY-AC01)
- [x] 1.2 AC02 tests: `verifying -> implementing` with note `spec sync:` is rework; the reopen route takes `verifying` to `spec_review` with `approval: null`; skill text lists `<file>:<line>` and `<AC ID>` lines, asks code or spec per mismatch in batches of 4, hands spec changes to `/specone:spec <ID>`, uses the merge-base diff and leaves out `specs/` and `.specone/` (covers: SKILL-VERIFY-AC02)
- [x] 1.3 AC03 tests: failure print uses `command`, `exit_code`, `output_tail` from the recorded run; `verifying -> implementing` with `verify failed:` is rework; back to `verifying` without red/green is refused `red_green_missing`; green with no `--cmd` then `--force --note "verify fix lint, no behavior change"` moves and `validate` warns `forced_move`; the note matches eval 04's regex; leaving `blocked` without `--note` exits 2 and the skill text passes `--note` (P14-20); `verify_rounds` on real CLI output gives 3 after three failed rounds and 0 after a recorded decision; skill text offers keep fixing, change the AC, cancel (covers: SKILL-VERIFY-AC03)
- [x] 1.4 Eval and seed tests: every `evals/verify/*.toml` parses, cites a SKILL-VERIFY AC, names an existing fixture and seeds, uses only runner-supported setup fields; every AC has a scenario; with Node present, the `-code` seed passes `node --test` and the lint script, `-lint-error` fails only the lint script, `-drift` passes all checks, `-partial` fails no check but lacks the AC02 ordering (covers: SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03)
- [x] 1.5 Write the verify seeds and scenarios 06 to 08; align 01 to 05 (test command, lint and typecheck commands, fixture of 02, DRAFT notes); add the shared `todo-important-design` and `-code` seeds and the runner's `[setup] branch` only if no other Step 1.6 builder has (covers: SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03)

### Phase 2: Skill

- [x] 2.1 Re-read https://code.claude.com/docs (skills page) and note changes in `docs/research/plugin-formats.md` (covers: SKILL-VERIFY-AC01)
- [x] 2.2 Finish the command and check steps of `plugin/skills/verify/SKILL.md` (covers: SKILL-VERIFY-AC01)
- [x] 2.3 Finish the spec sync step (covers: SKILL-VERIFY-AC02)
- [x] 2.4 Finish the failure loop: print, rework move, fix kinds, P14-15 green rule, forced note, round count, three choices, `blocked` with `--note` (covers: SKILL-VERIFY-AC03)
- [x] 2.5 `make skills`, then `make check` (shared blocks exact, PLUGIN-BASE tests) and `claude plugin validate ./plugin --strict` (covers: SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03)

### Phase 3: Evals and docs

- [ ] 3.1 Run scenarios 01 to 08 with the agent runner (`python3 evals/agent/runner.py evals/verify`, QA-MASS-AC04), 5 runs each, pass rate 0.8; fix the skill text from what is seen (covers: SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03)
- [x] 3.2 Write the owner questions below into a Step 1.6 follow-ups proposal (covers: SKILL-VERIFY-AC03)
- [x] 3.3 `specone validate SKILL-VERIFY --require-tests` 0 errors; update CHANGELOG and `docs/PROGRESS.md` (covers: SKILL-VERIFY-AC01, SKILL-VERIFY-AC02, SKILL-VERIFY-AC03)

## Test plan (QA)

Deterministic checks live in `plugin/cli/tests/test_skill_verify.py`
(stdlib `unittest`, temp projects from `tests/support.py` and
`tests/flow_support.py`; every test name starts `test_SKILL_VERIFY_ACnn_`).
What the model does is proved by the scenario evals in `evals/verify/`
(D0022: 5 runs, pass rate 0.8). Both are traced: `tests:
[evals/verify/]` is rewritten to `evals/verify/**` by trace (P15-4), and
each scenario's `covers` names its AC.

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-VERIFY-AC01 | `plugin/cli/tests/test_skill_verify.py` | `test_SKILL_VERIFY_AC01_context_gives_check_commands`, `..._verify_run_recorded_once_with_exit_codes`, `..._command_that_cannot_start_is_a_failure`, `..._missing_test_command_exit_2_no_run`, `..._verify_runs_keep_state`, `..._forced_move_warning_not_an_error`, `..._skill_runs_checks_through_cli_only`, `..._skill_reports_skipped_lint_typecheck` | integration, unit |
| SKILL-VERIFY-AC01 | `evals/verify/01-all-checks-pass.toml`, `02-missing-lint.toml`, `06-missing-test-command.toml` | scenario names | e2e (agent eval) |
| SKILL-VERIFY-AC02 | `plugin/cli/tests/test_skill_verify.py` | `test_SKILL_VERIFY_AC02_change_code_is_rework`, `..._change_spec_reopens_to_spec_review`, `..._skill_lists_file_line_and_ac_id`, `..._skill_asks_code_or_spec_in_batches`, `..._skill_diff_base_and_exclusions` | integration, unit |
| SKILL-VERIFY-AC02 | `evals/verify/03-spec-sync.toml`, `07-spec-sync-change-code.toml`, `08-then-not-implemented.toml` | scenario names | e2e (agent eval) |
| SKILL-VERIFY-AC03 | `plugin/cli/tests/test_skill_verify.py` | `test_SKILL_VERIFY_AC03_failure_print_from_recorded_run`, `..._failed_round_is_rework`, `..._unforced_leave_refused`, `..._no_behavior_fix_forced_and_logged`, `..._note_matches_eval_regex`, `..._blocked_return_needs_note`, `..._round_count_on_real_history`, `..._skill_offers_three_choices` | integration, unit |
| SKILL-VERIFY-AC03 | `evals/verify/04-lint-fix-loop.toml`, `05-three-rounds.toml` | scenario names | e2e (agent eval) |
| all | `plugin/cli/tests/test_skill_verify.py` | `test_SKILL_VERIFY_AC01_AC02_AC03_evals_and_seeds` | unit |
| all | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Edge and failure cases beyond the main paths: no test command (06), a
command that cannot start (02), lint and typecheck missing (02), an AC
whose Then is not implemented (08), "change the code" (07), a no-behavior
fix whose green run fails (unit test: falls back to the behavior-fix way
in text), a decision that resets the round count (unit test 1.3), leaving
`blocked` without `--note` (unit test 1.3), Python missing (shared block,
PLUGIN-BASE tests). Node-dependent tests skip with a reason when `node` is
not on PATH; `make check` stays green either way and branch coverage stays
at or above 90% (the new file adds tests only).

## Risks

- **Round count in prose.** The count is deterministic logic and reads two
  files; the model can miscount. Mitigation: one rule, one reference test
  on real CLI output, eval 05 counts exactly 3 failed verify runs. The
  real fix is owner question 1.
- **Spec sync is judgment.** The model may miss drift or flag test-only
  code. Evals 03, 07 and 08 check both mismatch kinds with seeds built for
  it; `specs/` and `.specone/` are left out of the diff.
- **Eval runner gaps (shared).** `[setup] branch` is listed in the README
  but reported as skipped by the runner, and 14 scenarios of plan,
  implement, review, build and verify use it. Without it the seeded code
  sits on `main` and the spec sync diff is empty (03, 07, 08 then fail for
  the wrong reason). One builder must add it once (Dependencies).
- **Missing shared seeds.** `todo-important-design` and
  `todo-important-code` are named by many Step 1.6 scenarios and do not
  exist yet. Two builders writing them in parallel would collide; one
  owner (the first Step 1.6 builder) writes them.
- **Fixture commands.** `node-npm-next` has `lint = "npm run lint"`
  (eslint, not installed) and no test script. Every verify scenario sets
  its own lint, typecheck and test commands in `[setup] commands`, so no
  scenario depends on npm packages.
- **Full-lane behavior fix goes through review again.** After a behavior
  fix the implement step moves to `reviewing` (SKILL-IMPLEMENT-AC05), so a
  verify failure costs one more review of the fix diff only (review
  converges, D0034 item 2). A no-behavior fix goes straight back to
  `verifying`. This matches the ACs; noted so the build eval timings are
  not a surprise.
- **Forced moves pile up.** Each lint fix adds a `forced_move` warning to
  `specone validate` until the next approval. They are expected and shown;
  `--strict` CI turns them into errors by design (P14-19).
- **Agent eval runner.** Scenarios need a live AI tool; `make check` does
  not run them.

## Dependencies on other Step 1.6 specs

- **SKILL-IMPLEMENT:** the fix-mode hand-off (failed checks in, red/green
  or green-only out). Verify owns the forced no-behavior move and its note;
  implement owns the code change and the red/green runs.
- **SKILL-REVIEW:** the diff base rule (`specone/<id-lower>` start) is the
  same; review moves the spec into `verifying`.
- **SKILL-BUILD:** calls verify for `verifying`, reads the envelope, and
  its "3 verify rounds" limit is this AC03 count (no second counter).
- **SKILL-DONE:** runs after `"next": "done"`; the done guard repeats
  `validate --require-tests` and refuses open blockers (P14-14).
- **Shared eval pieces:** `[setup] branch` in the runner and the
  `todo-important-design` / `-code` seeds, built once by the first Step 1.6
  builder.
- Built already: SKILL-SPEC-REVIEW (reopen to `spec_review`), CLI-STACK-AC07
  (`--test-command`).

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_skill_verify.py` (35 tests; red
  first: 61 failures, 10 errors, the CLI-contract tests already green since
  every CLI call exists; then green). No CLI code changed. `make skills`,
  `make check`, `specone validate SKILL-VERIFY --require-tests`, `specone
  validate`, `make plugin-check` and the mass matrix pass. Official skills
  page re-read (research note 5a).
- **No-behavior fix target.** The CLI allows `implementing -> verifying`
  only in the quick lane; in the full lane it is `not_allowed` (not
  forceable), so the scratch check above held for the quick lane only. The
  forced move goes to the lane's next state, as the implement step's own
  move does: `reviewing` (full) or `verifying` (quick), command `specone
  state set <ID> <next> --by specone --force --note "verify fix <check>, no
  behavior change" --json`. AC03 says "leaves `implementing`", so no AC
  text changes. Eval 04 checks `to = "reviewing"`.
- **Round count rule.** "Else the last non-forced, non-rework move into
  `verifying`" would reset the count every full-lane round (`reviewing ->
  verifying` "review clean" is such a move). The rule is: rounds after the
  last move into `approved`, later than the latest `question` entry with
  step `verify` in the metrics file. Verify records every question it asks
  (spec sync and the three choices) with `metrics add --step verify`. Unit
  tests pin it on real CLI output, including a "review clean" between
  rounds.
- **Eval setup.** The runner's `[setup] branch` was not built: the review
  builder chose `{eval_tools}/seed-on-branch` instead, and verify uses the
  same tool (one mechanism, no shared runner change). New seed
  `node-verify-scripts` (package scripts `test`, `lint`, `typecheck` and
  `scripts/lint-todos.mjs`) on `main`, so `specone init` configures all three
  commands with no npm package; `--test-command` is not needed. Code seeds
  keep the shared file names (`src/todos/important.js`,
  `important_test.js`, follow-ups item 8), not `todos.js`. All 8 scenarios
  run on `node-npm-next`; 05 runs in the quick lane so rounds repeat
  without a review step in between.
- The test plan's `test_SKILL_VERIFY_AC01_AC02_AC03_evals_and_seeds` is
  named `test_SKILL_VERIFY_AC01_evals_and_seeds_cover_every_ac` (trace read
  the joined name as one unknown AC ID).
- Task 3.1 (5-run live evals) is open: no live AI-tool runs in this build.

## Open questions for the owner

Decided 2026-12-01 with the recommended answer (owner: "accept
recommendations and continue with workflow"): question 1 is written as
[step-1-6-followups](../../../docs/proposals/2026-12-01-step-1-6-followups.md)
item 12.

1. **Round count in the CLI.** Counting failed verify rounds since the
   last user decision is deterministic (rule 7). Recommended: a proposal
   for an additive `verify_rounds` field in `specone.state/1` (failed
   `verify failed:` rework moves since the last `verify` question in
   metrics), so the skill only reads a number. Until then the skill counts
   with the rule above.
