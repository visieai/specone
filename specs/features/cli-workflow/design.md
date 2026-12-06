# Design: Workflow commands: new, lane, testrun, guards, status (CLI-WORKFLOW)

## Host plan

None.

## Approach

Two modules. `workflow.py` holds `specone new`, `specone lane`, `specone
testrun`, three state guards (plan, red-before-green, done) and small
helpers others reuse (`design.md` parsing, app lookup, config ints, git).
`status.py` holds `specone status`. Both follow the Step 1.2 contract in
`specs/features/cli-state/design.md`; guards plug in with
`state.register_guard`.

Rejected: reading the spec template from `specone/templates/` (owned by
CLI-INIT, built in parallel); the template text is a constant here, and a
test keeps it equal to `plugin/templates/feature-spec.md`. Rejected: `subprocess.run(
timeout=...)` for test runs (with `shell=True` a grandchild keeps the pipe
open and the call hangs); a new process group is killed instead.

### Fix 2026-12-06 (D0051)

Four gaps from the 2026-12-06 History line (AC02, AC03, AC04), all in
`workflow.py` plus one record in `findings.py`:

- **A9 (AC02):** `run_lane` quick: `quick.max_files` actual = max of
  `--estimated-files` and `len(branch_files(...))` (workflow.py:1168, the
  AC08 count; None outside git, so only the estimate is used then). A lane
  change that is not a move appends a history entry `{from: S, to: S, note:
  "lane quick"|"lane full", rework: false, forced: false}` (same keys as
  state.py:677), only when the lane really changes. The quick-to-full
  switch already logs via `apply_move`.
- **A2 (AC03):** new `dirty_feature_files(project, spec) -> list[str] | None`
  = `context.changed_files(project, None)` (context.py:896: uncommitted and
  untracked changes, without `not_feature_file`, tools.py:245) minus the
  spec's own folder, shared with `branch_files`. The spec folder holds
  `state.json`, `metrics.json` and `review.sarif`, which specone writes, so
  they never count. `testrun` stores `dirty = bool(that list)` (None outside
  git) in place of the porcelain check at workflow.py:1452. `findings add`
  (findings.py:820) computes it the same way and passes `dirty=` to `_add`,
  which keeps `last_review.dirty_lenses` (lenses whose latest end review was
  dirty; a clean review removes its lens). Checks: `verify_problems` /
  `_check_problems` ignore runs with `dirty is True`; `review_at_head`
  treats a lens in `dirty_lenses` as missing; `_done_guard` adds
  `done_uncommitted` (forceable, names up to 5 files and "and N more")
  while the list is non-empty.
- **A6 (AC03):** `_done_guard` refuses `done_test_missing` (forceable) when
  `configured_tests` (workflow.py:435) is empty and `app_check`
  (workflow.py:420) is None, and skips `done_verify_missing` in that case.
  `verify_problems` returns the same problem there, so `next`
  (context.py:640) never offers done.
- **A10 (AC04):** `not_started(exit_code, output) -> bool`: exit in
  `NOT_RUN_EXIT_CODES` (workflow.py:1327), or `NOT_STARTED_RE` matches
  `command not found` or `cd: ...: No such file or directory`. `matched` is
  False for every phase when it is true. `_run_notes` uses it.

Rejected: a new run field `feature_dirty` (the run record sits in 6 schemas
with `additionalProperties: false`; nothing reads `dirty` today). Rejected:
per-lens `{commit, dirty}` objects in `lenses` (changes the shape other
readers parse). Rejected: a separate lane-history list (the history already
carries notes).

## Architecture

- **Components:** `workflow.py` (AC01 to AC05), `status.py` (AC06);
  schemas `new-1`, `lane-1`, `testrun-1`, `status-1` (written).
- **Interfaces (`workflow.py`):**

