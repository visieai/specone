# Design: done step, change note, knowledge, metrics, PR text (SKILL-DONE)

Scope: the internal `done` skill (`plugin/skills/done/SKILL.md`), its use
of the `knowledge-curator` agent (owned by SKILL-INIT, reused here), and
the eval scenarios in `evals/done/` (SKILL-DONE-AC01 to AC04). No CLI
command is added: done only calls commands that exist (CLI-WORKFLOW,
CLI-STATE, CLI-METRICS, CLI-STACK, CLI-TRACE, CLI-CONTEXT). Nothing here
changes approved AC text (D0034).

Accepted items built in this step (owner, 2026-12-01, "accept
recommendations and continue with workflow"; list in the session file
`accepted-for-1-6.md`):

- **P14-14 (skill part):** the done guard refuses open review blockers
  (`open_blockers`) and `specone next` reports them for `done` specs. The
  skill checks `specone next <ID> --json` first; on `fix blockers` it shows
  the finding IDs, writes nothing and sends the user back to review/fix
  (`/specone:build <ID>`). The same text is shown when the guard itself
  refuses with `open_blockers`.
- **P14-17 (skill part):** `--from-state implementing` is for project-wide
  CI only. Done never runs validate itself; the guard runs
  `specone validate <ID> --require-tests` for the one spec.
- **P15-15:** `maxTurns: 60` added to `plugin/agents/knowledge-curator.md`
  (it already says "stop after about 60 tool calls"), since done is the
  Step 1.6 user of that agent.
- **P14-27:** accepted as "keep": front matter `status` stays the document
  status; done sets it to `active` (AC01). Build nothing more.
- **P14-20:** done never moves a spec out of `blocked`; a blocked curator
  is a question to the user, not a state change. Nothing to build.

Sources checked on 2026-12-01: `docs/research/plugin-formats.md` sections
1d, 1e and 5a (skill and subagent frontmatter, `user-invocable`,
`maxTurns`, plugin subagents ignore `hooks`/`permissionMode`) and
`docs/research/alongside.md` ("nothing ships with open blockers" is part
of the proof-layer promise). Read https://code.claude.com/docs (skills and
sub-agents pages) again right before writing the skill or agent file
(CLAUDE.md rule 8); task 2.1.

## Approach

The skill is a thin conductor. Every check is the CLI's: the state, the
lane, the trace, the stack diff, the metrics and the done guard. The skill
only asks, shows and writes prose.

0. **Preflight (no writes).** Shared blocks `find-cli`, `python-check`,
   `secret-files` (PLUGIN-BASE-AC06), word for word. Then
   `specone state get <ID> --json`: the state must be `verifying`; any other
   state writes nothing, says the state and stops (from `/specone:build` this
   cannot happen; alone it can). Then `specone next <ID> --json`: action
   `fix blockers` means open blockers (P14-14); show the IDs from `reason`,
   write nothing, return `refused` and name `/specone:build <ID>`. The lane
   comes from the same `state get`.
1. **Spec and change note** (AC01). In `spec.md` front matter set
   `status: active` and `last_reviewed: <today>`; add one History line
   `- <today>: Done (<lane> lane); change note changes/<file>.` These
   lines are not AC lines, so the approval hash stays fresh (a test proves
   it). Write `changes/<YYYY-MM-DD>-<slug>.md` (slug = spec folder name)
   from `change-note.md`: `{{TITLE}}`, `{{ID}}`, `{{DATE}}`,
   `{{SPEC_PATH}}` filled; `Type` given by the caller (`feature` default,
   `fix` from `/specone:fix`); commit range `<merge-base>..HEAD` when git
   has one, else the comment stays; the AC table from
   `specone trace <ID> --json` (one row per AC, its test files); "Decisions"
   lists waivers from `review.sarif` and forced moves from the state
   history. **Re-run rule** (after a refused guard): a History line of
   today that starts with "Done" is replaced, not added again; a change
   note for this slug dated after the spec's last `done` move (or with no
   `done` move) is rewritten under today's name, so a re-run never leaves
   two notes.
