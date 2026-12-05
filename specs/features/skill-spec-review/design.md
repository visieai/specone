# Design: /specone:spec review: spec review, approval, reopen and /specone:validate (SKILL-SPEC-REVIEW)

Scope: the review half of `/specone:spec` and the `/specone:validate` skill
(SKILL-SPEC-REVIEW-AC01 to AC04). Writing the draft (interview, brainstorm,
knowledge, lane) is SKILL-SPEC and has its own design; both specs share the
folder `plugin/skills/spec/` (spec Constraints), so this design names the
exact sections it owns there. Nothing here changes approved AC text or an
accepted decision (D0034); needed changes go to
`docs/proposals/2026-12-01-step-1-5-followups.md`.

Sources checked on 2026-12-01: https://code.claude.com/docs/en/sub-agents
(plugin agent frontmatter, `tools` comma form, fresh context, scoped name
`specone:spec-reviewer`, nesting) and https://code.claude.com/docs/en/skills
via `docs/research/plugin-formats.md` section 5. Read the docs again right
before writing any plugin file (CLAUDE.md rule 8).

CLI behaviour this design relies on was checked on a scratch project
(fixture `node-npm-next` plus seed `todo-important-spec`, session
scratchpad): `state set <ID> spec_review` from `approved` sets `rework: true`
and `approval: null`; `metrics add <ID> --spec-finding <text> --json` records
a `spec_finding` entry; `approve <ID> --by <name> --json` approves from
`spec_review`; with `review-request.md` next to `spec.md`, `status --json`
gives `waiting_for: "developer_review"` and `next --json` gives action
`developer review`; `state get NOPE --json` exits 1 with `specone.error/1`
"unknown spec: NOPE; known IDs: ...".

## Host plan

None.

## Approach

The skills are thin conductors. Every check that code can make is already
in the CLI (`specone validate`, `specone approve`, `specone state`, `specone
metrics`, `specone status`, `specone next`); the skills ask, show and apply the
edits the user accepts (brief section 4). No CLI change is needed for the
ACs.

