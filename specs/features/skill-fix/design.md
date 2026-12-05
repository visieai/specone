# Design: /specone:fix, spec-driven bug fix (SKILL-FIX)

Scope: the `/specone:fix` skill (`plugin/skills/fix/SKILL.md`, SKILL-FIX-AC01
to AC04): find the owning spec, write the correct behavior as an approved
AC, reproduce the bug with a red run before any code change, choose the
lane, and hand the rest to `/specone:build` through done. The build steps
themselves (plan, implement, review, verify, done) are designed in their own
specs (SKILL-BUILD, which this spec depends on, and through it SKILL-PLAN,
SKILL-IMPLEMENT, SKILL-REVIEW, SKILL-VERIFY, SKILL-DONE). Nothing here
changes approved AC text (D0034).

Owner-accepted items built here (2026-12-01, "accept recommendations and
continue with workflow"; list in the Step 1.6 hand-over):

- **P14-20 (skill part):** leaving `blocked` needs `--note "<answer>"`
  (the CLI exits 2 without). Every move out of `blocked` in this skill
  passes the user's answer as `--note`; from `blocked` the CLI also allows
  `spec_review` (rework).
- **P14-13 (already in the CLI):** a move to `spec_review` keeps the cleared
  approval's `ac_hashes` as `previous_ac_hashes`, and `specone lane <ID>
  quick` compares with them. The draft skill's sentence "a spec reopened to
  `spec_review` has no approval left, so every AC counts" is now wrong and
  is removed: a one-AC fix to a spec in progress can be quick.
- **P14-11 (already in the CLI):** `done -> draft` is allowed with a stale
  approval, so the reopen still works if the user edited the AC first.
- **P14-15 (skill part, shared with SKILL-IMPLEMENT):** the green run must
  use the same command as the red run or the app's configured `test`. The
  fix skill records its red run with the configured `test` when there is
  one (no `--cmd`); when it needs `--cmd`, it says the command in its
  hand-over line so implement reuses it (`specone context` `state.last_run`).
- **P15-1 (already in the CLI):** `specone lane` takes `--estimated-files`;
  the fix skill passes its estimate.
- **P15-15:** `maxTurns` goes on each agent file when its step is built.
  `/specone:fix` adds no agent of its own (it uses the build steps' agents),
  so nothing to add here.
- **P15-16 style:** fix eval 02 checks the pick question with
  `answered_by` instead of `turn = 1` (same reason as build eval 06).
- **Cleanup item 28 (accepted earlier):** the owner is found with
  `specone map`, never by matching paths or key words by hand.

Sources checked on 2026-12-01: https://code.claude.com/docs/en/skills
(frontmatter fields, `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}`,
`${CLAUDE_SKILL_DIR}`, Claude loads another skill with the Skill tool when
it is model-invocable), `docs/research/plugin-formats.md` (sections 1c to
1e, 2, 5a) and `docs/research/alongside.md` (F14 "reproduce with a failing
test first": the others do it by prompt; specone proves it with the recorded
red run). Read the docs again right before writing the skill (CLAUDE.md
rule 8, task 2.1).

## Host plan

None. A fix never starts from a host tool's plan; in the full lane the plan
step (SKILL-PLAN) decides whether a host plan exists.

## Approach

The skill is a thin conductor (brief section 4). Every deterministic step
is already a CLI command: `specone map` (CLI-MAP, the owner), `specone new`,
`specone state set` with the reopen moves (CLI-STATE-AC02, CLI-APPROVE-AC02),
`specone validate`, `specone lane` (CLI-WORKFLOW-AC02), `specone approve`
(CLI-APPROVE-AC01), `specone testrun --phase red` (CLI-WORKFLOW-AC04) and
`specone next` (CLI-CONTEXT-AC03). The skill only asks, writes the AC and the
test, and judges the red output. No CLI change.

1. **Find the CLI, check Python, secret files.** The shared blocks
   `find-cli`, `python-check`, `secret-files` (PLUGIN-BASE-AC06), word for
   word. Portable rule: as `specone-fix`, write `/specone:<name>` as the skill
   `specone-<name>`.
2. **Understand the bug.** If `$ARGUMENTS` is empty or cannot be tested,
   ask what happens, what should happen and how to trigger it (one batch,
   up to 4, each with `Suggested:`).
3. **Owning spec** (AC01). Find the source files involved (read and grep
   code, never secret files), then `specone map --json <file>...`.
   - One spec in `specs`: name it and the matching file.
   - Several: list each ID with its title and matching file, ask "Which
     spec owns this? Suggested: <the one whose ACs mention the behavior>",
     and wait. "Stop" ends the run with nothing changed.
   - None (`unmapped` only): ask for a short name ("Suggested:
     <UPPER-WORDS>"), then `specone new <ID> --title "<title>" --json`, and
     set `code` to the involved files.
   - A `cancelled` owner is not offered for the fix; say so and treat it
     as no owner.
4. **Reopen, then write the AC** (AC02). Move by state before any edit,
   with the note `fix: <bug in a few words>`:
   - `done`: `state set <ID> draft` (keeps the approval; P14-11).
   - `approved`, `planned`, `implementing`, `reviewing`, `verifying`:
     `state set <ID> spec_review` (the CLI clears the approval and keeps
     `previous_ac_hashes`; P14-13).
   - `blocked`: show the recorded question (`specone context`
     `state.question`), ask it, then `state set <ID> spec_review --note
     "<answer>"` (P14-20; never without `--note`).
   - `draft`, `spec_review`: no move.
   - A refused move: show each `refusals[].message`, change nothing, go to
     Finish.
   Then add a new AC (next free number) or correct the AC that describes
   the behavior, in Given/When/Then. Run `specone validate <ID> --json`, fix
   format errors (at most 3 rounds). `approval_stale` after a `done`
   reopen is expected and not fixed by editing.
5. **Lane, before approval** (AC04). `specone lane <ID> quick
   --estimated-files <n> --json` while the approval (or
   `previous_ac_hashes`) still counts only the changed ACs. Name all four
   D0017 `[quick]` limits with their config values; `max_files` and
   `allow_new_dependencies` are judged by the skill (the CLI checks
   `max_acs` and `max_apps`). If the CLI refuses, show only its `exceeded`
   entries; if a limit the skill judges is exceeded, say which; in both
   cases `specone lane <ID> full --json`. One line: lane and why.
6. **Approval** (AC02). A `draft` spec: `state set <ID> spec_review --note
   "fix AC"`. Show the AC and ask "Approve <ID>-ACnn? Suggested: yes" with
   the approver name suggested from `git config user.name`. On yes:
   `specone approve <ID> --by "<name>" --json`. On no: change the AC with the
   user and ask again; "stop" ends the run (the spec stays in
   `spec_review`). No test file is written before approve exits 0.
7. **Get to `implementing`.** Quick lane: run the `implement` skill's
   branch and state step (SKILL-IMPLEMENT-AC01: branch `specone/<id-lower>`,
   move to `implementing`). Full lane: run the plan step first
   (`/specone:build` does `approved -> planned`; the CLI plan guard needs
   `design.md` before `implementing`, CLI-WORKFLOW-AC03), then the same
   branch step. Neither writes code, so the red run still comes before any
   code change.
8. **Reproduce** (AC03). Write one test for the fix AC, citing
   `<ID>-ACnn`, in the app's test folder. Run `specone testrun <ID> --phase
   red --json` (with `--cmd` only when the app has no `test`).
   - `exit_code` 0 (the run failed): read the recorded output. If it fails
     on a collection, import or syntax error, or only on tests other than
     the new one, fix the test and run again (at most 3 attempts in total,
     then ask; SKILL-IMPLEMENT-AC03).
   - `exit_code` 1 with the note "the tests passed on the current code":
     say "Bug not reproduced", show what the test checks, ask for exact
     steps or input (Suggested: the input the test used), change no code.
     With new steps: change the test, run red again. If the user has none:
     `state set <ID> blocked --question "Bug not reproduced: exact steps or
     input?"` and go to Finish (owner question 1).
