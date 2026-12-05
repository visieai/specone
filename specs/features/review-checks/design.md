# Design: The spec checks and optional correctness check (REVIEW-CHECKS)

## Host plan

None.

## Approach

Two kinds of checks over the `ReviewMap` of REVIEW-MAP
(`review/ARCHITECTURE.md`, Mapping and Flow step 4 and 7).

**Without the LLM** (`checks.deterministic`, run before any LLM call and
in `mode: analyze`):

- **ac-tested (AC01):** every touched AC with a head hash that is not in
  `tested_at_head` gives the existing `checks.ac_tested` finding (major,
  rule `no-test`, AC-level, evidence: the `specone trace --json` result at
  head). The loop moves from `run.py` into `deterministic`.
- **spec-drift blocker (AC04, first part):** for each `SpecChange` with
  `approval_stale`, each ID in `changed ∩ approved_on_base` gives a
  blocker `spec-drift` finding, rule `approval-stale`, AC-level, `ac_hash`
  = head hash, evidence: base approval hash, head hash and
  "`specone validate`: approval_stale for <spec>". `(spec-drift, AC ID)`
  joins `StatusContext.checked`, so a re-approved AC becomes `fixed`
  (FINDINGS-STORE-AC04).

**With the LLM** (`checks.AcReviewer`, driven by `noise.run_passes`; the
first design's `llm_checks` and `CheckResult` were removed as unused on
2026-12-02 and are kept below as the original plan). The call loop, budget, retries,
size caps and two passes belong to COST-NOISE and PARTIAL-RUNS; this spec
only supplies what goes in and what comes out, through one injected
function `ask: Callable[[LlmRequest], str | None]` (None: the call was not
made, so the AC is "not reviewed"). Tests pass
`lambda r: stub.complete(r).text`.

- **One prompt per touched AC** (`prompts.ac_request`, COST-NOISE-AC05
  layout). The user part lists the spec's hunks with IDs `H1..Hn`
  (`prompts.hunk_ids`, stable order: path, then `new_start`). The system
  text asks for one JSON object:
  `{"verdict": "implemented|partly|not implemented|unclear",
  "evidence_hunk": "H2"|null, "reason": str,
  "hunks": [{"hunk": "H1", "label": "implements|unrequested|no-behavior-change|contradicts", "reason": str}]}`.
  The model has no tools (decision 0003).
- **ac-implemented (AC02):** `partly` and `not implemented` give a major
  finding, rule `partly-implemented` / `not-implemented`; summary quotes
  the AC title, evidence quotes `AcRef.text` and the model's reason. With
  a valid `evidence_hunk` it is placed on a line of that hunk, else it is
  AC-level. `implemented` and `unclear` give none. Every verdict goes to
  `CheckResult.verdicts` and to the summary's AC table.
- **unrequested-change (AC03):** a hunk gets one major finding, rule
  `unrequested`, `ac_id` None, when every AC reply that saw it labels it
  `unrequested` (a hunk one AC implements is not unrequested for the
  spec). Summary: "Which AC needs this change?" plus the reason.
  `no-behavior-change` gives none.
- **spec-drift contradicts (AC04, second part):** a hunk labelled
  `contradicts` gives a major `spec-drift` finding, rule `contradicts`,
  with the AC ID, placed on that hunk.
- **correctness (AC05):** only when `inputs.correctness` is true, one
  extra prompt per touched spec over its (capped) hunks
  (`prompts.correctness_request`). Reply:
  `{"bugs": [{"hunk": "H1", "line": int, "summary": str, "failing_input": str}]}`.
  A bug is kept only with a non-empty `failing_input` and `line` in
  `diff.changed_lines` of that hunk's file; it is a major `correctness`
  finding, rule `likely-bug`, `ac_id` None, evidence shows the failing
  input.
- **Placement:** "a line in hunk H" is the range from the first to the
  last non-blank added line of H, with every head line in that range as
  its code (`checks._hunk_anchor`; `Location(path, first, last, code)`),
  or the first added line when every added line is blank. It is stable
  across runs, survives blank lines inserted above moved code, and is
  always in the diff. A hunk with no added line is not placeable: the
  finding is dropped and counted. (Changed by EVAL-SUITE task 1.10: the
  first added line could be a blank separator, whose empty code made the
  fingerprint change when blank lines moved. Changed again by the
  end-to-end fixes of 2026-12-01: with only the first line as its code, a
  fix that kept that line, such as `if b == 0:` above a wrong `return 0`,
  never made the finding `fixed` (FINDINGS-STORE-AC04). The cost: a waived
  hunk finding comes back when another line of the same hunk changes,
  because its code changed (decision 0004). Owner sign-off: PROGRESS.)
- **Replies** (`replies.py`): `json.loads`, then a schema check by hand
  (stdlib only). An unreadable reply counts as verdict `unclear` with no
  findings; an item with an unknown hunk ID, unknown label or empty reason
  is dropped. Every drop is counted.

