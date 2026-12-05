# Design: Pipeline state machine (CLI-STATE)

## Approach

`state.py` owns the state file `<spec folder>/state.json`, the transition
table, the lock, the atomic write, and one function every move goes
through: `apply_move`. Guards that need other modules (approval, findings,
plan, red/green, done) are **registered** with `register_guard` by those
modules at import time, the same pattern as `validate.register_check`
(`cli._commands()` imports every module, D0028). `state.py` never imports
`approve`, `findings` or `workflow`.

This file also holds the **Step 1.2 contract** shared by CLI-STATE,
CLI-FINDINGS, CLI-APPROVE, CLI-WORKFLOW, CLI-METRICS and CLI-CONTEXT
(module order, helpers, file formats). The other five designs build on it.

Rejected: a state class hierarchy or TypedDicts (plain `dict[str, Any]` is
enough, D0021); `O_EXCL` lock files (a crash leaves a lock behind; Phase 1
has no stale-lock recovery, so we use `fcntl.flock`, released by the OS on
exit); timestamps to order runs and moves (ties at one-second resolution;
`move_index` is used instead).

## Step 1.2 contract

### Module order (imports only point down; extends ARCHITECTURE.md)

| Module | Spec | Imports (new modules only) |
|---|---|---|
| `context.py` | CLI-CONTEXT (`context`, `next`, `handoff`) | status, workflow, approve, findings, state |
| `status.py` | CLI-WORKFLOW-AC06 (`status`) | workflow, approve, findings, state |
| `metrics.py` | CLI-METRICS (`metrics add/record`) | findings, state |
| `workflow.py` | CLI-WORKFLOW-AC01..05 (`new`, `lane`, `testrun`, plan/red-green/done guards) | approve, state |
| `approve.py` | CLI-APPROVE (`approve`, stale and untested checks/guards) | state |
| `findings.py` | CLI-FINDINGS (`findings add/waive`, blocker guard) | state |
| `state.py` | CLI-STATE (`state get/set/list`, lock, guard registry) | none |

All may import the Step 1.1 modules (`command`, `project`, `secrets`,
`spec`, `frontmatter`, `validate`, `trace`). `validate.py` and `trace.py`
never import a Step 1.2 module.

### Shared conventions

- Spec lookup for every `<id>` argument: `state.find_spec(project, arg)`.
  Unknown → `SpeconeError("unknown spec: <arg>; known IDs: A, B")` (exit 1;
  CLI-CONTEXT-AC02 relies on the list).
- Time: `state.now_iso()` → UTC, seconds, `Z` suffix:
  `2026-12-01T10:00:00Z`.
- Paths in payloads: POSIX, relative to the project root (`spec.relative`).
- Every file specone writes under `.specone/` and `review.sarif` is written
  with `state.write_json_atomic` (or `write_text_atomic`) while holding
  `state.locked(path)`.
- Spec IDs in file names are the exact spec ID (`PWRESET.json`).
- New commands return `Result`; refusals are exit 1 with the reasons in
  the payload (`refusals`); missing/bad input that prevents any result
  raises `SpeconeError` (1) or `UsageError` (2).
- Refusal shape (every guard): `{"code": str, "message": str,
  "forceable": bool}`.

## Architecture

- **Components:** `plugin/cli/src/specone/state.py` (AC01 to AC05);
  `plugin/cli/tests/flow_support.py` (shared fixtures for all six Step 1.2
  test files); `docs/schemas/state-1`, `state-list-1`, `move-1`
  (already written).
- **Flow (`state set`):** `run` → `find_spec` → `apply_move` → lock →
  `load_state` → table check → guards → write → unlock → `Result`.
- **Data: state file** `<spec folder>/state.json` (public contract, D0011):

```json
{"schema_version": 1, "id": "PWRESET", "state": "implementing", "lane": "full",
 "approval": {"by": "anna", "at": "2026-12-01T10:00:00Z", "hash": "<sha256 hex>",
              "ac_hashes": {"PWRESET-AC01": "<sha256 hex>"}},
 "blocked_from": null, "question": null,
 "runs": [{"phase": "red", "command": "pytest", "cwd": "apps/api", "exit_code": 1,
           "timed_out": false, "matched": true, "commit": "abc123" , "dirty": true,
           "duration_s": 1.234, "started_at": "...Z", "output_tail": "...",
           "move_index": 5}],
 "history": [{"from": "planned", "to": "implementing", "at": "...Z", "by": "specone",
              "note": "start", "rework": false, "forced": false}]}
```

  `runs` items are written by CLI-WORKFLOW-AC04 (`move_index` =
  `len(history)` when the run started). `approval` by CLI-APPROVE-AC01.
  `history[0].from` is `null` for the entry `specone new` writes. A missing
  file means the default state: `draft`, lane `full`, everything else
  null/empty.

