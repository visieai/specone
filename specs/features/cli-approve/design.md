# Design: Approval and state-aware guards (CLI-APPROVE)

## Approach

`approve.py` adds `specone approve`, the AC hash, two state guards
(`use_approve`, `approval_stale`) and one validate check (stale approval and
untested ACs in late states). It plugs into `state.register_guard` and
`validate.register_check` at import; neither `state.py` nor `validate.py`
imports it. The forced override itself lives in `state.apply_move`
(CLI-STATE design); this spec owns its tests. Clearing the approval on any
move to `spec_review` is step 6 of `apply_move`; its tests are here.

Rejected: hashing the raw section text (whitespace and comment edits would
make approvals stale); a separate approval file (the state file already
holds it, D0021).

## Architecture

- **Components:** `approve.py` (AC01 to AC04); `docs/schemas/approve-1`
  (written).
- **AC hash (AC01, AC02):** for one AC: lines = `"<AC-ID>: <title>"` plus
  every body line whose text, after `strip()`, removing one list marker
  (`^(?:[-*+]|\d+[.)])\s+`) and leading `**`/`__`, starts with `given`,
  `when`, `then`, `and` or `but` (case-insensitive, followed by a non
  alphanumeric char or end). Each kept line is the stripped original with
  every whitespace run collapsed to one space. `ac_hash = sha256("\n".join(
  lines).encode("utf-8")).hexdigest()`. Spec hash = sha256 of `"\n".join`
  of all kept lines of every AC with an ID, in file order. ACs with
  `id is None` are skipped (validation already fails).
- **Interfaces (`approve.py`):**

```python
LATE_STATES = frozenset({"reviewing", "verifying", "done"})
def hash_lines(ac: AC) -> list[str]
def ac_hash(ac: AC) -> str
def spec_hash(spec: Spec) -> str
def ac_hashes(spec: Spec) -> dict[str, str]            # AC ID -> ac_hash
def open_questions(spec: Spec) -> list[str]
    # stripped text of each "- [ ]" line under "## Open questions"
    # (regex ^\s*(?:[-*+]|\d+[.)])\s+\[ \]); also used by status and context
def is_stale(spec: Spec, state: StateData) -> bool      # approval set and hash differs
def register(subparsers: Subparsers) -> None            # "approve <id> --by NAME [--note TEXT]"
def run(args: argparse.Namespace, project: Project) -> Result
register_guard(_use_approve_guard); register_guard(_stale_guard)
register_check(_approval_check)                         # all at import
```

- **Flow (`specone approve <id> --by NAME`, AC01):** `find_spec` →
  `load_state` → collect refusals, all non-forceable:
  `not_in_spec_review` (state is not `spec_review`, message names the state);
  `validation_errors` (one refusal per error issue from
  `validate.validate(project, [spec.id])` whose `file == spec.rel_path` or
  `spec_id == spec.id`, message `<code>: <message>`); `open_questions`
  (one per open question). Any refusal → exit 1, state file untouched.
  Otherwise `apply_move(project, spec, "approved", by=..., note=args.note
  or "approved", via="approve", mutate=set_approval)` where `set_approval`
  writes `approval = {"by", "at": now_iso(), "hash": spec_hash, "ac_hashes":
  ac_hashes}`. Refusals from `apply_move` (for example `approval_stale` is
  impossible here; a future guard is not) are returned the same way.
  Payload `specone.approve/1`: `{"id", "approved", "refusals", "approval",
  "state"}`; exit 0 only when approved. `--by` is required (exit 2 when
  missing or empty).
- **Guard `_use_approve_guard` (AC01):** `move.to == "approved" and
  move.via == "state"` → `Refusal("use_approve", "use `specone approve <ID>
  --by <name>` to approve", forceable=False)`. So `state set <id>
  approved` exits 1 with or without `--force`. (`via="lane"` passes
  `check_guards=False`, so the lane switch is never refused.)
- **Guard `_stale_guard` (AC02):** `is_stale(move.spec, move.state)` and
  `move.to not in ("spec_review", "blocked", "cancelled")` →
  `Refusal("approval_stale", "the ACs changed after approval by <by> on
  <at>; move the spec to spec_review and approve again", forceable=False)`.
- **Check `_approval_check(ctx)` (AC02, AC03):** for each spec in
  `ctx.selected` with an id: `state = load_state(...)`; a broken state file
  is skipped (`state get` reports it). Issues:
  - `approval_stale` (error) when `is_stale`; file `spec.rel_path`, line =
    the `## Acceptance criteria` section line, hint "Move the spec to
    spec_review and run specone approve again."
  - `untested_ac` (error) when `state["state"] in LATE_STATES` and not
    `ctx.require_tests`: one per AC with an id that no mention in
    `trace.scan_tests(ctx.project, ctx.specs)` names (scan once per call,
    only if some selected spec is late); same file/line/message as trace's
    issue, message suffix ` (required in <state>)`. With `--require-tests`
    trace already reports errors, so this check adds nothing.
  The trace check still adds its `untested_ac` warning for the same AC.
  Exit code and the error count are right; the duplicate warning is a
  follow-up for `validate.py` (see Risks).
