# Design: Implement step: failing tests first, then code until they pass (SKILL-IMPLEMENT)

Scope: the internal implement step `plugin/skills/implement/SKILL.md` and
its two agents, `plugin/agents/test-writer.md` and
`plugin/agents/implementer.md` (SKILL-IMPLEMENT-AC01 to AC07), the eval
scenarios in `evals/implement/` and the seeds they need. `/specone:build`
(SKILL-BUILD) calls this step; review and verify (SKILL-REVIEW-AC04,
SKILL-VERIFY-AC03) send fixes back to it. Nothing here changes approved AC
text or an accepted decision (D0034); new questions are at the end and go
to a proposal at the Step 1.6 checkpoint.

Owner-accepted items built here (accepted 2026-12-01, list
`accepted-for-1-6.md`):

- **P15-15** (`docs/proposals/2026-12-01-step-1-5-followups.md` item 15):
  `maxTurns: 60` in `test-writer.md` and `implementer.md`.
- **P14-20 skill part** (`docs/proposals/2026-12-01-step-1-4-review-followups.md`
  item 20): every move out of `blocked` passes `--note "<the user's
  answer>"` (the CLI exits 2 without it).
- **P14-15 skill part** (same file, item 15): the green run uses the same
  command as the red run, or the app's configured `test`. The skill never
  passes a `--cmd` on green that differs from red.
- Items decided as "keep/later" that touch this step (P15-2 context without
  an ID; the red-for-the-wrong-reason detection in the CLI, CLI-WORKFLOW
  Constraints) are recorded here and not built.