```python
SPEC_TEMPLATE: str          # exact copy of plugin/templates/feature-spec.md
QUICK_DEFAULTS = {"max_acs": 2, "max_apps": 1}
DEFAULT_TIMEOUT_S = 900
OUTPUT_TAIL_CHARS = 4000
TASK_RE = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(?:(\d+(?:\.\d+)*)\s+)?(.*\S)\s*$")

@dataclass(frozen=True)
class Task:   id: str | None; text: str; done: bool; line: int; covers: list[str]
              def to_dict(self) -> dict[str, Any]
@dataclass(frozen=True)
class Design: path: Path; rel_path: str; tasks: list[Task]
              tasks_text: str                       # lines of "## Tasks" up to the next "## "
              files: list[tuple[str, list[str]]]    # "## Files to change" rows: (path, AC IDs)
              @property done -> int; @property total -> int
              def next_task(self) -> Task | None    # first not done

def load_design(spec: Spec) -> Design | None        # spec dir/design.md; None when missing
    # covers = trace.find_ac_refs(task text); files: table rows "| `path` | ... | ACs |",
    # first cell with backticks removed, AC IDs via find_ac_refs on the last cell;
    # header and |---| rows skipped
def config_int(project: Project, section: str, key: str, default: int) -> int
    # project.config[section][key]; non-int (or bool) -> SpeconeError naming "[section] key"
def app_for(project: Project, spec: Spec) -> dict[str, Any] | None
    # first name in spec.list_field("app") found in config["apps"] (list of tables);
    # no app field and exactly one [[apps]] -> that one; else None
def git(root: Path, *args: str) -> str | None
    # subprocess.run(["git", *args], cwd=root, capture_output, text, timeout=10);
    # None on OSError, timeout or non-zero exit; stdout stripped
def changed_acs(spec: Spec, state: StateData) -> list[str]
    # IDs whose approve.ac_hash differs from approval["ac_hashes"]; all when no approval
register_guard(_plan_guard); register_guard(_red_green_guard); register_guard(_done_guard)
def register(subparsers: Subparsers) -> None        # "new", "lane", "testrun"
def run_new / run_lane / run_testrun(args, project) -> Result
```

- **`specone new <ID> --title T [--owner NAME] [--app NAME]` (AC01):** ID must
  match `spec.SPEC_ID_RE` with root length `SPEC_ID_MIN_LEN..MAX_LEN`, else
  `SpeconeError("invalid spec id ...(D0010)")`. Title non-empty, one line.
  Refuse (`SpeconeError`, exit 1) when `specs_dir/<id-lower>/` exists, any
  loaded spec has that id, or `<spec folder>/state.json` exists. Nothing is
  written before all checks pass. Writes `spec.md` from `SPEC_TEMPLATE`
  (`{{ID}}`, `{{TITLE}}`, `{{OWNER}}` = `--owner` or `getpass.getuser()` or
  `"unknown"`, `{{APP}}` = `--app` or the only `[[apps]]` name or `""`,
  `{{DATE}}` = UTC date), then `state.create_state(..., by=owner)`. If the
  state write fails, the new `spec.md` is removed. Payload `specone.new/1`:
  `{"id", "file", "state_file", "state": "draft", "lane": "full"}`.
- **`specone lane <id> quick|full [--by NAME]` (AC02):**
  - `quick`: refused (exit 1, `Refusal("lane_too_late", ..., False)`) when
    state is not in `draft`, `spec_review`, `approved`, `planned`. Limits:
    `changed = changed_acs(spec, state)`; `apps = spec.list_field("app")`.
    `len(changed) > config_int("quick", "max_acs", 2)` → exceeded entry
    `{"limit": "quick.max_acs", "max", "actual"}`; same for
    `quick.max_apps`. Any exceeded → exit 1, nothing written. Otherwise
    `update_state` sets `lane = "quick"`.
  - `full`: always exit 0. When the stored lane was `quick` and the state is
    `implementing` or `verifying`: `apply_move(project, spec, "approved",
    by=..., note="lane switch", via="lane", check_guards=False, mutate=set
    lane full)` (table allows it in the quick lane; rework, approval kept).
    Otherwise `update_state` sets `lane = "full"` (no history entry).
  - Payload `specone.lane/1`: `{"id", "lane", "previous_lane",
    "changed_acs", "exceeded", "refusals", "moved_to": "approved"|null,
    "state"}`.