- **Interfaces (`state.py`):**

```python
STATE_DIR = Path(".specone") / "state"
SCHEMA_VERSION = 1
STATES = ("draft", "spec_review", "approved", "planned", "implementing",
          "reviewing", "verifying", "done", "blocked", "cancelled")
ACTIVE = frozenset(STATES) - {"blocked", "cancelled", "done"}
LANES = ("full", "quick")
FORWARD: frozenset[tuple[str, str]]   # draft>spec_review>approved>planned>implementing>reviewing>verifying>done
QUICK_FORWARD: frozenset[tuple[str, str]]   # (approved, implementing), (implementing, verifying)
BACKWARD: frozenset[tuple[str, str]]  # rework table, brief section 5:
    # (spec_review, draft); (approved|planned|implementing|reviewing|verifying, spec_review);
    # (reviewing|verifying, implementing); (implementing, planned); (done, draft)
QUICK_BACKWARD: frozenset[tuple[str, str]]  # (implementing, approved), (verifying, approved)
StateData = dict[str, Any]

@dataclass(frozen=True)
class Refusal:
    code: str; message: str; forceable: bool
    def to_dict(self) -> dict[str, Any]

@dataclass(frozen=True)
class Move:                       # what a guard sees
    project: Project; spec: Spec; state: StateData   # state BEFORE the move
    frm: str; to: str
    via: str                      # "state" | "approve" | "lane"

Guard = Callable[[Move], Iterable[Refusal]]
def register_guard(fn: Guard) -> Guard          # idempotent, usable as decorator

@dataclass(frozen=True)
class MoveResult:
    moved: bool; frm: str; to: str; rework: bool; forced: bool
    refusals: list[Refusal]; allowed: list[str]; state: StateData   # state after (or unchanged)

def now_iso() -> str
def find_spec(project: Project, arg: str) -> Spec             # see conventions
def state_path(project: Project, spec_id: str) -> Path        # root/<spec folder>/state.json
def default_state(spec_id: str) -> StateData
def load_state(project: Project, spec_id: str) -> StateData
    # missing -> default_state; invalid JSON / not an object / schema_version != 1 /
    # unknown state or lane -> SpeconeError("state file <rel>: <why>") exit 1. No lock.
def allowed_moves(state: StateData) -> list[str]   # table only, in STATES order
def is_rework(frm: str, to: str) -> bool           # (frm, to) in BACKWARD | QUICK_BACKWARD
@contextmanager
def locked(path: Path) -> Iterator[None]
    # opens <path>.lock (mkdir parents, mode "a"), fcntl.flock(LOCK_EX) blocking,
    # releases on exit; lock file is never deleted. On Windows (sys.platform ==
    # "win32") msvcrt.locking(LK_LOCK) in a retry loop.
def write_json_atomic(path: Path, data: object) -> None
    # json.dumps(indent=2, sort_keys=False) + "\n" -> tempfile.mkstemp(dir=path.parent,
    # prefix=path.name, suffix=".tmp") -> write, flush, os.fsync -> os.replace.
    # Temp file removed on failure.
def write_text_atomic(path: Path, text: str) -> None  # same, for text
def update_state(project: Project, spec_id: str,
                 fn: Callable[[StateData], None]) -> StateData
    # lock, load, fn(state) mutates, write; returns the written state
def create_state(project: Project, spec_id: str, *, by: str) -> StateData
    # used by `specone new`: default + history [{"from": None, "to": "draft", note "created"}]
def apply_move(project: Project, spec: Spec, to: str, *, by: str, note: str = "",
               force: bool = False, question: str | None = None, via: str = "state",
               check_guards: bool = True,
               mutate: Callable[[StateData], None] | None = None) -> MoveResult
def state_payload(state: StateData) -> dict[str, Any]   # state minus schema_version
def register(subparsers: Subparsers) -> None            # "state" with get/set/list
def run(args: argparse.Namespace, project: Project) -> Result
```

  `allowed_moves(state)`: `cancelled` → `[]`; `done` → `["draft"]`;
  `blocked` → `[blocked_from, "cancelled"]`; active S → every `to` with
  `(S, to)` in `FORWARD | BACKWARD`, plus `QUICK_FORWARD | QUICK_BACKWARD`
  when lane is `quick`, plus `blocked` and `cancelled`.

  `apply_move` steps, all under `locked(state_path)`:
  1. `state = load_state(...)`; `frm = state["state"]`; `allowed =
     allowed_moves(state)`.
  2. `to not in allowed` → `MoveResult(moved=False, refusals=[Refusal(
     "not_allowed", "cannot move <ID> from <frm> to <to>; allowed: ...",
     False)])`, nothing written. Guards are not run.
  3. If `check_guards`: run every registered guard with `Move(...)`;
     collect refusals, sort by `code`. `blocking = [r for r in refusals if
     not (force and r.forceable)]`. Any blocking → `moved=False`, nothing
     written.
  4. Append history `{"from", "to", "at", "by", "note", "rework":
     is_rework(frm, to), "forced": force and bool(refusals)}`; set
     `state["state"] = to`.
  5. `to == "blocked"`: `blocked_from = frm`, `question = question`.
     Leaving `blocked`: both set to `None`.
  6. `to == "spec_review"`: `approval = None` (CLI-APPROVE-AC02; tested in
     `test_approve.py`).
  7. `mutate(state)` if given; `write_json_atomic`.

