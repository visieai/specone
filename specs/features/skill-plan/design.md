# Design: plan step, design and task list in design.md (SKILL-PLAN)

Scope: the internal plan step (`plugin/skills/plan/SKILL.md`, run by
`/specone:build`) and the read-only `architect` agent
(`plugin/agents/architect.md`), SKILL-PLAN-AC01 to AC06. Nothing here
changes approved AC text or an accepted decision (D0034); the two CLI
additions it would like are owner questions below.

Accepted items built here (owner, 2026-12-01, "accept recommendations and
continue with workflow"; list in the Step 1.6 accepted-items note):

- **P14-23, skill part** (`docs/proposals/2026-12-01-step-1-4-review-followups.md`
  item 23): `stack.md` stays short; the full dependency table is in
  `.specone/knowledge/apps/<app>/stack-deps.md`, which `specone context` does
  not load. The plan skill passes that path to the architect, which reads
  only the rows it needs (Grep by package name) for the version check
  (AC03) and the "not in the stack" test (AC04).
- **P15-15** (`docs/proposals/2026-12-01-step-1-5-followups.md` item 15):
  `maxTurns: 60` in `plugin/agents/architect.md`, matching
  `[agents] max_tool_calls = 60` and `spec-reviewer`.
- Already in the CLI and used as is: `specone next` names `.specone/bin/specone`
  when the launcher exists; the trace rewrite of folder entries (P15-4), so
  `tests: [evals/plan/]` traces the scenario files; the agent eval runner
  (QA-MASS-AC04), where unimplemented check kinds (`similar_to_setup`) are
  reported `skipped`.
- Settled as "keep/later", nothing built: P14-2 (`allowed-tools` in skill
  front matter waits for a live check), P14-4 (b), P15-2.

Sources checked on 2026-12-01: `docs/research/plugin-formats.md` sections
1d, 1e and 5 (code.claude.com skills and sub-agents pages, read
2026-12-01: `user-invocable: false`, `${CLAUDE_PLUGIN_ROOT}`, agent
`tools` comma form, `maxTurns`, plugin agents ignore `hooks`,
`mcpServers`, `permissionMode`); `docs/research/alongside.md` (specone
defers the plan to the host tool; F06 "plans checked against versions" is
specone's own value); D0031 item 3. Read the official docs again right
before writing the skill and agent files (CLAUDE.md rule 8, task 2.1).

CLI behaviour this design relies on was checked on a scratch project
(fixture `node-npm-next` plus seed `export-csv-spec`, session scratchpad,
2026-12-01): `specone context <ID> --json` gives `state.state`,
`state.lane`, `trace[].id`, `app.name`, `design` (`tasks_total`,
`tasks[].covers`) and `files[]` with `stack.md` but not `stack-deps.md`;
`stack-deps.md` has one row per dependency with `Resolved`; config has
`autonomy = "balanced"`; `specone state set <ID> planned` with a Tasks
section missing AC02 exits 1 with `plan_missing` "design.md Tasks does not
mention: EXPORT-CSV-AC02", `forceable: true`.

## Host plan

None.

## Approach

The skill is a thin conductor; the architect drafts; the CLI decides
(brief section 4). Lane, state, AC list, task count and the plan guard all
come from the CLI. The skill only routes, asks, writes `design.md` and
reports.

1. **Should it run** (AC01). `specone context <ID> --json` once.
   - `state.lane` is `quick`: write nothing, say "The quick lane skips
     planning (D0017)." and return.
   - `state.state` not `approved` or `planned`: write nothing, print the
     state and one command: `draft`, `spec_review` → `/specone:spec <ID>`;
     `implementing`, `reviewing`, `verifying`, `blocked` → `/specone:build
     <ID>`; `done`, `cancelled` → the step from `specone next <ID> --json`
     (AC01 names only the two commands; these two states have neither).
   - `planned` with no reason for change given by the caller: nothing to
     plan; return `next: implement`.
2. **Host plan** (AC02). Looked for in this order, with Glob only:
   a. an adopted spec (ADOPT-AC04 generated spec): its recorded source
      gives the plan: the Spec Kit folder's `plan.md` and `tasks.md`, or
      the Superpowers plan file itself;
   b. Spec Kit: `specs/*/tasks.md` (and `plan.md`) whose folder name,
      without its number or timestamp prefix, matches the spec folder name;
   c. Superpowers: `docs/superpowers/plans/*-<spec folder name>.md`.
   Case a needs no question. For b or c, ask once: "Is `<path>` the plan
   for <ID>? Suggested: yes." No match, or "no": no host plan.
3. **Draft** (AC02, AC03, AC05). Start the read-only `specone:architect`
   agent in a fresh context with only: the spec ID, the `specone context`
   output, the `stack-deps.md` path, the template path
   (`${CLAUDE_PLUGIN_ROOT}/templates/design.md`), the host plan path if
   any, and for a revision the existing `design.md` and the reason. Its
   rules live only in the agent file (thin sections, follow
   `architecture.md` and existing code, every new file, abstraction, layer
   or option names its AC, version from `stack.md`/`stack-deps.md` and how
   it was checked, never "latest", tests-first tasks with
   `(covers: <ID>-ACnn)`, host tasks mapped not repeated). It returns the
   D0027 envelope with `design` and `new_dependencies`, summary at most
   300 words.
4. **New dependency** (AC04). For each `new_dependencies` item, at any
   autonomy level, stop and ask: approve, choose the alternative, or avoid
   it (suggested answer given; up to 4 per message, D0023). Record each
   question with `specone metrics add <ID> --question "<text>" --json`. Write
   the answer as a row of New dependencies:
   `| <ecosystem> | <package>@<version> | <AC> | not checked (Phase 2) | approved by <name>, <date> |`,
   or `avoided: <alternative>`. On "avoid" or an alternative, a fresh
   architect redrafts with that answer. Install nothing; never run a
   package manager.
5. **Version unknown** (AC03). An architect `blocked` with a version
   question: ask the user (suggested answer: the constraint from
   `stack-deps.md`), then a fresh architect with the answer.
6. **Write** `design.md` next to `spec.md`. Revision: apply only what the
   reason needs; keep checked tasks checked and keep task numbers.
7. **Guard and move** (AC02, AC06).
   - From `approved`: `specone state set <ID> planned --by specone --note
     "plan written" --json`. On `plan_missing`, add tasks for the listed
     AC IDs (fresh architect or by hand), write, try again; at most 3
     tries, then ask the user. Never `--force`.
   - From `planned` (revision, no move exists): every `trace[].id` must be
     in some `design.tasks[].covers` of a fresh `specone context <ID>
     --json` (owner question 1 moves this into the CLI); same retry rule.
     The `planned → implementing` guard checks it again in `/specone:build`.
   - `balanced` (the only Phase 1 level): no plan-approval question.
8. **Report** (AC06): one line: `Plan for <ID>: <design.tasks_total> tasks,
   files: <Files to change paths>` plus `host plan: <path>` when there is
   one. Then the shared `finish-step` block (returns
   `{"step": "plan", "status": ..., "summary": ..., "next": "implement"}`
   to `/specone:build`).

**Without subagents** (other tools, or `specone-plan`): the skill drafts
itself with the rules from `${CLAUDE_PLUGIN_ROOT}/agents/architect.md`
(portable copy: `references/architect.md`, shipped by `make skills` because
the skill names the path), reading only the files of step 3.

Rejected: a CLI `specone plan` that writes `design.md` (no AC; the plan is
prose); the skill computing the AC coverage itself before the first move
(the guard does it and lists the missing IDs); `--force` on `plan_missing`
(would skip the only plan gate); asking for plan approval under `balanced`
(AC06); repeating the host plan in `design.md` (D0031); a package registry
check for new dependencies (Phase 2 gate).

## Architecture

- **Components:** `plugin/skills/plan/SKILL.md` (AC01 to AC06),
  `plugin/agents/architect.md` (AC02, AC03, AC05), template
  `plugin/templates/design.md` (unchanged, AC02), portable copy
  `plugin/cli/src/specone/templates/skills/specone-plan/` (generated).
- **Flow:** `--version` → `context` → (quick or wrong state: message,
  return) → host plan Glob (one confirm) → architect → (new dependency:
  ask, `metrics add --question`, record) → write → `state set planned` or
  revision coverage check → report → `finish-step`.
- **Interfaces (front matter, from the official docs):**
  ```yaml
  # plugin/skills/plan/SKILL.md
  name: plan
  description: <internal step, under 1,024 chars>
  user-invocable: false
  license: MIT
  metadata: {spec: SKILL-PLAN}
  # plugin/agents/architect.md
  name: architect                 # specone:architect in Claude Code
  description: <one paragraph>
  tools: Read, Grep, Glob, WebFetch   # read-only; WebFetch for one version's docs
  model: inherit
  maxTurns: 60                    # P15-15
  ```
- **CLI calls (all `--json`, existing schemas):**
  ```text
  specone --version
  specone context <ID>                          # specone.context/1
  specone metrics add <ID> --question "<text>"  # specone.metrics/1
  specone state set <ID> planned --by specone --note "plan written"   # specone.move/1
  specone next <ID>                             # specone.next/1 (wrong state, done/cancelled)
  ```
- **Architect envelope (D0027):** `{status, summary, design,
  new_dependencies[{ecosystem, package, reason, alternatives}], questions}`;
  `blocked` adds `reason`, `question`; `handoff` adds `done`, `next`,
  `notes` and a partial `design`.
- **Errors and limits:** Python missing → shared `python-check` message,
  nothing written. Invalid JSON from the architect → one fresh retry, then
  the inline pass. `plan_missing` after 3 tries → ask the user. `handoff`
  → `specone handoff <ID> --note`, fresh architect from `context` and the
  handoff file.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/plan/SKILL.md` | Finish the draft: state routing table, host plan order and one confirm, `stack-deps.md` path to the agent, dependency question and row format, metrics per question, revision coverage rule, no `--force`, report line, inline fallback names `${CLAUDE_PLUGIN_ROOT}/agents/architect.md`; remove DRAFT note | SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06 |
| `plugin/agents/architect.md` | `maxTurns: 60`; reads `stack-deps.md` rows; "how checked" values; Files to change rows name ACs; JSON-only return; remove DRAFT note | SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC05 |
| `plugin/cli/src/specone/templates/skills/specone-plan/**` | Regenerated with `make skills` only (adds `references/architect.md`) | SKILL-PLAN-AC02 |
| `plugin/cli/tests/test_skill_plan.py` | New: deterministic checks (Test plan) | SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06 |
| `evals/plan/01-10*.toml` | Remove DRAFT notes; fix counts for the 2-AC seed (03, 10: each AC ID at least once, not `count_min = 5`); 04 adds a `file_contains` on the kept task line (its `similar_to_setup` is skipped by the runner); 06 uses the new seed; 08 uses the new pattern seed and `src/routes/` | SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06 |
| `evals/plan/11-plan-inline.toml` | New: `subagents = false`; same checks as 03, no `Agent` call | SKILL-PLAN-AC02, SKILL-PLAN-AC06 |
| `evals/plan/12-wrong-state-implementing.toml` | New: spec in `implementing`; nothing written, `/specone:build EXPORT-CSV` named | SKILL-PLAN-AC01 |
| `evals/seeds/export-csv-host-plan/` | New: Spec Kit layout `specs/001-export-csv/plan.md` and `tasks.md` with `T001` to `T008` | SKILL-PLAN-AC02, SKILL-PLAN-AC06 |
| `evals/seeds/export-csv-needs-lib/` | New: `EXPORT-CSV` whose AC asks for `.xlsx` output, no "No new dependency" line | SKILL-PLAN-AC04 |
| `evals/seeds/stack-unknown-version/` | New: `package.json` that adds `express` with no lockfile entry, so `stack-deps.md` shows no resolved version (a seeded `stack.md` would be overwritten by setup `stack detect --write`) | SKILL-PLAN-AC03 |
| `evals/seeds/export-csv-pattern/` | New: `.specone/knowledge/apps/proj/architecture.md` (route file per feature in `src/routes/`, logic in `src/<feature>/`) plus `src/routes/todos.js` and `src/todos/list.js`; init keeps it (create-only) | SKILL-PLAN-AC05 |
| `evals/README.md` | Seed table rows for the four seeds (shared file: one editor at a time) | SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Skill front matter (`user-invocable`, `metadata`), `${CLAUDE_PLUGIN_ROOT}` | current docs | code.claude.com/docs/en/skills via `docs/research/plugin-formats.md` 1d and 5, read 2026-12-01 |
| Plugin agent front matter (`tools`, `model`, `maxTurns`), scoped name `specone:architect`, `WebFetch` tool | current docs | code.claude.com/docs/en/sub-agents via `docs/research/plugin-formats.md` 1e and 5, read 2026-12-01 |
| `specone.context/1`, `specone.move/1`, `specone.metrics/1`, `specone.next/1`; `stack.md`/`stack-deps.md` layout | this repo | `docs/cli-json.md`; scratch run 2026-12-01 (intro) |
| `unittest`, `tomllib`, `re`, `tempfile`, `subprocess` (tests) | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Test plan (QA)

Deterministic checks live in `plugin/cli/tests/test_skill_plan.py`
(stdlib `unittest`, temp projects from `tests/support.py` and
`tests/flow_support.py`, helpers reused from `test_skill_spec.py` and
`test_plugin_files.py`; names start `test_SKILL_PLAN_ACnn_`). What a model
does is proved by the scenario evals in `evals/plan/` (D0022: 5 runs, pass
rate 0.8, `python3 evals/agent/runner.py evals/plan`).

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-PLAN-AC01 | `plugin/cli/tests/test_skill_plan.py` | `test_SKILL_PLAN_AC01_skill_routes_every_state` (every `specone.state.STATES` value has a route; `/specone:spec <ID>` and `/specone:build <ID>` as in AC01; quick-lane sentence) | unit |
| SKILL-PLAN-AC01 | same | `test_SKILL_PLAN_AC01_context_gives_lane_and_state` (temp project: quick and full specs) | integration |
| SKILL-PLAN-AC01 | same | `test_SKILL_PLAN_AC01_scenarios_are_well_formed`, `..._every_ac_has_a_scenario` (parse, `covers`, fixtures and seeds exist, no DRAFT) | unit |
| SKILL-PLAN-AC02 | same | `test_SKILL_PLAN_AC02_template_has_thin_sections` (six headings in order; portable `references/design.md` equal) | unit |
| SKILL-PLAN-AC02 | same | `test_SKILL_PLAN_AC02_guard_lists_missing_then_moves` (refusal names the missing AC; after the task is added, `planned`); `..._skill_never_forces` | integration |
| SKILL-PLAN-AC02 | same | `test_SKILL_PLAN_AC02_revision_rule_never_weaker_than_guard` (sample designs: the `covers` rule misses at least what the guard misses) | integration |
| SKILL-PLAN-AC02 | same | `test_SKILL_PLAN_AC02_host_plan_design_passes_guard` (Host plan path, `Host tasks T003 (covers: ...)` lines; `context --task 1.1` finds the files) | integration |
| SKILL-PLAN-AC02 | same | `test_SKILL_PLAN_AC02_agent_is_read_only_with_max_turns`, `..._inline_fallback_reference_shipped` | unit |
| SKILL-PLAN-AC03 | same | `test_SKILL_PLAN_AC03_stack_files_give_versions` (`stack.md` framework versions, `stack-deps.md` rows, context does not load `stack-deps.md`); `..._unknown_version_seed_has_no_resolved`; `..._agent_never_assumes_latest` | integration |
| SKILL-PLAN-AC04 | same | `test_SKILL_PLAN_AC04_skill_asks_at_any_autonomy_and_installs_nothing` (three options, row format, no install command outside a "never" line); `..._needs_lib_seed_not_in_stack` | unit, integration |
| SKILL-PLAN-AC05 | same | `test_SKILL_PLAN_AC05_agent_simplest_design_rules`; `..._pattern_seed_survives_init`; `..._eval_08_regex_on_sample_rows` (a `New` row without an AC fails) | unit, integration |
| SKILL-PLAN-AC06 | same | `test_SKILL_PLAN_AC06_balanced_moves_without_asking` (exact `state set` call, no approval question, report line names tasks, files and host plan); `..._task_count_from_context` | unit, integration |
| all | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 (shared blocks, `finish-step`; owned by PLUGIN-BASE) | unit |

Agent evals (`evals/plan/`):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-PLAN-AC01 | `01-quick-lane-skips`, `02-wrong-state`, `12-wrong-state-implementing` (new) | no `design.md`; quick-lane message; state and the right command |
| SKILL-PLAN-AC02 | `03-thin-design`, `04-revise-plan`, `10-host-plan`, `11-plan-inline` (new) | six sections, every AC under Tasks, `planned`; revision keeps the plan; host plan path and `T0nn` per AC; inline fallback |
| SKILL-PLAN-AC03 | `05-version-check`, `06-version-unknown` | version and "how checked" per API, never "latest"; unknown version asked or that version's docs read |
| SKILL-PLAN-AC04 | `07-new-dependency` | question asked, answer recorded, nothing installed |
| SKILL-PLAN-AC05 | `08-simplest-design` | `architecture.md` read, existing `src/routes/` pattern used, every new file names an AC, no speculative layers |
| SKILL-PLAN-AC06 | `09-plan-accepted`, `10-host-plan` | no question, `planned`, task and file counts; host plan named |

Edge and failure cases: quick lane (01), early state (02), late state
(12), revision (04), host plan (10), no subagents (11), version unknown
(06), new package (07), guard refusal (unit test), Python missing (shared
block, PLUGIN-BASE tests).

## Tasks

### Phase 1: Tests and evals first

- [x] 1.1 Write `test_skill_plan.py` AC01 tests (state routing, context lane and state); red on the draft (covers: SKILL-PLAN-AC01)
- [x] 1.2 AC02 tests: template sections, guard refusal then move, no `--force`, revision rule versus guard, host-plan design parsed by `context --task`, agent read-only with `maxTurns`, portable `references/architect.md` (covers: SKILL-PLAN-AC02)
- [x] 1.3 AC03 and AC04 tests: `stack.md`/`stack-deps.md` versions, unknown-version seed, never "latest"; dependency question at any autonomy, row format, nothing installed (covers: SKILL-PLAN-AC03, SKILL-PLAN-AC04)
- [x] 1.4 AC05 and AC06 tests: simplest-design rules, pattern seed survives init, eval 08 regex; balanced move without asking, report line, task count from context (covers: SKILL-PLAN-AC05, SKILL-PLAN-AC06)
- [x] 1.5 Scenario tests (well formed, every AC has one) and the four seeds, scenarios 11 and 12, fixes to 03, 04, 06, 08 and 10, README seed rows (covers: SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06)

### Phase 2: Agent and skill

- [x] 2.1 Re-read code.claude.com skills and sub-agents docs (CLAUDE.md rule 8); note changes in `docs/research/plugin-formats.md` (covers: SKILL-PLAN-AC02)
- [x] 2.2 Finish `plugin/agents/architect.md`: `maxTurns: 60`, `stack-deps.md`, how-checked values, AC per new row, envelope (covers: SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC05)
- [x] 2.3 Finish `plugin/skills/plan/SKILL.md` steps 1 to 3: routing, host plan, architect input (covers: SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC05)
- [x] 2.4 Steps 4 to 8: dependency question and record, version question, write, guard and revision rule, report and `finish-step` (covers: SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC06)
- [x] 2.5 `make skills`, `make check`, `claude plugin validate ./plugin --strict` (covers: SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06)

### Phase 3: Evals and docs

- [ ] 3.1 Run `evals/plan/` 01 to 12 by hand once (scratch copies, `claude -p --plugin-dir ./plugin`) and fix the skill text from what is seen; then 5 runs each with the agent runner, pass rate 0.8 (covers: SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06)
- [x] 3.2 `specone validate SKILL-PLAN --require-tests`; CHANGELOG and `docs/PROGRESS.md`; owner questions below to `docs/proposals/` only if still open (covers: SKILL-PLAN-AC01, SKILL-PLAN-AC02, SKILL-PLAN-AC03, SKILL-PLAN-AC04, SKILL-PLAN-AC05, SKILL-PLAN-AC06)

## Risks

- **Revision has no CLI guard run.** No move re-enters `planned`, so for a
  revision the skill checks `covers` against `trace` itself (rule 7 says
  the CLI should). Mitigation: the rule is stricter than the guard (unit
  test), and `/specone:build` hits the guard again at `planned →
  implementing`. Owner question 1.
- **Host plan found by name match.** Glob by folder or file name can miss
  a host plan in a custom folder (Superpowers allows "user preferences for
  plan location") or match the wrong one; the one confirm question catches
  the second, not the first. Adopted specs (ADOPT) avoid both. Owner
  question 2.
- **New-package test is a lookup by the model.** "Not in the stack" is a
  Grep of `stack-deps.md`; the full dependency gate is Phase 2.
- **Network off.** The architect's `WebFetch` fails without network; it
  must then return `blocked` with a version question, never guess (eval 06
  allows either path). Eval 06 sets `network = true`.
- **Seed and fixture fit.** `export-csv-spec` names `src/todos/`, which
  the `node-npm-next` fixture lacks; eval 08 adds the pattern seed, and
  eval 09 on `python-requirements-pinned` may raise a question about the
  missing folder (watch in task 3.1).
- **Shared files.** `evals/README.md`, `evals/seeds/` and the
  `export-csv-*` seeds are shared with other Step 1.6 specs (implement,
  build): one editor at a time (one builder per repo). The README says
  `export-csv-design` has 4 tasks with one over budget, but it has 2; that
  is SKILL-IMPLEMENT's seed to fix, not changed here.
- **Model drift.** The model may ask for plan approval, repeat the host
  plan, or use `--force`. Evals 09 and 10 and the unit test on the skill
  text guard each.

## Open questions for the owner

Decided 2026-12-01 (owner accepted the recommendations): question 1 is
raised as `docs/proposals/2026-12-01-step-1-6-followups.md` item 1;
question 2 is "later" (item 2), nothing built.

1. **Coverage check for a revised plan.** Recommended: a proposal for an
   additive `design.missing_acs` in `specone.context/1` (the plan guard's own
   function, CLI-CONTEXT), so the revision check is CLI code. Until then
   the skill compares `design.tasks[].covers` with `trace[].id`.
2. **Host plan discovery in the CLI.** Recommended: later, after ADOPT
   ships: a proposal for `host_plans` candidates in `specone.context/1`
   (adopted source first, then Spec Kit and Superpowers name matches).
   Until then the skill uses the Glob order in Approach step 2.

## Build notes

- 2026-12-01, test-first: `plugin/cli/tests/test_skill_plan.py` (32 tests)
  was red first (30 failures, 8 errors), then green. Built:
  `plugin/skills/plan/SKILL.md` and `plugin/agents/architect.md` final
  (DRAFT notes removed, `maxTurns: 60`), portable copy regenerated with
  `make skills` (ships `references/architect.md` and `references/design.md`),
  scenarios 01-10 fixed and 11-12 new, seeds `export-csv-host-plan`,
  `export-csv-needs-lib`, `stack-unknown-version` (adds `src/server.js`
  with Express routes so the plan actually uses `express`),
  `export-csv-pattern`, README seed rows.
- Official docs re-read 2026-12-01 (code.claude.com skills and
  sub-agents): no change to what the skill and agent use; note in
  `docs/research/plugin-formats.md` section 5a.
- `context` lists the knowledge files under `files` (and `knowledge`),
  not a separate field; `context --task` lists only files that exist, so
  a new file in Files to change appears there once it is written.
- The agent runner's `_count_ok` uses a default minimum of 1, so
  `count_max = 0` alone never passes; scenarios 05, 06, 08 set
  `count_min = 0` and 11 sets `min = 0` (proposal item 3).
- Open: task 3.1 (hand runs and 5-run pass rates) needs a live AI tool and
  paid model calls; not run in this pass.
