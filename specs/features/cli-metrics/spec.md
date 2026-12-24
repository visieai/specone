---
id: CLI-METRICS
title: Metrics: add entries and record a summary
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/metrics.py]
tests: [plugin/cli/tests/test_metrics.py]
depends_on: [CLI-STATE, CLI-FINDINGS, CLI-TRACE, CLI-APPROVE]
last_reviewed: 2026-12-24
---

# Metrics: add entries and record a summary

## Purpose

specone counts a few things per spec so the team can see how well the process works (brief section 13): how many questions were asked, how many findings the spec review raised, how many tokens were used, how many review findings came up, how often work went backward, and how well the ACs are tested. Skills add small entries while they work with `specone metrics add`. When a spec is finished, `specone metrics record` turns these entries, the state history, the review findings and the trace into one summary file. Both commands are CLI code, so every skill can use them without depending on the done step.

## Users and scenarios

- The spec skill asks the user a question and records it with `specone metrics add PWRESET --question "Who can reset a password?"`.
- The spec review records each finding with `specone metrics add PWRESET --spec-finding <text>`.
- The build flow of `/specone:spec` finishes a step and records the token use the host reported.
- The done step runs `specone metrics record PWRESET` to write the summary.

## Requirements

- When an entry is added, the system shall append it to the spec's metrics file with the time it was added.
- When a summary is recorded, the system shall compute it only from recorded data and never invent a value.

## Acceptance criteria

### CLI-METRICS-AC01: Add an entry

- **Given** an existing spec
- **When** `specone metrics add <id> --question <text>`, `specone metrics add <id> --spec-finding <text>` or `specone metrics add <id> --tokens <n> --step <step>` runs
- **Then** one entry with its kind, value, step (if given) and time (UTC ISO 8601) is appended to `<spec folder>/metrics.json`, creating the file if needed; none of `--question`, `--spec-finding` or `--tokens`, more than one of them, or `--tokens` (or `--agents`) that is not a whole number of 0 or more, or is above 10^15, is a usage error (exit 2); a `--question` or `--spec-finding` text over 10,000 characters is a usage error (exit 2, STATE-SIZE-AC01); a write that would make `metrics.json` larger than 1,000,000 bytes exits 1 and leaves the file unchanged (STATE-SIZE-AC06); and an unknown ID exits 1 and nothing is written

### CLI-METRICS-AC02: Record the summary

- **Given** a spec with added entries, a state history, and possibly a `review.sarif`
- **When** `specone metrics record <id>` runs
- **Then** `<spec folder>/metrics.json` matches schema `specone.metrics/1` (docs/cli-json.md) and its summary has: question count, spec-review finding count and token total from the added entries (tokens null when none were added), findings by severity and lens from `review.sarif` (all zero when it does not exist), rework loops, forced moves and seconds per state from the state history, and AC count, tested AC count and AC coverage from the trace; the added entries are kept

## Constraints and non-goals

- Only the CLI writes `<spec folder>/metrics.json`, with the same lock and write-then-rename rule as the state file (CLI-STATE-AC05).
- Running `record` again replaces the summary; it never adds entries twice. With no new entry, state move or finding since the last run, it leaves the file byte for byte unchanged, so a run after the final commit does not dirty it.
- A project summary for `specone metrics` with no action is Phase 2 (roadmap).
- The metrics file format is a public contract (D0011).
- Non-goal: trends across specs (`/specone:status --metrics`, Phase 3) and whether a change was reverted (later).

## Glossary

- **Entry**: one small fact added while working, for example one question asked.
- **Summary**: the totals written by `specone metrics record` when a spec is finished.
- **Rework loop**: a backward move in the state history (CLI-STATE-AC01).
- **Forced move**: a move made with `--force` (CLI-APPROVE-AC04).
- **AC coverage**: tested ACs divided by all ACs.

## Open questions

## History

- 2026-11-30: Created from cross-spec issue 11. `specone metrics add` had no AC, and `metrics record` was in SKILL-DONE-AC04, which caused a dependency cycle for SKILL-SPEC. Fixed cross-spec issues and trimmed (new spec, 2 ACs).
- 2026-11-30: Final consistency pass (added the `--po-finding` entry kind to AC01 and its count to AC02 (brief section 13); depends on CLI-APPROVE for forced moves).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 7): Constraints: a repeated `record` with nothing new leaves the file unchanged; the project summary is Phase 2.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Prose only, no AC text changed (owner plan 2026-12-02 (PROGRESS section B.3)): names the build flow of `/specone:spec` and `/specone:security` instead of the removed `/specone:build` and the old `/specone:secure`.
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC01, AC02 and Constraints, the metrics file is `<spec folder>/metrics.json`.
- 2026-12-05: Renamed by owner decision D0046: the `product-owner` agent is now `spec-reviewer` (name only; the state `po_review` and `--po-finding` stay).
- 2026-12-06: Renamed the state `po_review` to `spec_review` and the metrics kind `po_finding` to `spec_finding` (owner decision D0048), name only.
- 2026-12-12: Changed by METRICS-BASELINE (owner-approved): AC01 tokens entries gain `agents` (`--agents`); AC02 the summary gains lane, tokens_by_step, agent_runs, build_seconds, findings.by_status and verify_rounds_total; `specone metrics summary` gives medians per lane (the project summary is no longer deferred).
- 2026-12-13: CLI-HARDENING-AC02 makes a non-object history or runs item a clean error (exit 1 naming the file); AC text unchanged.
- 2026-12-20: CLI-METRICS-AC01 amended by FIX-BATCH-FOUR-AC02 (owner approval of FIX-BATCH-FOUR, D0034).
- 2026-12-23: Amended by PR-TEXT-FROM-METRICS-AC01: CLI-METRICS-AC02: the `metrics record` result adds `review_text` (not stored in the file). AC text unchanged.
- 2026-12-23: STATE-SIZE (draft) adds a 10,000-character text limit to AC01 and refuses a write that would make metrics.json unreadable; the AC text here changes only through `specone amend` and the owner's approval once STATE-SIZE is approved.
- 2026-12-23: CLI-METRICS-AC01 amended by STATE-SIZE-AC01 and STATE-SIZE-AC06 (text limit, size refusal); `specone amend` cannot run on this spec (no state file), so the owner re-approves it with STATE-SIZE.
- 2026-12-23: CLI-METRICS-AC01 amended: FINISH-TOUCHES: `--tokens` and `--agents` above 10^15 exit 2, as the code does (METRICS-BASELINE added `--agents`).
- 2026-12-23: CLI-METRICS-AC01 amended: FINISH-TOUCHES (2026-12-23): ACs updated to today's behavior; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-metrics.md.
