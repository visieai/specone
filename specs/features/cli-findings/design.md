# Design: Review findings: format, SARIF file and blocker guard (CLI-FINDINGS)

## Approach

`findings.py` checks reviewer output, merges it into `review.sarif` next to
`spec.md`, and registers a state guard that refuses moves to `verifying`
while a blocker is open. The SARIF file is the only store: each result
carries the full specone finding under `properties`, so reading it back is
trivial and other tools still see standard SARIF 2.1.0 (D0015). The
module order, lock, atomic write, `find_spec` and `Refusal` come from the
Step 1.2 contract in `specs/features/cli-state/design.md`.

The check and SARIF functions are public so `audit.py` (CLI-AUDIT-AC02,
Step 1.3) reuses them and keeps no copy.

Rejected: a separate `findings.json` plus a SARIF export (two sources of
truth); finding IDs built from `<lens>/<slug>` (two findings may share a
slug in different files); fuzzy matching by line (lines move between runs).

## Architecture

- **Components:** `findings.py` (AC01 to AC03); `docs/schemas/findings-1`
  (written).
- **Input** (`specone findings add <id> --lens <lens> [--input FILE]`, FILE
  default `-` = stdin): JSON that is either the reviewer return object
  (`{"status": ..., "findings": [...]}`, as in
  `plugin/agents/reviewer-*.md`) or a bare list of findings. Each finding:

| Field | Rule (error `field` name in brackets) |
|---|---|
| `lens` | string equal to `--lens` [`lens`] |
| `severity` | one of `blocker`, `major`, `minor`, `nit` [`severity`] |
| `slug` | `^[a-z0-9]+(?:-[a-z0-9]+)*$`, at most 64 chars [`slug`] |
| `file` | non-empty relative POSIX path, no `..` part, not absolute; may be missing/null only when `ac` is set [`file`] |
| `line` | int >= 1 (not bool); missing/null only when `file` is missing/null [`line`] |
| `ac` | null/missing, or an AC ID of this spec [`ac`] |
| `summary`, `evidence` | non-empty strings [`summary`, `evidence`] |
| `verified` | `false` (Phase 1) [`verified`] |
| `cwe`, `fix` | optional; `cwe` matches `^CWE-\d+$`, `fix` a string (used by CLI-AUDIT) |
| any other key | rejected [`<key>`] |

  `--lens` must match `^[a-z0-9]+(?:-[a-z0-9]+)*$` (else `UsageError`).
  Input that is not JSON, or not a list/object with a `findings` list →
  `SpeconeError("findings input: <why>")` exit 1. Any field error → exit 1,
  payload lists every error, **nothing is written**.

- **Merge** (under `locked(sarif_path)`): key = `(lens, slug, file or "",
  ac or "")`. A reported finding whose key matches a stored one updates
  `severity`, `line`, `summary`, `evidence`, `verified`, `cwe`, `fix`; a
  stored `fixed` one is reopened (`status: open`, `fixed_at: null`); a
  `waived` one stays waived. A new key gets `id = "F<n>"` (n = 1 + highest
  number used in the file), `status: open`, `first_seen: now_iso()`. Every
  stored finding of the same lens with `status: open` that this run did not
  report becomes `fixed` with `fixed_at: now_iso()` (decided open
  question). Other lenses are untouched.
- **Stored finding** (= `properties` of a SARIF result, and items of
  `findings` in the payload): `{"id", "lens", "severity", "slug", "file",
  "line", "ac", "summary", "evidence", "verified", "cwe", "fix", "status":
  "open"|"fixed"|"waived", "first_seen", "fixed_at", "waiver": null |
  {"by", "reason", "at"}}`.
- **SARIF file** `specs/features/<id-lower>/review.sarif` (AC02):