1. **Spec review** (AC01). In `plugin/skills/spec/SKILL.md`,
   section "Review and approval", step 1.
   - Lane comes from `specone state get <ID> --json` (`lane`), never from the
     model. `quick` skips the agent (Constraints, D0017); approval still
     applies.
   - The skill runs `specone context <ID> --json` and passes the agent only:
     the spec path, the `knowledge[].path` list, and the spec paths of
     `depends_on`. It does not pass the conversation (fresh context). This
     fixes a mismatch in the drafts: the agent says it gets the context
     output, the skill says "spec path and knowledge paths only"; both
     files will say the same thing.
   - The agent is `plugin/agents/spec-reviewer.md`, `tools: Read, Grep,
     Glob` (read-only; no `Agent`, so it cannot spawn helpers; no `Bash`, so
     it cannot run the CLI or write). Its checklist (testable and
     observable, edge and failure cases, contradictions, scope and
     non-goals, readability with the D0024 numbers) lives only in the agent
     file; the skill names it but does not copy it.
   - It returns the D0027 envelope with a `findings` list (`ac`, `check`,
     `problem`, `suggestion`), `questions`, summary at most 300 words.
     `blocked` and `handoff` follow the existing "Blocked and handoff"
     section (fresh agent with the user's answer or the notes).
   - The skill records each finding once, before showing it:
     `specone metrics add <ID> --spec-finding "<check>: <problem>" --json`
     (CLI-METRICS-AC01).
   - Findings are shown in batches of up to 4 (D0023), each with its
     suggestion and a suggested decision. The user accepts, edits or
     rejects each. The skill (never the agent) applies accepted and edited
     ones, then runs `specone validate <ID> --json` and fixes format errors
     until there are none.
2. **Approval** (AC02). Same section, steps 3 and 4.
   - Open questions are asked first: `specone approve` refuses a spec with an
     open `- [ ]` item, so the skill clears them before asking who
     approves.
   - One question: "Approve it yourself, or send it to a developer?"
     (suggested: yourself).
   - Self: show the AC list, get an explicit yes, run
     `specone approve <ID> --by "<name>" --json` (name from `git config
     user.name`, else ask). A refusal is shown reason by reason
     (`refusals[].message`) and fixed with the user; the skill never
     retries with a different state.
   - Developer: write `review-request.md` next to `spec.md` (D0004): what
     to review (the AC list), the open points, the rejected findings with
     why, and the command the reviewer runs to approve
     (`specone approve <ID> --by <name>`). Leave the state in `spec_review`;
     never call `specone approve`. `specone status` then shows
     `developer_review` by itself (CLI, checked above).
   - Finish: the shared `finish-command` block (PLUGIN-BASE-AC06): exactly
     one step from `specone next --json`, with an offer to run it.
3. **Reopen** (AC03). In `plugin/skills/spec/SKILL.md`, sections "Pick the
   route" and "Reopen".
   - Route: the argument is one word matching the D0010 ID pattern (the
     same rule as `SPEC_ID_RE` in `spec.py`: uppercase words joined by
     hyphens, 2 to 40 characters); anything else is an idea for SKILL-SPEC.
   - `specone state get <ID> --json` first. Exit 1 with `specone.error/1`: say
     no spec with that ID exists, change no file, offer to start a new spec
     with that ID, then finish with one step from `specone next --json`.
   - Move **before any edit**: `done` → `state set <ID> draft`;
     `approved`, `planned`, `implementing`, `reviewing`, `verifying` →
     `state set <ID> spec_review` (the CLI clears the approval,
     CLI-APPROVE-AC02); `draft`, `spec_review` stay. All moves pass
     `--by specone --note "reopened"`. Order matters: once an AC changes, the
     stale-approval guard refuses `done → draft` (`approve.py`
     `reapprove_hint`), so a skill that edits first gets stuck.
   - States not listed in AC03 (`blocked`, `cancelled`): the skill makes no
     move, shows the CLI's `allowed_next` and the `specone next` step. No AC
     covers them; see owner question 2.
   - Then ask what should change (batched, suggested answers), edit,
     validate, and for a spec now in `draft` move it to `spec_review` (SKILL-SPEC
     step 8); then the review and approval above. The current draft text
     says "steps 6 and 7 of New spec", which misses that move; it becomes
     "steps 6 to 8".
4. **`/specone:validate`** (AC04). `plugin/skills/validate/SKILL.md`.
   - Run `specone validate [<ID>] --json` once. `specone.error/1` (unknown ID)
     → one line with its `error`, then finish.
   - No issues → one line: "No problems in <n> specs." (or "in <ID>").
   - Else group by `spec_id`, errors before warnings, one line each
     `<severity> <file>:<line> <message>` with the `hint` below; leave out
     a null file or line; end with the `counts` totals.
   - One question, only when there are issues: "Fix these now?" Files
     change only on yes, only what an issue names, never an AC of an
     approved spec (that is `/specone:spec <ID>`); then validate again.
   - Finish with the shared block.

**Without subagents** (other tools, or subagents turned off): the skill
does the review itself in a separate pass after the draft is finished,
reading the agent file (`${CLAUDE_PLUGIN_ROOT}/agents/spec-reviewer.md`, or
`references/spec-reviewer.md` in the portable `specone-spec` folder, which
`make skills` already ships). Findings, metrics and decisions are the same.

**Portable copies.** `make skills` regenerates `specone-spec` (with
`references/spec-reviewer.md`) and `specone-validate` under
`plugin/cli/src/specone/templates/skills/`; never edit those by hand. Both
skills keep the one-line rule "If this skill is named `specone-<name>`, write
each `/specone:<name>` command as the skill `specone-<name>`."

Rejected: letting the agent edit the spec (Constraints: it never edits);
running the review inside the interview session without a fresh agent when
subagents exist (shares the writer's assumptions); a new `specone review`
CLI command (no AC; would need a proposal); computing the reopen target
state in the skill from a table the CLI does not own (it is a fixed table
in AC03, and the CLI enforces each move, so the skill only picks the target
and shows refusals); deleting `review-request.md` on reopen or approval
(no AC; owner question 1).

## Architecture

- **Components:** `plugin/skills/spec/SKILL.md` sections "Pick the route"
  (ID branch), "Review and approval", "Reopen", "Blocked and handoff",
  "Without subagents or hooks" (AC01 to AC03); `plugin/agents/spec-reviewer.md`
  (AC01); `plugin/skills/validate/SKILL.md` (AC04). The other sections of
  `spec/SKILL.md` belong to SKILL-SPEC; when both are built in one run, one
  agent owns the whole file (CLAUDE.md: one owner per file).
- **Flow (review):** `state get` (lane) → full: `context` → agent →
  `metrics add --spec-finding` × n → user decides in batches of 4 → apply →
  `validate` → open questions → who approves → `approve` or
  `review-request.md` → `next`.
- **Flow (reopen):** ID route → `state get` → (unknown: message, offer,
  `next`) → `state set` by table → edit → `validate` → (`draft`: `state
  set spec_review`) → review flow.
- **Flow (validate):** `--version` → `validate [ID] --json` → show → (yes:
  fix, `validate` again) → `next`.
- **Interfaces (frontmatter, from the official docs):**
  ```yaml
  # plugin/skills/validate/SKILL.md
  name: validate
  description: <what and when, under 1,024 chars>
  argument-hint: "[SPEC-ID]"        # Claude Code only (SKILL-HELP owner question 3)
  license: MIT
  metadata: {spec: SKILL-SPEC-REVIEW}
  # plugin/agents/spec-reviewer.md
  name: spec-reviewer               # specone:spec-reviewer in Claude Code
  description: <one sentence>
  tools: Read, Grep, Glob           # read-only, no Bash, no Agent
  model: inherit
  ```
- **CLI calls (all `--json`, existing schemas):**
  ```text
  specone --version
  specone state get <ID>                                  # specone.state/1, or specone.error/1 exit 1
  specone context <ID>                                    # specone.context/1: spec.file, knowledge[].path
  specone metrics add <ID> --spec-finding "<check>: <problem>"   # specone.metrics/1
  specone validate [<ID>]                                 # specone.validate/1, exit 1 on errors
  specone approve <ID> --by "<name>"                      # specone.approve/1, refusals[]
  specone state set <ID> draft|spec_review --by specone --note "reopened"   # specone.move/1
  specone next                                            # specone.next/1
  ```
- **Agent envelope (D0027):** `{status, summary, findings[{ac, check,
  problem, suggestion}], questions}`; `blocked` adds `reason`, `question`;
  `handoff` adds `done`, `next`, `notes`.
- **Errors and limits:** Python missing → shared `python-check` message,
  nothing written. Agent returns invalid JSON → one fresh retry, then the
  inline pass. `approve` refused → show each `refusals[].message`, fix with
  the user, run it again; never `--force`. A reopen move refused → show the
  refusal and the `specone next` step; never edit the state file.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/spec/SKILL.md` | Owned sections only: lane from `state get`; context paths to the agent; record findings; batches of 4; open questions before approval; review-request contents; reopen move before edit; "steps 6 to 8"; `blocked`/`cancelled` branch; remove DRAFT note when SKILL-SPEC is also final | SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03 |
| `plugin/agents/spec-reviewer.md` | Align inputs with the skill (spec path, knowledge paths, `depends_on` specs); D0024 numbers; JSON-only return; remove DRAFT note | SKILL-SPEC-REVIEW-AC01 |
| `plugin/skills/validate/SKILL.md` | Unknown-ID branch, line format, one-line clean result, shared blocks exact, remove DRAFT note | SKILL-SPEC-REVIEW-AC04 |
| `plugin/cli/src/specone/templates/skills/specone-spec/**`, `specone-validate/SKILL.md` | Regenerated with `make skills` only | SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC04 |
| `plugin/cli/tests/test_skill_spec_review.py` | New: deterministic checks (Test plan) | SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04 |
| `evals/spec-review/01-10*.toml` | Remove DRAFT notes; align regexes with final skill text | SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04 |
| `evals/spec-review/11-approve-refused.toml` | New: open `- [ ]` item; `approve` refused, reason shown, question asked, then approved | SKILL-SPEC-REVIEW-AC02 |
| `evals/spec-review/12-po-inline.toml` | New: `subagents = false`; review done inline, findings recorded, no agent call | SKILL-SPEC-REVIEW-AC01 |
| `evals/spec-review/13-validate-unknown-id.toml` | New: `/specone:validate NOPE`; one error line, nothing changed, one next step | SKILL-SPEC-REVIEW-AC04 |
| `evals/seeds/{export-csv-weak,export-csv-spec,export-csv-design,broken-spec}/` | New seed folders named by the scenarios | SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04 |
| `evals/spec-review/05-reopen-done.toml` | Seed `todo-important-spec` plus `states` `done` instead of a separate `todo-important-done` seed | SKILL-SPEC-REVIEW-AC03 |
| `docs/proposals/2026-12-01-step-1-5-followups.md` | Owner questions below, with recommendations | SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Plugin subagent frontmatter (`name`, `description`, `tools`, `model`), fresh context, `specone:spec-reviewer` scoped name | current docs | https://code.claude.com/docs/en/sub-agents, read 2026-12-01 |
| Skill frontmatter, `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}` | current docs | https://code.claude.com/docs/en/skills via `docs/research/plugin-formats.md` section 5 |
| `specone.state/1`, `specone.move/1`, `specone.approve/1`, `specone.metrics/1`, `specone.validate/1`, `specone.status/1`, `specone.next/1`, `specone.context/1` | this repo | `docs/cli-json.md`; scratch run 2026-12-01 (Approach intro) |
| `tomllib`, `re`, `tempfile`, `subprocess` (tests) | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Tests and evals first

- [x] 1.1 Write `test_skill_spec_review.py` AC01 tests (agent read-only tools, checklist items, envelope keys, skill records `--spec-finding`, quick lane skips, batches of 4, inline fallback names `references/spec-reviewer.md`); red on the drafts (covers: SKILL-SPEC-REVIEW-AC01)
- [x] 1.2 AC02 tests: CLI contract on a temp project (`approve` from `spec_review`; refusal with an open question; `review-request.md` gives `developer_review` in `status` and `developer review` in `next`); skill text asks one who-approves question and never approves on the developer route (covers: SKILL-SPEC-REVIEW-AC02)
- [x] 1.3 AC03 tests: every AC03 state moves to the target with the CLI (`done`→`draft`, five late states→`spec_review` with `approval: null`, `draft`/`spec_review` unchanged); `done`→`draft` is refused after an AC edit (proves "move before edit"); unknown ID exits 1 and writes nothing; the skill's ID route regex equals `SPEC_ID_RE` on sample words (covers: SKILL-SPEC-REVIEW-AC03)
- [x] 1.4 AC04 tests: `validate --json` on `broken-spec` gives `spec_id`, `file`, `line`, `hint`; unknown ID gives `specone.error/1`; sample outputs built from the skill's line format match eval 09 and 10 regexes, bad ones fail (covers: SKILL-SPEC-REVIEW-AC04)
- [x] 1.5 Eval tests: every scenario in `evals/spec-review/` parses, cites a SKILL-SPEC-REVIEW AC, names existing fixtures and seeds; every AC has a scenario (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04)
- [x] 1.6 Write the four seeds and scenarios 11 to 13; switch 05 to `states` (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04)

### Phase 2: Agent and skills

- [x] 2.1 Read the sub-agents and skills docs again (CLAUDE.md rule 8); note changes in `docs/research/plugin-formats.md` (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC04)
- [x] 2.2 Finish `plugin/agents/spec-reviewer.md` (covers: SKILL-SPEC-REVIEW-AC01)
- [x] 2.3 Finish the review and approval sections of `plugin/skills/spec/SKILL.md` (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02)
- [x] 2.4 Finish the route and reopen sections (covers: SKILL-SPEC-REVIEW-AC03)
- [x] 2.5 Finish `plugin/skills/validate/SKILL.md` (covers: SKILL-SPEC-REVIEW-AC04)
- [x] 2.6 `make skills`, then `make check` and `claude plugin validate ./plugin --strict` (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04)

### Phase 3: Evals and docs

- [ ] 3.1 Run scenarios 01 to 13 by hand once (`claude -p` with `--plugin-dir ./plugin` on a scratch copy of the fixture) and fix the skill text from what is seen; 5 runs each, pass rate 0.8 once the agent runner (QA-MASS-AC04) exists (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04)
- [x] 3.2 Write `docs/proposals/2026-12-01-step-1-5-followups.md` items for owner questions 1 to 3 (covers: SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03)
- [x] 3.3 `specone validate SKILL-SPEC-REVIEW --require-tests`; update CHANGELOG and `docs/PROGRESS.md` (covers: SKILL-SPEC-REVIEW-AC01, SKILL-SPEC-REVIEW-AC02, SKILL-SPEC-REVIEW-AC03, SKILL-SPEC-REVIEW-AC04)

## Test plan (QA)

Deterministic checks live in `plugin/cli/tests/test_skill_spec_review.py`
(stdlib `unittest`, temp projects from `tests/support.py` and
`tests/flow_support.py`; test names start `test_SKILL_SPEC_REVIEW_ACnn_`).
What a model does is proved by the scenario evals in `evals/spec-review/`
(D0022: 5 runs, pass rate 0.8).

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| SKILL-SPEC-REVIEW-AC01 | `plugin/cli/tests/test_skill_spec_review.py` | `test_SKILL_SPEC_REVIEW_AC01_agent_is_read_only_with_checklist`, `..._skill_records_spec_findings`, `..._quick_lane_skips_agent`, `..._inline_fallback_reference_shipped` | unit |
| SKILL-SPEC-REVIEW-AC01 | `evals/spec-review/01-po-review.toml`, `02-quick-skips-po.toml`, `12-po-inline.toml` | scenario names | e2e (agent eval) |
| SKILL-SPEC-REVIEW-AC02 | `plugin/cli/tests/test_skill_spec_review.py` | `test_SKILL_SPEC_REVIEW_AC02_approve_and_developer_route_cli`, `..._open_question_blocks_approve`, `..._skill_asks_who_approves_once` | integration |
| SKILL-SPEC-REVIEW-AC02 | `evals/spec-review/03-approve-self.toml`, `04-route-developer.toml`, `11-approve-refused.toml` | scenario names | e2e (agent eval) |
| SKILL-SPEC-REVIEW-AC03 | `plugin/cli/tests/test_skill_spec_review.py` | `test_SKILL_SPEC_REVIEW_AC03_reopen_moves_by_state`, `..._move_before_edit`, `..._unknown_id_writes_nothing`, `..._id_route_matches_cli_pattern` | integration |
| SKILL-SPEC-REVIEW-AC03 | `evals/spec-review/05` to `08` | scenario names | e2e (agent eval) |
| SKILL-SPEC-REVIEW-AC04 | `plugin/cli/tests/test_skill_spec_review.py` | `test_SKILL_SPEC_REVIEW_AC04_validate_json_has_file_and_line`, `..._unknown_id_error`, `..._eval_regexes_match_skill_format` | integration |
| SKILL-SPEC-REVIEW-AC04 | `evals/spec-review/09-validate-problems.toml`, `10-validate-clean.toml`, `13-validate-unknown-id.toml` | scenario names | e2e (agent eval) |
| all | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Edge and failure cases beyond the main paths: quick lane (02), open
question blocks approval (11), no subagents (12), unknown ID for reopen
(08) and validate (13), `draft` stays (07), late state clears approval
(06), move refused after an AC edit (unit test 1.3), Python missing
(shared block, PLUGIN-BASE tests).

## Risks

- **`--require-tests` traces nothing in `evals/`.** The spec's `tests:
  [evals/spec-review/]` folder entry matches no file in trace (SKILL-HELP
  and CLI-MAP Risks), so `specone validate SKILL-SPEC-REVIEW --require-tests`
  passes only through the unit test names. Same follow-up as SKILL-HELP.
- **Shared skill file.** `plugin/skills/spec/SKILL.md` serves two specs.
  Two parallel builders would collide; one agent must own the file (or
  build SKILL-SPEC first, then this spec's sections).
- **Stale `review-request.md`.** `specone approve` does not remove it, so a
  spec that was routed to a developer, approved, and later reopened shows
  `developer_review` again at once. Owner question 1.
- **Reopen of `blocked` or `cancelled`.** AC03 does not name them; the
  design shows the CLI's answer and moves nothing. Owner question 2.
- **Fresh context is not empty.** Plugin subagents still load the project
  `CLAUDE.md` unless `omitClaudeMd: true` (docs, 2026-12-01). Recommended:
  keep it (project rules help the contradiction check); the writer's
  conversation is what must not leak, and it does not.
- **Model drift.** The model may approve on the developer route, edit
  before the move, or merge findings. Evals 04, 05 and 01 check each; the
  move-before-edit rule is also backed by the CLI guard.
- **Finding text in metrics.** Long findings make long metrics lines; the
  skill records `<check>: <problem>` only, not the suggestion.
- **Agent eval runner.** Scenarios need QA-MASS-AC04; until then they run
  by hand (task 3.1).

## Open questions for the owner

1. **Stale `review-request.md`.** Recommended: a proposal that `specone
   approve` renames it to `review-request.done.md` (or records it in
   history and deletes it), so status stays right after a reopen. Until
   then the skill leaves it alone and the risk stays.
2. **Reopen from `blocked` or `cancelled`.** Recommended: no move; show
   the CLI's allowed moves and the `specone next` step (for `cancelled`:
   write a new spec). A proposal adds this to AC03 only if the owner wants
   it specified.
3. **Spec `tests:` entry.** Recommended: add
   `plugin/cli/tests/test_skill_spec_review.py` to the spec's `tests:`
   (frontmatter, not AC text) through the follow-ups proposal, as for
   SKILL-HELP.

## Build notes (2026-12-01)

Built test-first: `plugin/cli/tests/test_skill_spec_review.py` (27 tests
citing SKILL-SPEC-REVIEW-AC01..AC04) was red on the draft texts (26
failures; the CLI-contract tests passed at once, as the Approach intro
expected), then green. Tasks 1.1-2.6, 3.2 and 3.3 are done; 3.1 is partly
done (below).

Differences from the plan above (no AC text or accepted decision changed):

- **`validate <unknown ID>`** is `specone.validate/1` with one `unknown_spec`
  error (no file, no line), not `specone.error/1`. `/specone:validate` handles
  both; the AC04 test checks the real payload (proposal item 10).
- **Reopen of a spec already in `spec_review`** goes straight to **Review and
  approval** instead of asking what should change. A live run of 01 and 04
  asked "what should change?" first and never reached the agent; the
  scenarios start every review from `spec_review`. AC03 still holds (the
  state stays; approval is still required).
- **`approval_stale` after a reopen from `done`.** `done` to `draft` keeps
  the old approval, so step 6 reports `approval_stale` once an AC changes;
  the skill says it is expected and cleared by the move to `spec_review`
  (seen in a live run of 05).
- **Unknown-ID offer** has an example line ("Start a new spec with the ID
  NOPE? Suggested: yes."); a live run of 08 offered it without "start" or
  "create", which eval 08 needs.
- **Eval 10** needs a spec with no warnings: its setup writes a test file
  that names both ACs (`untested_ac` warnings otherwise).
- **Eval 11** checks order (question answered before `approve`), no
  `--force`, no open item and `approved`; a good run never gets a refused
  `approve` (proposal item 11). Its answer regex accepts "(done) todos".
- **ID route** names the CLI's regex (`SPEC_ID_RE`, with the optional
  `.N` split suffix); the test compares both on sample words.
- Extra unit tests beyond the Test plan: agent envelope, blocked/handoff,
  reopen of `draft`/`spec_review`, seeds validate, scenario 11 and 12 shape.

Live hand runs (scratch copies, `claude -p --plugin-dir ./plugin`,
`--resume` per answer, a small driver in the session scratchpad; not the
QA-MASS runner): 07, 09, 10 (before the clean setup), 13 single turn pass;
08 passes after the offer fix; 01, 04 and 12 reach the review after the
`spec_review` fix (agent or inline pass, findings recorded, batches of 4,
04 writes `review-request.md` and never approves); 05 moves `done` to
`draft` before the edit and runs the agent; 06 moves `implementing` to
`spec_review` with the approval cleared; 11 shows the refusal reason when
the user says "approve" before answering, never forces, and approves after
the answer. Open: 02 and 03 not run by hand; the 5-run pass rate waits for
the agent runner (QA-MASS-AC04).
