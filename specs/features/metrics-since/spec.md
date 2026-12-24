---
id: METRICS-SINCE
title: "Batch outcome report: metrics summary --since <ref>"
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/metrics.py, plugin/cli/src/specone/map.py, docs/cli-json.md, docs/schemas/metrics-1.schema.json, docs/schemas/metrics-summary-1.schema.json]
tests: [plugin/cli/tests/test_metrics_since.py]
depends_on: [CLI-METRICS, METRICS-BASELINE, MAP-FILL-BRANCH, CLI-STATE, CLI-FINDINGS, STATE-SIZE]
last_reviewed: 2026-12-24
test: make -C ../.. test-spec SPEC=METRICS-SINCE
---

# Batch outcome report: metrics summary --since <ref>

## Purpose

A batch plan sets targets, for example "verify rounds from 4 to 2 or
fewer". Today the owner counts the numbers by hand from each spec's
`state.json` and `metrics.json`; the v0.32 baseline was counted that way.
`specone metrics summary` (METRICS-BASELINE-AC03) already gives medians per
lane, but over every `done` spec ever, not over one batch. This spec adds
`--since <ref>` to that command: it picks the specs finished since a git
tag and gives the median and the total of the numbers a batch plan uses.
It also makes `map --fill` leave a note when it refuses an old branch
(MAP-FILL-BRANCH-AC01), so the report can say how often that refusal hit a
batch (proposal S4: keep the refusal, measure how often it happens). No new
command is added. This follows the common practice of release tools that
measure "since the last tag": `git log <tag>..HEAD`, git-cliff and
release-please all take the range from a tag to the current commit.

## Users and scenarios

- The owner closes the v0.32 batch and runs
  `specone metrics summary --since v0.31.0 --json`. The `since` part shows
  9 specs, verify rounds median 1 and total 6, review rounds median 1, no
  blocker and 2 majors, and 1 spec whose `map --fill` was refused.
- The owner writes the v0.33 plan and copies its baseline table from that
  output instead of counting by hand.
- The done step runs `map --fill` on a spec whose `feat/<id>` branch is old.
  The refusal is shown as today, and one `fill_refused` entry is added to
  the spec's `metrics.json`.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Commands to get a batch's verify rounds, review rounds, findings by severity, questions and spec-review findings | one read of each spec's files, by hand | 1 (`specone metrics summary --since <tag>`) |
| `map --fill` refusals of an old branch that can be counted later | 0 (the refusal leaves no trace) | every one, as a `fill_refused` entry |
| Source of the v0.33 plan's baseline table | hand count | this command's output |

## Requirements

- When `metrics summary` runs with `--since <ref>`, the system shall use only the `done` specs finished after that ref and add their medians and totals.
- When `map --fill` refuses because a spec branch is not based on the current base branch, the system shall add one `fill_refused` entry to the spec's metrics file.
- If the ref cannot be resolved to a commit, the system shall exit 1, name the ref and write nothing.

## Acceptance criteria

### METRICS-SINCE-AC01: Pick the specs finished since a ref

- **Given** a git repository, a tag `v1` and specs in several states
- **When** `specone metrics summary --since v1 --json` runs
- **Then** a spec is picked when its state is `done` now and its current
  history has more moves into `done` than the copy of its `state.json` in
  the commit `v1` points to; a copy that is missing or cannot be read
  counts as no move into `done`
- **And** `lanes`, `missing_summary` and `unreadable` are computed as in
  METRICS-BASELINE-AC03, but over the picked specs only
- **And** the result gains `since`: `ref` (the text given), `commit` (the
  full commit ID it points to) and `specs` (the sorted IDs of the picked
  specs that have a summary)
- **And** without `--since` the output is as today, with `since` null

### METRICS-SINCE-AC02: Medians and totals of the batch

