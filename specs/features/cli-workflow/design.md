# Design: Workflow commands: new, lane, testrun, guards, status (CLI-WORKFLOW)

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

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `subprocess.Popen(start_new_session=True)`, `communicate(timeout=)`, `TimeoutExpired` | Python 3.11+ stdlib | Python docs (the "kill and communicate again" pattern) |
| `os.killpg`, `signal.SIGKILL` (POSIX), `CREATE_NEW_PROCESS_GROUP` (Windows) | Python 3.11+ stdlib | Python docs |
| `getpass.getuser`, `datetime.UTC` | Python 3.11+ stdlib | Python docs (`datetime.UTC` added in 3.11) |
| `specone.approve.ac_hash`, `specone.findings.open_blockers`, `specone.trace.find_ac_refs`, `specone.validate.validate` | this repo | sibling designs and `ARCHITECTURE.md` |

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

## Risks

- `shell=True` runs the configured or given command through the shell.
  That is the feature (the user's own command); nothing else is run.
- `lane full` on a spec already in the full lane does not move it back to
  `approved` (only a quick-to-full switch replans, D0017).
- The red/green window skips returns from `blocked`, so blocking does not
  erase recorded runs.
- When CLI-INIT ships `specone/templates/feature-spec.md`, the fixer may
  switch `SPEC_TEMPLATE` to read it; the sync test guards drift until then.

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

Edge and failure cases covered beyond the ACs' main path:

- `--timeout 0` and `--timeout x` exit 2.
- Output over 4,000 characters keeps only the tail.
- `testrun` outside git stores `commit: null`, `dirty: null`.
