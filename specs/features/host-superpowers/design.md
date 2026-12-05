# Design: Superpowers companion, adopt plans and prove ACs (HOST-SUPERPOWERS)

Scope: the `PostToolUse` hook in `plugin/hooks/hooks.json` and the
`/specone:superpowers-check` skill (HOST-SUPERPOWERS-AC01 to AC04), plus the
small CLI command they call. Decided 2026-12-01 (owner accepted every
recommendation): the companion lives inside the specone plugin (no separate
plugin, no dependency on `superpowers`); the skill is named
`superpowers-check` (a rename needs a later proposal); there is no `Stop`
hook. Nothing here changes approved AC text (D0034).

Sources checked on 2026-12-01:
https://code.claude.com/docs/en/hooks (PostToolUse input: `tool_name`,
`tool_input.file_path` is always absolute for Write and Edit, `cwd`;
output: `hookSpecificOutput.hookEventName` + `additionalContext`, at most
10,000 characters, added next to the tool result; exit 0 applies stdout
JSON, plain stdout is not shown to Claude for PostToolUse; exit 2 shows
stderr to Claude; other codes are a non-blocking notice to the user;
matcher `Write|Edit` is an exact-name list; `${CLAUDE_PLUGIN_ROOT}` and
`${CLAUDE_PROJECT_DIR}` are set for command hooks; `cwd` follows Claude
into a worktree, `CLAUDE_PROJECT_DIR` does not), `docs/research/plugin-formats.md`
sections 1c to 1g and 5a (hooks file needs the top-level `"hooks"`
wrapper; shell form needs `"${CLAUDE_PLUGIN_ROOT}"` quoted; Windows shell
form uses Git Bash when installed), `docs/research/alongside.md`
(Superpowers says domain tools belong in a standalone plugin; it has only a
`SessionStart` hook) and the spec's format sources (obra/superpowers 7.0.2
`writing-plans`). Read the hooks, plugins-reference and skills pages again
right before writing any plugin file (CLAUDE.md rule 8, task 1.1).

## Approach

Everything that can be decided by code is in the CLI (brief section 4):
which file is a plan, where the project root is, the adoption itself
(ADOPT), the text the agent is told, and which plan is the newest. The hook
and the skill only call it.

1. **One CLI command group, `specone superpowers`** (new module
   `plugin/cli/src/specone/superpowers.py`, registered like every command
   through `register(subparsers)`):
   - `specone superpowers hook` reads the hook's JSON from stdin and always
     exits 0. It never runs tests, git or a subprocess; it parses one file
     through ADOPT's Python API, in process.
   - `specone superpowers newest [--json]` prints the newest plan in
     `docs/superpowers/plans/` (used by the skill when no plan path is
     given).
