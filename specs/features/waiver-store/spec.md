---
id: WAIVER-STORE
title: Stored waivers for audit advisories, with an expiry date
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/cli/src/specone/guard.py, plugin/skills/security/, plugin/cli/src/specone/templates/skills/specone-security/, docs/schemas/audit-1.schema.json, docs/cli-json.md]
tests: [plugin/cli/tests/test_waiver_store.py]
depends_on: [CLI-AUDIT, SKILL-SECURE, AUDIT-NO-FIX, HUMAN-ONLY, GUARD-GAPS-TWO, SECURITY-NEXT, SCHEDULED-AUDIT, CLEAR-QUESTIONS]
last_reviewed: 2026-12-24
test: make -C ../.. test-spec SPEC=WAIVER-STORE
---

# Stored waivers for audit advisories, with an expiry date

## Purpose

`/specone:security` asks "Why not fix <advisory ID>?" for each advisory the user does not fix, and writes the typed reason only into that run's SARIF report. The next run forgets it and asks again, so an advisory with no fixed version is asked about every run. Common tools keep such decisions in one committed file with a reason and an expiry date: OSV-Scanner `osv-scanner.toml` (`[[IgnoredVulns]]` with `id`, `reason`, `ignoreUntil`), Snyk `.snyk` (`reason`, `expires`; `snyk ignore` expires after 30 days by default), Trivy `.trivyignore.yaml` (`expired_at`). This spec does the same: an advisory waiver is kept in `.specone/audit-waivers.toml` for 30 days; only the owner stores it, with `specone audit waive` or `/specone:waive <advisory ID> <reason>` (WAIVER-HUMAN). Until then the advisory is shown as waived and is not asked about again. Outcome: a waived advisory is asked about again only after its waiver expires. Measure: in a second run within 30 days, 0 waiver questions for an advisory the owner waived after the first run (the AC03 and AC02 tests).

## Users and scenarios

- A developer waives an advisory with no fixed version, typing "not reachable: we never parse untrusted YAML". The next week's run lists it as "waived until 2027-01-22" and asks nothing about it.
- 30 days later the waiver has expired. The run lists the advisory as open again, with a warning that its waiver expired, and asks again.
- A reviewer sees the new waiver in the pull request diff of `.specone/audit-waivers.toml`, with who waived it, the reason and the date it ends.
- An agent tries to add a waiver by editing the file. The guard denies it.

## Requirements

- When the owner runs `specone audit waive` (WAIVER-HUMAN), the system shall store that advisory waiver in `.specone/audit-waivers.toml` with an expiry date.
- When `specone audit` runs and an advisory has a stored waiver that has not expired, the system shall mark the advisory as waived in every output.
- While an advisory has an unexpired stored waiver, the system shall not offer it for fixing in `/specone:security` and shall not ask for a waiver reason for it.
- If an agent tool call edits or writes `.specone/audit-waivers.toml`, the system shall deny it.

## Acceptance criteria

### WAIVER-STORE-AC01: The owner's command stores advisory waivers

- **Given** an advisory ID and the owner's reason
- **When** the owner runs `specone audit waive <ID> --reason <reason>` (WAIVER-HUMAN-AC01)
- **Then** the waiver is stored in `.specone/audit-waivers.toml` as one `[[waivers]]` table with `id`, `by`, `reason` (secrets masked), `at` (today, UTC) and `until` (today + 30 days, UTC), and the next report shows it as waived with those values.
- **And** the report run (`specone audit --sarif <path> --input -`) stores no waiver: an advisory or code-finding (`F<n>`) input waiver is written to that report only (WAIVER-HUMAN-AC02).
- **And** a new waiver for an ID already stored replaces that entry; entries whose `until` has passed are removed in the same write; every other entry, including one whose advisory no audit lists, is kept as it was.
- **And** when `specone audit` exits 1 for any reason (bad input, OSV unreachable, a refused `--sarif` path, a failed report write), the file is not created or changed; when the file cannot be written (no permission, a folder or a symlink at its path), `specone audit waive` exits 1 naming it.

### WAIVER-STORE-AC02: Every audit output shows a stored waiver

- **Given** `.specone/audit-waivers.toml` with an entry whose `until` is today or later
- **When** `specone audit` runs (with or without `--json`, `--sarif` or `--issue`)
- **Then** each advisory whose `id` or one of its `aliases` equals the entry's `id` has `waiver` `{"by", "at", "reason", "until"}` in the JSON; every other advisory has `waiver: null`.
- **And** the text output ends that advisory's line with `waived until <until>`; the report shows it as waived with the stored values without an input waiver; `report.waived` counts it.
- **And** `next` (SECURITY-NEXT-AC02) counts only advisories with `waiver: null`; with none left, `next` is null.
- **And** the `--issue` table (SCHEDULED-AUDIT-AC03) leaves waived advisories out and adds the line `<N> waived in .specone/audit-waivers.toml until their dates.` when N > 0; with every advisory waived, the table gives way to `No known advisories.` plus that line.