**Every finding (AC06):** `checks.screen(findings, diff)` is the last step
before the store, for both kinds. It keeps a finding only if `evidence`
is not blank, it has `lens`, `rule`, `severity`, `summary` and either a
`location` or an `ac_id`, a location's path is in the diff and its lines
lie inside one head-side hunk range, and `findings_format_problems(f)`
(the specone findings field rules: rule slug, severity name, required
fields) is empty. Dropped findings are counted; `run.py` logs
`specone-review: dropped N finding(s): <reason>=<count>, ...` to stderr.

Rejected: letting the model pick the line (unstable, and often outside
the diff); one prompt for all ACs (COST-NOISE-AC05); a JSON-schema
library (new dependency); an `unrequested-change` finding per AC reply
(duplicates and false hits on hunks that implement a sibling AC).

Risks: the specone findings format check (CLI-FINDINGS, specone Step 1.2) is
not a callable command yet, so `findings_format_problems` copies its
documented field rules; a contract test runs it against
`specone findings` when `SPECONE_EXE` is set and the command exists, and we
switch to calling specone once it is there. Models sometimes wrap JSON in
code fences: `replies.loads` strips one surrounding fence and nothing
else. The severity of `correctness` findings is not in the spec; this
design uses major (see open point in the report to the owner).

## Interfaces

```python
# checks.py
Verdict = Literal["implemented", "partly", "not implemented", "unclear"]
Ask = Callable[[LlmRequest], str | None]

@dataclass(frozen=True)
class CheckResult:
    findings: tuple[Finding, ...]
    verdicts: dict[str, Verdict]          # AC ID -> verdict, reviewed ACs only
    not_reviewed: tuple[str, ...]         # ask returned None (partial run)
    dropped: dict[str, int]               # reason -> count (AC06 log)

def deterministic(review_map: ReviewMap) -> list[Finding]                       # AC01, AC04
def llm_checks(review_map: ReviewMap, diff: Sequence[FileDiff], *, ask: Ask,
               correctness: bool, stack: Mapping[str, Any]) -> CheckResult    # AC02-AC05
def screen(findings: Sequence[Finding], diff: Sequence[FileDiff]
           ) -> tuple[list[Finding], dict[str, int]]                           # AC06
def findings_format_problems(f: Finding) -> list[str]                           # AC06

# replies.py
@dataclass(frozen=True)
class HunkLabel: hunk: str; label: Literal["implements", "unrequested",
                 "no-behavior-change", "contradicts"]; reason: str
@dataclass(frozen=True)
class AcReply: verdict: Verdict; evidence_hunk: str | None; reason: str
               hunks: tuple[HunkLabel, ...]
@dataclass(frozen=True)
class Bug: hunk: str; line: int; summary: str; failing_input: str
def parse_ac_reply(text: str, hunk_ids: Collection[str]) -> tuple[AcReply, int]  # (reply, items dropped)
def parse_bugs(text: str, hunk_ids: Collection[str]) -> tuple[list[Bug], int]

# prompts.py (COST-NOISE layout; this spec adds)
def hunk_ids(hunks: Sequence[Hunk]) -> dict[str, Hunk]                          # "H1".. in stable order
def ac_request(...) -> LlmRequest       # system text gains the lens instructions and reply schema
def correctness_request(spec_text: str, hunks: Mapping[str, Hunk],
                        stack: Mapping[str, Any]) -> LlmRequest
PROMPT_VERSION                          # bumped (reuse key, REVIEW-INCREMENTAL-AC05)
```

