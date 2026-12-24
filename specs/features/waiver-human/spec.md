---
id: WAIVER-HUMAN
title: Only the owner stores an advisory waiver
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/cli/src/specone/guard.py, plugin/cli/src/specone/owner.py, plugin/skills/waive/SKILL.md, plugin/skills/security/, plugin/cli/src/specone/templates/skills/specone-security/, docs/schemas/audit-waive-1.schema.json, docs/cli-json.md]
test: make -C ../.. test-spec SPEC=WAIVER-HUMAN
tests: [plugin/cli/tests/test_waiver_human.py]
depends_on: [WAIVER-STORE, HUMAN-ONLY, OWNER-COMMANDS, AUDIT-NO-FIX, CLI-AUDIT, GUARD-GAPS-TWO]
last_reviewed: 2026-12-24
---

# Only the owner stores an advisory waiver

## Purpose

WAIVER-STORE keeps an advisory waiver for 30 days in `.specone/audit-waivers.toml`. Today the report run, `specone audit --sarif --input`, stores every advisory waiver its input names. The guard refuses direct agent writes of the file (WAIVER-STORE-AC05), but an agent can still run the report command with a waiver the user never typed. The waived advisory then leaves `next` and the weekly audit issue for 30 days. Review findings already work the safe way: only a person runs `specone findings waive`, through `/specone:waive`. This spec does the same for advisories. The agent may propose a waiver; only the owner stores it, with `specone audit waive` or `/specone:waive <advisory ID> <reason>`. The report run keeps an input waiver in that run's SARIF report only, as before WAIVER-STORE.

Expected outcome: no advisory waiver is stored unless a person ran the command. Measure: an agent-run report with an advisory waiver leaves `.specone/audit-waivers.toml` byte for byte unchanged, and the guard refuses an agent's `specone audit waive` (0 agent-stored waivers, the AC02 and AC04 tests); an owner-typed `/specone:waive GHSA-... <reason>` is stored and the next `specone audit` shows `waived until <date>` (the AC01 and AC03 tests).

## Users and scenarios

- `/specone:security` finds an advisory with no fixed version. The user picks `waive` and types "not reachable: we never parse untrusted YAML". The report of this run shows the waiver. The summary says it is kept for this report only and shows `/specone:waive GHSA-xxxx-xxxx-xxxx not reachable: we never parse untrusted YAML`. The owner types it; the next week's run lists the advisory as `waived until 2027-01-22`.
- An agent runs `specone audit waive GHSA-xxxx-xxxx-xxxx --reason "fine"` by itself. The guard refuses it and tells it to ask the owner.
- An agent runs `specone audit --sarif r.sarif --input -` with a waiver the user never typed. The report holds it; `.specone/audit-waivers.toml` does not change.
- In Codex or another tool, the skill shows `specone audit waive <ID> --reason "<their reason>"` for the owner to run in a terminal.

## Requirements

- When the owner runs `specone audit waive <advisory ID> --reason <reason>`, the system shall store that waiver in `.specone/audit-waivers.toml` until 30 days from today.
- When `specone audit --sarif --input` writes a report with an advisory waiver, the system shall keep that waiver in the report only and leave `.specone/audit-waivers.toml` unchanged.
- When the owner types `/specone:waive <advisory ID> <reason>`, the system shall store the waiver as `specone audit waive` does.
- If an agent tool call runs `specone audit waive`, the system shall deny it.
- When the user waives an advisory in `/specone:security`, the system shall show the owner the command that stores it.

## Acceptance criteria

### WAIVER-HUMAN-AC01: specone audit waive stores one advisory waiver

- **Given** a project, an advisory ID (see Glossary) and a reason
- **When** `specone audit waive <ID> --reason <reason> [--by <name>] --json` runs
- **Then** it writes `.specone/audit-waivers.toml` as WAIVER-STORE-AC01 writes it (one `[[waivers]]` entry with `id` as typed, `by`, `reason` with secrets masked, `at` today UTC and `until` today + 30 days UTC; an entry with the same `id` is replaced; expired entries are removed; other entries are kept; atomic write, sorted by `id`, the same first line), prints `Waived <ID> until <until>.`, and with `--json` prints `{"schema": "specone.audit-waive/1", "ok": true, "waiver": {"id", "by", "at", "reason", "until"}}`
- **And** `by` is `--by`, else `git config user.name`; when both are empty it exits 2 and writes nothing, saying to set `git config user.name` or to run `specone audit waive <ID> --reason <reason> --by <name>` in a terminal
- **And** `waive` must be the first word after `audit` (global flags such as `--root` may come before `audit`); `specone audit <any audit option> waive ...` exits 2 and writes nothing
- **And** it exits 2 and writes nothing for an ID that is not an advisory ID (an `F<n>` code finding included), a missing, empty or whitespace-only reason, or a reason holding a `<...>` placeholder; it exits 1 naming the file and writes nothing when the file is not valid TOML, has a broken entry (WAIVER-STORE-AC04) or cannot be written
- **And** it uses no network: the ID is stored even when no current audit lists it, and it waives nothing until an audit lists that ID or alias
- **And** `docs/schemas/audit-waive-1.schema.json` describes the JSON and `docs/cli-json.md` lists it