### WAIVER-STORE-AC03: The security skill does not ask again

- **Given** `plugin/skills/security/SKILL.md` and its portable copy `specone-security`, and an audit where some advisories have a non-null `waiver`
- **When** step 5 shows the items
- **Then** each waived advisory is listed once under `Waived:` as `<ID> <package> <version>, until <until> (<by>: <reason>)`, is not an item to pick, is not in the recommended set and gets no "Why not fix" question; with no other item left to pick, the "Which should I fix?" question is not asked.
- **And** step 8 sends no input waiver for it (the CLI applies the stored one); step 9 counts it as waived, not open, and it is never the `Next:` command.
- **And** a waiver the user gives in this run, including the AUDIT-NO-FIX `waive` choice, is kept in the step 8 report only; the step 9 summary shows the owner's command that stores it for 30 days (WAIVER-HUMAN-AC05).
- **And** both copies say the same (`make skills`), checked by one test with line endings and wrapping normalized.

### WAIVER-STORE-AC04: An expired or broken waiver never hides an advisory

- **Given** `.specone/audit-waivers.toml` with an entry whose `until` is before today, or a file that is not valid TOML, or an entry with a missing or empty `id`, `by` or `reason`, or an `until` or `at` that is not a `YYYY-MM-DD` date
- **When** `specone audit` runs
- **Then** that entry (for a broken file, every entry) waives nothing; the advisory is listed open, and `warnings` has one item naming the file and the ID (or the TOML line) and the reason: `waiver for <ID> expired on <until>`, or the parse error.
- **And** without `--sarif` the exit code is unchanged; with `--sarif` and a file that is not valid TOML or has a broken entry, the command exits 1 naming the file, writes no report and does not change the file, so a hand-edited file is never overwritten.
- **And** a missing file means no stored waivers, with no warning.

### WAIVER-STORE-AC05: Agents cannot write the waiver file

- **Given** a Claude Code session with the specone plugin
- **When** an agent or subagent writes `.specone/audit-waivers.toml` in any way the guard refuses for `state.json` and `review.sarif` (HUMAN-ONLY-AC06 as widened by GUARD-GAPS-TWO: Edit, Write, MultiEdit, NotebookEdit, or a Bash write target such as a redirect, `tee`, `cp`, `mv`, `rm`, `sed -i`, `dd of=`, `ln` or `rsync`), with the name in any letter case
- **Then** `specone guard` denies it with a reason saying only the specone CLI writes this file, the owner stores waivers with `/specone:waive`, and the owner edits it by hand; reading it and git commands stay allowed.

## Constraints and non-goals

- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- One store path: `specone audit waive`, run only by the owner (WAIVER-HUMAN); the `--sarif` input waivers (CLI-AUDIT-AC02) stay in their report. Reasons are only the user's typed words (SKILL-SECURE-AC05, CLEAR-QUESTIONS-AC05). `specone findings waive` (review findings of a spec) is a different store and is unchanged.
- Human-only: a waiver comes only from the owner's command (WAIVER-HUMAN); the guard refuses an agent's `audit waive` and every agent write of the file (AC05). The file is committed (it is not under `state/` or `reports/`, so `.specone/.gitignore` does not cover it), so every new or changed waiver also shows in the pull request diff, a second check. The audit branch of step 6 never commits, so the change stays for the user, as today.
- File format, kept small like `osv-scanner.toml`: one `[[waivers]]` table per advisory with exactly `id`, `by`, `at`, `reason`, `until`; dates as `YYYY-MM-DD` strings. Written atomically; read with `tomllib` (standard library, no new dependency). Entries are written sorted by `id`. An entry with an unknown key is broken (AC04). The CLI rewrites the whole file, so hand comments are not kept; its first line says `# Written by specone audit; edit until or delete entries by hand.`
- Expiry: 30 days from the waive date, as Snyk's `snyk ignore` default; there is no expiry question (owner rule: no extra questions). The owner changes `until` or deletes an entry by hand in their editor; the CLI accepts any valid date there. A waiver is active through its `until` day (UTC) and expired from the next day, as OSV-Scanner's `ignoreUntil`.
- Matching is by advisory ID or alias across the whole project, as OSV-Scanner does: the same advisory in two apps or two package versions is waived in all of them. The waiver is not tied to a package version, so upgrading to a still-vulnerable version keeps it waived until it expires.
- Amends, each with a History line, AC text unchanged: CLI-AUDIT-AC02 (advisory waivers are also stored; stored ones appear in the report without an input waiver), SKILL-SECURE-AC05 (an advisory with an active stored waiver is not offered or asked about), AUDIT-NO-FIX-AC02 (the `waive` choice is stored for 30 days; its "Re-runs ... asks again" corner case no longer holds), HUMAN-ONLY-AC06 (one more file only the CLI writes). SECURITY-NEXT-AC02 and SCHEDULED-AUDIT-AC03 are not approved yet; their text gets the AC02 rule before approval.
- Schema: `advisories[].waiver` is added to `docs/schemas/audit-1.schema.json` (object with the four string fields, or null), always set by the CLI and not in `required`, so `specone.audit/1` stays (a new optional field does not bump it, `docs/cli-json.md`). `packages[]`, `upgrade_to` and the exit codes do not change.
- Corner cases:
  - Empty: with no advisory waiver in the input and no stored entry, the file is not created; when removals leave no entry, the file keeps only its first line (it is not deleted).
  - Offline: OSV unreachable exits 1 before any write (AC01); stored waivers are untouched.
  - Concurrency: two `specone audit waive` runs at once: the file is written with the existing atomic write, the last writer wins; no lock (runs are interactive and rare).
  - Windows: the file is written with `\n` line endings and read with either; paths in messages use `/`.
  - Secrets: `by` and `reason` are masked before storing, as the report masks them today.
  - An input waiver that names an advisory this audit does not list is still refused (CLI-AUDIT-AC02 check). The owner's command stores any advisory ID; a mistyped one matches nothing and expires (WAIVER-HUMAN).
  - Waived advisory later fixed by an upgrade: the audit no longer lists it; the entry stays until it expires and then is removed by the next `specone audit waive` or by hand.
- Non-goals: waivers for code findings across runs (their IDs are per run); reading `osv-scanner.toml` or `.snyk`; a waiver per package version or path (Snyk's path rules); notifying when a waiver is about to expire.

## Glossary

- **Advisory**: one known vulnerability from OSV for a package version, listed by `specone audit`.
- **Waiver**: a recorded decision not to fix an item now, with who decided, the user's typed reason and the date.
- **Stored waiver**: an advisory waiver kept in `.specone/audit-waivers.toml` between runs.
- **Expiry (`until`)**: the last day the stored waiver applies; after it the advisory is open again.
- **Alias**: another ID of the same advisory (for example a CVE for a GHSA), from the advisory's `aliases`.
- **Portable copy**: the rendered skill for other tools under `plugin/cli/src/specone/templates/skills/`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Decided (recommended, owner to confirm): the store is one committed TOML file, `.specone/audit-waivers.toml`, shaped like `osv-scanner.toml`, written only by `specone audit --sarif`.
- [x] Decided (recommended, owner to confirm): a stored waiver expires after 30 days (Snyk's default); no expiry question; the owner edits `until` by hand.
- [x] Decided (recommended, owner to confirm): only advisory waivers are stored; code-finding (`F<n>`) waivers stay in the report only.
- [x] Decided (recommended, owner to confirm): the guard denies agent writes to the file, as for `state.json` and `review.sarif`.
- [x] Decided (recommended, owner to confirm): the weekly `--issue` leaves waived advisories out of the table and counts them in one line.

## History

- 2026-12-23: Created (v0.32, proposal S2 of docs/proposals/2026-12-22-standards-followups.md).
- 2026-12-23: Constraint "Human-only" renamed "Control" (audit, owner decision 2026-12-23): the committed file's pull request diff is the control for stored waivers; the guard blocks direct writes only, and the CLI report path stays. AC text unchanged.
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): AC01 (the report run stores no waiver; `specone audit waive`, run only by the owner, stores it), AC03 (step 9 shows the owner's `/specone:waive` command instead of storing), AC05 (refusal names `/specone:waive`), the Constraints lines "One waive path ... No new command" and "Human-only ... pull request diff" (the guard is the control; the diff a second check) the non-goal "a `specone audit waive` command", the Purpose, measure and first Requirement, and the corner cases on unknown IDs, expiry removal by the next report write and concurrent report runs. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: WAIVER-STORE-AC01, WAIVER-STORE-AC03, WAIVER-STORE-AC05 amended: WAIVER-HUMAN: only the owner stores an advisory waiver (specone audit waive or /specone:waive); the report run keeps input waivers in the report only; AC01, AC03, AC05 and the Constraints follow
- 2026-12-24: Done (full lane); change note changes/2026-12-24-waiver-store.md.