- **CLI:**
  - `specone state get <id>` → `specone.state/1` (`state_payload`), exit 0.
  - `specone state list` → `specone.state-list/1` `{"specs": [state_payload]}`
    for every loaded spec that has an `id`, in `load_specs` order (no file
    → default state).
  - `specone state set <id> <state> [--by NAME] [--note TEXT] [--question
    TEXT] [--force]`. `<state>` uses `choices=STATES` (bad name → exit 2).
    `--by` default `"specone"`, `--note` default `""`. `blocked` without
    `--question` → `UsageError` (exit 2); `--question` with another state →
    `UsageError`. `--force` with an empty `--note` → `UsageError`
    (CLI-APPROVE-AC04). Payload `specone.move/1`: `{"id", "from", "to",
    "moved", "rework", "forced", "refusals", "allowed", "state"}`; exit 0
    when moved, else 1. Text: `PWRESET: approved -> planned` or `refused:
    <message>` lines plus `allowed: a, b`.
- **Errors and limits:** a broken state file is never overwritten (the
  error is raised before the write). The lock has no timeout (Phase 1).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/state.py` | New: table, file I/O, lock, guard registry, `apply_move`, `state` command | CLI-STATE-AC01, CLI-STATE-AC02, CLI-STATE-AC03, CLI-STATE-AC04, CLI-STATE-AC05 |
| `plugin/cli/tests/flow_support.py` | New shared fixtures (below) | CLI-STATE-AC01 |
| `plugin/cli/tests/test_state.py` | New tests | CLI-STATE-AC01, CLI-STATE-AC02, CLI-STATE-AC03, CLI-STATE-AC04, CLI-STATE-AC05 |
| `docs/schemas/state-1.schema.json`, `state-list-1.schema.json`, `move-1.schema.json` | Written by the architect; keep in sync | CLI-STATE-AC01, CLI-STATE-AC04 |

`flow_support.py` (test helper, not a test module):

```python
def spec_md(spec_id: str, *, acs: int = 2, app: str | None = None,
            open_questions: Sequence[str] = (), status: str = "draft") -> str
    # valid spec: front matter, Purpose, Acceptance criteria with <ID>-AC01..n
    # (Given/When/Then), Constraints and non-goals, Open questions ("- [ ] q")
def design_md(spec_id: str, acs: Sequence[str], *, done: int = 0, total: int = 2) -> str
    # "## Tasks" with total tasks "- [x]/- [ ] 1.<n> ... (covers: <acs>)"
def write_state(root: Path, spec_id: str, **fields: Any) -> Path
    # writes <spec folder>/state.json = default state updated with fields