- **`specone testrun <id> --phase red|green|verify [--cmd C] [--timeout S]`
  (AC04):** `--timeout` positive int (else exit 2). `app = app_for(...)`;
  command = `--cmd` or `app["test"]`; none → `UsageError("no test command
  for app '<name>': set [[apps]].test in .specone/config.toml or pass
  --cmd")` (exit 2; app name `"(none)"` when no app). cwd = `root /
  app["path"]` (or root). `commit = git(root, "rev-parse", "HEAD")`; `dirty
  = git(root, "status", "--porcelain")` → `bool(out)`, `None` outside git.
  `started_at = now_iso()`, `move_index = len(state["history"])` read
  before running. Run `subprocess.Popen(command, shell=True, cwd=cwd,
  stdout=PIPE, stderr=STDOUT, start_new_session=True)` (Windows:
  `creationflags=CREATE_NEW_PROCESS_GROUP`), `communicate(timeout=S)`; on
  `TimeoutExpired`: `os.killpg(proc.pid, SIGKILL)` (Windows `proc.kill()`),
  `communicate()`, `timed_out=True`, `exit_code=None`. Output decoded UTF-8
  with `errors="replace"`, last 4,000 characters. `matched`: red = not
  timed out and exit code != 0; green/verify = exit code == 0. Run dict as
  in the state-file contract; appended with `update_state`. Exit 0 when
  `matched`, else 1. Payload `specone.testrun/1`: `{"id", "run"}`. Text
  mode prints the tail on failure. Never installs anything.
- **Guards:**
  - `_plan_guard` (AC03): lane `full` and `move.to in ("planned",
    "implementing")`: no `design.md` → `Refusal("plan_missing", "design.md
    is missing", True)`; else AC IDs of the spec not mentioned by
    `find_ac_refs` in `tasks_text` → `Refusal("plan_missing", "design.md
    Tasks does not mention: X, Y", True)`.
  - `_red_green_guard` (AC05): `move.frm == "implementing"` and `move.to in
    ("reviewing", "verifying")`. `start` = index+1 of the last history
    entry with `to == "implementing"` and `from != "blocked"` (0 if none).
    Runs with `move_index >= start` and phase red/green only: need a red
    run with `matched` followed (later in the list) by a green run with
    `matched`. Else `Refusal("red_green_missing", "record a failing red
    run, then a passing green run, since entering implementing", True)`.
  - `_done_guard` (AC03): `move.to == "done"`: errors from
    `validate.validate(project, [spec.id], require_tests=True)` with
    `spec_id == spec.id` or `file == spec.rel_path` → `Refusal(
    "done_validate", "<n> validation error(s): code1, code2", True)`.
- **Interfaces (`status.py`, AC06):**