2. **Knowledge** (AC02). Full lane: start `knowledge-curator` in update
   mode, read-only, with the spec path, the change-note path and the
   app's knowledge paths from `specone context <ID> --json` (`knowledge`).
   Quick lane: first ask "Did this change teach something new about the
   project? Suggested: no"; run the curator only on a yes. Show each item
   (file, text, source `<ID>-ACnn`, date) with a suggested scope; batches
   of at most 4, each with `Suggested:`. Approve, edit or reject per item;
   scope `app` or `common`. Approved app items are written under
   `.specone/knowledge/apps/<app>/` (in `apps` mode a module file may be the
   target) with the curator's `<!-- source: <ID>-ACnn, updated: <today> -->`
   line. Common items are shown as a proposal block only; nothing is
   written in `.specone/knowledge/common` (Phase 1, D0035). After writing,
   `specone context <ID> --json` again: a `file_over_budget` warning (budget
   1,500 tokens unless `[knowledge] file_token_budget` says otherwise)
   means the skill proposes a shorter version of that file and writes it
   only on approval. No items, or a no in the quick lane: no knowledge
   file changes and the skill prints exactly "no knowledge updates".
3. **Stack re-detect** (AC03). `specone stack detect --app <app> --json`
   (no `--write`). Each `changed` entry is shown as one line
   `<name>: <old> -> <new> (<source>)`. Empty `changed`: no question,
   no write. Otherwise one question "Update stack.md? Suggested: yes";
   on yes `specone stack detect --app <app> --write --confirmed --json`
   (rewrites `stack.md` and `stack-deps.md`, CLI-STACK-AC04); on no,
   nothing is written. No `stack.md` yet (no `changed` key): ask once
   whether to write it, same rule.
4. **Metrics** (AC04). `specone metrics record <ID> --json` (writes
   `.specone/metrics/<ID>.json`, CLI-METRICS-AC02). Its `summary` gives
   the review counts for the PR text.
5. **PR text** (AC04). Write `pr.md` next to `spec.md`: title line
   `<title> (<ID>)`; "What changed" from the change note; an AC table
   (AC ID, title, test files from the trace); review results (findings by
   severity and by lens from the metrics summary; open/fixed/waived
   counts); every waiver with finding ID, slug, reason and who waived it
   (SARIF `suppressions` in `review.sarif`); a link to the change note.
   "Waivers: none" and "Review: no findings" when there are none, so the
   sections always exist. The skill never runs `git push`, `gh pr create`
   or any other PR command; the final message may show the user the
   command to run themselves.
6. **Move to done** (AC01). `specone state set <ID> done --by specone --note
   "done" --json`, never with `--force` (`done_validate` is forceable, but
   a forced done would break the proof). On refusal the spec stays in
   `verifying`: show each `{code, message}`, for `open_blockers` also the
   P14-14 text, say that the files written above stay and are rewritten
   by the next run, and stop; the next `/specone:build <ID>` runs verify
   again (SKILL-BUILD-AC02). Return `refused`.
7. **Finish.** From `/specone:build`: return only `{"step": "done",
   "status": "ok" | "refused" | "stopped", "summary": "<= 300 words",
   "next": "<command from specone next>"}`. Alone: run `specone next --json`,
   end with exactly that one step and offer to run it. List the files
   done wrote, so the user can commit them (done never commits).

Curator handling (D0027): `blocked` → ask the user, then one fresh
curator with the answer; `handoff` → `specone handoff <ID> --note
"<notes>" --json` and a fresh curator from `specone context <ID> --json` and
the handoff file only. Keep only `items` and a summary of at most about
300 words. Without subagents: read the agent file
(`${CLAUDE_PLUGIN_ROOT}/agents/knowledge-curator.md`, or
`references/knowledge-curator.md` in the portable copy) and draft the
items inline by its update-mode rules; each item still needs approval.