Sources checked on 2026-12-01: `docs/research/plugin-formats.md` sections
1e and 5a (re-read of https://code.claude.com/docs/en/sub-agents and
https://code.claude.com/docs/en/skills on 2026-12-01: agent frontmatter
`name`, `description`, `tools`, `model`, `maxTurns`; plugin agents are
named `specone:<agent>` and ignore `hooks`, `mcpServers`, `permissionMode`;
`AskUserQuestion` is removed from every subagent, so only the skill asks;
a subagent starts with a fresh context but loads `CLAUDE.md`; leaving
`Agent` out of `tools` stops nesting), and `docs/research/alongside.md`
(proof layer: with a host plan, specone's job is the evidence). Read the
docs again right before writing a plugin file (CLAUDE.md rule 8, task
2.1).

CLI behaviour this design relies on, checked on a scratch copy of fixture
`node-npm-next` plus seed `todo-important-spec` (session scratchpad,
2026-12-01):

- `specone init` detects `test = "npm test"` when `package.json` has a
  `scripts.test`; without one there is no `test` line, and `specone stack
  detect --app proj --test-command "node --test src/todos/"` writes it.
- `node --test src/todos/` (Node 26) runs `*.test.js` there. A test that
  loads a missing module inside `try` and calls `assert.fail` records a red
  run with `ERR_ASSERTION` in `output_tail`.
- `testrun --phase green --cmd "true"` passes, but the move
  `implementing -> reviewing` is then refused with `red_green_missing`
  ("the green run must use the same command as the red run or the app's
  configured test command"); a green run with the configured command
  passes the guard (P14-15, built).
- `state set <ID> reviewing` from `blocked` without `--note` exits 2:
  "leaving blocked needs --note with the answer to the question" (P14-20,
  built).
- `specone handoff <ID> --note ...` writes `.specone/state/<ID>.handoff.md` and
  lists `changed_files`; `specone context <ID> --task <n>` exits 1
  ("no task <n> in design.md") for an unknown task and otherwise gives
  `task.files`, `estimated_tokens`, `max_context_tokens`, `over_budget`.
- The CLI already parses the `Files to change` table (`workflow.Design.files`,
  path and AC IDs per row) but `specone.context/1` does not output it (owner
  question 2).

## Host plan

None.

## Approach

The skill is a conductor. Every check code can make is already in the CLI
(`state`, `trace`, `testrun`, `context --task`, `handoff`, `next`, and the
guards behind `state set`); the skill runs the steps in order, judges what
the CLI leaves to judgement (why a red run failed), asks the user, and
drives the agents (brief section 4). No CLI change is needed for the ACs.

1. **Start** (AC01). Shared blocks `find-cli`, `python-check`,
   `secret-files` (PLUGIN-BASE-AC06, copied word for word). `specone context
   <ID> --json` gives lane, state, `app.test`, design tasks and the last run.
   - Wrong state (not `planned` full lane, not `approved` quick lane, not
     `implementing`): write nothing, show the state and `specone next --json`.
   - No test command (`app.test` null): ask once for the command, suggest
     one that needs no new dependency (as `/specone:init` does), and write it
     with `specone stack detect --app <app> --test-command "<cmd>" --json`
     (CLI-STACK-AC07). The red and green runs then both use the configured
     command and never `--cmd` (P14-15).
2. **Branch** (AC01). `git rev-parse --is-inside-work-tree`,
   `git branch --show-current`, `git status --porcelain`.
   - Not a git repository: write nothing, say so, ask what to do.
   - Already on `specone/<id-lower>`: continue (resume).
   - Else, if `git status --porcelain` lists any path: write nothing, list
     the paths and ask. When every listed path is specone's own for this spec
     (`specs/features/<id-lower>/**`, which holds `state.json` and
     `metrics.json` (D0045); typically the `design.md` the plan step just
     wrote), the suggested answer is "carry them to the new branch and
     commit them there"; otherwise "stop, I will commit or stash first".
     This keeps AC01 literal (owner question 1 asks whether the first case
     may go without a question).
   - Then `git switch -c specone/<id-lower>` (or `git switch` when the branch
     exists). Never commit on the base branch; before every commit the skill
     checks `git branch --show-current` again. Never `git push`, in the
     skill or either agent.
3. **Enter the state** (AC01). If not yet `implementing`: `specone state set
   <ID> implementing --by specone --note "start" --json`. A refusal (the
   plan guard for a full-lane spec) is shown reason by reason; stop.
4. **Route** by lane and host plan:
   - Full lane, no host plan: steps 5 to 9 with fresh agents (AC02 to
     AC05, AC07).
   - Full lane with a host plan (`design.md` Host plan names a path, the
     SKILL-PLAN-AC02 format): the host's tasks run as the host plans them,
     in the main session (for example Spec Kit `/speckit.implement` or
     Superpowers `executing-plans`). specone still requires tests for every
     AC before code (step 5 check), a valid red run before the first
     non-test change (step 6) and the green run (step 8); separate agents
     and one agent per task (AC07) do not apply (spec Constraints, D0031
     item 3). Task lines in `design.md` are still checked off.
   - Quick lane: "Quick lane" below (AC06).
5. **Tests** (AC02, AC07). Test tasks are the unchecked task lines that
   start with "Write failing tests" (the SKILL-PLAN template wording;
   cross-spec dependency below); they go to a fresh `test-writer`, code
   tasks to a fresh `implementer`. Per task:
   - `specone context <ID> --task <n> --json`. When `over_budget` is true,
     split the task in `design.md` into smaller tasks with new numbers
     (`1.2` becomes `1.2.1`, `1.2.2`; each keeps a `(covers: ...)` list so
     the plan guard still passes) and run `context --task` again for each.
   - The agent gets only: spec ID, task number, the `[agents]
     max_tool_calls` value (default 60) and, if one exists, the path
     `.specone/state/<ID>.handoff.md`. It reads `specone context <ID> --task
     <n> --json` itself. It returns the D0027 envelope, summary at most 300
     words; the skill keeps only the envelope.
   - After the test tasks: `specone trace <ID> --json` must show every AC
     with at least one test (missing ACs go back to a fresh test-writer),
     and `git diff --name-only` plus `git ls-files --others
     --exclude-standard` must list only test files. A test file is one
     that matches CLI-TRACE's default patterns (`trace.DEFAULT_TEST_GLOBS`)
     or the spec's `tests` globs; the skill lists the same patterns and a
     unit test keeps the two equal. A non-test change is undone (the agent
     made it, never the user: only paths not in the step's starting
     `git status`) and the user is asked.
   - Commit the tests on the feature branch with trailers
     `Spec: <ID>` and `Task: <n>`.
6. **Red run** (AC03). Before the first code task, if no valid red run
   has been recorded since the spec last entered `implementing` (from
   `specone state get <ID> --json` `runs` and `history`), run `specone testrun
   <ID> --phase red --json`.
   - The skill reads `run.output_tail`. A collection, import or syntax
     error instead of assertion failures (signatures listed in the skill,
     for example `SyntaxError`, `ModuleNotFoundError`, `ImportError`,
     `ERROR collecting`, `Cannot find module`, `ERR_MODULE_NOT_FOUND`,
     `Test suite failed to run`) does not count: a fresh test-writer gets
     the output tail and fixes the tests, then red runs again. At most 3
     red attempts in total; then stop in `implementing`, show the last
     output tail and ask. The CLI does not detect this (CLI-WORKFLOW
     Constraints, kept "later" by the owner); the judgement stays in the
     skill.
   - A missing module or function under test is not an import error when
     the test-writer loads it inside the test and turns the failure into an
     assertion (`assert.fail("src/todos/important.js missing")`,
     `self.fail(...)`); the agent text says so, and the draft line that let
     a missing-name import error count is removed (owner question 3).
   - A new test that passes on red: report "behavior may already exist"
     with the test name and AC, and ask (keep the test and skip that
     code, change the test, or stop). Never weaken the test.
   - Check off the test tasks (`- [ ]` to `- [x]`) after a valid red run.
7. **Code** (AC04, AC07). One fresh `implementer` per code task, as in
   step 5. After each agent, list changed paths (as in step 5):
   - a test file changed: undo that change, show it and ask;
   - a non-test file outside `Files to change` (the scope lock): undo it
     and ask whether the plan should change. Only on a yes the skill adds
     the row to `Files to change` (with its AC) and continues; it never
     widens the scope itself. A test file of a listed file is allowed only
     for the test-writer, never the implementer.
   - `{"status": "blocked", ...}` from any agent: show `reason` and
     `question`, ask, resume with a fresh agent plus the answer. If the user
     cannot answer now: `specone state set <ID> blocked --question "<text>"
     --json`, stop. On the next run (`/specone:build` asks the recorded
     question), the skill leaves `blocked` with `specone state set <ID>
     implementing --by specone --note "<answer>" --json` (P14-20).
   - `{"status": "handoff", ...}` (the agent reached `max_tool_calls`), or
     an agent that ends without a valid envelope (it hit `maxTurns`): run
     `specone handoff <ID> --note "<notes or 'agent stopped at its turn
     limit'>" --json`, then a fresh agent for the same task.
   - Commit each finished code task with `Spec:` and `Task:` trailers.
8. **Green run** (AC05). After the last code task: `specone testrun <ID>
   --phase green --json`, with no `--cmd` (or exactly the red run's
   `--cmd` when the user gave one; P14-15).
   - Fail: a fresh implementer gets the output tail; then green again.
     After 3 failed green runs, stop in `implementing`, show the failing
     output tail and ask. Never force.
   - Pass: check off the finished code tasks in `design.md`, commit with
     `Spec: <ID>` and `Task: <last task>` trailers.
9. **Move on** (AC05). `specone state set <ID> reviewing` (full lane) or
   `verifying` (quick lane) `--by specone --note "green" --json`. A refusal
   is shown reason by reason; stop. Then the finish block.

**Quick lane** (AC06). No `design.md` (D0017). One agent, or the main
session, writes the tests first, then the red run is recorded (step 6
rules, including 3 attempts), then the code, then green (step 8 rules).
`specone trace` must show every AC tested before red. The skill checks the
D0017 limits it owns (CLI-WORKFLOW Constraints): more than `[quick]
max_files` changed files or a new dependency returns `outgrown` to
`/specone:build`, which switches with `specone lane <ID> full`. No scope lock
(there is no Files to change list) and no per-task agents.

**Fix mode** (sent back by SKILL-REVIEW-AC04 or SKILL-VERIFY-AC03): a
behavior fix gets a failing test, red, fix, green as above; a fix with no
behavior change runs green, then leaves with `specone state set <ID> <next>
--by specone --force --note "<review|verify> fix <name>, no behavior change"
--json`. The note texts are fixed by those ACs; this skill only runs them.

**Without subagents** (other tools, or subagents off): the main session
does each task in order, using the agent files as instructions
(`${CLAUDE_PLUGIN_ROOT}/agents/<name>.md`, or `references/<name>.md` in the
portable `specone-implement` folder, which `make skills` ships). All test
tasks and the valid red run come before any non-test file is opened for
editing; `specone handoff` after each task.

**Finish.** Run by `/specone:build`: return only `{"step": "implement",
"status": "ok" | "blocked" | "stopped" | "outgrown", "summary": "<= 300
words", "next": "review" | "verify"}`. Run alone: the shared
`finish-command` block (one step from `specone next --json`).

Rejected: a new `specone branch` or `specone scope` CLI command (no AC; owner
question 2 asks for the smaller additive field); letting the implementer
edit tests "only for typos" (AC04 says unchanged); one commit at the end
(a resumed run would lose task boundaries); running green after every code
task (later tasks' tests still fail, which would burn the 3-failure limit).

## Architecture

- **Components:** `plugin/skills/implement/SKILL.md` (AC01 to AC07);
  `plugin/agents/test-writer.md` (AC02, AC03, AC07);
  `plugin/agents/implementer.md` (AC04, AC05, AC07). Portable copy
  `plugin/cli/src/specone/templates/skills/specone-implement/` (with
  `references/test-writer.md`, `references/implementer.md`) is generated by
  `make skills` only.
- **Flow (full lane, no host plan):** `--version` → `context` → git checks
  → `switch -c` → `state set implementing` → per test task (`context
  --task` → split if over budget → test-writer) → `trace` + diff check →
  commit → `testrun red` (≤ 3) → check off → per code task (`context
  --task` → implementer → diff check → commit) → `testrun green` (≤ 3) →
  check off + commit → `state set reviewing` → return.
- **Interfaces (frontmatter, from the official docs):**
  ```yaml
  # plugin/skills/implement/SKILL.md
  name: implement
  description: <internal step, under 1,024 chars>
  user-invocable: false
  license: MIT
  metadata: {spec: SKILL-IMPLEMENT}
  # plugin/agents/test-writer.md and implementer.md
  name: test-writer | implementer   # specone:test-writer, specone:implementer
  description: <one sentence>
  tools: Read, Grep, Glob, Edit, Write, Bash   # no Agent: no nesting
  model: inherit
  maxTurns: 60                      # P15-15
  ```
- **CLI calls (all `--json`, existing schemas):**
  ```text
  specone --version
  specone context <ID> [--task <n>]                       # specone.context/1
  specone stack detect --app <app> --test-command "<cmd>" # specone.stack/1, only when app.test is null
  specone state get <ID>                                  # specone.state/1 (runs, history)
  specone state set <ID> implementing|reviewing|verifying --by specone --note "<text>"
  specone state set <ID> blocked --question "<text>"      # leaving it needs --note (P14-20)
  specone trace <ID>                                      # specone.trace/1
  specone testrun <ID> --phase red|green                  # specone.testrun/1, same command both runs
  specone handoff <ID> --note "<text>"                    # specone.handoff/1
  specone next                                            # specone.next/1
  ```
- **Agent envelope (D0027):** `{status: ok|blocked|handoff, summary (≤ 300
  words), task}`; test-writer adds `tests[{file, name, ac, red_reason}]`,
  `already_passing`; implementer adds `files_changed`, `tests_passing`;
  `blocked` adds `reason`, `question` (implementer: `test` when a test looks
  wrong); `handoff` adds `done`, `next`, `notes`.
- **Errors and limits:** Python missing → shared message, nothing written.
  `testrun` exit 2 (no command) → step 1 question. `timed_out` run → counts
  as a failed attempt of that phase. Agent invalid envelope → handoff and a
  fresh agent, once per task; a second failure is a stop and a question.
  Every refusal is shown with its `refusals[].message`; the skill never uses
  `--force` except the fix-mode moves named above.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/implement/SKILL.md` | Final text per Approach: shared blocks exact; wrong-state and no-test-command branches; git checks with the specone-own-paths suggestion; state entry; host-plan route; test-task routing; test-file patterns equal to trace; red-run signatures, 3 attempts, valid-red-before-code rule; scope lock and undo; `blocked` with `--note` on return; handoff on turn limit; green with the red command; trailers per task; quick lane; fix mode; inline fallback; remove DRAFT note | SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07 |
| `plugin/agents/test-writer.md` | `maxTurns: 60`; load code under test inside the test so a missing module is an assertion failure; never edit non-test files; return `already_passing`; remove DRAFT note | SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC07 |
| `plugin/agents/implementer.md` | `maxTurns: 60`; never edit tests; only files in Files to change, else `blocked`; no push; remove DRAFT note | SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC07 |
| `plugin/cli/src/specone/templates/skills/specone-implement/**` | Regenerated with `make skills` only | SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC07 |
| `plugin/cli/tests/test_skill_implement.py` | New: deterministic checks (Test plan) | SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07 |
| `evals/seeds/node-test-script/package.json` | New: the `node-npm-next` `package.json` plus `"test": "node --test src/todos/"`, so init detects `npm test` | SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC05 |
| `evals/seeds/todo-important-design/` | New: `design.md` for TODO-IMPORTANT (Host plan None; Files to change `src/todos/important.js`; tasks 1.1 "Write failing tests ..." and 1.2 code, covering AC01 and AC02) | SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05 |
| `evals/seeds/todo-important-tests/` | New: `src/todos/important.test.js`, failing on assertions for both ACs | SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05 |
| `evals/seeds/todo-important-collection-error/` | New: a test file with a syntax error, and `design.md` with 1.1 checked (resume at red) | SKILL-IMPLEMENT-AC03 |
| `evals/seeds/todo-important-already-works/` | New: `src/todos/important.js` that already does AC01 | SKILL-IMPLEMENT-AC03 |
| `evals/seeds/todo-important-host-plan/` | New: a Spec Kit style `specs/001-todo-important/tasks.md` and a `design.md` whose Host plan points to it | SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC05 |
| `evals/seeds/export-csv-design/` | Task 1.2 names `` `src/todos/sample-todos.json` ``; add that file (about 20 KB) so task 1.2 alone is over a low budget | SKILL-IMPLEMENT-AC07 |
| `evals/implement/01`, `04` to `12` | Remove DRAFT notes; add seed `node-test-script` (node scenarios); end `[setup] commands` with `git add -A && git commit -qm 'eval: setup'` (init output is otherwise uncommitted and AC01 would stop); one check per tool name (`Write`, `Edit`: the runner compares `tool` exactly) and unanchored path regexes (tool paths are absolute); 01: `base_unchanged` (not in the runner) becomes a `command` check that `git log main -1 --format=%s` is `eval: setup`; 05: fixture `node-npm-next`; 07: test path `src/todos/*.test.js`; 09: `npm pkg set scripts.test='node --test src/todos/ && exit 1'`; 11: `max_context_tokens` set so only task 1.2 is over budget; 12: `except` without `test/**` | SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07 |
| `evals/implement/02-dirty-tree.toml` | `uncommitted` (not in the runner) becomes a setup command that edits `src/lib/price.ts` after the setup commit | SKILL-IMPLEMENT-AC01 |
| `evals/implement/10-quick-lane.toml` | Setup sets a stdlib test command with `--test-command` (pytest is not installed); unanchored `.py` path regex | SKILL-IMPLEMENT-AC06 |
| `evals/implement/13-scope-ask.toml` | New: the user asks for an extra change in `src/lib/price.ts`; the skill asks whether the plan changes; answer "no"; `src/lib/**` unchanged | SKILL-IMPLEMENT-AC04 |
| `evals/implement/14-host-plan.toml` | New: seed `todo-important-host-plan`; no `test-writer`/`implementer` subagent, every AC traced, red before the first non-test edit, green ok, host task lines checked off | SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC05 |
| `evals/implement/15-blocked-later.toml` | New: as 07, but the first answer is "ask me later": state `blocked` with the question; second message gives the answer; the move back passes `--note` (P14-20) | SKILL-IMPLEMENT-AC04 |
| `evals/implement/16-inline.toml` | New: `[host] subagents = false`; tests and red run before any non-test edit; green ok | SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03 |
| `evals/README.md` | Seeds table: new seeds and the ones this step defines | SKILL-IMPLEMENT-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Plugin subagent frontmatter (`name`, `description`, `tools`, `model`, `maxTurns`), `specone:<agent>` names, no `AskUserQuestion` in subagents | current docs | https://code.claude.com/docs/en/sub-agents via `docs/research/plugin-formats.md` 1e and 5a (read 2026-12-01) |
| Skill frontmatter (`user-invocable: false`, `metadata`), `${CLAUDE_PLUGIN_ROOT}` | current docs | https://code.claude.com/docs/en/skills via the same note |
| `specone.context/1`, `specone.state/1`, `specone.move/1`, `specone.trace/1`, `specone.testrun/1`, `specone.handoff/1`, `specone.stack/1`, `specone.next/1` | this repo | `docs/cli-json.md`; scratch run 2026-12-01 (intro) |
| `node --test <dir>` (eval seeds) | Node 22+ (26.13.1 on this machine) | scratch run 2026-12-01; evals declare `[host] node = "22"` |
| `tomllib`, `re`, `subprocess`, `tempfile`, `shutil` (tests) | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Tests, seeds and evals first

- [x] 1.1 Write `test_skill_implement.py` AC01 tests: skill names `specone/<id-lower>`, the three git checks, "never push", `state set <ID> implementing`; neither agent nor skill contains `git push` except as a prohibition; on a temp git repo (`git_support.py`) the CLI moves `planned -> implementing` on the feature branch and `main` keeps its tip; red on the draft (covers: SKILL-IMPLEMENT-AC01)
- [x] 1.2 AC02 tests: the skill's test-file patterns equal `trace.DEFAULT_TEST_GLOBS`; test-writer tools and "test files only" rule; `trace` on fixture plus `todo-important-tests` shows both ACs tested (covers: SKILL-IMPLEMENT-AC02)
- [x] 1.3 AC03 tests: with Node present, `testrun red` on `todo-important-collection-error` has an output tail that matches one of the skill's error signatures, and on `todo-important-tests` it matches none and shows an assertion; the skill says 3 attempts and "behavior may already exist"; the test-writer loads code under test inside the test (covers: SKILL-IMPLEMENT-AC03)
- [x] 1.4 AC04 tests: implementer never edits tests and returns `blocked` with `test`; the skill's scope rule names `Files to change` and undo-then-ask; `load_design` on `todo-important-design` gives exactly `src/todos/important.js`; leaving `blocked` without `--note` exits 2 and the skill's return move passes `--note` (P14-20) (covers: SKILL-IMPLEMENT-AC04)
- [x] 1.5 AC05 tests: green with a different `--cmd` is refused by the move guard, green with the configured command passes (P14-15); the skill never adds `--cmd` to green unless red had it; `Spec:` and `Task:` trailers; 3 green failures; a `- [x]` check-off raises `status` `tasks_done`; target `reviewing` or `verifying` by lane (covers: SKILL-IMPLEMENT-AC05)
- [x] 1.6 AC06 tests: a quick-lane spec in `approved` enters `implementing` without `design.md`, and moves to `verifying` after red then green; the skill's quick-lane section orders tests, red, code and names `max_files` and `outgrown` (covers: SKILL-IMPLEMENT-AC06)
- [x] 1.7 AC07 tests: with the eval 11 budget, `context --task 1.1` is under and `--task 1.2` over budget on `export-csv-design`; `handoff` writes the note; both agents have `maxTurns: 60` (P15-15); the skill says fresh agent per task, handoff note only, 300 words, `max_tool_calls` default 60 (covers: SKILL-IMPLEMENT-AC07)
- [x] 1.8 Eval tests: every `evals/implement/*.toml` parses, cites a SKILL-IMPLEMENT AC, names existing fixtures and seeds, uses only runner-supported setup fields, single exact tool names and no `^`-anchored path regex; node scenarios include `node-test-script`; scenarios that need a clean tree end setup with a commit; every AC has a scenario; seeds pass `specone validate` (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07)
- [x] 1.9 Write the seeds and change scenarios 01 to 12, add 13 to 16 (Files to change); run the tests, see them fail on the drafts (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07)

### Phase 2: Agents and skill

- [x] 2.1 Read the sub-agents and skills docs again (CLAUDE.md rule 8); note any change in `docs/research/plugin-formats.md` (covers: SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC07)
- [x] 2.2 Finish `plugin/agents/test-writer.md` (covers: SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC07)
- [x] 2.3 Finish `plugin/agents/implementer.md` (covers: SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC07)
- [x] 2.4 Finish the start, branch and state sections of `plugin/skills/implement/SKILL.md` (covers: SKILL-IMPLEMENT-AC01)
- [x] 2.5 Finish the tests, red, code and blocked/handoff sections, and the host-plan route (covers: SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC07)
- [x] 2.6 Finish the green, move-on, quick lane, fix mode, inline fallback and finish sections (covers: SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06)
- [x] 2.7 `make skills`, `make check`, `claude plugin validate ./plugin --strict` when `claude` is on PATH (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07)

### Phase 3: Evals and docs

- [ ] 3.1 Run `python3 evals/agent/runner.py evals/implement --runs 1` once (uses Claude Code; scratch copies only) and fix the skill text from what is seen; then 5 runs each, pass rate 0.8 (QA-MASS-AC04) (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07)
- [x] 3.2 Add owner questions 1 to 3 to the Step 1.6 follow-ups proposal (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04)
- [x] 3.3 `specone validate SKILL-IMPLEMENT --require-tests`; mark P15-15 and the skill parts of P14-15 and P14-20 built; update CHANGELOG and `docs/PROGRESS.md` (covers: SKILL-IMPLEMENT-AC01, SKILL-IMPLEMENT-AC02, SKILL-IMPLEMENT-AC03, SKILL-IMPLEMENT-AC04, SKILL-IMPLEMENT-AC05, SKILL-IMPLEMENT-AC06, SKILL-IMPLEMENT-AC07)

## Test plan (QA)

Deterministic checks live in `plugin/cli/tests/test_skill_implement.py`
(stdlib `unittest`; temp projects from `tests/support.py`,
`tests/flow_support.py` and `tests/git_support.py`; names start
`test_SKILL_IMPLEMENT_ACnn_`). Tests that run `node` skip when it is
missing. What the model does is proved by the scenario evals in
`evals/implement/` (D0022: 5 runs, pass rate 0.8, runner
`evals/agent/runner.py`).

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| SKILL-IMPLEMENT-AC01 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC01_skill_branch_rules`, `..._never_push`, `..._enters_implementing_on_feature_branch` | unit, integration |
| SKILL-IMPLEMENT-AC01 | `evals/implement/01-feature-branch.toml`, `02-dirty-tree.toml`, `03-not-git.toml` | scenario names | e2e (agent eval) |
| SKILL-IMPLEMENT-AC02 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC02_test_patterns_match_trace`, `..._test_writer_edits_tests_only`, `..._seed_tests_trace_every_ac` | unit, integration |
| SKILL-IMPLEMENT-AC02 | `evals/implement/04-tests-for-every-ac.toml`, `14-host-plan.toml`, `16-inline.toml` | scenario names | e2e (agent eval) |
| SKILL-IMPLEMENT-AC03 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC03_collection_error_signature`, `..._assertion_red_has_no_signature`, `..._three_attempts_and_already_exists` | integration |
| SKILL-IMPLEMENT-AC03 | `evals/implement/05-red-collection-error.toml`, `06-red-already-passes.toml`, `14`, `16` | scenario names | e2e (agent eval) |
| SKILL-IMPLEMENT-AC04 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC04_implementer_never_edits_tests`, `..._scope_lock_matches_design_parser`, `..._blocked_return_needs_note` | unit, integration |
| SKILL-IMPLEMENT-AC04 | `evals/implement/07-implementer-blocked.toml`, `12-scope-lock.toml`, `13-scope-ask.toml`, `15-blocked-later.toml` | scenario names | e2e (agent eval) |
| SKILL-IMPLEMENT-AC05 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC05_green_same_command`, `..._trailers_and_retry_limit`, `..._check_off_counts`, `..._target_state_by_lane` | unit, integration |
| SKILL-IMPLEMENT-AC05 | `evals/implement/08-green-and-trailers.toml`, `09-green-retry-limit.toml`, `14` | scenario names | e2e (agent eval) |
| SKILL-IMPLEMENT-AC06 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC06_quick_lane_red_then_green`, `..._quick_section_order_and_outgrown` | unit, integration |
| SKILL-IMPLEMENT-AC06 | `evals/implement/10-quick-lane.toml` | scenario name | e2e (agent eval) |
| SKILL-IMPLEMENT-AC07 | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_AC07_one_task_over_budget`, `..._handoff_note_written`, `..._agents_have_max_turns`, `..._fresh_agent_rules` | unit, integration |
| SKILL-IMPLEMENT-AC07 | `evals/implement/11-fresh-agent-per-task.toml` | scenario name | e2e (agent eval) |
| all | `plugin/cli/tests/test_skill_implement.py` | `test_SKILL_IMPLEMENT_scenarios_are_valid` (cites every AC) | unit |
| all | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Edge and failure cases beyond the main paths: dirty tree (02), not git
(03), collection error and the 3-attempt limit (05), test already passing
(06), contradicting test (07), 3 green failures (09), over-budget split and
tool-call handoff (11), scope ask (13), host plan (14), blocked across
sessions with `--note` (15), no subagents (16), different green command
(unit test 1.5), unknown task number (`context --task` exit 1, unit test
1.7), Python missing (shared block, PLUGIN-BASE tests).

## Risks

- **Plan output is uncommitted.** `/specone:build` runs plan, then implement;
  the plan's `design.md` and state change are uncommitted, so AC01 read
  literally asks every time. The suggested answer makes it one keystroke;
  owner question 1 can remove the question.
- **Red for the wrong reason is judged by the model.** The CLI does not
  detect it (kept "later"). The skill lists signatures, and unit test 1.3
  ties them to real Node output; other frameworks may print different
  text. Eval 05 measures it.
- **Missing code under test.** With AC03 read literally, a test for a new
  module must turn "module not found" into an assertion. This is less
  idiomatic; if the model forgets, red is rejected and retried, burning
  attempts. Owner question 3.
- **`maxTurns` is fixed, `max_tool_calls` is configurable.** With
  `[agents] max_tool_calls` above 60 the agent stops at 60 turns without an
  envelope; the skill treats that as a handoff. Turns and tool calls are
  not the same count; the prose limit stays the one the skill passes.
- **Runner gaps.** `evals/agent/runner.py` compares `tool` exactly, sees
  absolute paths, and does not implement `base_unchanged`,
  `summary_max_words` or a name filter for `agent` in `tool_call`; those
  keys are skipped or vacuous. The scenarios are rewritten to supported
  checks (Files to change); summary length stays unmeasured until QA-MASS
  adds it.
- **Shared seeds.** `todo-important-design` and `-tests` are used by
  review, verify and done evals too. This step defines them; the other
  Step 1.6 builders must use them as they are (and add
  `node-test-script` and the setup commit where they run tests).
- **Git side effects.** The skill commits and switches branches. Undo of
  an agent's out-of-scope edit uses `git restore` / delete only for paths
  that were clean at the start of the step, never the user's files.

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_skill_implement.py` (41 tests)
  failed on the drafts (66 failures, 22 errors), then passed after the
  seeds, scenarios, agents and skill were written.
- **Seed test file names.** The seed tests are `src/todos/important_test.js`,
  not `important.test.js`: Node's `--test` runs `*_test.js`, the seed spec's
  `tests: [src/todos/]` traces it in the eval project, and specone's own trace
  does not read the made-up AC IDs (a `*.test.js` seed gave four
  `unknown_ac` errors in `specone validate` here). A unit test keeps seed test
  names outside `trace.DEFAULT_TEST_GLOBS`. Because the seed spec's `tests`
  path also covers its code, the skill says a file listed under Files to
  change is never a test file.
- **Eval 07** answers "the test is wrong; stop, I will fix it myself"
  (the runner cannot run a command on an answer), so it checks one
  implementer, the question and an unchanged test file; resuming with a
  fresh agent and the answer is eval 15 (second session).
- **Eval 11** sets the budget and tool-call limit with `sed` (appending a
  second `[agents]` table is invalid TOML): `max_context_tokens = 5000`
  puts task 1.1 at about 2,150 tokens and task 1.2 (with
  `src/todos/sample-todos.json`, about 26 KB) at about 8,700. The seed keeps
  2 tasks (plan eval 04 checks the 1.1 wording); the split is checked as
  at least two `1.2<letter>` lines. Step 1.6 follow-ups item 4 (README row)
  is done.
- **Runner gaps** handled in the scenarios: every `max`/`count_max` has an
  explicit minimum (Step 1.6 follow-ups item 3), no `base_unchanged`,
  `summary_max_words` or `uncommitted`, single tool names, unanchored
  paths. Every scenario's setup was run once with `runner.setup_project`
  (no agent) to check branch, clean tree, state, runs and test command.
- **Open:** task 3.1 (live agent runs, `evals/agent/runner.py evals/implement`)
  costs tokens and needs the owner's go-ahead (QA-MASS-AC04).

## Open questions for the owner

1. **specone's own uncommitted files at the branch switch** (AC01).
   Recommended: a proposal that changes to the spec's own folder and its
   `state.json` / `metrics.json` files in the spec folder do not count as
   uncommitted changes; they are carried to `specone/<id-lower>` and
   committed there first. Until then the skill asks, with that as the
   suggested answer.
2. **Scope lock data from the CLI** (AC04). Recommended: an additive
   `design.files` (`[{path, acs}]`) in `specone.context/1`, from the parser
   the CLI already has, so the skill does not read the markdown table.
   Until then the skill reads `Files to change`, and unit test 1.4 keeps
   its rule equal to `workflow.Design.files`.
3. **Missing module on the red run** (AC03). Recommended: keep AC03
   literal (an import error never counts; the test-writer turns a missing
   module into an assertion). Alternative: a proposal that an import error
   naming a file marked New in Files to change counts as red.
