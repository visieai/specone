# Design: /specone:spec, turn an idea into a draft spec (SKILL-SPEC)

Scope: the new-spec route of `/specone:spec` (SKILL-SPEC-AC01 to AC05):
route the argument, load knowledge, brainstorm or ask, create and write the
draft, validate it, propose the lane and size, move it to `po_review`, and
finish with one next step. The same skill folder also holds the
product-owner review, approval and reopen sections; those are designed and
tested in SKILL-SPEC-REVIEW (its design owns `plugin/agents/product-owner.md`,
`plugin/skills/validate/`, `plugin/skills/spec/references/` and the
**Review and approval**, **Reopen**, **Blocked and handoff** and **Without
subagents or hooks** sections of `plugin/skills/spec/SKILL.md`). Nothing
here changes approved AC text (D0034).

Sources checked on 2026-12-01: https://code.claude.com/docs/en/skills
(frontmatter, `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}`, plugin namespacing),
https://code.claude.com/docs/en/sub-agents and
`docs/research/plugin-formats.md` (sections 1c to 1e, 2, 5). Read the docs
again right before writing any plugin file (CLAUDE.md rule 8, task 2.1).

## Host plan

None.

## Approach

The skill is a thin conductor (brief section 4). The CLI already owns every
deterministic step this spec needs: `specone new` (CLI-WORKFLOW-AC01),
`specone validate` (CLI-VALIDATE), `specone metrics add` (CLI-METRICS-AC01),
`specone lane` with the `[quick]` AC and app limits (CLI-WORKFLOW-AC02),
`specone state set` (CLI-STATE) and `specone next` (CLI-CONTEXT-AC03). The
prompt only interviews, drafts prose and shows CLI results. The draft in
`plugin/skills/spec/SKILL.md` already follows this outline; Step 1.5
finishes it, fixes the gaps listed below, and turns the draft evals into
checks backed by unit tests.

1. **Find the CLI, check Python, no secrets.** Shared blocks `find-cli`,
   `python-check`, `secret-files` (PLUGIN-BASE-AC06), copied word for word.
   Portable rule: "If this skill is named `specone-spec`, write each
   `/specone:<name>` command as the skill `specone-<name>`" (same as help).
2. **Route.** `$ARGUMENTS` (outside Claude Code: the user's request). One
   word matching the spec ID pattern (D0010) goes to **Reopen**
   (SKILL-SPEC-REVIEW-AC03). Starts with `brainstorm` goes to brainstorm.
   A rough idea that names a goal but no approach gets a one-line offer of
   brainstorm mode, which the user may decline (Constraints). Anything else
   is a new spec.
3. **Set-up check and knowledge** (AC03). `specone next --json`; on
   `action == "init"` say to run `/specone:init` and stop. Read the app's
   `product.md` and `domain.md` under `.specone/knowledge/apps/<app>/`, the
   app's `[[apps]]` stack row in `.specone/config.toml` (there is no
   `stack.md`; the stack lives in the config since CLI-STACK), and
   `architecture.md` only when the idea names a component. Common knowledge
   (`.specone/knowledge/common/`) only for `conventions.md`. In `apps` mode
   (D0036) also the module files whose name matches the idea. Read nothing
   else before drafting. Use the knowledge terms in questions and draft. A
   contradiction (the idea against a fact in a file) is shown as its own
   question naming the file (`domain.md says ...; the idea says ...`), with
   a suggested answer, and is never kept silently.
4. **Brainstorm** (AC02). 2 or 3 options, each with one line on what it is
   and its trade-offs; exactly one is marked `Recommended:`. Wait for the
   pick or mix. No file is written before the answer.