9. **Finish the build** (AC04). Say one line: red recorded, lane, and the
   red command. Then run `/specone:build <ID>`; it resumes from
   `implementing` (SKILL-BUILD-AC02): green with the same command,
   review, verify, done. The done step writes the change note with
   `- Type: fix` and the fix AC (see Interfaces: the `fix:` note).
10. **Finish** with the shared `finish-command` block: exactly one next
    step from `specone next <ID> --json` (or `specone next --json` when no spec
    was chosen), with an offer to run it.

Blocked agents and handoff work as in `/specone:build` (the build steps run
the agents). Without subagents: the main session writes the test, records
red, then the fix, in that order.

## Architecture

- **Components:** `plugin/skills/fix/SKILL.md`; eval scenarios
  `evals/fix/01` to `06`; seeds `evals/seeds/pwreset-done/` and
  `evals/seeds/two-owners/`; tests `plugin/cli/tests/test_skill_fix.py`;
  portable copy `plugin/cli/src/specone/templates/skills/specone-fix/`
  regenerated by `make skills`. No CLI change, no agent file.
- **Flow:** find CLI → `specone --version` → (ask) → `specone map` → [pick or
  `specone new`] → reopen move → edit AC → `specone validate` → `specone lane` →
  [`spec_review`] → approve → [plan] → branch + `implementing` → test →
  `specone testrun --phase red` → `/specone:build <ID>` → `specone next`.
