# Design: /specone:build, run the pipeline after approval (SKILL-BUILD)

Scope: the `/specone:build` skill (`plugin/skills/build/SKILL.md`), its
evals (`evals/build/`) and the deterministic tests behind them
(SKILL-BUILD-AC01 to AC05). The build owns no agent: the agents it starts
belong to the step specs (architect: SKILL-PLAN; test-writer, implementer:
SKILL-IMPLEMENT; reviewers: SKILL-REVIEW; knowledge-curator: SKILL-INIT,
reused by SKILL-DONE), so P15-15 (`maxTurns`) is applied by those designs,
not here. Nothing here changes approved AC text (D0034).

Owner-accepted items built here (2026-12-01, "accept recommendations and
continue with workflow"; list in the session file `accepted-for-1-6.md`):

- **P15-16:** `evals/build/06-blocked-asks` checks the question with
  `answered_by = '(?i)semicolon'` instead of `turn = 1`
  ([step-1-5 followups](../../../docs/proposals/2026-12-01-step-1-5-followups.md) item 16).
- **P14-20 (skill part):** leaving `blocked` needs `--note "<answer>"`
  (exit 2 without). The draft skill passes the literal `--note "answered"`;
  the final skill passes the user's answer. From `blocked` the CLI also
  allows `spec_review` (rework) and, for a non-stale approval, `approved`
  (unblock, P15-17) ([step-1-4 followups](../../../docs/proposals/2026-12-01-step-1-4-review-followups.md) item 20).
- **P14-14 (as it touches build):** `specone next` reports open review
  blockers for `done` specs. For a `done` spec the build still changes
  nothing (AC02) and its one next step is whatever `specone next` returns,
  which may be the blocker step.

Sources checked on 2026-12-01: https://code.claude.com/docs/en/skills
(`user-invocable: false`: "you can't invoke the skill, but Claude still
can" through the Skill tool; `context: fork` starts a subagent without the
conversation), https://code.claude.com/docs/en/sub-agents (a subagent
"returns only the summary"; `AskUserQuestion` is removed from every
subagent; nesting up to three levels; `maxTurns` returns partial output),
`docs/research/plugin-formats.md` (1d, 1e, 5a) and
`docs/research/alongside.md` (D0031: plan and implement are thin and defer
to a host plan; `/specone:build` stays as the lite standalone flow). Read the
docs again right before editing `SKILL.md` (CLAUDE.md rule 8, task 2.1).

## Host plan

None.

## Approach

The skill is a thin conductor (brief section 4). The CLI already owns
every deterministic part: state and lane (`specone context`), allowed moves
and guards (`specone state set`, CLI-STATE, CLI-WORKFLOW), the lane switch
(`specone lane`, CLI-WORKFLOW-AC02), the handoff note (`specone handoff`,
CLI-CONTEXT-AC04), token entries (`specone metrics add`, CLI-METRICS-AC01)
and the next step (`specone next`, CLI-CONTEXT-AC03). The skill picks the
step from CLI output, runs the step skill, prints one line and loops. The
draft `SKILL.md` already has this outline; Step 1.6 finishes it, fixes the
gaps below and backs every rule with a test.

1. **Find the CLI, check Python, no secrets.** Shared blocks `find-cli`,
   `python-check`, `secret-files` (PLUGIN-BASE-AC06), word for word.
   Portable rule as in the other skills: "If this skill is named
   `specone-build`, write each `/specone:<name>` command as the skill
   `specone-<name>`."
2. **Pick the spec.** `$ARGUMENTS` is the ID. Empty: `specone next --json`
   and offer its `spec_id`. Unknown ID: `specone context` exits 1; show the
   known IDs from `specone status --json` and stop.
