# Design: Cost and noise controls (COST-NOISE)

## Host plan

None.

## Approach

Three pure modules from `review/ARCHITECTURE.md` (Module map), plus small
changes to `summary.py`, `run.py` and the LLM seam. Build order is
PARTIAL-RUNS, COST-NOISE, REVIEW-CHECKS, REVIEW-INCREMENTAL, so this
design relies on PARTIAL-RUNS' `RetryingClient`, `AnthropicClient`,
`OpenAICompatibleClient` (`llm.py`) and partial-run notes (`limits.py`).
The LLM lenses themselves (what is asked, how replies are parsed) are
REVIEW-CHECKS; here a pass is any callable that turns one AC into
findings, and tests pass a stub one built on `StubLlm`.

- **Minimum severity and comment limit (AC01, AC02):**
  `noise.select(findings, min_severity, max_comments) -> Selection`.
  Input: open, confirmed findings (settled findings are removed first by
  `store.split_settled`; unconfirmed ones never reach it). Findings below
  `min_severity` are only counted per severity (`below`). The rest are
  sorted by severity (worst first), then path, then start line (path is
  `location.path`, or `spec_path` for an AC-level finding, line 0), then
  fingerprint as the last tie-break so the order is total. The first
  `max_comments` are `inline`; the rest are `over_limit`. `gate.counted`
  is unchanged: limits never change what the gate counts (ACTION-IO-AC05).
  Posting `inline` as review comments is REVIEW-PUBLISH (R3); until then
  `run.py` lists `inline` as the findings table and `over_limit` and
  `below` under their own headings in the job summary.
- **Two-pass reproduction (AC03):** `noise.run_passes(ac_ids, ask,
  reproduce) -> Passes`. For each AC in the given order it calls
  `ask(ac_id)` `reproduce` times back to back, so a budget stop leaves
  whole ACs unreviewed. `noise.reproduce(first, second)` is pure: a
  finding of pass 1 is confirmed when pass 2 has the same fingerprint, or
  the same `ac_id`, same `location.path` and an overlapping line range;
  the pass-1 copy is kept with `passes=2`. Every other finding of either
  pass is `unconfirmed` (pass-1 copy wins on duplicates). With
  `reproduce: 1` each finding is confirmed with `passes=1`. Deterministic
  findings never go through `run_passes`. Unconfirmed findings go to a
  collapsed `<details>` "Unconfirmed (found by one pass only)" part of
  the summary, never inline and never counted.
- **Budget stops (AC04):** `budget.Meter` wraps the `LlmClient`
  (`RetryingClient` in production) and implements the same protocol, so
  `ask` only sees an `LlmClient`. Before each `complete`:
  `n = client.count_input_tokens(request)`;
  `worst = n x price.input_max + request.max_tokens x price.output`
  (prices per million tokens, `Decimal`). The call is made only if
  `spent + worst <= budget_usd` and `tokens_sent + n <= max_input_tokens`;
  else it raises `Stopped("budget")` or `Stopped("input_tokens")` and
  makes no call. After a call, `spent` grows by the reply's actual cost
  (AC06 formula) and `tokens_sent` by `n`. Since actual cost is never
  above `worst` (see Risks), `spent` never exceeds `budget_usd`. A model
  missing from the price table skips the cost test, keeps the token test,
  and the summary says "cost limit not enforced: model `<m>` has no price;
  only max-input-tokens applies". `run_passes` catches `Stopped`, stops,
  and returns the ACs not reviewed (the stopped AC and every later one);
  `run.py` adds the partial note through `limits` with those AC IDs.
  `LlmRequest.max_tokens` is already a required field, so every call sets
  its output cap.
- **Only what is needed (AC05):** `prompts.build(instructions, spec_text,
  ac, hunks, tests, stack) -> LlmRequest`. `system` = the fixed
  instructions (with `PROMPT_VERSION`); `prefix` = the AC's own
  `spec.md` with its `## Acceptance criteria` section removed
  (`specdoc.without_acs`), so it is identical for every AC of that spec
  and in both passes; `user` = this AC's heading and text, the spec's
  hunks (`ReviewMap.hunks[spec_id]`), the head text of the test files
  linked to this AC (`ReviewMap.tested_at_head[ac_id]`) and the stack
  summary (`prompts.stack_summary(specone.stack(head))`, new
  `SpeconeCli.stack`), each quoted in a fence longer than any backtick run
  in it. Nothing else from the trees is read. The clients already send
  `system`, then `prefix` (Anthropic: `cache_control` on it), then
  `user`; a contract test pins that order.
