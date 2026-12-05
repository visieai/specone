# Design: /specone:help: what to do now, without overwhelming (SKILL-HELP)

## Host plan

None.

## Approach

`/specone:help` is one short, read-only skill. All decisions about the
project come from the CLI (`specone next --json`, CLI-CONTEXT-AC03); the
prompt only formats them (`docs/PROJECT_BRIEF.md` section 4). The draft in
`plugin/skills/help/SKILL.md` already follows this; Step 1.4 finishes it,
checks it against the current Claude Code skill docs (read 2026-12-01,
https://code.claude.com/docs/en/skills) and the Agent Skills spec, and
turns the draft evals into checks that catch the gaps listed below.

1. **Find the CLI and check Python.** The shared blocks `find-cli`,
   `python-check` and `secret-files` (PLUGIN-BASE-AC06), copied word for
   word. Help has no `finish-command` block: its first line already is the
   next step (PLUGIN-BASE Constraints).
2. **Ask the CLI.** Run `specone next --json` once (no ID). Without
   `.specone/config.toml` it returns `action: "init"`, `command:
   "/specone:init"`, exit 0 (`docs/cli-json.md`), so one call covers both
   branches of AC01.
3. **Not set up (`action == "init"`).** Two fixed sentences: specone is the
   proof layer for spec-driven development (D0031) and what it checks by
   code; then "Run `/specone:init` to set it up." Nothing else, no other
   command (AC01).
4. **Set up.** Line 1 is exactly the `specone next` result: its `reason` and
   its `command` (for example
   `Next: the spec waits for product owner approval. Run: specone approve TODO-IMPORTANT --by <name>`).
   No greeting or heading before it (AC01).
5. **Main commands by use case** (AC02), one line each, in this order and
   only those that exist in this version:
   - Add a small feature safely: `/specone:spec <idea>`, then `/specone:build <ID>`
   - Fix a bug so it stays fixed: `/specone:fix <bug>`
   - Check security, code and dependencies: `/specone:secure`
   - Block untested work in CI: `specone validate --require-tests`
   - See every spec and what waits for you: `/specone:status`

   `specone adopt` and `specone verify` (UC3, proving Spec Kit or Superpowers
   output) are added to this list in the same change that ships them; the
   list is static per version because the skill and the CLI ship together
   in the plugin and in the `dist` tree (D0028, D0029).
6. **`all`.** Only when the argument is `all` (`$ARGUMENTS` in Claude Code;
   in other tools, the word `all` in the user's request), add
   `/specone:init` and `/specone:validate [ID]`, each marked "(advanced)".
7. **Never** list plan, implement, review, verify or done; never write a
   file; at most 20 lines in total (Constraints).

**Portable copies.** `specone init --tools` writes this skill as
`specone-help` (D0028) for Codex, Cursor, Gemini, Copilot and the
`.claude/skills/` copy. There, `${CLAUDE_PLUGIN_ROOT}` is not substituted
(docs: "substituted only in plugin skills"), so the `find-cli` block falls
through to `.specone/bin/specone`, and `$ARGUMENTS` is not substituted. The
skill gets one portable rule: "If this skill is named `specone-help`, write
each `/specone:<name>` command as the skill `specone-<name>`." (Owner question
1.)

**How the CLI is reached in each install path** (owned by PLUGIN-BASE and
INSTALL-ANY-TOOL; listed here because help is the first command a new user
runs):

| Install path | CLI path help uses | Owner |
|---|---|---|
| Claude Code plugin | `${CLAUDE_PLUGIN_ROOT}/cli/bin/specone` | PLUGIN-BASE-AC02 |
| Submodule on the slim `dist` branch (owner decision 2026-12-01) | `.specone/bin/specone`, written by `tools/specone/specone init` | INSTALL-ANY-TOOL-AC01 |
| Teammate after `git clone --recursive` | the same `.specone/bin/specone`, which must be repo-relative (approved proposal item 2, portable launcher) | INSTALL-ANY-TOOL design |

`make dist` (D0029) builds the slim tree that the submodule tracks:
`specone` launcher, `plugin/` (skills, agents, `cli/bin`, `cli/src`,
templates), `.claude-plugin/marketplace.json`, `LICENSE`, `README.md`; no
`specs/`, `evals/`, `docs/` or CLI tests. It creates or updates the `dist`
branch only when HEAD has a commit; with no commit it writes the tree,
refuses the branch step with exit 1 and prints the command to run
(`git add -A && git commit -m "..."`, then `make dist` again). The specone
repo had no commit when this was built, so help's submodule eval (scenario 04) is tested
from a scratch clone with one commit under the session scratchpad, never
in the real repo. Help needs nothing from `make dist` beyond
`plugin/skills/help/` being in the tree.

Rejected: listing commands from `specone --help` at run time (more tokens,
and argparse prints internal commands); a new `specone help --json` command
(not in any approved AC; would need a proposal, D0034); letting the model
choose the next step (D0023 says the CLI computes it).

## Architecture

- **Components:** `plugin/skills/help/SKILL.md` (AC01, AC02); eval
  scenarios in `evals/help/` (AC01, AC02). No CLI change: `specone next`
  (CLI-CONTEXT-AC03) and its `specone.next/1` contract already exist.
- **Flow:** find CLI → `specone --version` (stop on missing Python) →
  `specone next --json` → branch on `action == "init"` → print line 1 →
  print use-case lines → if `all`, print advanced lines.
- **Data used:** `specone.next/1` fields `action`, `reason`, `command`,
  `cli_command`. `command` may be null only for `done`/`cancelled` of one
  spec, which the project-level call never returns (it returns `spec`
  instead).
- **Interfaces (skill frontmatter):**
  ```yaml
  name: help
  description: <what it does and when; 1-1024 chars>
  argument-hint: "[all]"      # Claude Code only; see Risks
  license: MIT
  metadata:
    spec: SKILL-HELP
  ```
  No `user-invocable: false` (help is a user command), no
  `disable-model-invocation` (Claude may load help when the user asks
  "what now?"), no `allowed-tools`, no subagents or hooks.
- **Errors and limits:** Python missing or < 3.11 → `python-check` message
  plus https://www.python.org/downloads/, nothing else. No CLI found at
  either path (a portable copy whose `.specone/` was deleted) → the two AC01
  sentences and `/specone:init`. `specone next` exit 1 or 2 (broken config,
  missing CLI behind the launcher) → show its `specone.error/1` message and
  the fix it names; never guess a step.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/help/SKILL.md` | Remove the DRAFT note; line-1 format; portable rule for `specone-help`; `all` outside Claude Code; error branch for `specone next` failures; re-check frontmatter against the official docs (CLAUDE.md rule 8) | SKILL-HELP-AC01, SKILL-HELP-AC02 |
| `evals/help/01-not-initialized.toml` | Add checks: "proof layer" named, at most 2 sentences before `/specone:init`, `specone next` was called | SKILL-HELP-AC01 |
| `evals/help/02-first-line-next.toml` | Keep; add `questions max = 0` | SKILL-HELP-AC01 |
| `evals/help/03-main-then-all.toml` | Add checks: turn 1 names `specone validate --require-tests`; turn 1 and 2 never name `specone adopt`/`specone verify` while they do not exist; turn 2 marks both `init` and `validate` advanced; order spec before build | SKILL-HELP-AC02 |
| `evals/help/04-returning-user.toml` | New: a spec in `implementing` after a fresh session; line 1 is `/specone:build <ID>` with reason "continue from implementing" | SKILL-HELP-AC01 |
| `evals/help/05-portable-submodule.toml` | New: `[host] plugin = "none"`; setup adds specone as a submodule from the `dist` branch of `{specone_git_url}` and runs `tools/specone/specone init --tools claude --json`; `/specone-help` uses `.specone/bin/specone`, line 1 is the next step, no file changes, and `.specone/bin/specone` holds no absolute path | SKILL-HELP-AC01, SKILL-HELP-AC02 |

The SKILL.md field rules and shared blocks are tested by PLUGIN-BASE-AC03
and PLUGIN-BASE-AC06 (`plugin/cli/tests/test_plugin_files.py`); this spec
adds no unit test (Constraints).

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Claude Code skill frontmatter (`name`, `description`, `argument-hint`, `license`, `metadata`), `$ARGUMENTS`, `${CLAUDE_PLUGIN_ROOT}` | current docs | https://code.claude.com/docs/en/skills, read 2026-12-01 |
| Agent Skills fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) | spec as of 2026-12-01 | https://agentskills.io/specification via `docs/research/plugin-formats.md` section 2 |
| `specone next --json` (`specone.next/1`) | this repo | `docs/cli-json.md`, `plugin/cli/src/specone/context.py` (`run_next`, `next_for_project`) |
| Root launcher `./specone`, `.specone/bin/specone` | this repo | `specone` at repo root; `plugin/cli/ARCHITECTURE.md` (Step 1.3, launcher notes) |

## New dependencies

None.

## Tasks

### Phase 1: Evals first

- [x] 1.1 Update `evals/help/01-not-initialized.toml`: "proof layer" check, two-sentence check, `specone next` tool call (covers: SKILL-HELP-AC01)
- [x] 1.2 Update `evals/help/02-first-line-next.toml` and write `evals/help/04-returning-user.toml` (covers: SKILL-HELP-AC01)
- [x] 1.3 Update `evals/help/03-main-then-all.toml`: CI line, no `adopt`/`verify` commands, both advanced marks, order (covers: SKILL-HELP-AC02)
- [x] 1.4 Write `evals/help/05-portable-submodule.toml`; until specone has a commit, the scenario runs only from a scratch clone with one commit under the session scratchpad and is skipped with the reason "specone has no commit; run git commit, then make dist" otherwise (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)
- [x] 1.5 Run each scenario by hand once on the draft skill (`claude -p "/specone:help"` with the plugin loaded from `./plugin`, on a scratch copy of the fixture; exact flags checked in the docs first) and record which checks fail (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)

### Phase 2: Skill

- [x] 2.1 Read the current skill and plugin docs again (CLAUDE.md rule 8); note any change in `docs/research/plugin-formats.md` (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)
- [x] 2.2 Finish `plugin/skills/help/SKILL.md`: line-1 format, not-set-up branch, error branch (covers: SKILL-HELP-AC01)
- [x] 2.3 Finish the use-case list, `all` handling in and outside Claude Code, portable `specone-<name>` rule, 20-line limit (covers: SKILL-HELP-AC02)
- [x] 2.4 Run `make check` (PLUGIN-BASE-AC03 and AC06 tests cover the help file) and `claude plugin validate ./plugin --strict` (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)
- [x] 2.5 Re-run the five scenarios by hand (5 runs each when the runner exists, D0022: 80%) (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)
- [ ] 2.6 Pilot: `/specone:help` in kothokai-backend, read-only; note the output in `docs/pilot-notes.md` (covers: SKILL-HELP-AC01, SKILL-HELP-AC02)

## Risks

- **`specone validate SKILL-HELP --require-tests` cannot pass today.** The
  spec's `tests: [evals/help/]` is a folder entry; trace compiles it as an
  exact path, and its default globs match only code test files, so the
  `covers = [...]` lines in the TOML scenarios are never scanned (checked
  2026-12-01: both ACs `untested_ac`). The same holds for every skill spec
  whose tests are `evals/<skill>/`. The fix is the follow-up already named
  in the CLI-MAP design Risks (move the `dir/` to `dir/**` rewrite into
  trace). Owner question 2.
- **`argument-hint` vs PLUGIN-BASE-AC03.** Claude Code documents
  `argument-hint`, but the Agent Skills spec allows only `name`,
  `description`, `license`, `compatibility`, `metadata` and
  `allowed-tools`, and the Claude Code docs say other surfaces reject any
  other key with a hard error. Six plugin skills use it. Options: keep it in
  the plugin copy and have `specone init --tools` drop Claude-only keys
  (`argument-hint`, `user-invocable`) in portable copies (recommended), or
  drop it everywhere. Owner question 3.
- **Slash names outside Claude Code.** `specone next` returns `/specone:<name>`
  commands; other tools call the skill `specone-<name>`. The one-line
  portable rule (Approach) keeps the CLI unchanged. Owner question 1.
- **`next_step` eval check vs the use-case list.** The check says the
  message "names no other `/specone:` command as a next step", but help lists
  five commands by design. With `position = "first_line"` the runner must
  apply that rule to line 1 only; note this when the runner is built (Step
  1.5).
- **Model drift.** The model may add a heading before line 1 or echo the
  "`specone adopt` joins later" note. Mitigation: the skill text gives line 1
  as a template and keeps the future-command note out of the output
  instructions; evals 02 and 03 check both.
- **Submodule eval needs a commit.** specone has no commit, so no `dist`
  branch exists. Scenario 05 must never commit in the real repo; it uses a
  scratch clone, and `make dist` refuses the branch step there with the
  command to run.
- **Absolute launcher.** Until the portable launcher is built, a
  teammate's `.specone/bin/specone` points at another machine and help fails
  with exit 2 (missing CLI). Scenario 05 checks the launcher has no
  absolute path.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| SKILL-HELP-AC01 | `evals/help/01-not-initialized.toml` | `01-not-initialized` | e2e (agent eval) |
| SKILL-HELP-AC01 | `evals/help/02-first-line-next.toml` | `02-first-line-next` | e2e (agent eval) |
| SKILL-HELP-AC01 | `evals/help/04-returning-user.toml` | `04-returning-user` | e2e (agent eval) |
| SKILL-HELP-AC01 | `evals/help/05-portable-submodule.toml` | `05-portable-submodule` | e2e (agent eval) |
| SKILL-HELP-AC02 | `evals/help/03-main-then-all.toml` | `03-main-then-all` | e2e (agent eval) |
| SKILL-HELP-AC02 | `evals/help/05-portable-submodule.toml` | `05-portable-submodule` | e2e (agent eval) |
| SKILL-HELP-AC01, SKILL-HELP-AC02 | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Every scenario: 5 runs, pass rate 0.8 (D0022), `unchanged paths = ["**"]`
(help writes nothing), at most 20 output lines, no questions.

Edge and failure cases covered beyond the ACs' main path:

- Python missing (`[host] python = "missing"`): only the Python message
  and link, no file written (shared block; scenario 01 variant).
- `specone next` with nothing to do: line 1 is "no specs yet; write the
  first one" with `/specone:spec <idea>`.
- `all` passed in a project without specone: still the two sentences and
  `/specone:init` only (AC01 wins).
- Portable copy: `${CLAUDE_PLUGIN_ROOT}` unset, falls back to
  `.specone/bin/specone`; commands shown as `specone-<name>`.
- No CLI at either path: the two AC01 sentences and `/specone:init`.

## Build notes (2026-12-01)

- Test-first: `plugin/cli/tests/test_skill_help.py` (24 tests citing
  SKILL-HELP-AC01/AC02) was red (22 failures, 2 errors) on the draft skill,
  then green. It checks the skill text, runs every eval regex against
  sample outputs built from the skill's own lines (good ones pass, bad ones
  fail), checks the `specone next --json` answers the skill relies on (no
  config, `po_review`, `implementing`, no specs, broken config), and runs
  scenario 05's path without an agent (scratch specone repo with one commit,
  `make dist`, submodule `-b dist`, `init --tools claude`, `git clone
  --recursive`). Tracing: the spec's `tests: [evals/help/]` folder entry
  still traces nothing (Risks), so `--require-tests` passes through this
  unit test, as for SKILL-INIT. The Constraints line "this spec has no unit
  test of its own" refers to the SKILL.md field rules; owner may want the
  spec's `tests:` to list `plugin/cli/tests/test_skill_help.py`.
- New seed `evals/seeds/todo-important-spec/` (TODO-IMPORTANT, 2 ACs,
  `app: proj`; the runner names the project folder `proj` like the unit
  tests). Scenario 04 reaches `implementing` with `approve`, then forced
  `planned` and `implementing` (`--note "eval setup"`; design.md missing).
- The future-command note (`specone adopt`/`specone verify` join later) was
  removed from the skill text so the model cannot echo it (Risks, model
  drift); the design keeps the rule.
- `argument-hint` kept (design Interfaces; owner question 3 still open).
  The 2026-12-01 skills docs say Claude Code ignores unrecognized fields;
  the strict Agent Skills list matters only for claude.ai / Skills API
  uploads (research note 5a, 5c).
- Task 1.5 / 2.5, by hand, one run each (`claude -p "<cmd>" --plugin-dir
  ./plugin --allowedTools "Bash(*specone*)" --max-turns 8` on a scratch copy
  of the fixture, Claude Code 2.1.326): 01, 02, 03 (`all`), 04 matched
  every check; 05 (no plugin, `.claude/skills/specone-help` from a scratch
  dist submodule) printed `specone-<name>` commands and changed no file. The
  5-run pass rate (D0022) waits for the agent runner (QA-MASS-AC04).
- Task 2.6 (pilot in kothokai-backend) not done: manual, read-only. Steps:
  in kothokai-backend run `claude --plugin-dir <specone checkout>/plugin`,
  type `/specone:help`, then `/specone:help all`; note both outputs in
  `docs/pilot-notes.md`.
- Found, not fixed (other specs' scope): running the CLI from a dist
  submodule writes `__pycache__/` inside `tools/specone`, so the parent
  repo's `git status` shows `? tools/specone`. Options: a `.gitignore` in the
  dist tree, or `PYTHONDONTWRITEBYTECODE` / `sys.dont_write_bytecode` in the
  launcher (INSTALL-ANY-TOOL / PLUGIN-BASE; needs a proposal).
- 2026-12-01 (ADOPT built): the use-case list gained "Prove Spec Kit or
  Superpowers output: `specone adopt`, then `specone validate --require-tests
  <ID>`" after the spec/build line, as SKILL-HELP-AC02 says ("`specone adopt`
  ... join when they ship"); `specone verify` is still not listed.