def read_state(root: Path, spec_id: str) -> dict[str, Any]
def json_out(argv: Sequence[str]) -> tuple[int, dict[str, Any]]   # run_cli + json.loads
def green_runs(move_index: int) -> list[dict[str, Any]]  # a matched red then green run
```

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `fcntl.flock`, `msvcrt.locking` | Python 3.11+ stdlib | Python docs (fcntl Unix only; guarded by `sys.platform`) |
| `tempfile.mkstemp`, `os.replace`, `os.fsync` | Python 3.11+ stdlib | Python docs (`os.replace` is atomic on POSIX and Windows for same-volume files) |
| `contextlib.contextmanager`, `json` | Python 3.11+ stdlib | Python docs |
| `specone.spec.load_specs`, `select`, `relative` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None.

## Tasks

### Phase 1: File and table

- [x] 1.1 Write `flow_support.py` and failing tests: allowed move adds history (from, to, at, by, note); refused move exits 1, lists `allowed`, file bytes unchanged; backward move `reviewing -> implementing` has `rework: true` (covers: CLI-STATE-AC01)
- [x] 1.2 Implement constants, `load_state`, `default_state`, `allowed_moves`, `is_rework`, `write_json_atomic`, `locked`, `apply_move` without guards (covers: CLI-STATE-AC01, CLI-STATE-AC05)
- [x] 1.3 Write failing tests: blocked stores `blocked_from` and question; no `--question` exits 2; from blocked only S or `cancelled`; `cancelled` allows nothing; `done` allows only `draft` (covers: CLI-STATE-AC02)
- [x] 1.4 Implement blocked handling and the `state set` arguments (covers: CLI-STATE-AC02)

### Phase 2: Lanes, reading, locking

- [x] 2.1 Write failing tests: quick lane `approved -> implementing` (no design.md) and `implementing -> verifying` (red then green runs) succeed; full lane both exit 1 with `planned` / `reviewing` in `allowed` (covers: CLI-STATE-AC03)
- [x] 2.2 Implement quick-lane table entries and `register_guard` (covers: CLI-STATE-AC03)
- [x] 2.3 Write failing tests: `get` and `list` payloads match `state-1` / `state-list-1`; spec without file shows `draft`/`full`; unknown ID, bad JSON, `schema_version: 2` exit 1 naming the ID or file and leave the file unchanged for `set` (covers: CLI-STATE-AC04)
- [x] 2.4 Implement `get`, `list`, `find_spec`, `state_payload` (covers: CLI-STATE-AC04)
- [x] 2.5 Write failing test: hold `state.locked(path)` in the test, start `python -m specone state set ...` in a subprocess, assert it is still running after 0.5 s, release, assert both history entries and valid JSON (covers: CLI-STATE-AC05)
- [x] 2.6 Run own tests, ruff and mypy (covers: CLI-STATE-AC01, CLI-STATE-AC02, CLI-STATE-AC03, CLI-STATE-AC04, CLI-STATE-AC05)

## Risks

- Guards registered by other modules run inside `state set`. Tests in
  `test_state.py` run through `cli.main`, so every module is imported; the
  AC03 quick-lane fixtures must satisfy the red/green guard (use
  `green_runs`), and the full-lane `approved` fixtures must have no
  `approval` (so the stale guard stays quiet).
- `blocked -> S` runs guards; a stale approval then refuses the return.
  The spec stays blocked until cancelled. Accepted for Phase 1.
- `fcntl` is not on Windows; the `msvcrt` branch is untested in CI on
  macOS/Linux.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-STATE-AC01 | `tests/test_state.py` | `test_CLI_STATE_AC01_allowed_move_adds_history` | integration |
| CLI-STATE-AC01 | `tests/test_state.py` | `test_CLI_STATE_AC01_backward_move_is_rework` | integration |
| CLI-STATE-AC01 | `tests/test_state.py` | `test_CLI_STATE_AC01_refused_move_lists_allowed_and_keeps_file` | integration |
| CLI-STATE-AC02 | `tests/test_state.py` | `test_CLI_STATE_AC02_blocked_stores_origin_and_question` | integration |
| CLI-STATE-AC02 | `tests/test_state.py` | `test_CLI_STATE_AC02_blocked_without_question_is_usage_error` | integration |
| CLI-STATE-AC02 | `tests/test_state.py` | `test_CLI_STATE_AC02_blocked_cancelled_done_exits` | unit |
| CLI-STATE-AC03 | `tests/test_state.py` | `test_CLI_STATE_AC03_quick_lane_shortcuts` | integration |
| CLI-STATE-AC03 | `tests/test_state.py` | `test_CLI_STATE_AC03_full_lane_refuses_shortcuts` | integration |
| CLI-STATE-AC04 | `tests/test_state.py` | `test_CLI_STATE_AC04_get_and_list_match_schema` | integration |
| CLI-STATE-AC04 | `tests/test_state.py` | `test_CLI_STATE_AC04_bad_file_or_unknown_id_exit_1` | integration |
| CLI-STATE-AC05 | `tests/test_state.py` | `test_CLI_STATE_AC05_second_writer_waits_for_lock` | integration |
| CLI-STATE-AC05 | `tests/test_state.py` | `test_CLI_STATE_AC05_write_is_temp_then_rename` | unit |

Edge and failure cases covered beyond the ACs' main path:

- `--force` without `--note` exits 2.
- A state file that is a JSON list, or has `state: "bogus"`, exits 1.
- `state set` to the current state is refused (`not_allowed`).