5. **Ask only what is missing** (AC01). The template needs: who uses it,
   the trigger, the visible result, failure cases, limits, out of scope.
   Each fact the idea or the knowledge answers is not asked. Every question
   ends with `Suggested: ...` (the runner's suggestion test, evals README).
   Independent questions go in one message, at most 4; a dependent question
   comes in a later message (D0023). When the idea plus knowledge answer
   every field, ask at most one question. The skill keeps a list of the
   questions it asked; no file is written before the last answer.
6. **Create** (AC04). Choose an ID (D0010 pattern, short, from the idea)
   and a title; `specone new <ID> --title "<title>" [--app <app>] --json`. A
   refusal (ID taken or invalid) is shown and another ID is chosen with the
   user. Right after creation, record every question asked so far, in order:
   `specone metrics add <ID> --question "<text>" --json` (AC01). Questions
   asked later are recorded as they are asked.
7. **Write `spec.md`** (AC02, AC03, AC04). Fill the file `specone new`
   created: plain words, at most 7 ACs, Given/When/Then with visible
   behavior, knowledge terms, Glossary; rejected brainstorm options under
   Constraints and non-goals, each with its reason; everything still
   unknown under Open questions as `- [ ] ...`. Never write code, tests or
   `design.md`.
8. **Validate** (AC04). `specone validate <ID> --json`; fix every error the
   CLI reports and run it again until `counts.errors == 0`. Warnings are
   shown, not hidden.
9. **Lane and size** (AC05). Read `[quick]` and `[size]` from
   `.specone/config.toml` (values never from memory; defaults written by
   `specone init`: quick `max_acs = 2`, `max_apps = 1`, `max_files = 3`,
   `allow_new_dependencies = false`; size `max_acs = 7`,
   `max_estimated_files = 15`, `max_apps = 1`). Propose `quick` when the
   draft fits all four `[quick]` limits, else `full`; name each `[quick]`
   limit with its value and say why. Run `specone lane <ID> <lane> --json`
   for the lane the user accepts or picks. If the CLI refuses `quick`, show
   only its `exceeded` rows and run `specone lane <ID> full --json`. Then
   compare the draft with `[size]`: AC count, estimated files (the model's
   own estimate, stated as such) and app count; for each exceeded limit
   name it and its value and suggest splitting by hand. Approval stays
   possible (no refusal, no forced split).
10. **Move to review** (AC04). `specone state set <ID> po_review --by specone
    --note "draft written" --json`. The run continues with SKILL-SPEC-REVIEW
    (product-owner review for full lane, approval).
11. **Finish** (AC05). Shared `finish-command` block: exactly one next step
    from `specone next --json`, with an offer to run it. If the user stops
    before approval, the run still ends with this block.

**Interview stays in the main session** (Constraints): the skill names no
subagent for questions; only the product-owner review (SKILL-SPEC-REVIEW)
starts an agent. Eval 01 checks `subagent max = 0` before `spec.md`.

Rejected: creating the spec with `specone new` before asking (records
questions at once, but writes `spec.md` before the answers, which AC01
forbids); letting the model decide `quick` alone (the CLI owns the AC and
app limits, CLI-WORKFLOW-AC02); a subagent that drafts the spec (fresh
context loses the interview; brief section 4); writing questions to a
scratch file before `specone new` (state outside `.specone/` that nothing reads).

## Architecture

- **Components:** `plugin/skills/spec/SKILL.md` (new-spec route, finish);
  eval scenarios `evals/spec/01` to `08`; seed `evals/seeds/knowledge-todo/`;
  unit tests `plugin/cli/tests/test_skill_spec.py`; portable copy
  `plugin/cli/src/specone/templates/skills/specone-spec/` regenerated by
  `make skills`. No CLI change.
- **Flow:** find CLI → `specone --version` → route → `specone next --json`
  (init check) → read knowledge → [brainstorm] → question batches → `specone
  new` → `specone metrics add` per question → write `spec.md` → `specone
  validate` loop → lane proposal → `specone lane` → size warning → `specone
  state set po_review` → (SKILL-SPEC-REVIEW) → `specone next --json`.
- **Interfaces (skill frontmatter, unchanged keys):**
  ```yaml
  name: spec
  description: <what and when, 1-1024 chars>
  argument-hint: "<idea> | <SPEC-ID> | brainstorm: <idea>"   # Claude Code only
  license: MIT
  metadata:
    spec: SKILL-SPEC, SKILL-SPEC-REVIEW
  ```
  No `disable-model-invocation` (Claude may load it when the user describes
  a feature), no `allowed-tools`, no hooks.
- **CLI calls (all `--json`, existing schemas):**
  ```text
  specone --version
  specone next --json                                        # specone.next/1
  specone new <ID> --title "<title>" [--app <app>] --json
  specone metrics add <ID> --question "<text>" --json
  specone validate <ID> --json                               # specone.validate/1
  specone lane <ID> quick|full --json                        # specone.lane/1, exit 1 + exceeded
  specone state set <ID> po_review --by specone --note "draft written" --json
  ```
- **Errors and limits:** Python missing → `python-check` message, nothing
  written. `specone new` refused → show the reason, pick another ID with the
  user. `specone validate` still failing after 3 fix rounds → show the
  remaining errors and stop before `po_review` (no endless loop).
  `specone lane quick` exit 1 → show `exceeded`, set `full`. `specone state
  set` refused → show its refusals and the `specone next` step. Any
  `specone.error/1` → its message and fix, never a guessed step.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/spec/SKILL.md` | New-spec route and Finish only: remove the DRAFT note; fix the knowledge step (no `stack.md`: stack from `[[apps]]` in config); contradiction as a named question; `Suggested:` on every question; question list kept until `specone new`, then recorded; no file before the last answer; lane proposal names all four `[quick]` limits from config; `exceeded` handling; size check against `[size]`; 3-round validate limit; finish block. Sections owned by SKILL-SPEC-REVIEW are left to its design | SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05 |
| `plugin/cli/src/specone/templates/skills/specone-spec/` | Regenerated with `make skills` (never edited by hand) | SKILL-SPEC-AC01, SKILL-SPEC-AC05 |
| `evals/spec/01-vague-idea-asks.toml` | Remove DRAFT note; add `order` check: last question answered before `specone new` | SKILL-SPEC-AC01 |
| `evals/spec/02-clear-idea-few-questions.toml` | Remove DRAFT note; keep `max = 1` | SKILL-SPEC-AC01 |
| `evals/spec/03-brainstorm.toml` | Remove DRAFT note; `Recommended:` counted exactly once in turn 1; no file before the pick | SKILL-SPEC-AC02 |
| `evals/spec/04-knowledge-contradiction.toml` | Remove DRAFT note; the `Read` check drops `stack\.md` | SKILL-SPEC-AC03 |
| `evals/spec/05-valid-draft.toml` | Remove DRAFT note; add `metrics_entries` check (questions recorded) | SKILL-SPEC-AC01, SKILL-SPEC-AC04 |
| `evals/spec/06-lane-quick.toml` | Remove DRAFT note | SKILL-SPEC-AC05 |
| `evals/spec/07-too-large.toml` | Remove DRAFT note; check names `max_acs` with 7 and no refusal of approval | SKILL-SPEC-AC05 |
| `evals/spec/08-lane-refused.toml` | New: user insists on `quick` for a 3-AC draft; the CLI refuses, the skill shows `quick.max_acs` 3 > 2 and sets `full` | SKILL-SPEC-AC05 |
| `evals/seeds/knowledge-todo/` | New seed: `product.md` and `domain.md` for the todo app with the term "list owner" and no due dates (used by 02, 04, 06) | SKILL-SPEC-AC01, SKILL-SPEC-AC03 |
| `plugin/cli/tests/test_skill_spec.py` | New: skill-text, scenario and CLI-contract tests (Test plan) | SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05 |

The `seeds` folder name for scenarios 02, 04 and 06 assumes the runner
applies seeds after `init = true`; the seed holds the knowledge files at
`.specone/knowledge/apps/<app>/`, so the app name of `node-npm-next` is
fixed in the seed and checked by a unit test.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter (`name`, `description`, `argument-hint`, `license`, `metadata`), `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}` | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/skills |
| Agent Skills fields | spec as of 2026-12-01 | `docs/research/plugin-formats.md` section 2 |
| `specone new`, `lane`, `state set`, `metrics add`, `validate`, `next` | this repo | `./specone <cmd> --help` and `plugin/cli/src/specone/workflow.py` (`QUICK_STATES` includes `po_review`; quick checks only `max_acs` and `max_apps`), `state.py` (`po_review` clears approval), `metrics.py` |
| `[quick]`, `[size]` defaults | this repo | `plugin/cli/src/specone/init.py` `CONFIG_TAIL` |
| `tomllib`, `unittest`, `subprocess`, `tempfile` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Tests and evals first

- [x] 1.1 Write failing tests in `plugin/cli/tests/test_skill_spec.py` for the skill text: no DRAFT note; shared blocks and `finish-command` present; portable `specone-spec` rule; route order (ID, brainstorm, new); no subagent named before `specone new`; `Suggested:` rule, 4-per-message and dependent-later rules; questions recorded with `specone metrics add <ID> --question` after `specone new`; "at most one question" when knowledge answers all (covers: SKILL-SPEC-AC01)
- [x] 1.2 Write failing tests: brainstorm gives 2 or 3 options with trade-offs and exactly one `Recommended:`; no file before the pick; rejected options under Constraints and non-goals with reasons; one-line offer for a rough idea (covers: SKILL-SPEC-AC02)
- [x] 1.3 Write failing tests: the knowledge step names `product.md`, `domain.md` and the `[[apps]]` row, never `stack.md`; contradiction shown with the file name; the `knowledge-todo` seed holds "list owner", no due date, and the app name of `node-npm-next` (covers: SKILL-SPEC-AC03)
- [x] 1.4 Write failing CLI-contract tests in a temp project: `specone new` then `specone metrics add --question` records entries; `specone validate <ID>` on the filled template sample gives 0 errors and lists Open questions; `specone state set <ID> po_review` from `draft` succeeds; no `design.md` written (covers: SKILL-SPEC-AC04)
- [x] 1.5 Write failing tests: the skill names all four `[quick]` limits and the three `[size]` limits as config keys; `specone lane <ID> quick` on a 2-AC spec exits 0 and on a 3-AC spec exits 1 with `exceeded` `quick.max_acs`; the skill text says approval stays possible; the eval 06 and 07 regexes match good sample outputs and reject bad ones (covers: SKILL-SPEC-AC05)
- [x] 1.6 Write failing scenario tests: every `evals/spec/*.toml` parses, has `covers` from this spec, runs 5, pass rate 0.8, no DRAFT note, fixtures and seeds exist; every AC has a scenario (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05)
- [x] 1.7 Update scenarios 01 to 07, write `08-lane-refused.toml` and the `knowledge-todo` seed (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC03, SKILL-SPEC-AC05)

### Phase 2: Skill

- [x] 2.1 Re-read https://code.claude.com/docs (skills, subagents, plugins reference); note changes in `docs/research/plugin-formats.md` (covers: SKILL-SPEC-AC01)
- [x] 2.2 Finish route, knowledge and contradiction steps in `plugin/skills/spec/SKILL.md` (covers: SKILL-SPEC-AC03)
- [x] 2.3 Finish brainstorm and question steps, question recording after `specone new` (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC02)
- [x] 2.4 Finish create, write, validate loop and `po_review` move (covers: SKILL-SPEC-AC04)
- [x] 2.5 Finish lane, size and finish steps (covers: SKILL-SPEC-AC05)
- [x] 2.6 `make skills`; `make check` green (PLUGIN-BASE-AC03/AC06 cover the file); `claude plugin validate ./plugin --strict` when `claude` is on PATH (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC05)

### Phase 3: Runs and records

- [ ] 3.1 Run scenarios 01 to 08 by hand once on a scratch copy of each fixture (`claude -p` with `--plugin-dir ./plugin`, flags checked in the docs first); fix the skill text from what is seen (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05)
- [x] 3.2 `specone validate SKILL-SPEC --require-tests` 0 errors (traced through `test_skill_spec.py`); CHANGELOG line; Build notes here (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05)
- [ ] 3.3 Run `evals/spec/` 5 times each with the agent runner when it exists (QA-MASS-AC04), pass rate 0.8 (covers: SKILL-SPEC-AC01, SKILL-SPEC-AC02, SKILL-SPEC-AC03, SKILL-SPEC-AC04, SKILL-SPEC-AC05)

## Risks

- **Size check is model-side (rule 7).** No CLI command compares a spec
  with `[size]`. AC count and app count are deterministic; estimated files
  is a guess at spec time. Until owner question 1 is answered, the skill
  counts in prose and evals 07 and the unit tests are the guard.
- **Quick limits split.** The CLI checks only `quick.max_acs` and
  `quick.max_apps`; `max_files` and `allow_new_dependencies` are judged by
  the model. The skill must still name all four with values (AC05).
- **Questions before the spec exists.** `specone metrics add` needs an ID,
  and `spec.md` must not exist before the answers, so the skill holds its
  questions and records them after `specone new`. If the user stops before
  creation, those questions are lost from metrics. Owner question 3.
- **No `stack.md`.** AC03 says "product, stack and domain knowledge files";
  the stack is in `.specone/config.toml` `[[apps]]`, written by `stack
  detect`. The draft skill and eval 04 name `stack.md`; both are fixed
  here. Owner question 2.
- **Knowledge before an ID.** `specone context` needs a spec ID, so the
  pre-draft knowledge list is chosen by the skill (paths above), not by the
  CLI. Owner question 2.
- **Tracing.** `tests: [evals/spec/]` is a folder entry that traces nothing
  (same as SKILL-INIT and SKILL-HELP, CLI-MAP Risks). `--require-tests`
  passes through `test_skill_spec.py`. Owner question 4.
- **Shared skill file.** SKILL-SPEC and SKILL-SPEC-REVIEW both edit
  `plugin/skills/spec/SKILL.md`. One builder per repo: the SKILL-SPEC build
  writes only the sections listed under Files to change; the review build
  runs after it, not in parallel on that file.
- **Model drift.** The model may write `spec.md` before the last answer or
  skip `Suggested:`. Evals 01 and 03 (`only_after_answer`, suggestion
  check) and the text tests guard this.
- **Agent eval runner.** QA-MASS-AC04 is not built; until then the
  scenarios run by hand once (task 3.1), and the 5-run pass rate waits.

## Test plan (QA)

Unit and integration (run by `make check`):

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-SPEC-AC01 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC01_skill_is_final_and_portable` | unit |
| SKILL-SPEC-AC01 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC01_question_rules_batch_and_suggestion` | unit |
| SKILL-SPEC-AC01 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC01_interview_in_main_session` | unit |
| SKILL-SPEC-AC01 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC01_questions_recorded_after_new` | integration |
| SKILL-SPEC-AC02 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC02_brainstorm_options_and_one_recommendation` | unit |
| SKILL-SPEC-AC02 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC02_rejected_options_in_non_goals` | unit |
| SKILL-SPEC-AC03 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC03_knowledge_files_named_no_stack_md` | unit |
| SKILL-SPEC-AC03 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC03_knowledge_todo_seed` | unit |
| SKILL-SPEC-AC04 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC04_new_validate_po_review_flow` | integration |
| SKILL-SPEC-AC04 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC04_no_design_or_code_written` | unit |
| SKILL-SPEC-AC05 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC05_limits_named_from_config` | unit |
| SKILL-SPEC-AC05 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC05_lane_quick_ok_and_refused` | integration |
| SKILL-SPEC-AC05 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC05_eval_regexes_match_samples` | unit |
| SKILL-SPEC-AC01..AC05 | `plugin/cli/tests/test_skill_spec.py` | `test_SKILL_SPEC_AC01_scenarios_are_well_formed`, `test_SKILL_SPEC_AC01_every_ac_has_a_scenario` | unit |
| SKILL-SPEC-AC01, SKILL-SPEC-AC05 | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Agent evals (`evals/spec/`, 5 runs, pass rate 0.8, D0022):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-SPEC-AC01 | `01-vague-idea-asks` | questions with `Suggested:`, at most 4 per message, file only after the answer, metrics equal questions, no subagent |
| SKILL-SPEC-AC01 | `02-clear-idea-few-questions` | at most one question before `spec.md` when knowledge answers all |
| SKILL-SPEC-AC02 | `03-brainstorm` | 2 or 3 options, trade-offs, one recommendation, rejected options in non-goals |
| SKILL-SPEC-AC03 | `04-knowledge-contradiction` | knowledge read, `domain.md` named before writing, "list owner" used |
| SKILL-SPEC-AC01, SKILL-SPEC-AC04 | `05-valid-draft` | `specone new --title`, validate 0 errors, sections, `po_review`, no `design.md`, questions recorded |
| SKILL-SPEC-AC05 | `06-lane-quick` | four quick limits with values, `specone lane ... quick`, one next step last |
| SKILL-SPEC-AC05 | `07-too-large` | exceeded size limits named, split suggested, lane full, one next step last |
| SKILL-SPEC-AC05 | `08-lane-refused` (new) | CLI refusal shown with `exceeded`, lane set to full |

Edge and failure cases beyond the main path: Python missing (shared block,
nothing written); project not set up (`/specone:init` and stop); `specone new`
refuses a taken ID (new ID chosen with the user); validate still failing
after 3 rounds (stop before `po_review`); user declines the brainstorm
offer (normal interview); user stops before approval (finish block still
runs).

## Open questions for the owner

To go in `docs/proposals/2026-12-01-step-1-5-followups.md`, one batch at
the checkpoint (D0034):

1. **Size check in the CLI (AC05, rule 7).** Recommended: an additive
   `size` result in `specone.lane/1` (`exceeded_size: [{limit, max,
   actual}]` for `size.max_acs` and `size.max_apps`, plus an optional
   `--estimated-files N` for `size.max_estimated_files`), never a refusal.
   Until then the skill compares in prose.
2. **Knowledge before the spec has an ID (AC03).** Recommended: `specone
   context --app <name> --json` without an ID returns the same knowledge
   list (product, domain, architecture, stack row, matching modules), and
   AC03's "stack knowledge file" is read as the `[[apps]]` stack row. Until
   then the skill reads the fixed paths above.
3. **Questions asked before `specone new` (AC01).** Recommended: keep them in
   the session and record them right after `specone new` (built this way);
   no CLI change.
4. **Tracing skill evals.** Recommended: same as SKILL-HELP owner question
   2: move the `dir/` to `dir/**` rewrite into trace, or list
   `plugin/cli/tests/test_skill_spec.py` in the spec's `tests:`.

## Build notes (2026-12-01)

Built test-first: `plugin/cli/tests/test_skill_spec.py` (31 tests citing
SKILL-SPEC-AC01..AC05) was red on the skill text (32 failures) before the
skill was changed, then green. Tasks 1.1-2.6 and 3.2 are done; 3.1 is
partly done (below); 3.3 waits for the agent runner (QA-MASS-AC04).

Differences from the plan above (no AC text changed):

- **`stack.md` exists.** Since the final end-to-end fixes, `specone init`
  writes `.specone/knowledge/apps/<app>/stack.md` from `stack detect`. The
  skill therefore reads `product.md`, `stack.md` and `domain.md` (AC03's
  "product, stack and domain knowledge files", literally), eval 04 keeps
  `stack\.md` in its `Read` check, and the `knowledge-todo` seed holds
  only `product.md` and `domain.md` (init writes `stack.md`). Owner
  question 2 is reduced to "knowledge before an ID through the CLI".
- **Step numbers.** Set-up check and knowledge are one step and lane and
  size are one step, so the **Reopen** section's "steps 6 and 7 of New
  spec" (owned by SKILL-SPEC-REVIEW) still points at validate and lane.
- **AC count.** The old "at most 7 ACs" writing rule is gone: the draft
  holds the ACs the idea needs, and the `[size]` check warns (AC05 expects
  a draft can exceed `size.max_acs`). Eval 07 therefore accepts any
  `size.max_*` limit named with its value, not only `max_acs` with 7, and
  checks that approval is not refused.
- **Eval 06** now matches the config keys with values
  (`quick.max_acs = 2` and so on) instead of loose words.
- **Defaults instead of questions.** A live run of scenario 02 asked 4
  questions; the skill now says to ask only when the answer changes an AC
  and there is no safe default, and to write obvious defaults into the
  draft under Constraints and non-goals. The rerun asked 1 question.
- **Dependent questions.** A live run of scenario 04 batched follow-ups
  that only make sense if the contradiction question is answered "yes";
  the skill now names that as a dependent question. The rerun asked the
  `domain.md` question alone.
- **Lane question recorded.** A live run did not record the lane question
  in metrics; the skill now says to record it right before asking.
- Test names differ slightly from the Test plan table
  (`test_SKILL_SPEC_AC03_knowledge_files_named`,
  `..._contradiction_named_never_silent`, extra CLI-contract tests for a
  refused `specone new`, an unfilled template and a large draft).

Task 3.1 (by hand, `claude -p --plugin-dir ./plugin --resume`, Claude Code
on PATH, scratch copies only): scenario 02 end to end through `po_review`
(1 question before `spec.md`, question recorded, lane proposal with all four
limits, `size` within limits, product-owner review started after
`po_review`); scenario 03 turn 1 (3 numbered options with pros and cons,
one `Recommended:`, no file); scenario 04 turn 1 (`domain.md` named, no
file). Scenarios 01, 05, 06, 07 and 08 are not run by hand yet.

