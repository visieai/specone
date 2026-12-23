# Proposal: a human-only way to store advisory waivers

Status: accepted (2026-12-23); built in v0.32 as WAIVER-HUMAN. From the v0.32 release audit
(WAIVER-STORE).

**Problem.** `specone audit --sarif --input` stores every advisory waiver
its input names in `.specone/audit-waivers.toml` for 30 days. The guard
refuses direct agent writes of the file (WAIVER-STORE-AC05), but an agent
can run the report command with a waiver the user never typed. The waived
advisory then leaves `next` and the weekly audit issue. In v0.32 the only
control is the committed file's pull request diff.

**Outcome.** Only a person can store an advisory waiver, as with review
findings (`specone findings waive` is guard-denied for agents). Reuse
`/specone:waive`: it already runs `specone owner waive` with the owner's
own words and cannot be started by the model. Give it an advisory form,
for example `/specone:waive GHSA-xxxx <reason>`, that stores the 30-day
entry. The report run keeps input waivers in that run's SARIF only.

**Measure.** An agent-run `specone audit --sarif --input` with a waiver
leaves `.specone/audit-waivers.toml` unchanged (a test). A waiver typed
through `/specone:waive` is stored and shown as `waived until <date>`.
