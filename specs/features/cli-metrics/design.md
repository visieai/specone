# Design: Metrics: add entries and record a summary (CLI-METRICS)

## Approach

`metrics.py` keeps one JSON file per spec, `<spec folder>/metrics.json`,
with a list of entries and one summary. `add` appends an entry; `record`
recomputes the summary from the entries, the state history, `review.sarif`
and the trace, and replaces the old summary. The file uses the lock and
atomic write from the Step 1.2 contract (`specs/features/cli-state/
design.md`). The file is itself an `specone.metrics/1` document, and the
command output is the same document plus `ok`.

Rejected: an append-only JSONL log (the AC asks for one JSON file that
matches a schema); counting seconds in the current state up to "now"
(that value is not recorded data, AC02).

## Architecture

- **Components:** `metrics.py` (AC01, AC02); `docs/schemas/metrics-1`
  (written).
- **Data: metrics file** (public contract, D0011):

```json
{"schema": "specone.metrics/1", "schema_version": 1, "id": "PWRESET",
 "entries": [{"kind": "question", "value": "Who can reset?", "step": null, "at": "...Z"},
             {"kind": "spec_finding", "value": "AC02 is vague", "step": null, "at": "...Z"},
             {"kind": "tokens", "value": 12000, "step": "plan", "at": "...Z"}],
 "summary": {"recorded_at": "...Z", "questions": 1, "spec_findings": 1, "tokens": 12000,
             "findings": {"by_severity": {"blocker": 0, "major": 1, "minor": 0, "nit": 0},
                          "by_lens": {"security": 1}},
             "rework_loops": 1, "forced_moves": 0,
             "seconds_per_state": {"draft": 120.0, "spec_review": 3600.0},
             "acs": 3, "tested_acs": 2, "ac_coverage": 0.6667}}
```

  Missing file = `{"schema", "schema_version": 1, "id", "entries": [],
  "summary": null}`.

- **Interfaces (`metrics.py`):**

```python
METRICS_DIR = Path(".specone") / "metrics"
SCHEMA = "specone.metrics/1"
def metrics_path(project: Project, spec_id: str) -> Path
def load_metrics(project: Project, spec_id: str) -> dict[str, Any]
    # missing -> empty doc; not JSON / not an object / schema_version != 1 ->
    # SpeconeError naming the file (never overwritten)
def add_entry(project: Project, spec_id: str, kind: str, value: str | int,
              step: str | None) -> dict[str, Any]          # lock, load, append, write
def summarize(project: Project, spec: Spec, doc: dict[str, Any],
              state: StateData) -> dict[str, Any]
def seconds_per_state(history: Sequence[dict[str, Any]]) -> dict[str, float]
def register(subparsers: Subparsers) -> None                # "metrics" with add / record
def run(args: argparse.Namespace, project: Project) -> Result
```

- **`specone metrics add <id> (--question T | --spec-finding T | --tokens N)
  [--step S]` (AC01):** a required mutually exclusive group (none or two →
  argparse error → exit 2). `--tokens` is parsed as `str` then checked:
  `re.fullmatch(r"\d+", value)` else `UsageError("--tokens must be a whole
  number of 0 or more")`. Empty `--question`/`--spec-finding` → `UsageError`.
  `find_spec` runs **before** any write (unknown ID → exit 1, no file).
  Kinds: `question`, `spec_finding`, `tokens` (value int). `--step` optional
  for every kind. Output `Result(SCHEMA, doc minus "schema", 0, text)`.