`summary.render` gains `verdicts: Mapping[str, str]` and shows a table
`AC | tested | verdict` (unreviewed ACs show `-`); REVIEW-PUBLISH-AC03
extends it later.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/checks.py` | `deterministic`, `spec_drift`, `AcReviewer` (was `llm_checks`), placement, `screen`, `findings_format_problems` | REVIEW-CHECKS-AC01, REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05, REVIEW-CHECKS-AC06 |
| `review/src/specone_review/replies.py` | New: reply types, `loads`, `parse_ac_reply`, `parse_bugs` | REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05, REVIEW-CHECKS-AC06 |
| `review/src/specone_review/prompts.py` | `hunk_ids`, lens instructions and schema in the AC system text, `correctness_request`, `PROMPT_VERSION` | REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05 |
| `review/src/specone_review/run.py` | Call `deterministic` (analyze and both), `AcReviewer` through `noise.run_passes` (was `llm_checks`), `screen`, drop log, verdicts to summary, `spec-drift` pairs in `checked` | REVIEW-CHECKS-AC01, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05, REVIEW-CHECKS-AC06 |
| `review/src/specone_review/summary.py` | AC table with tested and verdict columns | REVIEW-CHECKS-AC02 |
| `review/tests/test_review_checks.py` | Tests (fake specone runner, `StubLlm`, hand-built `ReviewMap` and diffs) | REVIEW-CHECKS-AC01, REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05, REVIEW-CHECKS-AC06 |
| `review/tests/support/ids.py` | `ac_id(spec, n)` so fixture AC IDs are never literal citations | REVIEW-CHECKS-AC01 |
| `review/tests/support/replies.py` | Builders for model reply JSON (`ac_reply(...)`, `bugs_reply(...)`) | REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05 |

## Test plan

| AC | Test (in `review/tests/test_review_checks.py`) |
|---|---|
| REVIEW-CHECKS-AC01 | Touched AC missing from head trace: one major `ac-tested`, AC-level, evidence cites `specone trace`; `StubLlm` records 0 calls in `mode: analyze` and before the first LLM call in `mode: both`. A tested AC gives none. |
| REVIEW-CHECKS-AC02 | Stub verdict `partly` with `evidence_hunk` H: verdict `partly`, major `ac-implemented` on the first non-blank added line of H (the first added line when all are blank), evidence quotes the AC text; `not implemented` same; `implemented`/`unclear` no finding; all four verdicts in the summary table. |
| REVIEW-CHECKS-AC03 | Stub labels H `unrequested` with a reason: major finding on H, summary asks which AC needs it; `no-behavior-change` none; H labelled `implements` by a sibling AC gives none. |
| REVIEW-CHECKS-AC04 | Approved-on-base AC changed with `approval_stale`: blocker `spec-drift`, 0 LLM calls; without `approval_stale` (re-approved) none; stub `contradicts` on H: major `spec-drift` on H with the AC ID. |
| REVIEW-CHECKS-AC05 | `correctness: true`: a bug on a changed line with a failing input is reported with that input in evidence; no failing input, or a context/unchanged line or a blank added line, is dropped; `correctness: false`: no request whose system text is the correctness prompt. |
| REVIEW-CHECKS-AC06 | Every finding from the tests above passes `findings_format_problems` and has evidence and location or AC ID; a blank-evidence finding, a path not in the diff and a line outside every hunk are dropped and the stderr log shows the counts; unreadable JSON gives `unclear` and one counted drop. Contract test against `specone findings` when `SPECONE_EXE` is set. |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `json.loads` | Python 3.11+ stdlib | Python docs |
| specone findings format (CLI-FINDINGS) | specone Step 1.2, not shipped yet | `docs/review/PROJECT_BRIEF.md` section 6; re-check specone's spec before task 1.11 |
| `specone validate --json` `approval_stale`, `specone state get --json` | `validate/1`, `state/1` | Already read by REVIEW-MAP |

## New dependencies

None.

## Tasks

- [x] 1.1 Add `review/tests/support/ids.py` (`ac_id`) and `review/tests/support/replies.py` reply builders (covers: REVIEW-CHECKS-AC01, REVIEW-CHECKS-AC02)
- [x] 1.2 Write failing tests: untested touched AC gives one major AC-level `ac-tested` with trace evidence and no LLM call (covers: REVIEW-CHECKS-AC01)
- [x] 1.3 Implement `checks.deterministic` and call it from `run.py` in place of the inline loop (covers: REVIEW-CHECKS-AC01)
- [x] 1.4 Write failing tests: approved-on-base AC changed with `approval_stale` gives a blocker `spec-drift` without an LLM call; re-approved gives none and the old finding becomes `fixed` (covers: REVIEW-CHECKS-AC04)
- [x] 1.5 Implement the blocker part of `deterministic` and the `checked` pairs (covers: REVIEW-CHECKS-AC04)
- [x] 1.6 Write failing tests for `replies.parse_ac_reply`: valid reply, fenced JSON, unknown hunk ID, unknown label, empty reason, unreadable text (covers: REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC06)
- [x] 1.7 Implement `replies.py` and `prompts.hunk_ids`, the AC system text and `PROMPT_VERSION` (covers: REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04)
- [x] 1.8 Write failing tests: verdicts, `ac-implemented`, `unrequested-change` and `contradicts` findings, placement on the first added line, verdict table in the summary (covers: REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04)
- [x] 1.9 Implement `checks.llm_checks` for AC prompts, placement and the summary table (covers: REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04)
- [x] 1.10 Write failing tests: correctness on and off, failing input required, changed line required (covers: REVIEW-CHECKS-AC05)
- [x] 1.11 Implement `prompts.correctness_request`, `replies.parse_bugs` and the correctness part of `llm_checks` (covers: REVIEW-CHECKS-AC05)
- [x] 1.12 Write failing tests: `screen` drops blank evidence and out-of-diff findings and the counts are logged; every finding of 1.2 to 1.10 passes `findings_format_problems`; contract test with `SPECONE_EXE` (covers: REVIEW-CHECKS-AC06)
- [x] 1.13 Implement `screen`, `findings_format_problems` and the drop log in `run.py` (covers: REVIEW-CHECKS-AC06)
- [x] 1.14 Run `make check` and `specone validate` (covers: REVIEW-CHECKS-AC01, REVIEW-CHECKS-AC02, REVIEW-CHECKS-AC03, REVIEW-CHECKS-AC04, REVIEW-CHECKS-AC05, REVIEW-CHECKS-AC06)
- [x] 1.15 Owner-accepted 2026-12-01 (PROGRESS owner question 17): failing tests, then `mapping.build_map(head_approvals=)`; `run._build` passes `not event.is_fork`, so a fork's own re-approval is stale unless the base approval already holds the AC's head hash (covers: REVIEW-CHECKS-AC04)