3. **Where to start** (AC02). `specone context <ID> --json`; read
   `state.state`, `state.lane`, `state.last_run`, `design.tasks`:

   | State | Start at |
   |---|---|
   | `approved` | full: plan; quick: implement |
   | `planned` | implement |
   | `implementing` | full: implement at the first task with `done: false` in `design.tasks`; quick: implement, or inline review when `state.last_run` is a matched `green` run |
   | `reviewing` | review |
   | `verifying` | verify |
   | `blocked` | ask `state.question` (step 7) |
   | `draft`, `spec_review` | change nothing; say to run `/specone:spec <ID>` |
   | `done`, `cancelled` | change nothing; report the state |

   The table is the only copy; a test compares it with the CLI's states
   and `specone next` (owner question 1 moves the choice into the CLI). If
   `.specone/state/<ID>.handoff.md` exists it is read and passed to the step.
4. **Run the steps** (AC01). Full lane: plan, implement, review, verify,
   done. Quick lane: implement, review (inline), verify, done. Each step is
   run by loading its internal skill with the Skill tool (`specone:plan`,
   `specone:implement`, `specone:review`, `specone:verify`, `specone:done`; these
   are `user-invocable: false`, which the docs say Claude can still load;
   portable copies `specone-plan` and so on). The step skill runs in the main
   session, because steps ask the user (approval, findings to fix, waiver
   reason, knowledge items) and subagents have no `AskUserQuestion`. Heavy
   work inside a step goes to that step's agents, which return only the
   D0027 envelope. Every step ends with
   `{"step", "status", "summary", "next"}`, `status` one of `ok`,
   `blocked`, `stopped`, `outgrown`, `handoff`, summary at most 300 words.
   Quick-lane order (owner question 3): implement records green and stays
   in `implementing`; inline review then moves the spec to `verifying`
   (SKILL-REVIEW-AC04), the only quick move the CLI allows
   (`QUICK_FORWARD`).