### WAIVER-HUMAN-AC02: The report run no longer stores waivers

- **Given** a `--sarif --input` input with advisory waivers (CLI-AUDIT-AC02), and a `.specone/audit-waivers.toml` with an active and an expired entry, or no such file
- **When** `specone audit --sarif <path> --input - --json` writes the report
- **Then** each input waiver is in that run's report only, and `.specone/audit-waivers.toml` is byte for byte unchanged, or still absent (no entry added, replaced or removed, the expired one included)
- **And** an advisory with an active stored waiver still shows it in every output, as WAIVER-STORE-AC02 says; a file that is not valid TOML or has a broken entry still makes the report run exit 1 with no report, as WAIVER-STORE-AC04 says

### WAIVER-HUMAN-AC03: /specone:waive also takes an advisory

- **Given** the owner's words on stdin of `specone owner waive` (the `/specone:waive` skill, OWNER-COMMANDS-AC02)
- **When** the first word is not the ID of a spec in the project and is an advisory ID
- **Then** it does what `specone audit waive <ID> --reason <rest>` does, the reason being the rest of the words exactly as typed (as OWNER-COMMANDS-AC01 reads a reason), and its output is followed by the next step as `specone next` gives it
- **And** when the first word is a spec ID, the words are read as `<ID> <finding>... <type> <reason>` (WAIVE-ONE-AC01); when it is neither, or no reason follows, it exits 2 and writes nothing, with both usages: `/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>` and `/specone:waive <advisory ID> <reason>`
- **And** the skill's `description` and `argument-hint` name both forms; its `allowed-tools` and heredoc stay as OWNER-COMMANDS-AC02 says

### WAIVER-HUMAN-AC04: The guard refuses an agent's audit waive

- **Given** a Claude Code session with the specone plugin
- **When** an agent's or subagent's Bash call runs the specone CLI with `audit waive`, in any form HUMAN-ONLY-AC01 matches for `findings waive` (global flags first, inside a longer command, module forms, any letter case)
- **Then** `specone guard` denies it with a reason that names `/specone:waive <advisory ID> <reason>` and whose list of human-only commands includes `audit waive`, and the command never runs
- **And** `specone audit waive --help` or `-h`, every other `specone audit` call, and reading `.specone/audit-waivers.toml` stay allowed (HUMAN-ONLY-AC02)

### WAIVER-HUMAN-AC05: The security skill shows the owner's command

