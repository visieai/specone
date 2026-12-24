---
id: FINISH-TOUCHES
title: Small v0.32 finishing touches
status: active
owner: akmamun
app: cli
code: [plugin/cli/bin/specone, scripts/tool_check.py, CONTRIBUTING.md, plugin/cli/ARCHITECTURE.md, docs/PROJECT_BRIEF.md, docs/schemas/testrun-1.schema.json, plugin/templates/, plugin/cli/src/specone/cli.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/shared_proof.py, scripts/dist_smoke.py, specs/features/dist-smoke/spec.md, README.md, plugin/skills/help/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md, docs/decisions/]
test: make -C ../.. test-spec SPEC=FINISH-TOUCHES
tests: [plugin/cli/tests/]
depends_on: [SECRET-GUARD, CLI-CORE, CLI-METRICS, SKILL-INIT, HUMAN-ONLY, COMMAND-CONSISTENCY, VERIFY-ONCE, GREEN-ONCE, CLI-INIT, INIT-NUDGE, CLI-WORKFLOW, DIST-SMOKE]
last_reviewed: 2026-12-24
---

# Small v0.32 finishing touches

## Purpose

Five small leftovers the owner asked to finish in v0.32 ("do all in 32").
The guard hook runs before every tool call and compiles specone's Python
code each time, because the launcher never writes bytecode; it now keeps
compiled code in the user's cache folder. The plugin ships 10 template
files that no command or skill reads; nine go (the CLI's packaged copies
stay the one source) and the decision template moves to the docs. `specone --help` lists `next` among the commands people type,
but people use `status`; `next` moves to the skills' group. A
`--skip-proven` run that cannot reuse another spec's run because of
uncommitted feature files now says why. And the open DIST-SMOKE review nit
F3 (the Windows launcher form) is fixed.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Guard hook CPU time per call (user + system, mean of 20 calls, warm cache) | measured before the build | about 10 ms less |
| Files in `plugin/templates/` | 12 | 2 (`design.md`, `change-note.md`) |
| Commands under "you use" in `specone --help` | 5 (with `next`) | 4 |
| `--skip-proven` runs refused for uncommitted feature files that say why (text and JSON) | 0 | all |
| Open DIST-SMOKE findings | 1 (F3) | 0 |

How measured: AC01 by timing 20 `bin/specone guard` calls with one hook
JSON on stdin, before and after, on the owner's Mac (both numbers go in the
verify note); the other rows by the AC tests and
`specone findings list DIST-SMOKE --json`.

## Users and scenarios

- A developer's agent makes 300 tool calls in a session; each guard call
  now loads compiled code instead of compiling specone's modules again.
- A maintainer looks for the `AGENTS.md` template and finds one copy, in
  the CLI.
- A new user runs `specone --help` and sees `status`, not `next`, as the
  command to type.
- An agent runs `testrun --phase verify --skip-proven` with uncommitted
  feature files and learns why the full suite runs instead of being reused.

## Requirements

- When the guard hook runs, the system shall keep Python bytecode in the user's cache folder, never next to the plugin source or in the project.
- If the cache folder cannot be made or written, the system shall still run the guard with no error.
- When the plugin is built, the system shall ship only the plugin templates a skill reads (`design.md`, `change-note.md`).
- When `specone --help` runs, the system shall list `next` under "used by the skills".
- When `--skip-proven` refuses reuse because the spec has uncommitted feature files, the system shall say so in text and JSON.
- When the smoke script runs on Windows, the system shall run the launcher the way the DIST-SMOKE spec says.

## Acceptance criteria

### FINISH-TOUCHES-AC01: The guard hook keeps compiled code in the user cache