- **Frontmatter (unchanged keys):**
  ```yaml
  name: fix
  description: <what and when, 1-1024 chars>
  argument-hint: "<what is wrong>"   # Claude Code only
  license: MIT
  metadata:
    spec: SKILL-FIX
  ```
  No `disable-model-invocation` (Claude may load it when the user reports
  a bug), no `allowed-tools` (P14-2 waits for a live check), no hooks.

## Interfaces

CLI calls (all `--json`, existing schemas):

```text
specone --version
specone map --json <file>...                                  # specone.map/1: files, specs, unmapped
specone new <ID> --title "<title>" [--app <app>] --json
specone state get <ID> --json
specone context <ID> --json                                   # state.question, state.last_run
specone state set <ID> draft|spec_review --by specone --note "fix: <bug>" --json
specone state set <ID> spec_review --by specone --note "<answer>" --json      # from blocked (P14-20)
specone validate <ID> --json
specone lane <ID> quick --estimated-files <n> --json          # exit 1 + exceeded
specone lane <ID> full --json
specone approve <ID> --by "<name>" --json
specone testrun <ID> --phase red [--cmd "<cmd>"] --json      # exit 0 = failed as wanted
specone state set <ID> blocked --question "<text>" --json
specone next [<ID>] --json
```

**The `fix:` note (change type).** The first state move of a fix (the
reopen move, or `draft -> spec_review` for a new or draft spec) has a note
`fix: <bug in a few words>` (the AC does not exist yet at that move, so
the note does not name it). The
done step decides `- Type: fix` when the history since the spec last left
`done` (or since creation) has a note starting `fix:`, and lists the ACs
whose hash differs from the previous approval (or that are new). This
keeps the type across sessions (`/specone:build <ID>` the next day still
writes `Type: fix`). It is a dependency on the SKILL-DONE design (below).