- **Given** `plugin/skills/security/SKILL.md` and its portable copy `specone-security`, and a run where the user waives one or more advisories (the "Why not fix" answer or the AUDIT-NO-FIX `waive` choice)
- **When** steps 8 and 9 run
- **Then** step 8 still sends each typed waiver as an input waiver, so the report holds it; it no longer says the CLI stores an advisory waiver, but that each input waiver is kept in this report only; the skill never runs `specone audit waive` or `specone owner`
- **And** the step 9 summary lists those advisories under `Kept in this report only. To keep a waiver for 30 days, type:` with one line per advisory: in Claude Code `/specone:waive <ID> <their reason>`, in other tools `specone audit waive <ID> --reason '<their reason>'`, the reason being the user's typed words in single quotes, each `'` in it written as `'\''`
- **And** the summary no longer says `Waived until <until>` for a waiver given in this run; the `Next:` line follows its existing rules
- **And** both copies say the same (`make skills`), checked by one test with line endings and wrapping normalized

## Constraints and non-goals

- Same pattern as review findings (HUMAN-ONLY, OWNER-COMMANDS): a plain CLI command only a person runs, plus the owner slash command in Claude Code. Similar tools store waivers through a person: Snyk's `snyk ignore --id <ID> --reason` (30 days by default), OSV-Scanner's hand-edited `osv-scanner.toml` and Trivy's hand-edited `.trivyignore.yaml`. None checks the ID online first; neither does this.
- Kept from WAIVER-STORE: the file, its format, the 30-day expiry, matching by ID or alias, the display in every output (AC02), the broken-file rules (AC04) and the guard on direct writes (AC05). The owner still edits `until` or deletes entries by hand.
- No expiry option and no question for it (owner rule: no extra questions). No `specone audit unwaive`: the owner deletes the entry by hand.
- Outside Claude Code there is no guard: an agent in another tool could run `specone audit waive`, as it can run `specone findings waive` today. The committed file's pull request diff stays the second check there.
- `specone audit` with no subcommand word keeps all its flags and output; `waive` is a subcommand word, as in `findings waive`. No new dependency.
- Amends, each with a History line there; AC text changes only through `specone amend` and the owner's approval (D0034):
  - WAIVER-STORE's Purpose, measure and first Requirement (the report run no longer stores; the owner's command does), its corner cases "An input waiver that names an advisory this audit does not list ... nothing unknown is stored" (the owner's command stores any advisory ID), "Waived advisory later fixed ... removed by the next report write" (removed by the next `specone audit waive` or by hand) and "Concurrency: two report runs" (two `audit waive` runs), and AC01 (the report run stores nothing; storing moves to `specone audit waive`), AC03 ("stored by step 8" becomes the owner's command in step 9), AC05 (the refusal says the owner stores waivers with `/specone:waive`), its Constraints lines "One waive path ... No new command" and "Human-only ... every new or changed waiver shows in the pull request diff" (the guard is now the control; the diff is a second check), and its non-goal "a `specone audit waive` command".
  - HUMAN-ONLY-AC01 (its list of human-only commands gains `audit waive`).
  - OWNER-COMMANDS-AC01 (`waive` also takes `<advisory ID> <reason...>`).
  - AUDIT-NO-FIX-AC02 (the `waive` choice is kept in the report; it is stored for 30 days only when the owner types the shown command) and its "Re-runs" corner case (a re-run asks again unless the owner stored the waiver).
  - CLI-AUDIT-AC02 (an advisory waiver is no longer stored by the report run) and SKILL-SECURE-AC05 (a new advisory waiver is stored only through the owner's command), both as WAIVER-STORE amended them.
- Corner cases:
  - Empty: an empty reason exits 2 (AC01). A first waive creates the file with its first line and one entry.
  - Offline: `audit waive` uses no network; a report run that cannot reach OSV still exits 1 and writes nothing (WAIVER-STORE-AC01).
  - Unknown or mistyped ID: stored, matches nothing and expires after 30 days; `specone audit` keeps listing the real advisory as open, so the owner sees the mistake.
  - An advisory ID that equals a spec ID (for example a spec named `GO-2026-1`): `/specone:waive` reads it as a spec ID; the owner runs `specone audit waive` in a terminal.
  - Concurrency: two `audit waive` runs at once: the last atomic write wins, as WAIVER-STORE says.
  - Expired entries stay in the file until the next `specone audit waive` removes them or the owner deletes them; each audit warns `waiver for <ID> expired on <until>` (WAIVER-STORE-AC04).
  - Broken file: unchanged from WAIVER-STORE-AC04; the report run still exits 1 so the owner fixes the hand edit first.
  - An older specone behind the project launcher: `/specone:waive <advisory ID> <reason>` fails with that version's usage and writes nothing; the owner updates the project's specone or runs `specone audit waive` in a terminal.
  - Windows: the plain CLI command works the same; the owner skill runs as OWNER-COMMANDS-AC02 says.
  - Secrets: `by` and `reason` are masked before storing, as WAIVER-STORE-AC01 does.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **Advisory ID**: an OSV vulnerability ID of an ecosystem specone audits: it starts with `GHSA-`, `CVE-`, `PYSEC-`, `GO-`, `RUSTSEC-`, `MAL-` or `OSV-`, has at least one more letter or digit, and holds only letters, digits, `-`, `.`, `_` and `:`.
- **Advisory waiver**: a decision not to fix an advisory now, with who decided, the typed reason and the date.
- **Input waiver**: a waiver in the `--sarif --input` input; it goes into that run's report only.
- **Stored waiver**: an entry in `.specone/audit-waivers.toml`, active through its `until` date.
- **Owner command**: the slash command for an owner step in Claude Code, here `/specone:waive`.
- **Portable copy**: the rendered skill for other tools under `plugin/cli/src/specone/templates/skills/`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner: nothing left for v0.33; from docs/proposals/2026-12-23-human-only-waiver-store.md).
- 2026-12-23: Spec review applied: `waive` first after `audit` (guard bypass), broken file keeps WAIVER-STORE-AC04, refusal list, skill step 8 wording, single-quoted reason for other tools, `--by` hint, wider WAIVER-STORE and AUDIT-NO-FIX amend list, expired entries and older-launcher corner cases.
- 2026-12-23: WAIVER-HUMAN-AC03 amended: WAIVE-ONE: the finding form takes a reason type; waive takes several findings
- 2026-12-23: WAIVER-HUMAN-AC03 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-waiver-human.md.