Rejected: running `specone validate <ID> --require-tests` before writing
(the spec says done does not run it a third time; the guard does);
checking `trace` for untested ACs before writing (a hand-made copy of the
guard, rule 7); reverting `status: active` when the guard refuses (AC01
does not ask for it, and the re-run rule makes the next run clean; owner
question 1); recording metrics after the move as well (AC04 asks for one
`record` before PR text; `record` again would only add the `done` move's
seconds).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/done/SKILL.md` | Finish the draft: steps 0-7 above, shared blocks exact, remove DRAFT note, preflight (state, `fix blockers`), re-run rule, quick-lane question text, scope per item, budget re-check, exact "no knowledge updates", stack line format and `--write --confirmed` after yes, `pr.md` sections, never `--force`/push/`gh`, return envelope | SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04 |
| `plugin/agents/knowledge-curator.md` | `maxTurns: 60` (P15-15); update mode: each item gets a suggested `scope` (`app` or `common`), source `<ID>-ACnn`; nothing else changes (SKILL-INIT owns the file; its tests must stay green) | SKILL-DONE-AC02 |
| `plugin/cli/src/specone/templates/skills/specone-done/` | Regenerated by `make skills` (portable copy with `references/change-note.md` and `references/knowledge-curator.md`) | SKILL-DONE-AC01, SKILL-DONE-AC02 |
| `evals/done/01-06*.toml` | Remove DRAFT note; seeds include the tests (`todo-important-tests` when `-code` has none); 02: `--force` never used, `pr.md` check replaced by "state verifying, reasons shown"; 04: fixture `node-npm-next` (the code seed is Node); 06: setup commands add one finding and waive it | SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04 |
| `evals/done/07-open-blockers.toml` | New (P14-14): a blocker added after setup; done writes nothing, names the finding ID and `/specone:build`, state stays `verifying` | SKILL-DONE-AC01 |
| `evals/done/08-subagents-off.toml` | New: same as 03 with `subagents = false`; items drafted inline, approved app items get a source and date | SKILL-DONE-AC02 |
| `evals/done/09-stack-unchanged.toml` | New: no stack change; no stack question, `stack.md` unchanged | SKILL-DONE-AC03 |
| `plugin/cli/tests/test_skill_done.py` | New deterministic tests (below) | SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04 |
| `evals/README.md` | Seed rows for any seed this step adds | SKILL-DONE-AC01 |
| `CHANGELOG.md` | One line: done step final | SKILL-DONE-AC01 |

## Interfaces

Skill frontmatter (unchanged keys; from the official docs):

```yaml
# plugin/skills/done/SKILL.md
name: done
description: <internal step run by /specone:build after verify; under 1,024 chars>
user-invocable: false          # hidden from the / menu (D0028)
license: MIT
metadata: {spec: SKILL-DONE}
# plugin/agents/knowledge-curator.md (adds one key)
maxTurns: 60
```

CLI calls the skill makes (all `--json`, existing schemas):

```text
specone --version
specone state get <ID>                       # specone.state/1: state, lane, history, runs
specone next <ID>                            # specone.next/1: "fix blockers" preflight, final step
specone trace <ID>                           # specone.trace/1: AC table, tests
specone context <ID>                         # specone.context/1: app, knowledge paths, file_over_budget
specone stack detect --app <app>             # specone.stack/1: changed[]
specone stack detect --app <app> --write --confirmed   # only after a yes
specone metrics record <ID>                  # specone.metrics/1
specone handoff <ID> --note <notes>          # curator handoff only
specone state set <ID> done --by specone --note done     # never --force
```

Caller input: `/specone:build` passes the ID; `/specone:fix` also passes
`type: fix` for the change note. Return envelope to `/specone:build`:
`{"step": "done", "status": "ok" | "refused" | "stopped", "summary",
"next"}` (`stopped`: the user stopped at a question).

Curator update-mode item (D0027 envelope unchanged; `scope` is new and
only a suggestion):

```json
{"file": "domain.md", "text": "...", "source": "TODO-IMPORTANT-AC02",
 "updated": "2026-12-01", "scope": "app"}