```json
{"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
 "runs": [{"tool": {"driver": {"name": "specone", "version": "<specone.__version__>",
                               "rules": [{"id": "security/sql-injection"}]}},
           "results": [{"ruleId": "security/sql-injection", "level": "error",
                        "message": {"text": "<summary>"},
                        "locations": [{"physicalLocation": {
                            "artifactLocation": {"uri": "src/db.py"},
                            "region": {"startLine": 42}}}],
                        "suppressions": [{"kind": "external", "status": "accepted",
                                          "justification": "<reason>"}],
                        "properties": {"<stored finding>": "..."}}],
           "properties": {"spec_id": "PWRESET"}}]}
```

  `level`: blocker/major → `error`, minor → `warning`, nit → `note`.
  `locations` only when `file` is set; `region` only when `line` is set.
  `suppressions` only for waived findings. `rules`: one `{"id": ruleId}`
  per distinct ruleId, sorted. Results sorted by finding number.

- **Interfaces (`findings.py`):**

```python
SEVERITIES = ("blocker", "major", "minor", "nit")
LEVELS: dict[str, str] = {"blocker": "error", "major": "error", "minor": "warning", "nit": "note"}
SARIF_NAME = "review.sarif"

@dataclass(frozen=True)
class FieldError:
    index: int | None; field: str; message: str
    def to_dict(self) -> dict[str, Any]

def parse_input(text: str) -> list[object]                 # SpeconeError on bad JSON/shape
def check_findings(items: Sequence[object], *, lens: str | None,
                   ac_ids: Collection[str] | None) -> tuple[list[dict[str, Any]], list[FieldError]]
    # lens None: any valid lens slug accepted; ac_ids None: any AC-ID-shaped value
    # accepted (CLI-AUDIT has no spec). Returns normalized findings (all keys
    # present, missing -> None) when there are no errors.
def sarif_result(finding: dict[str, Any]) -> dict[str, Any]
def sarif_log(findings: Sequence[dict[str, Any]], *,
              run_properties: dict[str, Any] | None = None) -> dict[str, Any]
def sarif_path(spec: Spec) -> Path                          # spec.path.parent / SARIF_NAME
def load_findings(spec: Spec) -> list[dict[str, Any]]
    # [] when the file does not exist; SpeconeError naming the file when it is
    # not JSON or not specone-shaped. Reads results[*].properties.
def open_blockers(spec: Spec) -> list[str]                  # ids with severity blocker, status open
def register(subparsers: Subparsers) -> None                # "findings" with add / waive
def run(args: argparse.Namespace, project: Project) -> Result
register_guard(_blocker_guard)                              # at import
```

- **Guard (AC03):** `_blocker_guard(move)`: when `move.to == "verifying"`
  and `move.frm in ("reviewing", "implementing")` and `open_blockers(spec)`
  is not empty → `Refusal("open_blockers", "open blocker findings: F1, F3;
  fix them or run specone findings waive", forceable=False)`. Moves to
  `implementing` or `spec_review` are never touched. Blockers are waived, not
  forced (brief section 5, stage 7).
- **Waive:** `specone findings waive <id> <finding> --by NAME --reason TEXT`
  (both required by argparse → exit 2 when missing; empty strings →
  `UsageError`). Unknown finding → `SpeconeError("unknown finding: F9")`;
  a `fixed` finding → `SpeconeError("finding F2 is fixed, nothing to waive")`.
  Sets `status: waived`, `waiver: {"by", "reason", "at": now_iso()}`.
- **Payload `specone.findings/1`** (add and waive): `{"id", "file" (sarif
  rel path), "errors": [FieldError], "added": [ids new this run], "fixed":
  [ids marked fixed this run], "findings": [all stored], "open_blockers":
  [ids]}`. Exit 1 only when `errors` is not empty.