- **`specone metrics record <id>` (AC02):** under `locked(metrics_path)`:
  load doc, `state = load_state`, compute:
  - `questions`, `spec_findings`: count of entries of that kind.
  - `tokens`: sum of `tokens` values, `null` when there is no tokens entry.
  - `findings`: from `findings.load_findings(spec)` (all statuses; the
    file missing gives `[]`): `by_severity` always has the four keys;
    `by_lens` counts per lens (empty object when none).
  - `rework_loops` / `forced_moves`: history entries with `rework` /
    `forced` true.
  - `seconds_per_state`: for each pair of consecutive history entries,
    `entry[i]["to"]` gets `at[i+1] - at[i]` seconds (summed, float); the
    last entry's state is not counted; entries with an unparsable `at` are
    skipped.
  - `acs`: ACs with an id; `tested_acs`: those mentioned in
    `trace.scan_tests(project, all specs)`; `ac_coverage =
    round(tested/acs, 4)`, `null` when `acs == 0`.
  - `recorded_at = now_iso()`.
  `doc["summary"]` is replaced (entries untouched, never duplicated),
  written with `write_json_atomic`. Output as for `add`.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/metrics.py` | New: metrics file, add, record | CLI-METRICS-AC01, CLI-METRICS-AC02 |
| `plugin/cli/tests/test_metrics.py` | New tests | CLI-METRICS-AC01, CLI-METRICS-AC02 |
| `docs/schemas/metrics-1.schema.json` | Written by the architect; keep in sync | CLI-METRICS-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `argparse` `add_mutually_exclusive_group(required=True)` | Python 3.11+ stdlib | Python docs (errors go through `parser.error`, which `_Parser` turns into exit 2) |
| `datetime.fromisoformat` with `Z` suffix | Python 3.11+ stdlib | Python docs (3.11 accepts `Z`) |
| `specone.findings.load_findings`, `specone.state.load_state`, `locked`, `write_json_atomic` | this repo | sibling designs |
| `specone.trace.scan_tests` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None.

## Tasks

### Phase 1: Add entries

- [x] 1.1 Write failing tests: each of `--question`, `--spec-finding`, `--tokens 5 --step plan` appends one entry with kind, value, step and UTC time, creating the file; no flag, two flags, `--tokens -1`, `--tokens 1.5` exit 2; unknown ID exits 1 and no file exists (covers: CLI-METRICS-AC01)
- [x] 1.2 Implement `load_metrics`, `add_entry`, `metrics add` (covers: CLI-METRICS-AC01)

### Phase 2: Record the summary

- [x] 2.1 Write failing tests: with entries, a history (one rework, one forced, known timestamps), a `review.sarif` and one tested AC of two, `record` writes the summary values exactly and the file matches `metrics-1`; without `review.sarif` all finding counts are 0; without tokens entries `tokens` is null; running `record` twice keeps the same entries (covers: CLI-METRICS-AC02)
- [x] 2.2 Implement `seconds_per_state`, `summarize`, `metrics record` (covers: CLI-METRICS-AC02)
- [x] 2.3 Run own tests, ruff and mypy (covers: CLI-METRICS-AC01, CLI-METRICS-AC02)

## Risks

- Test fixtures for `review.sarif` should be produced with
  `findings.sarif_log` (or `specone findings add`), so a SARIF layout change
  breaks one place only.
- The trace scan reads every test file; `record` runs once per spec at
  done, so cost is fine.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-METRICS-AC01 | `tests/test_metrics.py` | `test_CLI_METRICS_AC01_each_kind_appends_entry` | integration |
| CLI-METRICS-AC01 | `tests/test_metrics.py` | `test_CLI_METRICS_AC01_bad_flags_are_usage_errors` | integration |
| CLI-METRICS-AC01 | `tests/test_metrics.py` | `test_CLI_METRICS_AC01_unknown_id_writes_nothing` | integration |
| CLI-METRICS-AC02 | `tests/test_metrics.py` | `test_CLI_METRICS_AC02_summary_values_and_schema` | integration |
| CLI-METRICS-AC02 | `tests/test_metrics.py` | `test_CLI_METRICS_AC02_no_sarif_zero_findings_null_tokens` | integration |
| CLI-METRICS-AC02 | `tests/test_metrics.py` | `test_CLI_METRICS_AC02_record_twice_keeps_entries` | integration |
| CLI-METRICS-AC02 | `tests/test_metrics.py` | `test_CLI_METRICS_AC02_seconds_per_state` | unit |

Edge and failure cases covered beyond the ACs' main path:

- A corrupt metrics file exits 1 naming the file and is not overwritten.
- A spec with no ACs gives `ac_coverage: null`.