5. **After each step** (AC03). Print exactly one line,
   `<step> done: state <new state>, next: <next step>`, where the new
   state comes from a fresh `specone context <ID> --json` (never from
   memory) and the next step from the table. When the host showed token
   use for the step (Claude Code shows it with each agent result; sum the
   step's agents), run `specone metrics add <ID> --tokens <n> --step <step>
   --json`; with no number shown, record nothing and never estimate.
6. **When to stop and ask** (AC01). Only for: an approval or decision a
   step returns (`blocked` with a question: new dependency, findings to
   fix, waiver reason, spec or code, knowledge items, stack changes); a
   retry limit a step returns as `stopped` (3 red attempts,
   SKILL-IMPLEMENT-AC03; 3 green failures, SKILL-IMPLEMENT-AC05; 3 verify
   rounds, SKILL-VERIFY-AC03); the quick lane outgrown (step 8). Anything
   else continues without a question. A step's question is asked as the
   step wrote it, with its `Suggested:` answer; independent questions go
   in one message, at most 4 (D0023).
7. **Blocked** (AC02, P14-20). For state `blocked`: show `state.question`
   and ask. Run `specone next --json`: its `cli_command` names the target
   (`blocked_from`, or `spec_review` when the approval is stale). Run that
   move with `--by specone --note "<the user's answer, verbatim>" --json`.
   Target `spec_review`: stop and say to run `/specone:spec <ID>` (re-approval).
   Else continue from the new state. A step that returns `blocked`: ask its
   question; the answer goes back to the same step. If the user cannot
   answer now: `specone state set <ID> blocked --question "<text>" --json`
   and stop (finish block).
8. **Quick lane outgrown** (AC04). The CLI checks the AC and app limits
   (`specone lane ... quick`, `exceeded`); implement checks files and new
   dependencies (CLI-WORKFLOW Constraints) and returns `outgrown` with
   `{limit, max, actual}` rows. Stop, name only those rows with their
   values, ask "Switch to the full lane?" with `Suggested: yes`. On yes:
   `specone lane <ID> full --json` (from `implementing` or `verifying` the
   CLI moves the spec back to `approved`, logged as rework, note
   `lane switch`), then continue with plan. On no: stop with the spec where
   it is.
9. **Handoff and summaries only** (AC05, D0027). A step returning
   `handoff`: `specone handoff <ID> --note "<notes>" --json`, then run the
   step again; the fresh agent starts from `specone context <ID>` and the
   note only. The build never pastes an agent transcript or a step's tool
   output into its own messages; it keeps only the four-field results.
   After every step, `specone handoff <ID> --note "<step> done; next <step>"
   --json`, so a new session resumes from `specone context` and the handoff
   note alone.
10. **Finish** (AC03). Shared `finish-command` block: `specone next --json`,
    exactly one next step (its reason and command), offer to run it, never
    a different step. Also after a stop and for `draft`, `spec_review`,
    `done` and `cancelled`.
11. **Without subagents or hooks.** Same order in one session; reviews
    inline, one lens after the other; handoff after each step; installs
    only with the user's yes.

Rules kept from the draft: never push, merge or open the PR; never change
an approved AC (goes through `/specone:spec <ID>`); secret files never read.

Rejected: one subagent per step (`context: fork` or Agent) running the step
skill (no `AskUserQuestion` in subagents, so every approval would round-trip
through `blocked`; nesting depth 3 is used up by step agents); computing
the start step from memory (AC02 needs the CLI state each time); recording
estimated tokens when the host shows none (AC03 says "when the host
reports"); checking the file limit in the build (implement already sees
the diff; one owner per check).

## Architecture

```text
/specone:build <ID>  (main session, this skill)
  specone context <ID> --json ──► start step (table)
  loop:
    Skill specone:<step> ──► step skill (main session)
        └─► step agents (architect, test-writer, implementer,
            reviewer-*, knowledge-curator) ──► D0027 envelope
    ◄── {"step","status","summary","next"}
    one progress line; specone metrics add (if tokens shown)
    specone handoff; specone context <ID> --json ──► next step or stop
  finish: specone next --json ──► one next step
```

Step contract (returned by every internal step skill; checked by a test
across `plan`, `implement`, `review`, `verify`, `done`):

```json
{"step": "implement", "status": "ok | blocked | stopped | outgrown | handoff",
 "summary": "<= 300 words", "next": "plan | implement | review | verify | done | none",
 "question": "only with blocked", "exceeded": [{"limit": "quick.max_files", "max": 3, "actual": 5}]}
```

`question` and `exceeded` are optional; the four required keys are the
AC05 summary (status, short summary, next).

CLI calls the skill makes (all `--json`, existing schemas):

```text
specone --version
specone context <ID> --json                    # specone.context/1: state.state, state.lane,
                                             #   state.blocked_from, state.question,
                                             #   state.last_run, design.tasks
specone next [<ID>] --json                     # specone.next/1: reason, command, cli_command
specone status --json                          # unknown ID: list known IDs
specone state set <ID> <to> --by specone --note "<answer>" --json   # leave blocked
specone state set <ID> blocked --question "<text>" --json
specone lane <ID> full --json                  # specone.lane/1: moved_to, previous_lane
specone handoff <ID> --note "<text>" --json    # specone.handoff/1
specone metrics add <ID> --tokens <n> --step <step> --json
```

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/build/SKILL.md` | Finish the draft: remove the DRAFT note; start table with the quick `last_run` rule; Skill-tool step loading; progress line format; tokens only when shown; blocked flow with the user's answer and `specone next` target (P14-20); outgrown rows from implement or `exceeded`; handoff after each step; finish block exact | SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05 |
| `evals/build/01-09*.toml` | Remove DRAFT notes; align regexes with the final text | SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05 |
| `evals/build/03-resume-implementing.toml` | Setup marks only task `1.1` done with a `sed` command (no `{eval_tools}/check-tasks`, which does not exist); checks `--task 1.1` max 0 and `--task 1.2` min 1 (works with the 2-task seed and a 4-task one) | SKILL-BUILD-AC02 |
| `evals/build/06-blocked-asks.toml` | P15-16: `answered_by = '(?i)semicolon'` instead of `turn = 1`; new check: the `state set EXPORT-CSV implementing` call carries a `--note` that is not `answered` | SKILL-BUILD-AC02 |
| `evals/build/10-blocked-from-approved.toml` | New: blocked from `approved`, answer given, spec unblocked to `approved` with the answer as note, plan runs | SKILL-BUILD-AC02 |
| `evals/build/11-subagents-off.toml` | New: 02 with `[host] subagents = false`; same states, handoff after each step | SKILL-BUILD-AC01, SKILL-BUILD-AC05 |
| `evals/seeds/todo-important-done/` | New seed if still missing (README lists it; also used by `evals/fix/01`): `TODO-IMPORTANT` spec with status `active`, a change note | SKILL-BUILD-AC02 |
| `evals/agent/runner.py`, `evals/agent/tests/` | Additive: `interrupt_after` (only `evals/build/` uses it) and `summary_max_words` on `subagent` checks (owner question 4); test-first | SKILL-BUILD-AC02, SKILL-BUILD-AC04, SKILL-BUILD-AC05 |
| `evals/README.md` | Runner support list updated | SKILL-BUILD-AC05 |
| `plugin/cli/tests/test_skill_build.py` | New deterministic tests (test plan) | SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05 |
| `CHANGELOG.md` | `/specone:build` final | SKILL-BUILD-AC01 |

No CLI source change is needed: every call above exists and behaves as
the skill relies on (checked by the integration tests).

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter, `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}`, `user-invocable: false` + Skill tool | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/skills |
| Subagent results, no `AskUserQuestion`, nesting depth, `maxTurns` | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/sub-agents |
| `specone.context/1`, `specone.next/1`, `specone.lane/1`, `specone.handoff/1`, `specone.state/1`, `specone.metrics/1` | this repo | `docs/schemas/*.schema.json`, `plugin/cli/src/specone/{context,state,workflow}.py` |
| `tomllib`, `json`, `re`, `subprocess`, `tempfile` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Tests and evals first

- [x] 1.1 Write `test_skill_build.py` text tests (they fail on the draft): no DRAFT note, shared blocks exact, both lane orders, stop list with the three retry limits, Skill-tool step names, no `--note "answered"` (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC02)
- [x] 1.2 Write the start-table tests: parse the table, every CLI state appears once, quick `last_run` rule present, and per state the `specone next --json` command agrees (`/specone:build` for build states, `/specone:spec` for `draft`/`spec_review`, none for `done`/`cancelled`) on a temp project (covers: SKILL-BUILD-AC02)
- [x] 1.3 Write the CLI-behaviour integration tests the skill relies on: resume task from `design.tasks`; blocked exit 2 without `--note`, answer kept in history with it; unblock to `approved`; stale approval goes to `spec_review`; `lane full` from quick `implementing` gives `moved_to: approved` and note `lane switch`; `metrics add --tokens --step`; `handoff` payload (covers: SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05)
- [x] 1.4 Write the progress, finish and contract tests: progress line format, tokens only when shown, finish block exact, four-key step contract in every internal step skill's Finish section, 300-word limit, handoff after each step (covers: SKILL-BUILD-AC03, SKILL-BUILD-AC05)
- [x] 1.5 Write the outgrown tests: skill names `exceeded`/`outgrown` rows only, asks with `Suggested: yes`, runs `specone lane <ID> full` only after yes, then plan (covers: SKILL-BUILD-AC04)
- [x] 1.6 Fix the evals: P15-16 in 06, task numbers in 03, new 10 and 11, the `todo-important-done` seed; write the scenario tests (well-formed, every AC covered, regexes match samples, 06 uses `answered_by`) (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05)
- [x] 1.7 Runner, test-first in `evals/agent/tests/`: `interrupt_after` ends the session after the first matching tool call; `summary_max_words` fails a subagent result over the limit (covers: SKILL-BUILD-AC02, SKILL-BUILD-AC05)
- [x] 1.8 Run the tests; see them fail for the right reason (covers: SKILL-BUILD-AC01)

### Phase 2: Skill

- [x] 2.1 Re-read https://code.claude.com/docs (skills, sub-agents); note the date in `docs/research/plugin-formats.md` section 5 (covers: SKILL-BUILD-AC01)
- [x] 2.2 Finish `SKILL.md`: start table, step loop and Skill-tool loading, stop list (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC02)
- [x] 2.3 Blocked flow with the user's answer as `--note` and the `specone next` target (P14-20) (covers: SKILL-BUILD-AC02)
- [x] 2.4 Progress line, token entries, finish block (covers: SKILL-BUILD-AC03)
- [x] 2.5 Quick lane outgrown (covers: SKILL-BUILD-AC04)
- [x] 2.6 Summaries only, handoff after each step, without-subagents section (covers: SKILL-BUILD-AC05)
- [x] 2.7 Runner additions (task 1.7) and README support list (covers: SKILL-BUILD-AC05)
- [x] 2.8 `make check`, PLUGIN-BASE file tests, `claude plugin validate ./plugin --strict` when `claude` is on PATH (covers: SKILL-BUILD-AC01)

### Phase 3: Runs and records

- [ ] 3.1 Run `/specone:build` by hand in the scratchpad on `python-flask` + `todo-important-spec` (quick) and `node-npm-next` + `export-csv-spec` (full), after the five step skills are built; fix the text from what is seen (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC03, SKILL-BUILD-AC05)
- [ ] 3.2 Run `python3 evals/agent/runner.py evals/build`, 5 runs each, pass rate 0.8 (D0022) (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05)
- [x] 3.3 `specone validate SKILL-BUILD --require-tests`, CHANGELOG, `docs/PROGRESS.md` (covers: SKILL-BUILD-AC01, SKILL-BUILD-AC02, SKILL-BUILD-AC03, SKILL-BUILD-AC04, SKILL-BUILD-AC05)

## Test plan (QA)

Unit and integration (run by `make check`; temp projects via `specone init`
in `tempfile` folders, as in `test_skill_spec.py`):

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-BUILD-AC01 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC01_skill_is_final_and_portable` | unit |
| SKILL-BUILD-AC01 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC01_lane_step_orders_match_cli_moves` (full lane = pipeline order; quick lane only uses `QUICK_FORWARD`) | unit |
| SKILL-BUILD-AC01 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC01_stops_only_for_listed_reasons_and_limits` (3 red, 3 green, 3 verify rounds, same numbers as the implement and verify skills) | unit |
| SKILL-BUILD-AC01 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC01_steps_loaded_by_skill_name` (each named internal skill exists, `user-invocable: false`) | unit |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_start_table_covers_every_state` | unit |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_start_table_agrees_with_specone_next` | integration |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_resume_task_is_first_unchecked` | integration |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_leaving_blocked_needs_the_answer_as_note` | integration |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_blocked_target_from_specone_next` (origin, unblock to `approved`, stale to `spec_review`) | integration |
| SKILL-BUILD-AC02 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC02_draft_and_done_change_nothing` (skill text; `specone next` for `done` with an open blocker) | integration |
| SKILL-BUILD-AC03 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC03_progress_line_format_matches_eval_07` | unit |
| SKILL-BUILD-AC03 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC03_metrics_add_tokens_step_recorded` | integration |
| SKILL-BUILD-AC03 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC03_tokens_only_when_shown` | unit |
| SKILL-BUILD-AC03 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC03_finish_block_exact` | unit |
| SKILL-BUILD-AC04 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC04_outgrown_names_rows_and_asks` | unit |
| SKILL-BUILD-AC04 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC04_lane_full_from_implementing_returns_to_approved` | integration |
| SKILL-BUILD-AC05 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC05_step_contract_in_every_step_skill` | unit |
| SKILL-BUILD-AC05 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC05_no_transcript_and_handoff_after_each_step` | unit |
| SKILL-BUILD-AC05 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC05_handoff_enough_to_resume` (`specone handoff` + `specone context` give state, lane, next task, last run) | integration |
| SKILL-BUILD-AC01..AC05 | `plugin/cli/tests/test_skill_build.py` | `test_SKILL_BUILD_AC01_scenarios_are_well_formed`, `test_SKILL_BUILD_AC01_every_ac_has_a_scenario`, `test_SKILL_BUILD_AC02_eval_06_uses_answered_by`, `test_SKILL_BUILD_AC04_eval_regexes_match_samples` | unit |
| SKILL-BUILD-AC02, SKILL-BUILD-AC05 | `evals/agent/tests/test_runner.py` | `test_SKILL_BUILD_AC02_interrupt_after_ends_session`, `test_SKILL_BUILD_AC05_summary_max_words` | unit |
| SKILL-BUILD-AC01 | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Agent evals (`evals/build/`, 5 runs, pass rate 0.8, D0022):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-BUILD-AC01 | `01-full-lane` | plan, implement, review, verify, done; architect, test-writer, implementer, both reviewers; `done`; at most 4 questions |
| SKILL-BUILD-AC01 | `02-quick-lane` | no `design.md`, no architect/reviewer/spec-reviewer agent, no `planned` move, `done` |
| SKILL-BUILD-AC01, SKILL-BUILD-AC05 | `11-subagents-off` (new) | same result without subagents; handoff note after each step |
| SKILL-BUILD-AC02 | `03-resume-implementing` | resumes at task 1.2, never runs `--task 1.1`, no architect |
| SKILL-BUILD-AC02 | `04-draft-refused` | nothing changed; final message names `/specone:spec TODO-IMPORTANT` |
| SKILL-BUILD-AC02 | `05-done-reports` | nothing changed; state reported |
| SKILL-BUILD-AC02 | `06-blocked-asks` | recorded question asked (`answered_by`); leaving `blocked` carries the answer as note |
| SKILL-BUILD-AC02 | `10-blocked-from-approved` (new) | unblock to `approved` with the answer, then plan |
| SKILL-BUILD-AC03 | `07-progress-and-next` | one progress line per step, `metrics add --tokens --step` at least 3 times, last message one next step |
| SKILL-BUILD-AC04 | `08-quick-outgrown` | `max_files` named, `specone lane ... full` only after yes, lane full, `design.md` written |
| SKILL-BUILD-AC05 | `09-summaries-and-resume` | each agent result at most 300 words; second session starts with `specone context` and reads the handoff note; ends `done` |

Edge and failure cases beyond the main path: empty `$ARGUMENTS` (offer
`specone next`'s spec); unknown ID (list IDs, stop); Python missing (shared
block); done guard refuses (SKILL-DONE-AC01: stays `verifying`, next build
runs verify; covered by the start-table test); user says no to the lane
switch (stops, lane unchanged); user cannot answer a blocked question (spec
set to `blocked` with the question, finish block).

## Risks

- **Cross-spec step contract.** The build depends on all five step skills
  returning the same four-field result. Their drafts differ (`next` values,
  `handoff` status). `test_SKILL_BUILD_AC05_step_contract_in_every_step_skill`
  reads their Finish sections, so it fails until the SKILL-PLAN,
  SKILL-IMPLEMENT, SKILL-REVIEW, SKILL-VERIFY and SKILL-DONE builders
  align. Build SKILL-BUILD last in Step 1.6 (ROADMAP order).
- **Quick-lane order.** The implement draft moves a quick spec to
  `verifying` after green; the review draft expects inline review in
  `implementing`. The CLI allows only `implementing -> verifying` in the
  quick lane, so inline review must come before that move (owner
  question 3).
- **Start step in prose (rule 7).** The start table is deterministic logic
  in a prompt until owner question 1 is answered; the table test and evals
  03 to 06 and 10 guard it.
- **Token numbers.** Only Claude Code shows per-agent usage; other tools
  show none, so eval 07 needs `[host] report_tokens = true`, which the
  runner does not implement (it runs Claude Code, which shows usage
  anyway). Never estimate.
- **Runner gaps.** `interrupt_after` (evals 03, 08, 09) and
  `summary_max_words` (09 and others) are not in `evals/agent/runner.py`;
  without task 1.7 those checks run to the end or are ignored.
  `metrics_entries` stays `skipped`; eval 07 also checks the
  `metrics add` tool call, which the runner supports.
- **Shared seeds.** `export-csv-design` has 2 tasks while the README says
  4 (SKILL-IMPLEMENT eval 11 needs 4); eval 03 marks only task 1.1 so it
  works with either. `todo-important-done` is also used by `evals/fix/01`;
  whichever builder runs first adds it, the other reuses it.
- **Long sessions.** A full-lane build in one session can be long; the
  handoff after each step and AC05 keep a new session able to resume.

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_skill_build.py` (30 tests) and
  three runner tests in `evals/agent/tests/test_runner.py` failed on the
  draft (DRAFT note, missing sections, `--note "answered"`, missing seed,
  eval 06 `turn = 1`, no `parse_results`), then passed. No CLI source
  change: the integration tests show every call behaves as the skill relies
  on.
- Quick-lane order follows the built step skills (SKILL-REVIEW design
  question 2, owner-accepted "keep as designed"): implement records green
  and moves the spec to `verifying`; the inline review runs right after in
  `verifying`. So owner question 3 below needs no answer any more. The
  start table therefore sends a quick-lane `verifying` spec through the
  inline review first (it reuses the last review when nothing changed),
  then verify; AC02's "`verifying` -> verify" holds for the full lane and
  for a reviewed quick-lane spec.
- The step skills return more statuses than the design's five: `fixes`
  (review), `failed` (verify), `refused` (done). The build gives each one
  rule; `test_SKILL_BUILD_AC01_every_step_status_has_a_rule` reads the
  statuses from the step skills' Finish sections, so a new status fails it.
- Runner (owner question 4, built as recommended): `interrupt_after` ends
  the agent program at the first matching main-session tool call, once per
  run (streamed with `subprocess.Popen`); `summary_max_words` reads the
  `tool_result` text of each `Agent`/`Task` call (`parse_results`).
  `[host] report_tokens` stays unimplemented.
- Evals: DRAFT notes removed; every `max` has an explicit `min` (runner
  default minimum is 1, step-1-6 follow-ups item 3); 03 checks off task 1.1
  with `sed` and expects `--task 1.2`; 06 uses `answered_by` (P15-16) and a
  `history` check that the answer is the note (P14-20); new 10 and 11; new
  seed `todo-important-done`.
- Open: tasks 3.1 and 3.2 need live runs (`claude -p`, paid model calls),
  not done here.

## Open questions for the owner

To go in a Step 1.6 proposal, one batch at the checkpoint (D0034):

1. **Start step from the CLI (rule 7).** Recommended: additive field
   `step` in `specone.next/1` (`plan`, `implement`, `review`, `verify`,
   `done` or null), using lane, `design.md` tasks and the last run. Until
   then the skill's table, guarded by the agreement test.
2. **Quick-lane file limit in the CLI.** Recommended: `specone lane <ID>
   quick --check --json` also reports `quick.max_files` from the branch
   diff, without changing the lane. Until then implement counts the files.
3. **Quick-lane order.** Recommended: implement records green and returns
   `next: review` without a state move in the quick lane; inline review
   then moves to `verifying` (SKILL-REVIEW-AC04). This reads
   SKILL-IMPLEMENT-AC05's "then moves on to `verifying` (quick lane)" as
   the move that ends the implement-plus-inline-review pair; no AC text
   change.
4. **Runner additions owned here.** Recommended: add `interrupt_after` and
   `summary_max_words` to the QA-MASS-AC04 runner in this step (additive,
   test-first); `[host] report_tokens` stays unimplemented.