- **Given** picked specs (AC01) with a stored summary
- **When** `specone metrics summary --since <ref> --json` runs
- **Then** `since` has `{median, total}` for each of: `verify_rounds`
  (the summary's `verify_rounds_total`), `review_rounds` (moves from
  `implementing` to `reviewing` in the state history), `questions`,
  `spec_findings`, and `findings_by_severity` with `blocker`, `major`,
  `minor` and `nit` (from the summary's `findings.by_severity`)
- **And** a spec without a value for a measure (a field missing from an
  older summary) is left out of that measure's median and total; with no
  value at all the median is null and the total 0
- **And** `since.fill_refused_specs` is the number of specs in
  `since.specs` whose `metrics.json` has at least one `fill_refused` entry
- **And** a stored value that is not a whole number from 0 to 10^15, or a
  `findings.by_severity` that is not an object, lists the spec in
  `unreadable` (exit 1), as METRICS-BASELINE treats its statistics
- **And** without `--json` it prints one more line after the lane lines:
  `since <ref>: <n> specs, verify rounds median <m> total <t>, review
  rounds median <m> total <t>, findings blocker <t> major <t> minor <t>
  nit <t>, fill refused <n>`

### METRICS-SINCE-AC03: A ref that cannot be used

- **Given** a project
- **When** `--since` names a ref that git cannot resolve to a commit, or
  the project is not in a git work tree, or git is not installed
- **Then** it exits 1 with `specone.error/1` naming the ref and the reason,
  and writes nothing
- **And** an empty `--since` value or one that starts with `-` is a usage
  error (exit 2), so the value is never read as a git option

### METRICS-SINCE-AC04: An old-branch refusal is recorded

- **Given** a spec whose spec branches are all refused by `map --fill`
  (MAP-FILL-BRANCH-AC04), at least one with the reason "is not based on
  the current <base>"
- **When** `specone map --fill <ID>` runs
- **Then** one entry `{"kind": "fill_refused", "value": <the refusal
  message>, "step": null, "at": <UTC ISO 8601 time>}` is appended to the
  spec's `metrics.json` (created when missing), and the exit code, the
  message and `spec.md` are as MAP-FILL-BRANCH-AC01 says
- **And** a refusal whose every reason is "has no merge base with <base>",
  a missing branch, or any other exit 1 adds no entry
- **And** when the entry cannot be written (the metrics file cannot be
  read, its lock cannot be taken, or the write would pass the
  1,000,000-byte limit of STATE-SIZE-AC06), the refusal is the same and nothing is written
- **And** `metrics record` keeps the entry and its per-spec summary is
  unchanged by it; `metrics add` gets no flag for this kind

## Constraints and non-goals

- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- Extends `specone metrics summary` (CLI-METRICS, METRICS-BASELINE-AC03);
  no new command. One new flag (`--since`), one new entry kind
  (`fill_refused`), one new result field (`since`).
- `--since` takes any git revision that resolves to a commit (a tag, a
  branch or a commit ID), as `git log` does; a tag is the usual case.
- "Finished since" compares the state files in the ref's tree with the
  current files, not dates: it does not depend on clocks, time zones or
  when the tag was made, and a spec reopened and finished again after the
  ref counts. A spec whose folder was renamed since the ref has no copy at
  the ref and counts when it is `done` now.
- The current files are read from the working tree, as `metrics summary`
  does today; only the ref's copies come from git (`git rev-parse`,
  `git show <commit>:<path>`, with the path taken from the repository top,
  also when the project sits in a subfolder of the repository). No fetch and no network: a tag missing from
  a shallow or tag-less clone is an unknown ref (AC03).
- Median is `statistics.median` (it may be a half, such as 1.5), as in
  METRICS-BASELINE; totals are sums. Standard library only; no new
  dependency.
- Review rounds count every move from `implementing` to `reviewing`, so a
  clean first review counts 1 and a `--no-behavior-change` move straight
  to `verifying` counts 0. The batch-end review of the whole branch is not
  in any spec's history and is not counted (non-goal).
- `metrics summary` stays read-only, with and without `--since`.
- `map --fill` writes the entry under the metrics file's lock with the
  write-then-rename rule (CLI-METRICS constraints). This is the one change
  to MAP-FILL-BRANCH-AC01's "every other file is unchanged": only
  `metrics.json` gains the entry. The refusal itself stays (proposal S4).
- A rerun that is refused again adds another entry; the report counts
  specs, not runs, so reruns do not inflate it.
- `specone.metrics/1` and `specone.metrics-summary/1` only gain (D0011):
  the `fill_refused` kind and the `since` field; `docs/cli-json.md` and
  both schemas say so.
- Amends METRICS-BASELINE-AC03 (new `--since` flag and `since` field) and
  MAP-FILL-BRANCH-AC01 (the `fill_refused` entry). Both specs get a History
  line; the amend runs after the build.
- Non-goals: trends across several batches, a chart, token or time medians
  in `since` (the lane statistics already give them), and counting
  refusals from before this spec ships.

## Glossary

- **Batch**: the specs finished between one release tag and now.
- **Ref**: a name git turns into a commit, such as a tag (`v0.31.0`).
- **Picked spec**: a `done` spec finished after the ref (AC01).
- **Verify round**: a failed verify that sends a spec back to implementing
  (METRICS-BASELINE).
- **Review round**: one move of a spec from implementing to reviewing.
- **Fill refusal**: `map --fill` exiting 1 because a spec branch is older
  than the base branch tip (MAP-FILL-BRANCH).
- **Median**: the middle value; for an even count, the mean of the two
  middle values.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Decided (recommended, owner to confirm): pick specs by comparing the state files at the ref with the current ones (moves into `done`), not by the tag's date.
- [x] Decided (recommended, owner to confirm): `map --fill` itself records the refusal (CLI, deterministic); no `metrics add` flag and no skill change.
- [x] Decided (recommended, owner to confirm): count refused specs (`fill_refused_specs`), not refused runs.
- [x] Decided (recommended, owner to confirm): review rounds are counted from the state history (`implementing` to `reviewing`), so older summaries need no rewrite.

## History

- 2026-12-23: Created (v0.32, proposal H2 in `docs/proposals/2026-12-22-harness-measure.md` and S4 in `docs/proposals/2026-12-22-standards-followups.md`; owner moved every open proposal into v0.32 on 2026-12-23).
- 2026-12-23: Spec review applied: STATE-SIZE in depends_on, fill refusals counted over `since.specs`, a non-object `findings.by_severity` is unreadable, a busy metrics lock, ref paths from the repository top.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-metrics-since.md.