- **Given** the plugin launcher `plugin/cli/bin/specone` and a user cache folder that exists or can be made: macOS `~/Library/Caches/specone`, Linux `$XDG_CACHE_HOME/specone` (else `~/.cache/specone`), Windows `%LOCALAPPDATA%\specone\Cache`
- **When** `bin/specone guard` runs with hook JSON on stdin, twice, with no plugin file changed in between
- **Then** the first run writes `.pyc` files only under that cache folder (Python's `sys.pycache_prefix`), no `__pycache__` folder appears under `plugin/` or the project, and the second run writes no file (a `.pyc` file is rewritten only when its plugin source file changes)
- **And** the guard's output and exit code are the same as without the cache
- **And** when the cache folder cannot be made or written (a file in its place, no write permission, or `HOME`/`LOCALAPPDATA` unset or empty), the guard runs as before, writes no bytecode anywhere, and prints nothing extra to stdout or stderr; a relative or empty `XDG_CACHE_HOME` is ignored and `~/.cache/specone` is used; a relative `HOME` or `LOCALAPPDATA` (a literal `~` included) gives no cache, and neither does a cache folder inside the current folder or the plugin folder
- **And** every other specone command run through the launcher uses the same cache folder under the same rules (without a usable one it writes no bytecode, the launcher's `sys.dont_write_bytecode`), and a `sys.pycache_prefix` the user already set (`PYTHONPYCACHEPREFIX` or `-X pycache_prefix`) is kept
- Measured by: tests with `HOME`, `XDG_CACHE_HOME` or `LOCALAPPDATA` set to a temp folder, one with `HOME` unset and one with a relative `XDG_CACHE_HOME`; the CPU timing in Expected outcome

### FINISH-TOUCHES-AC02: The plugin ships only the templates a skill reads

- **Given** the plugin folder after the change
- **When** its `templates/` folder is listed
- **Then** it holds exactly `design.md` and `change-note.md` (the files the plan and done skills read through `${CLAUDE_PLUGIN_ROOT}/templates/`); `AGENTS.md`, `feature-spec.md` and `knowledge/common/` are gone, and the CLI's `templates/AGENTS.md`, `templates/knowledge/common/` and the spec template in `workflow.py` (`SPEC_TEMPLATE`) are unchanged and remain the one source; `decision.md`, which only maintainers use, moves to `docs/decisions/TEMPLATE.md` (not shipped), and `CONTRIBUTING.md` and `docs/decisions/README.md` point there
- **And** `specone init` and `specone new` write the same files as before, the portable skills built by `make dist` are unchanged, and no skill, agent, hook, script (`scripts/tool_check.py` fills `SPEC_TEMPLATE`), test or current doc (`plugin/cli/ARCHITECTURE.md`, `docs/PROJECT_BRIEF.md`) names a removed path; dated history, research and archive files are left as written
- **And** decision D0060 records the change; D0013, D0029 and D0035 each get a "superseded in part by D0060" note in their Status line and no other change
- Measured by: a test listing `plugin/templates/`; a test that no file under `plugin/`, `scripts/` or `plugin/cli/tests/`, and none of `CONTRIBUTING.md`, `README.md`, `plugin/cli/ARCHITECTURE.md`, `docs/PROJECT_BRIEF.md`, or `docs/decisions/README.md` names `plugin/templates/AGENTS.md`, `plugin/templates/feature-spec.md`, `plugin/templates/decision.md`, `plugin/templates/knowledge/` or `templates/decision.md`; the existing init and new tests

### FINISH-TOUCHES-AC03: `next` is listed with the commands the skills use

- **Given** the CLI's command list
- **When** `specone --help` runs
- **Then** "you use" lists `init`, `status`, `validate` and `audit` in that order, "you decide" lists `approve`, and `next` is listed once, in sorted order, under "used by the skills"
- **And** the README's `--help` paragraph and the help skill's command groups (step 3) list the same groups, so COMMAND-CONSISTENCY-AC04 still holds
- Measured by: the CLI-CORE-AC05 and COMMAND-CONSISTENCY-AC04 help tests, updated

### FINISH-TOUCHES-AC04: A refused reuse for uncommitted feature files says why

- **Given** spec B has no own proof and `n` uncommitted feature files (n > 0; an unknown git state does not count)
- **When** `specone testrun B --phase verify --skip-proven` (or `--phase green --skip-proven` while B is `implementing`) runs
- **Then** B runs the command itself as VERIFY-ONCE-AC02 says, and the text output has the line `note: no reuse of another spec's run: <n> uncommitted feature files`, like the existing notes for an unreadable state file or a failed run
- **And** the JSON result has `reuse_refused` with the note's text (without `note: `) for each of these three refusal notes, and has no `reuse_refused` when nothing refused reuse; `docs/cli-json.md` and `testrun-1.schema.json` name the field
- Measured by: one CLI test per phase, plus one JSON test for an existing refusal note

### FINISH-TOUCHES-AC05: DIST-SMOKE's Windows launcher form is consistent (review F3)

- **Given** DIST-SMOKE review finding F3: on Windows `scripts/dist_smoke.py` runs the launcher as `sys.executable <copy>/specone`, while a DIST-SMOKE constraint still says `python3 <copy>/specone`
- **When** the fix is made
- **Then** the DIST-SMOKE constraint says, in one bullet that replaces the two that disagree, that on Windows the script runs the launcher with `sys.executable` (the Python that runs the smoke), and a test checks that `launcher_argv` returns `[sys.executable, <copy>/specone]` when `os.name` is `nt` (the `pragma: no cover` on that line goes)
- **And** F3 is recorded as fixed with the fix commit, so `specone findings list DIST-SMOKE --json` has no open finding
- Measured by: the new test; the findings list

## Constraints and non-goals

- AC01 uses only the standard library (`sys.pycache_prefix`, Python 3.8+); no new dependency. The cache path mirrors the plugin folder's absolute path, so each installed plugin version has its own files; old versions' files stay in the cache folder for the OS to clear.
- AC01 changes only the launcher `plugin/cli/bin/specone`; a `specone` installed with uv or pipx is not changed.
- AC02 changes accepted decisions D0013 (its design-records row), D0029 and D0035 (their template lists) through the new decision D0060, accepted by the owner on 2026-12-23, and amends INIT-NUDGE-AC02 (one `AGENTS.md` copy). Tests that compared the plugin copies with the CLI copies (CLI-WORKFLOW-AC01, CLI-INIT-AC02, CLI-INIT-AC04, INIT-NUDGE-AC02, APPROVE-PR-AC03, approve-by-default, dist) read the CLI copy only.
- AC03 amends CLI-CORE-AC05 (also to today's three groups, COMMAND-CONSISTENCY-AC04).
- Text-only amends that match today's code, no build work: CLI-CORE-AC04 (the stdin list names `amend --note` and `audit waive --reason`) CLI-METRICS-AC01 (`--tokens` and `--agents` above 10^15 exit 2) and SKILL-INIT-AC03 (a human-only next step is shown, never offered, HUMAN-ONLY).
- AC04 adds a note and a JSON field only; when reuse happens and which run is recorded do not change (VERIFY-ONCE-AC02 and GREEN-ONCE-AC02 unchanged).
- Non-goal: auto-approval of quick-lane fixes (owner: keep the approve step).

## Glossary

- **Bytecode cache**: the `.pyc` files Python writes after compiling a module, so the next run loads them instead of compiling again.
- **Guard hook**: the `specone guard` command Claude Code runs before every tool call (`plugin/hooks/hooks.json`).
- **Feature files**: the files a spec's `code:` list covers; uncommitted ones are changed but not committed.
- **Reuse (`--skip-proven`)**: recording another spec's passing run at the same commit instead of running the tests again (VERIFY-ONCE-AC02, GREEN-ONCE-AC02).
- **Help groups**: the headings `specone --help` sorts commands under (CLI-CORE-AC05): "you use", "you decide" and "used by the skills".
- **Finding F3**: an open review finding on DIST-SMOKE, listed by `specone findings list DIST-SMOKE`.
- **Quick lane**: the short build path for small changes, with no plan step (D0017).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Where does the guard keep compiled code?: in the user cache folder, written only when the plugin changes (owner, 2026-12-23).

## History

- 2026-12-23: Created (owner: "do all in 32"; v0.32 leftovers: hook bytecode cache, unused plugin templates, help grouping, reuse note, DIST-SMOKE F3).
- 2026-12-23: FINISH-TOUCHES-AC02 amended: the removed-path scan leaves out the bodies of D0013, D0029 and D0035, which stay unchanged as records; their Status line carries the note (build found the two rules conflicted).
- 2026-12-23: FINISH-TOUCHES-AC02 amended: review and build findings (2026-12-23): AC wording follows the owner decisions; owner re-approval
- 2026-12-23: FINISH-TOUCHES-AC03 amended: the help skill's command groups are now in step 3 (v0.32 consistency pass).
- 2026-12-23: FINISH-TOUCHES-AC03 amended: v0.32 consistency pass (2026-12-23): AC text matches WAIVE-ONE and today's skills; owner re-approval
- 2026-12-23: FINISH-TOUCHES-AC01 amended: v0.32 final audit: a relative `HOME` or `LOCALAPPDATA`, or a cache folder inside the current folder or the plugin folder, gives no cache, so no `.pyc` file lands in the project.
- 2026-12-23: FINISH-TOUCHES-AC01 amended: v0.32 speed audit: owner decision 2026-12-23 ("Cache for all commands"): every specone command uses the user cache, not only `guard`.
- 2026-12-23: FINISH-TOUCHES-AC01 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-finish-touches.md.