```

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter (`user-invocable`, `metadata`) | Claude Code docs, read 2026-12-01 | `docs/research/plugin-formats.md` 1d, 5a; re-read live docs in task 2.1 |
| Subagent `maxTurns`, `tools` | Claude Code docs | `docs/research/plugin-formats.md` 1e |
| SARIF 2.1.0 `suppressions` | as written by `specone/findings.py` | `plugin/cli/src/specone/findings.py` |
| `tomllib`, `json`, `subprocess`, `tempfile` | Python 3.11+ stdlib | tests only |

## New dependencies

None.

## Test plan (QA)

Deterministic tests in `plugin/cli/tests/test_skill_done.py` (run by
`make check`; each name cites its AC). They check the skill and agent
text, the eval files and seeds, and that every CLI call and rule the
skill relies on behaves as written, on a temp project (`tempfile`,
`git -c user.name=t -c user.email=t@example.invalid`).

| AC | Test name | Kind |
|---|---|---|
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_skill_is_final_and_shared_blocks_exact` | unit |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_steps_in_order_move_last` | unit |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_never_force_push_or_commit` | unit |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_status_history_edit_keeps_approval_fresh` | integration |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_change_note_template_placeholders_exist` | unit |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_guard_refuses_untested_ac_state_stays_verifying` | integration |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_guard_refuses_open_blocker_and_next_says_fix_blockers` | integration |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_guard_passes_moves_to_done` | integration |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_rerun_rule_in_skill_text` | unit |
| SKILL-DONE-AC02 | `test_SKILL_DONE_AC02_quick_lane_question_and_no_updates_text` | unit |
| SKILL-DONE-AC02 | `test_SKILL_DONE_AC02_common_scope_never_written` | unit |
| SKILL-DONE-AC02 | `test_SKILL_DONE_AC02_agent_update_mode_scope_and_max_turns` | unit |
| SKILL-DONE-AC02 | `test_SKILL_DONE_AC02_context_gives_knowledge_paths_and_budget_warning` | integration |
| SKILL-DONE-AC03 | `test_SKILL_DONE_AC03_stack_detect_without_write_reports_changed` | integration |
| SKILL-DONE-AC03 | `test_SKILL_DONE_AC03_write_confirmed_only_after_yes_in_text` | unit |
| SKILL-DONE-AC04 | `test_SKILL_DONE_AC04_metrics_record_writes_file` | integration |
| SKILL-DONE-AC04 | `test_SKILL_DONE_AC04_sarif_waiver_has_reason_for_pr_text` | integration |
| SKILL-DONE-AC04 | `test_SKILL_DONE_AC04_pr_sections_named_in_skill` | unit |
| SKILL-DONE-AC01 | `test_SKILL_DONE_AC01_scenarios_well_formed_and_cover_every_ac` | unit |
| SKILL-DONE-AC04 | `test_SKILL_DONE_AC04_waiver_scenario_setup_runs` | integration |
| PLUGIN-BASE-AC03, PLUGIN-BASE-AC06 | `test_plugin_files.py` (owned by PLUGIN-BASE; covers the skill) | unit |

The SKILL-INIT agent tests (`test_skill_init.py`) must stay green after
the `maxTurns` and `scope` change.

Scenario evals (`evals/done/`, `python3 evals/agent/runner.py
evals/done`, 5 runs, pass rate 0.8, D0022; unimplemented check kinds are
reported `skipped`):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-DONE-AC01 | `01-spec-and-change-note` | `status: active`, `last_reviewed` today, History line, change note sections, state `done` |
| SKILL-DONE-AC01 | `02-guard-refuses` | AC02 untested: state stays `verifying`, the reason names AC02, no `--force` call |
| SKILL-DONE-AC01 | `07-open-blockers` (new) | P14-14: finding ID named, `/specone:build` named, nothing written, state `verifying` |
| SKILL-DONE-AC02 | `03-knowledge-full-lane` | curator read-only, approved app items with source and today, common shown only, common unchanged |
| SKILL-DONE-AC02 | `04-quick-lane-no-learning` | question asked, no curator, knowledge unchanged, "no knowledge updates" |
| SKILL-DONE-AC02 | `08-subagents-off` (new) | inline items, same write rules |
| SKILL-DONE-AC03 | `05-stack-redetect` | detect without `--write` first, change shown with source, written after yes |
| SKILL-DONE-AC03 | `09-stack-unchanged` (new) | no stack question, `stack.md` unchanged |
| SKILL-DONE-AC04 | `06-metrics-and-pr` | `metrics record` run, metrics file, `pr.md` with ACs, tests, review and waiver, no push, no `gh pr create` |