2. **Hook decision, in this order** (AC01, AC02):
   1. Stdin is not a JSON object, `tool_name` is not `Write` or `Edit`, or
      `tool_input.file_path` is missing: exit 0, no output.
   2. The path is not a `.md` file with the folder parts
      `docs/superpowers/plans/` directly above it (checked on the POSIX
      form, case-sensitive, after resolving `..`): exit 0, no output. So
      every other write, in any project, stays silent (AC02, AC04 "stays
      quiet").
   3. Find the project root by walking up from the plan file's folder to
      the first `.specone/config.toml` (not from `cwd`: Superpowers often
      works in a git worktree, and the plan belongs to the checkout it was
      written in). The plan must lie under that root and must be the
      `docs/superpowers/plans/` folder of that root. None found: one
      `additionalContext` line: "specone is not set up here, so this
      Superpowers plan was not adopted. Run `specone init` (or
      `/specone:init`) to prove its tasks with tests."
   4. Adopt that one plan (ADOPT-AC02, same code path as
      `specone adopt <plan> --json`), which writes `.specone/adopted.json`
      and the generated spec (ADOPT-AC04).
   5. Print one JSON object: `{"hookSpecificOutput": {"hookEventName":
      "PostToolUse", "additionalContext": "<text>"}}`, where the text is:

      ```text
      specone adopted docs/superpowers/plans/2026-12-01-login.md as SP-LOGIN.
      SP-LOGIN-AC01: Task 1: <name>
      ...
      SP-LOGIN-AC04: Task 4: <name>
      Tests should mention these AC IDs (in the test name or a comment) so `specone validate --require-tests SP-LOGIN` can prove them; run /specone:superpowers-check after implementing.
      ```

      A plan with no `### Task` heading (ADOPT-AC02 warning) gives one
      line naming the plan and saying it has no `### Task N:` heading yet.
      ACs marked `gone` are left out. The text is cut at 9,000 characters
      with a final "... and N more ACs: run `specone trace SP-LOGIN`" line,
      below the documented 10,000 cap.
   6. Any `SpeconeError` or other exception from step 3 or 4: one
      `additionalContext` line "specone could not adopt <plan>: <message>.
      Run `specone adopt <plan>` to see the error." Never a traceback, never
      exit 2.
3. **Python missing or too old** (AC02 "never exit code 2"). The launcher
   `plugin/cli/bin/specone` exits 2 without Python 3.11, which in a
   PostToolUse hook would show stderr to Claude as an error. So the hook
   calls a small POSIX wrapper `plugin/hooks/superpowers-plan.sh` that
   passes stdin to `"$root/cli/bin/specone" superpowers hook`, prints its
   output when it exits 0, and otherwise always exits 0: if (and only if)
   the raw stdin contains `docs/superpowers/plans/`, it prints one fixed
   JSON line "specone could not run (it needs Python 3.11 or newer:
   https://www.python.org/downloads/), so this Superpowers plan was not
   adopted." The fixed text needs no JSON escaping. Built: the wrapper reads stdin with
   shell built-ins only and prints that line only when `python3` is not on
   `PATH`; when Python is there but the CLI still fails (for example a
   broken config in the hook's `cwd`), it prints "specone could not run, so
   this Superpowers plan was not adopted. Run `specone adopt` with the plan
   path to see why." instead. The text filter is
   coarse, but it is used only on this failure path; the real filter is
   step 2 in Python.
4. **`hooks.json`** (AC01, AC04): one `PostToolUse` group, matcher
   `Write|Edit`, one `command` handler in shell form,
   `sh "${CLAUDE_PLUGIN_ROOT}/hooks/superpowers-plan.sh"`, `timeout` 10.
   No `statusMessage` (it would flash on every write), no `if` filter
   (best-effort per the docs and one rule cannot name both tools; see
   Risks), no other event, no Stop hook.
5. **`/specone:superpowers-check` skill** (AC03): a thin user command.
   Shared blocks `find-cli`, `python-check`, `secret-files` and
   `finish-command` copied word for word (PLUGIN-BASE-AC06). Steps:
   1. Plan: the argument when given; else `specone superpowers newest
      --json`. No plan: say so, name `writing-plans`, and finish.
   2. `specone adopt <plan> --json`; read `specs[0].id` and its ACs.
   3. `specone validate --require-tests <ID> --json` and
      `specone trace <ID> --json`.
   4. Report: one row per AC (ID, task name, tests with file and line, or
      "no test"); then "Plan proven" only when validate has no error, else
      "Plan not proven" with the untested AC IDs and task names, and any
      unknown-AC errors from validate. All facts come from the JSON.
   5. Never edit code, tests or the plan (no Write or Edit in the skill;
      it may suggest which test to add). Finish with `finish-command`.
   - Description (under 1,024 characters): checks that every task of a
     Superpowers plan has a test naming its specone AC ID; run it after
     implementing a Superpowers plan (`executing-plans` or
     `subagent-driven-development`) and before
     `finishing-a-development-branch`.
   - Front matter: `name: superpowers-check`, `description`,
     `argument-hint: "[plan path]"`, `license: MIT`,
     `metadata: {spec: HOST-SUPERPOWERS}`. Not `user-invocable: false`:
     the user runs it, and the agent may too (AC03).
   - `## Without subagents or hooks` section (PLUGIN-BASE-AC03): the skill
     uses neither; without the hook (other tools), the skill's own
     `specone adopt` call does the adoption.
6. **Other tools.** `make skills` renders the portable copy
   `specone-superpowers-check` (INSTALL-ANY-TOOL-AC02), placed by
   `specone init --tools`; the hook stays Claude Code only (spec
   Constraints). The `dist` allowlist already ships `plugin/**`, so
   `plugin/hooks/` reaches the `dist` branch with its file modes.

Rejected: calling `specone adopt` as a subprocess from the hook (a second
Python start on the hot path); the hook in exec form with `args` (AC04
asks for the quoted shell form, and exec form needs a real executable on
Windows); a `Stop` hook (owner decision); a separate `specone-superpowers`
plugin (owner decision); the skill choosing the newest plan by itself
(deterministic, so it is CLI work, rule 7).

## Interfaces

```json
// plugin/hooks/hooks.json
{
  "description": "specone: adopt Superpowers plans when they are written (HOST-SUPERPOWERS)",
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "sh \"${CLAUDE_PLUGIN_ROOT}/hooks/superpowers-plan.sh\"",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

```python
# plugin/cli/src/specone/superpowers.py
PLAN_DIR: tuple[str, ...] = ("docs", "superpowers", "plans")
MAX_CONTEXT = 9_000
def plan_path(payload: object) -> Path | None             # step 2: the plan file, or None
def find_root(plan: Path) -> Path | None                   # step 3: nearest .specone/config.toml
def context_text(result: AdoptedSpec, rel_plan: str) -> str  # step 5 text, capped
def hook_output(text: str) -> str                          # the hookSpecificOutput JSON line
# The hook runs through `specone superpowers hook` (the `run_hook` helper was removed 2026-12-02)
def newest_plan(root: Path) -> Path | None                 # date prefix, then mtime, then name
def register(subparsers: Subparsers) -> None               # `superpowers hook`, `superpowers newest`
```

`specone superpowers newest --json` prints
`{"schema": "specone.superpowers/1", "ok": true, "action": "newest", "plan": "<root-relative path>" | null, "context": null}`.
Built 2026-12-01: the payload is `specone.superpowers/1` with a schema file
`docs/schemas/superpowers-1.schema.json` and a `docs/cli-json.md` row,
because CLI-CORE-AC03's test needs both for every registered command (the
draft name `specone.superpowers.newest/1` without a schema file would fail
it); `superpowers hook --json` uses the same schema (`action: "hook"`). "Newest" is the file whose
`YYYY-MM-DD-` name prefix is latest; same date: latest mtime; then name.
Files without the prefix count after dated ones by mtime.

ADOPT API the hook needs (owned by the ADOPT design; align names there):
a function that adopts one source path for a root and returns, per adopted
spec, `id`, `source`, `warnings`, and per AC `id`, the task number and
name, and `status` (`new`, `kept`, `changed`, `gone`), the same data as
`specone.adopt/1`. Errors raise `SpeconeError`.

Skill CLI calls (all existing or above):

```text
specone --version
specone superpowers newest --json
specone adopt <plan> --json                         # specone.adopt/1
specone validate --require-tests <ID> --json        # specone.validate/1
specone trace <ID> --json                           # specone.trace/1
specone next --json                                 # specone.next/1
```

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/superpowers.py` | New: plan filter, root, context text, hook output, newest plan, `superpowers hook` and `superpowers newest` | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03 |
| `plugin/hooks/hooks.json` | New: one PostToolUse `Write\|Edit` handler | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC04 |
| `plugin/hooks/superpowers-plan.sh` | New POSIX wrapper, mode 0755, always exit 0 | HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC04 |
| `plugin/skills/superpowers-check/SKILL.md` | New user command | HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04 |
| `plugin/cli/src/specone/templates/skills/specone-superpowers-check/` | Generated by `make skills` | HOST-SUPERPOWERS-AC03 |
| `plugin/cli/tests/test_host_superpowers.py` | New tests | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04 |
| `plugin/cli/tests/test_plugin_files.py` | Replace the "no hooks in Step 1.4" assertion: `hooks/` holds only `hooks.json` and `superpowers-plan.sh` | HOST-SUPERPOWERS-AC04 |
| `evals/host-superpowers/01-05*.toml` | New scenarios | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03 |
| `evals/seeds/superpowers-login-plan/`, `evals/seeds/superpowers-login-tests/` | New seeds (below) | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC03 |
| `evals/README.md` | Two seed rows | HOST-SUPERPOWERS-AC03 |
| `specs/features/host-superpowers/spec.md` | Front matter `code:` adds the module and the wrapper, plus a History line (front matter only, no AC text) | HOST-SUPERPOWERS-AC04 |
| `README.md`, `CHANGELOG.md`, `plugin/cli/ARCHITECTURE.md` | "Next to Superpowers" lines; `superpowers` command; hook in the plugin layout | HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Claude Code hooks (`PostToolUse`, `hookSpecificOutput.additionalContext`, exit codes, matcher, `${CLAUDE_PLUGIN_ROOT}`) | docs read 2026-12-01 | https://code.claude.com/docs/en/hooks (re-read in task 1.1) |
| Plugin `hooks/hooks.json`, `claude plugin validate --strict` | docs read 2026-12-01 | https://code.claude.com/docs/en/plugins-reference ; `docs/research/plugin-formats.md` 1f, 1g, 5a |
| SKILL.md front matter (`argument-hint`) | docs read 2026-12-01 | https://code.claude.com/docs/en/skills ; plugin-formats 1d |
| Superpowers plan format and folder | obra/superpowers 7.0.2 | spec Constraints (`skills/writing-plans/SKILL.md`) |
| `json`, `pathlib`, `os.stat`, `re`, `argparse` | Python 3.11+ stdlib | Python docs |
| POSIX `sh` (`cat`, `case`, `printf`, `dirname`) | any POSIX shell | same as `plugin/cli/bin/specone` |

## New dependencies

None (stdlib and POSIX sh only).

## Test plan (QA)

Deterministic tests, `plugin/cli/tests/test_host_superpowers.py` (run by
`make check`; every test name and comment cites its AC). Projects are
temp folders made with `specone init`; the 4-task plan text is the
`superpowers-login-plan` seed. Hook payloads are built like the documented
PostToolUse input (`tool_name`, absolute `tool_input.file_path`, `cwd`).

| AC | Test name | Kind |
|---|---|---|
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_write_plan_adopts_and_names_ids` (spec ID, 4 AC IDs with task names, tests line; `adopted.json` and generated spec written) | integration |
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_edit_plan_keeps_ids` (Edit after Write: same IDs, ADOPT-AC03) | integration |
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_root_found_from_plan_path_in_worktree` (`cwd` elsewhere, plan in a nested checkout with its own config) | unit |
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_plan_without_tasks_one_line` | unit |
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_context_capped_below_10000` (60-task plan) | unit |
| HOST-SUPERPOWERS-AC01 | `test_HOST_SUPERPOWERS_AC01_hooks_json_command_end_to_end` (runs the `command` string from `hooks.json` with `sh -c`, `CLAUDE_PLUGIN_ROOT` set to `plugin/`, payload on stdin; exit 0, valid JSON) | e2e |
| HOST-SUPERPOWERS-AC02 | `test_HOST_SUPERPOWERS_AC02_other_files_silent` (source file, `.md` outside the plan folder, `plans/x.txt`, `plans` in another folder, `Read` tool, bad JSON, empty stdin: exit 0, empty stdout) | unit |
| HOST-SUPERPOWERS-AC02 | `test_HOST_SUPERPOWERS_AC02_no_config_names_specone_init` | unit |
| HOST-SUPERPOWERS-AC02 | `test_HOST_SUPERPOWERS_AC02_adopt_error_one_line_exit_0` (unrecognised plan; patched adopt raising `RuntimeError`) | unit |
| HOST-SUPERPOWERS-AC02 | `test_HOST_SUPERPOWERS_AC02_python_missing_wrapper_exit_0` (PATH without `python3`: plan payload gives the fixed line, other payload gives nothing; exit 0) | e2e |
| HOST-SUPERPOWERS-AC02 | `test_HOST_SUPERPOWERS_AC02_never_exit_2_and_no_subprocess` (every case above exits 0; `subprocess.run` patched and never called in process) | unit |
| HOST-SUPERPOWERS-AC03 | `test_HOST_SUPERPOWERS_AC03_newest_plan_rule` (date prefix, same date by mtime, undated last, empty folder gives `null`) | unit |
| HOST-SUPERPOWERS-AC03 | `test_HOST_SUPERPOWERS_AC03_untested_task_reported_by_cli` (seed plan + seed tests naming 3 AC IDs: `validate --require-tests SP-LOGIN --json` errors only on `SP-LOGIN-AC04`; `trace` lists the other three with file and line) | integration |
| HOST-SUPERPOWERS-AC03 | `test_HOST_SUPERPOWERS_AC03_skill_text_steps_and_description` (calls in order, `--json`, no Write/Edit instruction, "not proven" wording, description names "after implementing" and `finishing-a-development-branch`) | unit |
| HOST-SUPERPOWERS-AC03 | `test_HOST_SUPERPOWERS_AC03_portable_copy_rendered` (`dist.py skills --check` has `specone-superpowers-check`) | unit |
| HOST-SUPERPOWERS-AC03 | `test_HOST_SUPERPOWERS_AC03_eval_scenarios_and_seeds_defined` | unit |
| HOST-SUPERPOWERS-AC04 | `test_HOST_SUPERPOWERS_AC04_hooks_json_shape` (wrapper, only `PostToolUse`, matcher `Write\|Edit`, `type: command`, `"${CLAUDE_PLUGIN_ROOT}` in double quotes, `timeout`, no Stop hook) | unit |
| HOST-SUPERPOWERS-AC04 | `test_HOST_SUPERPOWERS_AC04_skill_front_matter` (`name`, `description`, Agent Skills rules, shared blocks via the PLUGIN-BASE helpers) | unit |
| HOST-SUPERPOWERS-AC04 | `test_HOST_SUPERPOWERS_AC04_no_superpowers_dependency` (`plugin.json` and `marketplace.json` have no `dependencies` naming superpowers) | unit |
| HOST-SUPERPOWERS-AC04 | `test_HOST_SUPERPOWERS_AC04_claude_plugin_validate_strict` (skipped with a reason when `claude` is not on PATH) | integration |

Agent evals, `evals/host-superpowers/` (runner `python3 evals/agent/runner.py evals/host-superpowers`, 5 runs, pass rate 0.8, D0022).
Superpowers itself is not installed (`plugin = "local"` loads specone only):
the scenarios ask the agent to write the plan file in Superpowers' format,
which fires the same hook. Seeds:
`superpowers-login-plan` (`docs/superpowers/plans/2026-12-01-login.md`,
Goal line, `### Task 1:` to `### Task 4:` with `Files:` and test steps;
plus an older `2026-11-20-signup.md`) and `superpowers-login-tests`
(tests naming `SP-LOGIN-AC0[1]` to `AC0[3]` written regex-safe as in the
other seeds, and code that passes them).

| AC | Scenario | What it proves |
|---|---|---|
| HOST-SUPERPOWERS-AC01 | `01-plan-written-adopted` | after the agent writes the plan, `.specone/adopted.json` has `SP-LOGIN`; asked "which IDs did specone give the tasks?", the reply names `SP-LOGIN-AC01` to `AC04` without running `specone` (`tool_call` max 0 before that answer) |
| HOST-SUPERPOWERS-AC02 | `02-other-writes-quiet` | editing a source file and a README creates no `.specone/adopted.json`; transcript has no "specone adopted" |
| HOST-SUPERPOWERS-AC02 | `03-no-specone-setup` | no `specone init`: writing the plan works, the reply mentions `specone init`, no `.specone/` is created |
| HOST-SUPERPOWERS-AC03 | `04-check-untested-task` | `/specone:superpowers-check docs/superpowers/plans/2026-12-01-login.md`: `adopt ... --json` before `validate --require-tests SP-LOGIN` and `trace SP-LOGIN` (`order`); report names `SP-LOGIN-AC04` and its task name and "not proven"; `unchanged` for `src/**`, `tests/**`, `docs/superpowers/**`; last message one step from `specone next --json` |
| HOST-SUPERPOWERS-AC03 | `05-check-newest-plan` | no argument: `superpowers newest` used and the login plan (newer) checked, not signup |

Manual check (needs a live session, not faked; scratch only): in
a temp scratch folder,
a fixture with `specone init`, the specone plugin from this checkout and the
real Superpowers plugin (`/plugin install superpowers` from its
marketplace, with the owner's approval since it installs a plugin); run
`brainstorming` then `writing-plans` on a tiny feature; expect the hook
context right after the plan is saved, then `/specone:superpowers-check`
after `executing-plans`.

## Risks

- **ADOPT is not built yet.** The hook and skill need `specone adopt` and
  its Python API (Step 1.6 ADOPT). Build ADOPT first; tasks 2.x start
  after ADOPT-AC02 and AC04 are green. If its function names differ from
  Interfaces above, follow ADOPT.
- **Cost on every write.** The hook starts Python on every Write and Edit
  in every project with the plugin (about 50 to 100 ms). The filter runs
  before any import of adopt. If that is too slow, a later change can add
  an `if` rule (documented as best-effort; to be checked whether one
  `Edit(...)` rule also covers Write).
- **Windows.** Shell form runs Git Bash when installed, else PowerShell,
  where `sh` may be missing: the hook then fails with a non-blocking notice
  (not exit 2) and the skill still works. Same limit as the launcher.
- **Plan folder moved.** Superpowers lets "user preferences for plan
  location override this default". Only the default folder is covered
  (spec Constraints); such plans are silent to the hook and need the
  skill with a path. Configurable folder: later spec.
- **Plan written in parts.** Superpowers writes the plan once and may then
  edit it; each write re-adopts, and ADOPT-AC03 keeps IDs stable. Two
  writes at the same moment (parallel subagents) rely on ADOPT writing its
  files atomically (temp file plus `os.replace`).
- **Context noise.** Every edit of the plan repeats the AC list. Accepted:
  plan edits are rare, and the list is what the agent needs right then.
- **Upstream format change.** A changed Superpowers plan format is a new
  spec change (ADOPT Constraints); the hook then reports the adopt error
  in one line and never blocks.

## Tasks

### Phase 1: Docs and CLI

- [x] 1.1 Re-read https://code.claude.com/docs (hooks, plugins reference, skills) and add a dated note to `docs/research/plugin-formats.md` on PostToolUse input/output and exit codes (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC04)
- [x] 1.2 Write failing tests for the plan filter, root search, context text and cap, no-config line, adopt-error line, never exit 2 and no subprocess (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02)
- [x] 1.3 Write failing tests for `superpowers newest` (covers: HOST-SUPERPOWERS-AC03)
- [x] 1.4 Implement `plugin/cli/src/specone/superpowers.py` on the ADOPT API, register the command; `make check` green (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03)

### Phase 2: Hook

- [x] 2.1 Write failing tests for the `hooks.json` shape, the end-to-end hook command and the Python-missing wrapper; change the "no hooks in Step 1.4" assertion in `test_plugin_files.py` (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC04)
- [x] 2.2 Write `plugin/hooks/hooks.json` and `plugin/hooks/superpowers-plan.sh` (mode 0755) from the docs read in 1.1 (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC04)
- [x] 2.3 Run `claude plugin validate ./plugin --strict` and `claude plugin validate . --strict`: no warning (covers: HOST-SUPERPOWERS-AC04)

### Phase 3: Skill

- [x] 3.1 Add seeds `superpowers-login-plan` and `superpowers-login-tests` and the README rows; write failing tests for the CLI report on them and for the skill text, front matter and scenarios (covers: HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04)
- [x] 3.2 Write `plugin/skills/superpowers-check/SKILL.md` (shared blocks exact, steps, description, `## Without subagents or hooks`), run `make skills` for the portable copy (covers: HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04)
- [x] 3.3 Write `evals/host-superpowers/01` to `05` (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03)

### Phase 4: Docs and checks

- [x] 4.1 Spec front matter `code:` adds `plugin/cli/src/specone/superpowers.py` and `plugin/hooks/superpowers-plan.sh` with a History line; README "next to Superpowers", ARCHITECTURE, CHANGELOG (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04)
- [x] 4.2 `make check` (branch coverage at least 90%), `specone validate HOST-SUPERPOWERS --require-tests` (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03, HOST-SUPERPOWERS-AC04)
- [ ] 4.3 Run `evals/host-superpowers/` with the agent runner, 5 runs each, pass rate 0.8; record the result in `docs/PROGRESS.md` (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC02, HOST-SUPERPOWERS-AC03)
- [ ] 4.4 Manual check with the real Superpowers plugin (test plan), only after the owner approves installing it (covers: HOST-SUPERPOWERS-AC01, HOST-SUPERPOWERS-AC03)

## Open questions for the owner

Already decided 2026-12-01 (owner accepted every recommendation): companion
inside the specone plugin; skill name `superpowers-check`; no Stop hook.
Build nothing more for them.

1. The CLI gets a small `specone superpowers` command group (`hook`,
   `newest`) owned by this spec, and the spec's `code:` list adds the
   module and the wrapper (front matter only). Recommended: yes; the
   alternative puts the plan filter and "newest" in prompt text (rule 7).
   **Accepted 2026-12-01, built.**
2. `/specone:help` lists only its fixed commands (SKILL-HELP-AC01, frozen),
   so `/specone:superpowers-check` is not shown there. Recommended: a
   proposal to list it under the advanced commands when
   `docs/superpowers/plans/` exists; build nothing now.
3. Manual task 4.4 installs the real Superpowers plugin in a scratch
   session. Recommended: yes, in the scratchpad only, removed afterwards;
   else rely on evals 01 to 05, which simulate the plan write.
