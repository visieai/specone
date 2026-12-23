# Proposal: measure the harness, not only build it

Status: accepted into v0.32 (owner, 2026-12-23): H1 RELEASE-EVAL, H2 METRICS-SINCE. Proposed 2026-12-22, for after v0.32. Raised by the owner's question
"anything need to add for harness engineering?".

## Why

specone already has the harness parts: the approved spec as the contract,
CLI guards, the plugin guard hook, role-scoped context, fresh sub-agents,
red/green proof, review findings and metrics. What is missing is a regular
measure of whether a change to a skill or a guard makes the agent's work
better or worse. Today that is judged by hand (the v0.32 plan's baseline
table was counted by hand from v0.31 records).

## H1: one eval run per release

- Before each release, run the core scenarios once on the built dist
  (`evals/agent/runner.py --runs 1`, about 5 scenarios: init, spec, spec-review,
  fix, security), owner-triggered because it costs money (lean-testing rule).
- Record pass/fail and agent calls per scenario in the release notes and
  compare with the previous release; a scenario that passed before and fails
  now blocks the release until fixed or accepted by the owner.
- Expected result: a skill regression is found before users see it.
  Measured by: the eval table in each release's notes.

## H2: batch outcome report from the metrics

- `specone metrics summary --since <tag>`: for the specs done since a tag,
  medians and totals of verify rounds, review rounds, findings by severity,
  questions asked and spec-review findings.
- Expected result: the targets of a batch plan (for v0.32: verify rounds 4 to
  2 or fewer, review rounds 3 to 1) are checked by one command, not by hand.
  Measured by: the v0.33 plan's baseline comes from this command.

## Not proposed

- No new guard or hook: the current ones cover the known failure modes, and
  each new failure found in a pilot becomes a fix spec, as OWNER-NEXT did.