## Risks

- **Partial writes on refusal.** The move is last (AC01), so a refused
  guard leaves `status: active`, a change note and `pr.md` while the
  state is `verifying`. The preflight catches open blockers; untested ACs
  are already caught by verify (SKILL-VERIFY-AC01). The re-run rule keeps
  the next run clean (owner question 1).
- **Open questions after `active`.** With `status: active`, an unchecked
  `- [ ]` under Open questions is an error (CLI-VALIDATE-AC04), so the
  guard refuses. Approval already refuses open questions (CLI-APPROVE), so
  this only happens if one was added after approval; the refusal message
  names it.
- **Deterministic text in a skill.** Change-note and `pr.md` assembly is
  deterministic and would fit the CLI better (rule 7). No CLI AC covers
  it in Phase 1 (owner question 2).
- **Shared seeds.** `todo-important-design`, `-tests` and `-code` are
  used by plan, implement, review, verify and done evals and do not exist
  yet. The first Step 1.6 builder creates them; done must not create a
  second version. The spec seed's `tests: [src/todos/]` means the tests
  must live under `src/todos/`; eval 02's `sed` path follows the seed.
- **Eval runner limits.** Check kinds the runner does not implement are
  `skipped`, so a 0.8 pass rate may prove less than the table says; the
  build notes list which checks ran.
- **Curator writes.** The curator has no Write tool; only the main
  session writes knowledge, after approval. Eval 03 checks `read_only`.

## Tasks

### Phase 1: Tests first

- [x] 1.1 Write failing text tests for the skill: shared blocks exact, DRAFT note gone, steps in order with the move last, preflight with `state get` and `fix blockers`, never `--force`, push, `gh` or commit, re-run rule, return envelope (covers: SKILL-DONE-AC01)
- [x] 1.2 Write failing integration tests on a temp project: front matter and History edit keeps approval fresh; guard refuses an untested AC and an open blocker (state stays `verifying`, `next` says `fix blockers`); guard passes and moves to `done`; template placeholders exist (covers: SKILL-DONE-AC01)
- [x] 1.3 Write failing tests for knowledge: quick-lane question text, exact "no knowledge updates", common never written, item scope, `maxTurns: 60` in the agent, `context` knowledge paths and `file_over_budget` (covers: SKILL-DONE-AC02)
- [x] 1.4 Write failing tests for the stack step: detect without `--write` lists `changed` with old, new and source and writes nothing; skill text writes with `--write --confirmed` only after yes (covers: SKILL-DONE-AC03)
- [x] 1.5 Write failing tests for metrics and PR text: `metrics record` writes the file; a waived finding carries its reason in `review.sarif`; `pr.md` sections named in the skill (covers: SKILL-DONE-AC04)
- [x] 1.6 Write failing scenario tests: every `evals/done/*.toml` parses, has no DRAFT note, cites only SKILL-DONE ACs, and every AC has a scenario; the waiver setup of 06 and the blocker setup of 07 run on a temp project (covers: SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04)

### Phase 2: Skill and agent