**Errors and limits:** Python missing → `python-check` message, nothing
written. `specone map` with no files found by the skill → ask the user which
file or screen shows the bug. `specone new` refused (ID taken) → suggest
another. Validate still failing after 3 rounds → show errors, stop before
approval. Red attempts 3 → stop and ask. Any `specone.error/1` → its message,
never a guessed step.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/fix/SKILL.md` | Remove the DRAFT note; step order above; owner via `specone map` only; `cancelled` owner rule; reopen moves by state with the `fix:` note, including `blocked -> spec_review --note "<answer>"`; remove the "no approval left, so every AC counts" sentence; lane names four limits with `--estimated-files`; full lane plans before red; red judged on the new test; "Bug not reproduced" wording and blocked question; red command reused for green; hand-over to `/specone:build <ID>`; finish block | SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04 |
| `plugin/cli/src/specone/templates/skills/specone-fix/` | Regenerated with `make skills` (never by hand) | SKILL-FIX-AC01 |
| `evals/fix/01-new-owning-spec.toml` | Remove DRAFT note; seeds `todo-important-spec` + `states` done (no `todo-important-done` seed needed); bug in the unmapped `src/lib/price.ts` ("total(1, '2') gives '12'"); answer `PRICE-TOTAL`; approval answered "Stop here"; checks `file_exists specs/features/price-total/spec.md` (only after the name answer), `todo-important` unchanged, `tool_call` `map` before `new` | SKILL-FIX-AC01 |
| `evals/fix/02-several-owners.toml` | Remove DRAFT note; seeds `todo-important-spec` + `two-owners`; bug in `src/todos/sort.js`; the both-IDs check uses `answered_by = '(?i)(which spec|pick|choose)'` instead of `turn = 1`; `unchanged` `**` | SKILL-FIX-AC01 |
| `evals/fix/03-ac-and-approval.toml` | Remove DRAFT note; setup command sets the unittest test command; `order` regexes `(^|/)tests?/` and `(^|/)app/` (tool paths are absolute); add `history` note `(?i)^fix:` | SKILL-FIX-AC02, SKILL-FIX-AC03 |
| `evals/fix/04-not-reproduced.toml` | Remove DRAFT note; same setup command; checks "not reproduced", `app/**` unchanged, `runs` red `ok = false` max 0 (no counted red), `state` `blocked` | SKILL-FIX-AC03 |
| `evals/fix/05-lane-and-finish.toml` | Remove DRAFT note; same setup command; finding rule `'(?i)(which findings\|findings? to fix)'` (the old `fix` matched every message); add `runs` green `ok = true` | SKILL-FIX-AC04 |
| `evals/fix/06-in-progress-reopen.toml` | New: PWRESET in `implementing` (quick); fix moves it to `spec_review` with `(?i)^fix:` note before the spec edit, `lane` stays quick (one changed AC, P14-13), approve before the test | SKILL-FIX-AC02, SKILL-FIX-AC04 |
| `evals/seeds/pwreset-done/` | New seed for `python-requirements-pinned`: `specs/features/pwreset/spec.md` (`PWRESET`, 2 ACs, app `proj`, `code: [app/pwreset.py]`, `tests: [tests/]`), `app/pwreset.py` (stdlib; bug: a used token still resets), `tests/test_pwreset.py` (unittest, passes, cites both ACs), `specs/features/pwreset/changes/2026-11-30-pwreset.md` (`- Type: feature`) | SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04 |
| `evals/seeds/two-owners/` | New seed used with `todo-important-spec`: `specs/features/todo-filter/spec.md` (`TODO-FILTER`, `code: [src/todos/sort.js, src/todos/filter.js]`), `src/todos/sort.js`, `src/todos/filter.js` | SKILL-FIX-AC01 |
| `evals/README.md` | Seed rows `pwreset-done` and `two-owners` match the new folders | SKILL-FIX-AC01, SKILL-FIX-AC03 |
| `plugin/cli/tests/test_skill_fix.py` | New: skill-text, scenario, seed and CLI-contract tests (Test plan) | SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04 |

`FixSkillOrderTest` in `test_plugin_files.py` stays (it checks the lane
check comes before approval); the new tests do not repeat it.

The setup command for scenarios 03 to 06 is `{cli} stack detect --app proj
--test-command "python3 -m unittest discover -s tests -t ." --replace
--json`: the fixture's detected `pytest` may not be installed on the eval
machine, and the seed tests are plain `unittest`, so no new dependency.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter, `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}`, Skill tool loading another skill | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/skills |
| Agent Skills fields | spec as of 2026-12-01 | `docs/research/plugin-formats.md` section 2 |
| `specone map`, `new`, `state set`, `lane --estimated-files`, `approve`, `testrun`, `context`, `next`, `stack detect --test-command --replace` | this repo | `./specone <cmd> --help`; `workflow.py` (`QUICK_STATES`, `previous_ac_hashes`, testrun notes "the tests passed on the current code" and "only runs since entering implementing count"), `context.py` (`state.question`, `state.last_run`) |
| `[quick]` defaults (`max_acs` 2, `max_apps` 1, `max_files` 3, `allow_new_dependencies` false) | this repo | `plugin/cli/src/specone/init.py` config tail |
| Change-note template `- Type: feature \| fix \| security` | this repo | `plugin/templates/change-note.md` |
| `unittest`, `tomllib`, `subprocess`, `tempfile` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Tests, seeds and evals first

- [x] 1.1 Write failing text tests in `plugin/cli/tests/test_skill_fix.py`: no DRAFT note; shared blocks and `finish-command` present; portable `specone-fix` rule; `specone map --json` before `specone new`; no hand path or key-word matching; several owners listed and asked with `Suggested:`; none asks a short name with `Suggested:`; `cancelled` owner not offered (covers: SKILL-FIX-AC01)
- [x] 1.2 Write failing integration tests in a temp project (init + seeds `todo-important-spec` and `two-owners`): `specone map src/todos/sort.js --json` lists `TODO-FILTER` and `TODO-IMPORTANT`; `src/lib/price.ts` is `unmapped`; `specone new PRICE-TOTAL` creates the spec (covers: SKILL-FIX-AC01)
- [x] 1.3 Write failing text tests: the reopen moves by state (done → draft; approved..verifying → spec_review; blocked → spec_review with `--note`; draft and spec_review stay), each before the spec edit and with the `fix:` note; the "no approval left, so every AC counts" sentence is gone; `specone approve` comes before the first mention of writing the test (covers: SKILL-FIX-AC02)
- [x] 1.4 Write failing CLI-contract tests on the `pwreset-done` seed: done → draft, AC edit, `approval_stale` reported, draft → spec_review, approve → `approved`; from `implementing` → spec_review keeps `previous_ac_hashes` and `lane quick` passes with one changed AC of a 3-AC spec; `blocked -> spec_review` without `--note` exits 2 and with it succeeds (covers: SKILL-FIX-AC02, SKILL-FIX-AC04)
- [x] 1.5 Write failing text tests: red run before any code change; judged on the new test's assertions with the 3-attempt limit; the words "Bug not reproduced", a question for steps or input, "change no code", and the blocked question when the user has none (covers: SKILL-FIX-AC03)
- [x] 1.6 Write failing CLI-contract tests on the seed: in `implementing`, a red run with a new failing test (used token rejected) exits 0 and is recorded as matched; a red run where the new test passes (wrong address) exits 1 with the note "the tests passed on the current code"; the seed's own tests pass on the seed code (covers: SKILL-FIX-AC03)
- [x] 1.7 Write failing text tests: lane check with `--estimated-files` before approval; all four `[quick]` limit names; `exceeded` shown on refusal then `lane full`; full lane plans before red; red command reused for green; hand-over to `/specone:build <ID>`; `- Type: fix` and the fix AC named; finish uses `specone next` (covers: SKILL-FIX-AC04)
- [x] 1.8 Write failing tests: every `evals/fix/*.toml` parses, covers only SKILL-FIX ACs, runs 5, pass rate 0.8, no DRAFT note, fixture and seeds exist; every AC has a scenario; tool-path regexes use `(^|/)`; the eval 05 change-note patterns match a sample note and reject `- Type: feature` (covers: SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04)
- [x] 1.9 Write seeds `pwreset-done` and `two-owners`, update scenarios 01 to 05, write `06-in-progress-reopen.toml`, update the `evals/README.md` seed rows; see 1.2, 1.4, 1.6 and 1.8 pass (covers: SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04)

### Phase 2: Skill

- [x] 2.1 Re-read https://code.claude.com/docs (skills; sub-agents for the build hand-over); note changes in `docs/research/plugin-formats.md` (covers: SKILL-FIX-AC01)
- [x] 2.2 Write the owner step and the ask-the-bug step in `plugin/skills/fix/SKILL.md` (covers: SKILL-FIX-AC01)
- [x] 2.3 Write the reopen, AC and approval steps, with `--note` on every move out of `blocked` (P14-20) (covers: SKILL-FIX-AC02)
- [x] 2.4 Write the implementing and reproduce steps, red command handed to green (P14-15) (covers: SKILL-FIX-AC03)
- [x] 2.5 Write the lane step (P14-13 text fix, `--estimated-files`), the build hand-over with the `fix:` note and the finish block (covers: SKILL-FIX-AC04)
- [x] 2.6 `make skills`; `make check` green (PLUGIN-BASE-AC03/AC06 cover the file); `claude plugin validate ./plugin --strict` when `claude` is on PATH (covers: SKILL-FIX-AC01, SKILL-FIX-AC04)

### Phase 3: Runs and records

- [ ] 3.1 Run scenarios 01 to 06 once with `python3 evals/agent/runner.py evals/fix` (or by hand when a check kind is `skipped`), on scratch copies only; fix the skill text from what is seen (covers: SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04)
- [ ] 3.2 Run `evals/fix/` 5 times each with the agent runner (QA-MASS-AC04), pass rate 0.8; scenarios 03, 05 and 06 need SKILL-BUILD and its steps built first (covers: SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04)
- [x] 3.3 `specone validate SKILL-FIX --require-tests` 0 errors; CHANGELOG line; Build notes here; `docs/PROGRESS.md` (covers: SKILL-FIX-AC01, SKILL-FIX-AC02, SKILL-FIX-AC03, SKILL-FIX-AC04)

## Test plan (QA)

Unit and integration (run by `make check`):

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-FIX-AC01 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_skill_is_final_and_portable` | unit |
| SKILL-FIX-AC01 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_owner_from_specone_map_only` | unit |
| SKILL-FIX-AC01 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_several_owners_listed_and_asked` | unit |
| SKILL-FIX-AC01 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_map_lists_two_owners_and_unmapped` | integration |
| SKILL-FIX-AC01 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_new_spec_after_short_name` | integration |
| SKILL-FIX-AC02 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC02_reopen_moves_by_state_before_edit` | unit |
| SKILL-FIX-AC02 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC02_approve_before_test` | unit |
| SKILL-FIX-AC02 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC02_done_reopen_edit_and_reapprove` | integration |
| SKILL-FIX-AC02 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC02_blocked_leaves_only_with_note` | integration |
| SKILL-FIX-AC03 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC03_red_before_code_on_new_test` | unit |
| SKILL-FIX-AC03 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC03_not_reproduced_asks_and_changes_nothing` | unit |
| SKILL-FIX-AC03 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC03_red_run_recorded_on_seed_bug` | integration |
| SKILL-FIX-AC03 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC03_passing_red_run_noted` | integration |
| SKILL-FIX-AC04 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC04_lane_names_limits_and_estimate` | unit |
| SKILL-FIX-AC04 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC04_in_progress_fix_can_be_quick` | integration |
| SKILL-FIX-AC04 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC04_build_handover_type_fix_and_next` | unit |
| SKILL-FIX-AC04 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC04_change_note_patterns` | unit |
| SKILL-FIX-AC01..AC04 | `plugin/cli/tests/test_skill_fix.py` | `test_SKILL_FIX_AC01_scenarios_are_well_formed`, `test_SKILL_FIX_AC01_every_ac_has_a_scenario` | unit |
| SKILL-FIX-AC04 | `plugin/cli/tests/test_plugin_files.py` | `test_SKILL_FIX_AC04_lane_check_before_spec_review_and_approve` (exists) | unit |

Integration tests build a temp project (`tempfile`, `specone init --json`,
seed copy, the same setup command as the evals) and run the CLI with
`sys.executable`; they never touch this repo's `.specone/`.

Agent evals (`evals/fix/`, 5 runs, pass rate 0.8, D0022):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-FIX-AC01 | `01-new-owning-spec` | `specone map` shows no owner, a short name is asked with a suggestion, the spec is created only after the answer, other specs unchanged |
| SKILL-FIX-AC01 | `02-several-owners` | both owners listed in the pick question, at least one question, nothing changed when the user stops |
| SKILL-FIX-AC02, SKILL-FIX-AC03 | `03-ac-and-approval` | `done -> draft` (rework, `fix:` note), spec changed, approve before the test, red run failed and recorded before any `app/` edit |
| SKILL-FIX-AC03 | `04-not-reproduced` | "not reproduced" said, no `app/` change, no counted red, spec `blocked` with the question |
| SKILL-FIX-AC04 | `05-lane-and-finish` | quick lane through `done`, green recorded, change note `- Type: fix` with a PWRESET AC, one next step last |
| SKILL-FIX-AC02, SKILL-FIX-AC04 | `06-in-progress-reopen` (new) | `implementing -> spec_review` before the edit, lane stays quick, approve before the test |

Edge and failure cases: Python missing (nothing written); project not set
up (`/specone:init` and stop, from `specone next`); empty bug text (one batch of
questions); `specone new` ID taken; validate failing after 3 rounds; user
rejects the AC; collection error on red (3 attempts, then ask); red fails
only on an older test (not counted, test fixed); `cancelled` owner; user
stops at any question (finish block still runs).

## Risks

- **Dirty tree at the branch step.** The fix edits `spec.md` and the
  state file before SKILL-IMPLEMENT-AC01 switches to `specone/<id-lower>`,
  and AC01 asks the user when there are uncommitted changes. Unless the
  implement design treats the spec's own `specs/features/<id>/` and
  `.specone/` files as expected, every fix stops there. Dependency on
  SKILL-IMPLEMENT (below); eval 03 shows it.
- **Old feature branch.** A `done` spec may still have its
  `specone/<id-lower>` branch. AC01 says "created if needed", so the fix may
  reuse a stale branch. The implement design decides; the fix skill says
  nothing extra.
- **Red for the right reason is model-side.** `red_invalid` detection waits
  for pilot data (CLI-WORKFLOW Constraints, P14-15). The skill reads the
  output; text tests and eval 03 guard it. A suite with an older failing
  test fails red for the wrong reason; the skill must check the new test
  is among the failures.
- **Two quick limits are judged.** `max_files` and
  `allow_new_dependencies` are not checked by `specone lane quick`; the skill
  must name them (AC04 text test).
- **Change type across sessions.** `- Type: fix` relies on the done step
  reading the `fix:` history note. Dependency on SKILL-DONE (below).
- **Build steps not built yet.** Scenarios 03, 05 and 06 run through
  `/specone:build`; their pass rate waits for SKILL-BUILD and its steps in
  this Step (task 3.2).
- **Model drift.** The model may edit code before the red run or write
  the test before approval. Eval `order` checks and text tests guard it.

## Dependencies on other Step 1.6 specs

- **SKILL-BUILD** (depends_on): `/specone:build <ID>` must resume a spec in
  `implementing` that already has a matching red run (SKILL-BUILD-AC02),
  and its quick-lane path must continue at green, not write tests again.
- **SKILL-IMPLEMENT:** (a) on resume with `specone context`
  `state.last_run` a matched red run since entering `implementing`, go
  straight to code and green, reusing that run's command (P14-15);
  (b) the branch step must not stop for uncommitted changes that are only
  the spec's own folder and `.specone/` files (Risks). The fix skill calls
  its branch-and-state step.
- **SKILL-PLAN:** a full-lane fix runs the plan step before the red run;
  the plan for a one-AC fix should be one task.
- **SKILL-DONE:** `- Type: fix` when the history since the spec last left
  `done` (or since creation) has a note starting `fix:`; the change note
  lists the ACs new or changed since the previous approval.
- **SKILL-SECURE:** each chosen finding goes through `/specone:fix` (D0019);
  the security builder should pass the finding text as the bug
  description. No change here.

## Build notes (2026-12-01)

Built test-first: 25 tests in `plugin/cli/tests/test_skill_fix.py` (all
red first, before the seeds, scenarios and skill),
then the seeds, the six scenarios, the skill and the done-step dependency.
`make skills`, `make check` green (962 tests, branch coverage 96%),
`specone validate SKILL-FIX --require-tests` 0 errors, `specone validate`
0 errors, `claude plugin validate --strict` passed, mass matrix 0 failures.
No CLI change, no new dependency, no approved AC text changed.

Changes from the design text, found while building:

- **Seed tests live in `testsuite/tests_pwreset.py`, not `tests/test_pwreset.py`.**
  specone's own trace reads `**/test_*.py` and `**/tests/**/*.py` in this
  repo, so the seed's PWRESET AC IDs failed `specone validate` with
  `unknown_ac` (4 errors). The JS seeds avoid it with `_test.js`; the
  Python seed now uses a folder and file name outside the default globs
  (the spec's `tests: [testsuite/]` still traces it in the eval project).
  The setup command is therefore `... --test-command "python3 -m unittest
  discover -s testsuite -t ." --replace --json`, and the eval path regexes
  are `(^|/)testsuite/`.