- **Forced override (AC04):** `state set ... --force --note <reason>`; a
  forceable refusal (plan, red/green, done guards from CLI-WORKFLOW) is
  bypassed and the history entry has `forced: true` and the note.
  `--force` with no or empty `--note` → exit 2 (`state.py` arguments).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/approve.py` | New: hashes, `approve` command, guards, validate check | CLI-APPROVE-AC01, CLI-APPROVE-AC02, CLI-APPROVE-AC03 |
| `plugin/cli/tests/test_approve.py` | New tests (including the `spec_review` clear and `--force` paths in `state.py`) | CLI-APPROVE-AC01, CLI-APPROVE-AC02, CLI-APPROVE-AC03, CLI-APPROVE-AC04 |
| `docs/schemas/approve-1.schema.json` | Written by the architect; keep in sync | CLI-APPROVE-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `hashlib.sha256` | Python 3.11+ stdlib | Python docs |
| `specone.validate.validate`, `register_check`, `Issue` | this repo | `plugin/cli/ARCHITECTURE.md`, `validate.py` |
| `specone.trace.scan_tests`, `Mention` | this repo | `plugin/cli/ARCHITECTURE.md` |
| `specone.state.apply_move`, `register_guard`, `load_state` | this repo | `specs/features/cli-state/design.md` |

## New dependencies

None.

## Tasks

### Phase 1: Approve

- [x] 1.1 Write failing tests: hash ignores blank lines, comments and extra spaces, changes when a Then line changes, per-AC hash changes only for that AC (covers: CLI-APPROVE-AC01, CLI-APPROVE-AC02)
- [x] 1.2 Implement `hash_lines`, `ac_hash`, `spec_hash`, `ac_hashes`, `open_questions` (covers: CLI-APPROVE-AC01)
- [x] 1.3 Write failing tests: approve from `spec_review` writes by/at/hash/ac_hashes and moves to `approved`; from `draft`, with a validation error, or with an open question exits 1 naming each reason and leaves the file bytes unchanged; `state set <id> approved` and with `--force --note x` exit 1 with code `use_approve` (covers: CLI-APPROVE-AC01)
- [x] 1.4 Implement `approve` command and `_use_approve_guard` (covers: CLI-APPROVE-AC01)

### Phase 2: Stale approval and late states

- [x] 2.1 Write failing tests: after editing a Given line, `validate` reports `approval_stale` (exit 1); `approved -> planned` exits 1; `-> blocked` allowed; `-> spec_review` allowed and clears `approval` (covers: CLI-APPROVE-AC02)
- [x] 2.2 Implement `is_stale`, `_stale_guard`, the stale part of `_approval_check` (covers: CLI-APPROVE-AC02)
- [x] 2.3 Write failing tests: untested AC in `reviewing`/`verifying`/`done` gives an `untested_ac` error and exit 1 without `--require-tests`; in `implementing` only a warning, exit 0 (covers: CLI-APPROVE-AC03)
- [x] 2.4 Implement the late-state part of `_approval_check` (covers: CLI-APPROVE-AC03)

### Phase 3: Forced override

- [x] 3.1 Write failing tests: full-lane `implementing -> reviewing` without runs is refused; with `--force --note "review fix F1, no behavior change"` it moves and history has `forced: true` and the note; `--force` without `--note` exits 2 (covers: CLI-APPROVE-AC04)
- [x] 3.2 Run own tests, ruff and mypy (covers: CLI-APPROVE-AC01, CLI-APPROVE-AC02, CLI-APPROVE-AC03, CLI-APPROVE-AC04)

## Risks

- Duplicate `untested_ac` (trace warning + approve error) for late
  states. Follow-up for the fixer: in `validate.validate`, drop a warning
  when an error with the same `(code, file, line)` exists.
- AC04 tests need a guard from CLI-WORKFLOW (`red_green_missing`); build
  order puts workflow after approve, so task 3.1 runs after workflow
  exists, or the test registers a temporary forceable guard with
  `register_guard` and removes it from `state._GUARDS` in `tearDown`.
  Prefer the temporary guard (no order dependency).

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-APPROVE-AC01 | `tests/test_approve.py` | `test_CLI_APPROVE_AC01_hash_normalizes_whitespace` | unit |
| CLI-APPROVE-AC01 | `tests/test_approve.py` | `test_CLI_APPROVE_AC01_approve_records_approval` | integration |
| CLI-APPROVE-AC01 | `tests/test_approve.py` | `test_CLI_APPROVE_AC01_refusals_named_file_unchanged` | integration |
| CLI-APPROVE-AC01 | `tests/test_approve.py` | `test_CLI_APPROVE_AC01_state_set_approved_refused_even_forced` | integration |
| CLI-APPROVE-AC02 | `tests/test_approve.py` | `test_CLI_APPROVE_AC02_validate_reports_stale` | integration |
| CLI-APPROVE-AC02 | `tests/test_approve.py` | `test_CLI_APPROVE_AC02_stale_refuses_forward_moves` | integration |
| CLI-APPROVE-AC02 | `tests/test_approve.py` | `test_CLI_APPROVE_AC02_spec_review_clears_approval` | integration |
| CLI-APPROVE-AC03 | `tests/test_approve.py` | `test_CLI_APPROVE_AC03_untested_is_error_in_late_states` | integration |
| CLI-APPROVE-AC03 | `tests/test_approve.py` | `test_CLI_APPROVE_AC03_untested_is_warning_in_implementing` | integration |
| CLI-APPROVE-AC04 | `tests/test_approve.py` | `test_CLI_APPROVE_AC04_force_with_note_logged` | integration |
| CLI-APPROVE-AC04 | `tests/test_approve.py` | `test_CLI_APPROVE_AC04_force_without_note_is_usage_error` | integration |

Edge and failure cases covered beyond the ACs' main path:

- `approve` with an unknown ID exits 1 listing known IDs.
- A broken state file does not crash `validate` (the check skips it).