- [x] 2.1 Re-read https://code.claude.com/docs (skills, sub-agents) and note the date in the build notes (covers: SKILL-DONE-AC01, SKILL-DONE-AC02)
- [x] 2.2 Finish `plugin/skills/done/SKILL.md`: preflight, spec and change note with the re-run rule, move last without `--force`, refusal text (P14-14) (covers: SKILL-DONE-AC01)
- [x] 2.3 Knowledge step: full and quick lane, per-item approval and scope, app write with source and date, common as proposal only, budget re-check, "no knowledge updates" (covers: SKILL-DONE-AC02)
- [x] 2.4 Stack step: detect, show `changed`, write after yes only (covers: SKILL-DONE-AC03)
- [x] 2.5 Metrics and `pr.md` steps, no push or PR command (covers: SKILL-DONE-AC04)
- [x] 2.6 Curator: `maxTurns: 60`, `scope` in update-mode items; run `test_skill_init.py` (covers: SKILL-DONE-AC02)
- [x] 2.7 `make skills` (portable `specone-done` with `references/`), then make 1.1 to 1.5 pass (covers: SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04)

### Phase 3: Evals

- [x] 3.1 Update evals 01-06 (DRAFT note, seeds with tests, 02 checks, 04 fixture, 06 waiver setup); add 07, 08, 09; make 1.6 pass (covers: SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04)
- [ ] 3.2 Once the shared `todo-important-*` seeds exist, run `python3 evals/agent/runner.py evals/done` (5 runs, pass rate 0.8) and record skipped check kinds in the build notes (covers: SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04)
- [ ] 3.3 One hand run in a scratch copy: a `verifying` spec through done to `done`, then a refused run and a re-run (one History line, one change note) (covers: SKILL-DONE-AC01, SKILL-DONE-AC04)

### Phase 4: Finish

- [x] 4.1 `make check`, `specone validate SKILL-DONE --require-tests`, `make plugin-check`; CHANGELOG line (covers: SKILL-DONE-AC01, SKILL-DONE-AC02, SKILL-DONE-AC03, SKILL-DONE-AC04)

## Open questions for the owner

Decided 2026-12-01 with the recommended answers (owner: "accept
recommendations and continue with workflow"): question 1 is built (files
kept, re-run rule); question 2 is
[step-1-6-followups](../../../docs/proposals/2026-12-01-step-1-6-followups.md)
item 13.

1. A refused done leaves `status: active`, the change note and `pr.md`
   while the state is `verifying`. Recommended: keep them; the next run
   rewrites them (re-run rule) and the refusal message says so. Else the
   skill would restore `status` and delete the files on refusal.
2. Change-note and `pr.md` assembly is deterministic (rule 7).
   Recommended: a proposal at the Step 1.6 checkpoint for a CLI command
   (for example `specone pr <ID>`, Phase 2); for Phase 1 the skill builds
   both from the CLI's JSON.

## Build notes

- 2026-12-01: official docs re-read before writing the skill and agent
  (https://code.claude.com/docs/en/skills and /en/sub-agents): `user-invocable`,
  `metadata`, `license` accepted; subagent `maxTurns` supported; plugin
  subagents ignore `hooks`, `mcpServers`, `permissionMode`.
- Tests first: `plugin/cli/tests/test_skill_done.py` (24 tests), red before
  the skill was written (37 failures, 5 errors; the CLI integration tests
  passed at once, since done adds no CLI code), then green.
- Seeds: no new seed. The shared `todo-important-*` seeds exist (built with
  SKILL-IMPLEMENT/REVIEW); the tests live in `src/todos/important_test.js`,
  so eval 02 edits that file. Every scenario uses `node-npm-next` and puts
  tests and code on `specone/todo-important` with `seed-on-branch` (the runner
  has no `[setup] branch`).
- Eval 05 bumps the Docker runtime (`node:26.13.1` -> `26.14.0`): the
  fixture's Dockerfile pins the exact runtime, so the old `engines.node`
  bump produced no `changed` entry. Checked on a scratch copy.
- Runner fix (test first, `evals/agent/tests/test_runner.py`): `{today}` in
  check paths and patterns is filled, as `evals/README.md` says; before, a
  check with `{today}` could never pass.
- Removed check keys the runner does not implement (`read_only`,
  `summary_max_words`, `base_unchanged`); eval 03 proves read-only by the
  curator's `tools` (unit test) and by `unchanged` common knowledge.
- Open: 3.2 (5-run agent evals) and 3.3 (hand run) need a live AI tool run;
  not run here (no paid model calls).