- **Errors and limits:** the SARIF file is read and written under its own
  lock with `write_json_atomic`. Findings never get secret values from specone
  (the reviewer prompt forbids them, D0019).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/findings.py` | New: checks, merge, SARIF, waive, blocker guard | CLI-FINDINGS-AC01, CLI-FINDINGS-AC02, CLI-FINDINGS-AC03 |
| `plugin/cli/tests/test_findings.py` | New tests | CLI-FINDINGS-AC01, CLI-FINDINGS-AC02, CLI-FINDINGS-AC03 |
| `docs/schemas/findings-1.schema.json` | Written by the architect; keep in sync | CLI-FINDINGS-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SARIF 2.1.0 (`version`, `runs[].tool.driver`, `results[].ruleId/level/message/locations/suppressions/properties`) | OASIS SARIF 2.1.0 | OASIS standard text; `level` values `error`/`warning`/`note`; `suppressions[].kind` `external` |
| `json`, `re` | Python 3.11+ stdlib | Python docs |
| `specone.state.locked`, `write_json_atomic`, `register_guard`, `find_spec`, `now_iso` | this repo | `specs/features/cli-state/design.md` |

## New dependencies

None.

## Tasks

### Phase 1: Checks and storage

- [x] 1.1 Write failing tests: valid reviewer output (both input shapes) is stored; each bad field (severity `high`, missing `file` without `ac`, `line: 0`, `verified: true`, unknown key, lens mismatch, unknown AC) exits 1 and names the field, file not written; a finding with `ac` and no file is accepted (covers: CLI-FINDINGS-AC01)
- [x] 1.2 Implement `parse_input`, `check_findings`, `findings add` (covers: CLI-FINDINGS-AC01)
- [x] 1.3 Write failing test: second `add` of the same lens without one finding marks it `fixed`; another lens untouched; re-reported fixed finding reopens (covers: CLI-FINDINGS-AC01)
- [x] 1.4 Implement the merge and `F<n>` IDs (covers: CLI-FINDINGS-AC01)

### Phase 2: SARIF

- [x] 2.1 Write failing test: `review.sarif` has version 2.1.0, driver name `specone`, levels per severity, `ruleId` `<lens>/<slug>`, `message.text`, `locations` only with a file, specone fields under `properties` (covers: CLI-FINDINGS-AC02)
- [x] 2.2 Implement `sarif_result`, `sarif_log`, `load_findings` (covers: CLI-FINDINGS-AC02)

### Phase 3: Blocker guard and waiver

- [x] 3.1 Write failing tests: open blocker refuses `reviewing -> verifying` (full) and quick `implementing -> verifying` (with red/green runs), exit 1 listing the IDs; `reviewing -> implementing` and `-> spec_review` allowed; after `waive` the move succeeds and the finding has by, reason, date and a SARIF suppression (covers: CLI-FINDINGS-AC03)
- [x] 3.2 Implement `_blocker_guard`, `open_blockers`, `findings waive` (covers: CLI-FINDINGS-AC03)
- [x] 3.3 Run own tests, ruff and mypy (covers: CLI-FINDINGS-AC01, CLI-FINDINGS-AC02, CLI-FINDINGS-AC03)

## Risks

- Keys include `file`: a finding moved to another file is "fixed" and a
  new one is "added". Acceptable and visible in the output.
- `audit.py` (Step 1.3, parallel) must call `check_findings(..., lens=
  "security", ac_ids=None)` and `sarif_log`; if it was built before this
  module, the fixer swaps its copy for these calls.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-FINDINGS-AC01 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC01_records_reviewer_output` | integration |
| CLI-FINDINGS-AC01 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC01_invalid_field_named_nothing_written` | integration |
| CLI-FINDINGS-AC01 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC01_ac_only_finding_allowed` | unit |
| CLI-FINDINGS-AC01 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC01_unreported_open_finding_marked_fixed` | integration |
| CLI-FINDINGS-AC02 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC02_sarif_shape_and_levels` | integration |
| CLI-FINDINGS-AC03 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC03_open_blocker_refuses_verifying` | integration |
| CLI-FINDINGS-AC03 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC03_waiver_records_and_unblocks` | integration |
| CLI-FINDINGS-AC03 | `tests/test_findings.py` | `test_CLI_FINDINGS_AC03_backward_moves_never_refused` | integration |

Edge and failure cases covered beyond the ACs' main path:

- Input that is not JSON exits 1 with `specone.error/1`.
- Waiving an unknown or fixed finding exits 1.
- A corrupt `review.sarif` exits 1 naming the file and is not overwritten.