```python
WAITING = ("blocked_question", "developer_review", "approval", "open_blockers", "none")
def waiting_for(spec: Spec, state: StateData) -> str
    # first that applies: state blocked; spec_review and review-request.md beside
    # spec.md; spec_review; findings.open_blockers(spec) non-empty; "none"
def spec_status(project: Project, spec: Spec, tested: set[str]) -> dict[str, Any]
def status_rows(project: Project) -> list[dict[str, Any]]
    # every loaded spec with an id, load_specs order; one trace.scan_tests call
def register(subparsers: Subparsers) -> None        # "status"
def run(args: argparse.Namespace, project: Project) -> Result
```

  Row: `{"id", "title", "status" (front matter, may be null), "state",
  "lane", "acs" (ACs with id), "tested_acs", "open_questions"
  (len(approve.open_questions)), "tasks_done", "tasks_total" (null without
  design.md), "waiting_for"}`. Payload `specone.status/1` `{"specs": [...]}`,
  always exit 0 (a broken state file raises `SpeconeError`). Text: one line
  per spec `ID  state  lane  tested/acs  waiting_for`; "no specs" when empty.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/workflow.py` | New: new, lane, testrun, guards, helpers | CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC05 |
| `plugin/cli/src/specone/status.py` | New: status command | CLI-WORKFLOW-AC06 |
| `plugin/cli/tests/test_workflow.py` | New tests | CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC05, CLI-WORKFLOW-AC06 |
| `docs/schemas/new-1`, `lane-1`, `testrun-1`, `status-1` `.schema.json` | Written by the architect; keep in sync | CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC06 |
| `plugin/cli/src/specone/workflow.py` (fix D0051) | lane file count and lane history; `dirty_feature_files`; `not_started`; done guard, verify and review dirty checks | CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04 |
| `plugin/cli/src/specone/findings.py` (fix D0051) | `findings add` passes `dirty`; `_add` keeps `last_review.dirty_lenses` | CLI-WORKFLOW-AC03 |
| `plugin/cli/src/specone/context.py` (fix D0051) | `uncommitted_files` (status plus changed files hidden by index flags), shared `_status_paths` | CLI-WORKFLOW-AC03 |
| `docs/schemas/findings-scope-1.schema.json` (fix D0051) | `last_review.dirty_lenses` (array of strings) | CLI-WORKFLOW-AC03 |
| `plugin/cli/tests/test_workflow.py`, `plugin/cli/tests/test_findings.py` (fix D0051) | New tests | CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `subprocess.Popen(start_new_session=True)`, `communicate(timeout=)`, `TimeoutExpired` | Python 3.11+ stdlib | Python docs (the "kill and communicate again" pattern) |
| `os.killpg`, `signal.SIGKILL` (POSIX), `CREATE_NEW_PROCESS_GROUP` (Windows) | Python 3.11+ stdlib | Python docs |
| `getpass.getuser`, `datetime.UTC` | Python 3.11+ stdlib | Python docs (`datetime.UTC` added in 3.11) |
| `specone.approve.ac_hash`, `specone.findings.open_blockers`, `specone.trace.find_ac_refs`, `specone.validate.validate` | this repo | sibling designs and `ARCHITECTURE.md` |
| `re.compile(..., re.MULTILINE)` (fix D0051) | python >=3.11 | stack.md; `NOT_STARTED_RE` in plugin/cli/src/specone/workflow.py |
| `context.changed_files`, `tools.not_feature_file` (fix D0051) | this repo | code in plugin/cli/src/specone/context.py:896, plugin/cli/src/specone/tools.py:245 |

## New dependencies

None.

## Tasks

### Phase 1: New and lane

- [x] 1.1 Write failing tests: `new LOGIN --title "Sign in"` writes `specs/features/login/spec.md` (passes `specone validate` format checks) and a `draft`/`full` state file; `new login`, `new A`, and an existing ID exit 1 with no file written; template equals `plugin/templates/feature-spec.md` (covers: CLI-WORKFLOW-AC01)
- [x] 1.2 Implement `SPEC_TEMPLATE` and `specone new` (covers: CLI-WORKFLOW-AC01)
- [x] 1.3 Write failing tests: `lane quick` with 3 changed ACs or 2 apps exits 1 naming each limit; with 1 changed AC since approval succeeds; `lane full` from quick `implementing` moves to `approved`, rework, note `lane switch`, approval kept (covers: CLI-WORKFLOW-AC02)
- [x] 1.4 Implement `changed_acs`, `config_int`, `specone lane` (covers: CLI-WORKFLOW-AC02)

### Phase 2: Guards and test runs

- [x] 2.1 Write failing tests: full lane `approved -> planned` without `design.md`, and with a Tasks section missing an AC, exits 1 listing the missing IDs; `verifying -> done` with an untested AC exits 1 (covers: CLI-WORKFLOW-AC03)
- [x] 2.2 Implement `load_design`, `_plan_guard`, `_done_guard` (covers: CLI-WORKFLOW-AC03)
- [x] 2.3 Write failing tests with `--cmd` using `sys.executable -c ...`: red failing exits 0 and stores every field; green failing exits 1; no command exits 2 naming `[[apps]].test`; `--timeout 1` on a sleeping command records `timed_out` and exits 1; config `[[apps]] test` runs in the app path (covers: CLI-WORKFLOW-AC04)
- [x] 2.4 Implement `app_for`, `git`, `specone testrun` (covers: CLI-WORKFLOW-AC04)
- [x] 2.5 Write failing tests: `implementing -> reviewing` refused with no runs, with only green, with green before red, with runs from before re-entering implementing, and with verify runs only; allowed after red then green (covers: CLI-WORKFLOW-AC05)
- [x] 2.6 Implement `_red_green_guard` (covers: CLI-WORKFLOW-AC05)

### Phase 3: Status

- [x] 3.1 Write failing tests: `status --json` matches `status-1` with all fields, tasks null without design.md, each `waiting_for` value; empty project gives `specs: []`, exit 0 (covers: CLI-WORKFLOW-AC06)
- [x] 3.2 Implement `status.py` (covers: CLI-WORKFLOW-AC06)
- [x] 3.3 Run own tests, ruff and mypy (covers: CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC05, CLI-WORKFLOW-AC06)
- [x] 3.4 Existing tests cover the size check, the quick-lane check and the spec's branch (`test_workflow.py`, `test_branch.py`) (covers: CLI-WORKFLOW-AC07, CLI-WORKFLOW-AC08, CLI-WORKFLOW-AC09)

### Phase 4: Fix 2026-12-06 (D0051)

- [x] 4.1 Write failing tests: `lane quick` on a branch with more changed feature files than `quick.max_files` exits 1 naming `quick.max_files` with no `--estimated-files` and with a smaller one; outside git only the estimate counts; `lane quick` then `lane full` (before implementing) each add one history entry noted `lane quick` / `lane full` with from == to; `lane full` on a full spec adds none (covers: CLI-WORKFLOW-AC02)
- [x] 4.2 Write failing tests: a red, green or verify run of `sh -c 'exit 127'`, of `exit 126`, of `nosuchcmd-xyz; true` (output `command not found`, exit 0) and of `cd missing-dir && true` never matches; a normal failing red and passing green still match (covers: CLI-WORKFLOW-AC04)
- [x] 4.3 Write failing tests: `verifying -> done` refused `done_test_missing` with no spec `test`, app `test` or `check`; a verify run recorded with an uncommitted feature file has `dirty` true and does not count; an untracked change to `.specone/**`, `__pycache__`, the spec's `state.json` or `review.sarif` leaves `dirty` false; an end review added while a feature file is uncommitted puts its lens in `last_review.dirty_lenses` and `done_review_missing` names it, and a clean re-review clears it; done refused `done_uncommitted` naming the file while a feature file is uncommitted (covers: CLI-WORKFLOW-AC03)
- [x] 4.4 Lane: in `run_lane` quick, `quick.max_files` actual = max of `--estimated-files` and `len(branch_files)`; append a from == to history entry inside the `update_state` lambda when the lane changes (covers: CLI-WORKFLOW-AC02; reuse: `branch_files` (plugin/cli/src/specone/workflow.py:1168), history entry keys as in `apply_move` (plugin/cli/src/specone/state.py:677))
- [x] 4.5 Testrun: add `dirty_feature_files` (shared spec-folder filter with `branch_files`) and set `dirty` from it in place of the porcelain check; add `NOT_STARTED_RE` and `not_started` and use it in `matched` for every phase and in `_run_notes` (covers: CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04; reuse: `changed_files` (plugin/cli/src/specone/context.py:896), `NOT_RUN_EXIT_CODES` (plugin/cli/src/specone/workflow.py:1327))
- [x] 4.6 Guards and review record: `verify_problems`/`_check_problems` skip runs with `dirty is True` and report a missing test command; `review_at_head` treats lenses in `dirty_lenses` as missing; `_done_guard` adds `done_test_missing` and `done_uncommitted`; `findings add` (findings.py:820) passes `dirty=` (lazy import of `dirty_feature_files`) and `_add` (findings.py:943) keeps `dirty_lenses`; add `dirty_lenses` to `findings-scope-1.schema.json` (covers: CLI-WORKFLOW-AC03; reuse: `configured_tests` (plugin/cli/src/specone/workflow.py:435), `app_check` (plugin/cli/src/specone/workflow.py:420), `review_at_head` (plugin/cli/src/specone/workflow.py:702))
- [ ] 4.7 Run `make check` (covers: CLI-WORKFLOW-AC01, CLI-WORKFLOW-AC02, CLI-WORKFLOW-AC03, CLI-WORKFLOW-AC04, CLI-WORKFLOW-AC05, CLI-WORKFLOW-AC06, CLI-WORKFLOW-AC07, CLI-WORKFLOW-AC08, CLI-WORKFLOW-AC09; reuse: `check` target (Makefile:45))

## Risks

- `shell=True` runs the configured or given command through the shell.
  That is the feature (the user's own command); nothing else is run.
- `lane full` on a spec already in the full lane does not move it back to
  `approved` (only a quick-to-full switch replans, D0017).
- The red/green window skips returns from `blocked`, so blocking does not
  erase recorded runs.
- When CLI-INIT ships `specone/templates/feature-spec.md`, the fixer may
  switch `SPEC_TEMPLATE` to read it; the sync test guards drift until then.

- (D0051) Lane history entries have from == to and occur only before
  implementing (or for a quick spec outside implementing/verifying), so the
  red/green and verify windows never see them as entering those states.
- (D0051) Runs recorded before the fix with the old `dirty` true stop
  counting for verify (rerun verify). Reviews recorded before the fix have
  no `dirty_lenses` and count as clean.
- (D0051) An uncommitted `spec.md` or `design.md` is in the spec folder, so
  it is not a feature file; `spec_sha256` and the approval hashes still
  catch a changed spec.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-WORKFLOW-AC01 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC01_new_writes_spec_and_state` | integration |
| CLI-WORKFLOW-AC01 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC01_bad_or_existing_id_writes_nothing` | integration |
| CLI-WORKFLOW-AC01 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC01_template_matches_repo_template` | unit |
| CLI-WORKFLOW-AC02 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC02_quick_limits_named` | integration |
| CLI-WORKFLOW-AC02 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC02_quick_counts_changed_acs_only` | integration |
| CLI-WORKFLOW-AC02 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC02_full_switch_moves_back_to_approved` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC03_plan_guard_lists_missing_acs` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC03_done_guard_requires_tests` | integration |
| CLI-WORKFLOW-AC04 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC04_run_recorded_with_all_fields` | integration |
| CLI-WORKFLOW-AC04 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC04_exit_code_matches_phase` | integration |
| CLI-WORKFLOW-AC04 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC04_no_command_is_usage_error` | integration |
| CLI-WORKFLOW-AC04 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC04_timeout_recorded` | integration |
| CLI-WORKFLOW-AC05 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC05_red_then_green_required` | integration |
| CLI-WORKFLOW-AC05 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC05_verify_runs_do_not_count` | integration |
| CLI-WORKFLOW-AC06 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC06_status_fields_and_schema` | integration |
| CLI-WORKFLOW-AC06 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC06_waiting_for_order` | integration |
| CLI-WORKFLOW-AC06 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC06_no_specs_empty_list` | integration |
| CLI-WORKFLOW-AC02 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC02_quick_counts_branch_files` | integration |
| CLI-WORKFLOW-AC02 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC02_lane_changes_recorded_in_history` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC03_done_refused_without_a_test_command` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC03_dirty_verify_run_does_not_count` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC03_done_refused_while_feature_files_uncommitted` | integration |
| CLI-WORKFLOW-AC03 | `tests/test_findings.py` | `test_CLI_WORKFLOW_AC03_dirty_end_review_lens_does_not_count` | integration |
| CLI-WORKFLOW-AC04 | `tests/test_workflow.py` | `test_CLI_WORKFLOW_AC04_not_started_never_matches` | integration |

Edge and failure cases covered beyond the ACs' main path:

- `--timeout 0` and `--timeout x` exit 2.
- Output over 4,000 characters keeps only the tail.
- `testrun` outside git stores `commit: null`, `dirty: null`.