- **Cost reported (AC06):** `budget.cost(reply, price) -> Decimal` =
  `input_tokens x input + cache_write_input_tokens x cache_write +
  cached_input_tokens x cache_read + output_tokens x output`, all from
  the provider's reported counts. `Meter.report() -> CostReport`
  (`usd: Decimal | None`, token totals). `cost-usd` is `usd` rounded half
  up to 4 decimal places, `0` when no call was made (REVIEW-INCREMENTAL-AC04),
  and `unknown` with no price; the summary line shows the cost (or
  "unknown") and the three token totals.

Rejected: a cheaper first-pass model (allowed but not needed in v1, spec
constraint); running pass 2 only on pass-1 findings (passes must be
independent); estimating tokens locally for Anthropic (the count endpoint
is exact and free); one prompt for all ACs of a spec (breaks "only that
AC" and per-AC budget stops).

Risks and questions for the owner:

- **Cache-write price (AC04).** Anthropic charges more than the base
  input price for tokens written to the prompt cache. If `worst` used the
  base input price, a cache write could make the reported cost exceed
  `budget-usd`, breaking AC04's last line. `Price.input_max` is
  therefore `max(input, cache_write)`. Recommended reading of "input
  price" in AC04: the highest price an input token can cost. AC text is
  unchanged; owner to confirm.
- **`LlmReply` needs cache-write tokens (AC06).** R1's `LlmReply` has no
  field for them. Add `cache_write_input_tokens: int = 0` to `llm.py` and
  to `review/ARCHITECTURE.md` (task 2.1). Client mapping: Anthropic
  `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`,
  `output_tokens`; OpenAI `prompt_tokens - cached_tokens`, 0,
  `prompt_tokens_details.cached_tokens`, `completion_tokens`.
- **Exit code on a budget stop.** AC04 says the review is posted as
  partial but not whether the job fails. Recommended: it does not fail
  for the stop alone (like a size cap, PARTIAL-RUNS-AC03); the gate still
  applies to the findings it has. Owner to confirm before task 4.2.
- **"Spec text" in the prefix (AC05).** Recommended reading: the spec
  without its AC sections, so the prompt holds only the one AC's text and
  the prefix is still stable. Owner to confirm.
- **Price table.** `budget.PRICES` is keyed by model name and filled at
  release from the providers' pricing pages; tests inject their own
  table. A model served under a known name by a custom `llm-base-url` gets
  the public price (may be wrong for a proxy). Values are never guessed in
  code review; the release checklist re-verifies them.
- **Linked test files are sent whole.** A huge test file can use much of
  `max-input-tokens`; AC04 stops the call safely, and PARTIAL-RUNS caps
  apply first.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/noise.py` | `Selection`, `select`, `Passes`, `reproduce`, `run_passes` | COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC04 |
| `review/src/specone_review/budget.py` | `Price`, `PRICES`, `cost`, `CostReport`, `Meter`, `format_usd` | COST-NOISE-AC04, COST-NOISE-AC06 |
| `review/src/specone_review/prompts.py` | `PROMPT_VERSION`, `build`, `stack_summary`, fence quoting | COST-NOISE-AC05 |
| `review/src/specone_review/errors.py` | `Stopped(reason: StopReason)`, unless PARTIAL-RUNS added an equal one | COST-NOISE-AC04 |
| `review/src/specone_review/llm.py` | `LlmReply.cache_write_input_tokens`; client token mapping | COST-NOISE-AC06 |
| `review/src/specone_review/specdoc.py` | `without_acs(text)` | COST-NOISE-AC05 |
| `review/src/specone_review/specone_cli.py` | `SpeconeCli.stack(root)` (schema `specone.stack/1`) | COST-NOISE-AC05 |
| `review/src/specone_review/summary.py` | Below-min counts, over-limit list, collapsed unconfirmed list, cost line | COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC06 |
| `review/src/specone_review/run.py` | Meter around the client, `run_passes`, `select`, cost into `cost-usd` | COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC04, COST-NOISE-AC06 |
| `review/ARCHITECTURE.md` | `LlmReply` field, `Stopped`, `SpeconeCli.stack` (contract first) | COST-NOISE-AC04, COST-NOISE-AC06 |
| `review/tests/test_cost_noise.py` | Tests (pure functions, `StubLlm`, fake specone runner) | COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC04, COST-NOISE-AC05, COST-NOISE-AC06 |
| `review/tests/support/stub_llm.py` | Token count per request (callable or sequence), default unchanged | COST-NOISE-AC04 |

## Interfaces

```python
# noise.py
@dataclass(frozen=True)
class Selection:
    inline: tuple[Finding, ...]                  # at most max_comments, worst first
    over_limit: tuple[Finding, ...]              # listed in the summary
    below: dict[Severity, int]                   # counted only
def select(findings: Sequence[Finding], min_severity: Severity, max_comments: int) -> Selection
def reproduce(first: Sequence[Finding], second: Sequence[Finding]) -> tuple[list[Finding], list[Finding]]
@dataclass(frozen=True)
class Passes:
    confirmed: tuple[Finding, ...]; unconfirmed: tuple[Finding, ...]
    not_reviewed: tuple[str, ...]; stop: StopReason | None
    verdicts: dict[str, str]              # pass-1 verdict per reviewed AC (R2 review)
@dataclass(frozen=True)
class Review: findings: tuple[Finding, ...] = (); verdict: str | None = None
Ask = Callable[[str], Review]
def run_passes(ac_ids: Sequence[str], ask: Ask, passes: int) -> Passes

# budget.py
@dataclass(frozen=True)
class Price: input: Decimal; output: Decimal; cache_write: Decimal; cache_read: Decimal  # USD / 1M tokens
PRICES: Mapping[str, Price]
def cost(reply: LlmReply, price: Price) -> Decimal
@dataclass(frozen=True)
class CostReport: usd: Decimal | None; input_tokens: int; cached_input_tokens: int
                  cache_write_input_tokens: int; output_tokens: int; calls: int
class Meter:                                     # an LlmClient
    def __init__(self, client: LlmClient, price: Price | None,
                 budget_usd: Decimal, max_input_tokens: int) -> None
    def count_input_tokens(self, request: LlmRequest) -> int
    def complete(self, request: LlmRequest) -> LlmReply  # raises Stopped before an over-limit call
    def report(self) -> CostReport
def format_usd(report: CostReport) -> str        # "0.0123", "0" or "unknown"

# prompts.py
PROMPT_VERSION: str
def build(instructions: str, spec_text: str, ac: AcRef, hunks: Sequence[Hunk],
          tests: Mapping[str, str], stack: str, max_tokens: int) -> LlmRequest
def stack_summary(payload: Mapping[str, Any]) -> str
```

## Test plan

All tests in `review/tests/test_cost_noise.py`; fixture AC IDs are built with the
`under`-style helper so `specone validate` never sees them.

- **AC01:** `select` with `min_severity=MAJOR` and one finding per
  severity: `inline` holds the blocker and major; `below` is
  `{MINOR: 1, NIT: 1}`; the summary has the counts and no row for them;
  `gate.counted` still counts a minor deterministic finding.
- **AC02:** 14 findings at or above major with mixed severities, paths and
  lines, `max_comments=10`: `inline` is the 10 worst in (severity, path,
  line) order; `over_limit` is the other 4, each listed in the summary;
  shuffled input gives the same result.
- **AC03:** `reproduce`: same fingerprint confirms; different code but
  same AC, path and overlapping lines confirms; same AC on another file
  does not; one-pass findings are `unconfirmed` and appear inside
  `<details>` in the summary and not in the findings table, and
  `gate.counted` skips them. `run_passes` with `reproduce=2` calls `ask`
  twice per AC (StubLlm records 2 requests per AC); with 1, once; a
  deterministic `ac-tested` finding is never passed through.
- **AC04:** `Meter` with an injected price table and `StubLlm` token
  counts: a call whose worst case lands exactly on `budget_usd` is made;
  one cent more is refused with no `complete` call; the token limit works
  the same way at the boundary; after a stop `run_passes` lists the
  stopped and later ACs as not reviewed and the summary note names them;
  over many scripted replies at the worst case `report().usd <=
  budget_usd`; a cache-write-heavy reply never pushes `spent` over the
  budget; an unknown model enforces only tokens and the summary says so.
- **AC05:** build requests for two ACs of LOGIN with an unrelated file
  and another spec in the head tree: the user text holds the AC's text,
  its hunks, its linked tests and the stack summary; the other AC's text,
  the unrelated file and the other spec are absent; `system` and `prefix`
  are identical across both ACs and both passes; a backtick run in a hunk
  cannot close its fence; the Anthropic client body puts system, then the
  prefix block with `cache_control`, then user (injected transport).
- **AC06:** `cost` from reported counts, including cached and cache-write
  tokens, matches a hand-computed `Decimal`; a full `run.run` with
  `StubLlm` sets `cost-usd` to that value and the summary shows it; no
  call gives `0`; an unknown model gives `cost-usd=unknown`, the summary
  says "unknown" and shows the token counts.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `decimal.Decimal`, `ROUND_HALF_UP` | Python 3.11+ stdlib | Python docs |
| Anthropic Messages `usage` (`input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens`), `/v1/messages/count_tokens`, `cache_control` | Current Messages API | Provider docs, re-checked before task 2.2 |
| OpenAI-compatible `usage.prompt_tokens`, `completion_tokens`, `prompt_tokens_details.cached_tokens` | Chat Completions | Provider docs, re-checked before task 2.2 |
| Model prices | At release | Providers' pricing pages; table re-verified per release |
| `specone stack --json` | specone schema `stack/1` | `docs/schemas/` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: `min-severity: major` keeps blocker and major inline, counts minor and nit in the summary only; the gate is unchanged (covers: COST-NOISE-AC01)
- [x] 1.2 Write failing tests: 14 findings with `max-comments: 10` give the 10 worst inline in severity, path, line order and list the other 4 in the summary (covers: COST-NOISE-AC02)
- [x] 1.3 Implement `noise.select` and the summary parts for below-min and over-limit findings (covers: COST-NOISE-AC01, COST-NOISE-AC02)
- [x] 2.1 Update `review/ARCHITECTURE.md` and `llm.py`: `LlmReply.cache_write_input_tokens`, `Stopped`, `SpeconeCli.stack` (covers: COST-NOISE-AC04, COST-NOISE-AC06)
- [x] 2.2 Write failing tests: `cost` from reported counts, `format_usd`, client token mapping for both providers, unknown model (covers: COST-NOISE-AC06)
- [x] 2.3 Implement `budget.Price`, `PRICES`, `cost`, `CostReport`, `format_usd` and the client token mapping (covers: COST-NOISE-AC06)
- [x] 3.1 Write failing tests: `Meter` boundary cases for `budget-usd` and `max-input-tokens`, no call after a refusal, reported cost never above the budget, unknown model enforces tokens only (covers: COST-NOISE-AC04)
- [x] 3.2 Implement `budget.Meter` and per-request token counts in `StubLlm` (covers: COST-NOISE-AC04)
- [x] 4.1 Write failing tests: `reproduce` matching rules, `run_passes` call counts for 1 and 2, unconfirmed list collapsed in the summary and not counted, a stop lists the ACs not reviewed (covers: COST-NOISE-AC03, COST-NOISE-AC04)
- [x] 4.2 Implement `noise.reproduce`, `run_passes` and the partial note through `limits`; budget-stop exit code per the owner's answer (covers: COST-NOISE-AC03, COST-NOISE-AC04)
- [x] 5.1 Write failing tests: a request holds only its AC's text, hunks, linked tests and stack summary; prefix identical across ACs and passes; fence quoting; Anthropic body order (covers: COST-NOISE-AC05)
- [x] 5.2 Implement `prompts.build`, `stack_summary`, `specdoc.without_acs` and `SpeconeCli.stack` (covers: COST-NOISE-AC05)
- [x] 6.1 Write failing tests: `run.run` with `StubLlm` and a stub `ask` sets `cost-usd`, shows cost and token counts in the summary, and applies `select` (covers: COST-NOISE-AC01, COST-NOISE-AC03, COST-NOISE-AC06)
- [x] 6.2 Wire `Meter`, `run_passes`, `select` and the cost report into `run.py` (covers: COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC04, COST-NOISE-AC06)
- [x] 6.3 Run `make check` and `specone validate` (covers: COST-NOISE-AC01, COST-NOISE-AC02, COST-NOISE-AC03, COST-NOISE-AC04, COST-NOISE-AC05, COST-NOISE-AC06)