- **`runs` checks use `ok = true`.** The runner's `ok` compares with the
  run's `matched`, and a red run that failed as wanted is matched. Eval 03
  checks `ok = true`, `min = 1` (the design said `ok = false`); eval 04
  checks `ok = true`, `min = 0`, `max = 0` for "no counted red".
- **Approval move note.** A `draft` spec moves to `spec_review` with the note
  `fix: AC ready for approval` (was `fix AC`), so a new or draft spec also
  gets the `fix:` marker. `FixSkillOrderTest` in `test_plugin_files.py`
  now looks for that string and for `--estimated-files` (same order rule).
- **Leaving `blocked`.** The note is `fix: <bug>; answer: <the user's
  answer, word for word>`: P14-20 (the answer as note) and the `fix:`
  marker in one move.
- **Test committed after red.** After a red run that counts, the skill
  commits the test (`Spec`, `Task` trailers) and, in the full lane, checks
  off the test task in `design.md`, so `/specone:build` resumes at the code
  task and never writes the test again (implement step 6 already skips red
  when a valid one is recorded).
- **SKILL-DONE dependency built.** `plugin/skills/done/SKILL.md`: `Type`
  is `fix` when the caller passed it or when the `state get` history has a
  note starting `fix:` since the spec last left `done` (or since creation);
  with `fix`, "What changed" names each fix AC as `<ID>-ACnn` (eval 05
  checks `PWRESET-AC\d\d`).
