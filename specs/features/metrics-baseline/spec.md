---
id: METRICS-BASELINE
title: Measure every build the same way
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-METRICS, CLI-STATE, CLI-FINDINGS]
last_reviewed: 2026-12-12
---

# Measure every build the same way

## Purpose

Decision D0050 lets specone cut reviews and context only after measured
evidence shows the quality stays the same. Today the metrics cannot give
that evidence. Tokens are filled in for 4 of 44 specs. There is no count of
agent runs, no build time, no count of waived findings and no summary
across specs. This spec records the same numbers for every build and adds a
summary per lane. The A/B gate and later token cuts then rest on data, not
on single runs.

## Users and scenarios

- The build flow of `/specone:spec` records the tokens and agent runs of
  each step when the host shows them.
- The owner runs `specone metrics summary` to compare builds per lane before
  deciding on token cuts.

## Requirements

- When tokens of a step are recorded, the system shall also accept the
  number of agent runs of that step.
- When a spec's metrics are recorded, the system shall add per-step tokens,
  agent runs, build time, findings by status and lifetime verify rounds.
- When the owner asks for a summary, the system shall give the median, the
  minimum and the maximum per lane across finished specs, and write nothing.

## Acceptance criteria

### METRICS-BASELINE-AC01: Agent runs with tokens

- **Given** an existing spec
- **When** `specone metrics add <ID> --tokens <n> [--step <step>] --agents <k>`
  runs
- **Then** the tokens entry stores `agents` (a whole number of 0 or more;
  null when `--agents` is not given); other entry kinds are written as before
- **And** `--agents` without `--tokens`, or a value that is not a whole
  number of 0 or more, exits 2; a usage error or an unknown ID writes nothing
- **And** the line in the spec skill that records tokens names
  `--agents <k>` and says to leave it out when the host does not show the
  number of agents

### METRICS-BASELINE-AC02: More in the per-spec summary

- **Given** a spec with metric entries, a state history and possibly
  findings
- **When** `specone metrics record <ID>` runs
- **Then** the summary also has:
  - `lane`: the lane in the state file when `record` runs;
  - `tokens_by_step`: step to summed tokens, with entries without a step
    under `unknown`; null when no tokens were added;
  - `agent_runs`: the sum of `agents` over the tokens entries; null when
    there is no tokens entry or any tokens entry has no `agents`;
  - `build_seconds`: from the last move into `approved` to the last move;
    null when the spec was never approved;
  - `findings.by_status`: `open`, `fixed`, `waived` and `accepted`, each 0
    when there are none;
  - `verify_rounds_total`: the number of moves from `verifying` back to
    `implementing` whose note starts with `verify failed:`
- **And** every existing field is unchanged, and a second run with no new
  entry, state move or finding leaves the file byte for byte unchanged

### METRICS-BASELINE-AC03: Summary across specs

- **Given** specs in state `done`
- **When** `specone metrics summary --json` runs
- **Then** it returns `specone.metrics-summary/1` with `lanes.quick` and
  `lanes.full` (the lane read from each spec's state file), and the
  top-level `missing_summary` (sorted IDs of `done` specs with no summary)
- **And** each lane has `specs` (the `done` specs with a summary),
  `with_tokens` (those with tokens), and for each of `tokens`, `agent_runs`,
  `build_seconds`, `verify_rounds_total` and `findings.by_status.waived`:
  `median`, `min` and `max` over the specs that have a value (null when none
  has one)
- **And** with no specs every value is 0 or null and it exits 0; a spec whose
  metrics or state file cannot be read is listed in `unreadable` (ID and
  message), is left out, and the exit code is 1
- **And** it writes no file; without `--json` it prints one line per lane

## Constraints and non-goals

- Standard library only (`statistics.median`); no new dependency; no paid
  runs.
- Tokens and agent runs are never estimated; a missing value stays null.
  This spec does not make tokens recorded more often; `with_tokens` shows the
  gap.
- `specone.metrics/1` only gains fields (D0011). The first `metrics record`
  after the upgrade rewrites a summary that lacks the new fields, once.
- A waived finding is counted as waived; specone does not judge whether the
  reviewer was wrong.
- `metrics summary` gives one snapshot, not trends over time; the CLI-METRICS
  non-goal on trends stays. `docs/cli-json.md` documents the new schema.
- Changes approved ACs: CLI-METRICS-AC01 (new `--agents`), CLI-METRICS-AC02
  (new summary fields), and the CLI-METRICS constraint that put a project
  summary in a later phase. They need the owner's re-approval (D0034); the
  CLI-METRICS text is updated in the same change with a History line.
- Non-goals: token budgets (they wait for 5 comparable builds per lane),
  changes to the review flow, slow-test profiling.

## Glossary

- **Lane:** the path a spec takes: `full` (every step) or `quick` (no plan
  step).
- **Step:** one stage of the build flow, such as plan, implement, review or
  verify.
- **Agent run:** one subagent started by a build step; 0 when the main agent
  did the step alone.
- **Verify round:** one failed verify that sends the spec back to
  implementing.
- **A/B gate:** the 12-run comparison D0050 requires before reviews are
  reduced.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21").