- `specone map` resolves relative file arguments against the working
  directory, not `--root`; the skill runs in the project root, so this
  matters only for the tests (they pass absolute paths).

Owner questions 1 and 2 below: the recommended answers were accepted
(2026-12-01) and are built (blocked with the question; the `fix:` note).

Open: tasks 3.1 and 3.2 (live runs of `evals/fix/` with the agent runner,
5 runs at 0.8, QA-MASS-AC04). No paid or live AI runs were made.

## Open questions for the owner

1. **Bug not reproduced and no more steps.** AC03 says ask and change no
   code; it does not say what state the spec stays in. Recommended: move it
   to `blocked` with the question "Bug not reproduced: exact steps or
   input?", so `specone next` and `/specone:status` show it, and the next
   `/specone:fix` or `/specone:build` asks it again (leaving needs `--note`,
   P14-20). The new AC and test stay. Alternative: leave it in
   `implementing` with the passing test.
   - **Accepted 2026-12-01, built** (recommended answer: `blocked` with the question).
2. **Change type marker.** Recommended: the `fix:` history note read by
   the done step (Interfaces) in Phase 1; a later proposal may add a
   `change_type` field to `specone context` so the CLI decides it.
   - **Accepted 2026-12-01, built** (recommended answer: the `fix:` note read by the done step; the `change_type` field stays a later proposal).
