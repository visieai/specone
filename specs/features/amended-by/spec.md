---
id: AMENDED-BY
title: Show which later specs amend each AC
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/spec.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/trace.py, plugin/cli/src/specone/validate.py, docs/spec-format.md, docs/cli-json.md, docs/schemas/context-1.schema.json, docs/schemas/trace-1.schema.json, plugin/cli/ARCHITECTURE.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-CONTEXT, CLI-TRACE, CLI-VALIDATE, REQ-WORDING, SPEC-AMEND]
last_reviewed: 2026-12-24
---

# Show which later specs amend each AC

## Purpose

Approved ACs are frozen (D0034). When a later spec changes how an old AC works, the old AC text stays the same. The change is written only as a History line in the old spec, such as "Amended by FLOW-SHIP-AC02: ... AC text unchanged." `specone context` and `specone trace` show the AC title alone. So an agent or a person who reads the AC can follow the old rule. This spec makes both commands list, next to each AC, the later specs that amend it. They read it from History lines in a fixed form. `specone validate` warns when a spec still in progress writes an amend line the CLI cannot tie to an AC.

## Users and scenarios

- An agent builds a change near SKILL-DONE. `specone context SKILL-DONE --json` shows SKILL-DONE-AC02 with `amended_by: ["PR-TEXT-FROM-METRICS-AC02"]`, so the agent reads that spec before it trusts the AC text.
- A reviewer runs `specone trace CLI-APPROVE` and sees `(amended by PROOF-INPUTS)` after the amended ACs.
- A spec author adds "Amended by NEW-SPEC: the done step ..." to an old spec and names no AC. `specone validate` warns, and the author adds the AC IDs.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| ACs in this repo that `context` and `trace` show as amended | 0 | at least 51 (in 31 specs), from today's History lines |
| JSON fields added per AC, in `specone.context/1` and `specone.trace/1` | 0 | 1 (`amended_by`) |
| Amend lines from in-progress specs that name no AC, reported (14 on 2026-12-23) | 0 of 14 | 14 of 14 as warnings, then 0 left after the build fixes those lines |
| History lines changed in specs whose state is done | 0 | 0, apart from the 14 lines above |

## Requirements

- When a spec's History has an amend line, the system shall tie it to each AC of that spec the line names.
- When `specone context` runs, the system shall list for each AC the specs that amend it.
- When `specone trace` runs, the system shall list for each AC the specs that amend it.
- If an amend line from a spec still in progress names no AC of the amended spec and does not say "no AC changed", then the system shall warn `amend_line_no_ac`.

## Acceptance criteria

### AMENDED-BY-AC01: Amend lines are read from History

- **Given** a spec `CLI-TRACE` with ACs AC01 to AC06, specs `FLOW-SHIP`, `CI-DEDUP` and `EARLY-SYNC` in the project, and these History items:
  - `- 2026-12-22: Amended by FLOW-SHIP-AC02: CLI-TRACE-AC04 lists ...` (item 1)
  - `- 2026-12-22: Changed by CI-DEDUP and EARLY-SYNC (owner decision): AC03's warning ...` (item 2)
  - `- 2026-12-22: Amended by FLOW-SHIP-AC02/AC03: AC04 also ...` (item 3)
  - `- 2026-12-22: Amended by FLOW-SHIP: CLI-TRACE-AC09 and SPEC-CLI-TRACE-AC05 ...` (item 4)
  - `- 2026-12-22: Changed by the product owner: AC01 ...` and `- 2026-12-22: Amended by NO-SUCH-SPEC: AC02 ...` and `- 2026-12-22: Amended by CLI-TRACE: AC05 ...` (items 5 to 7)
  - a wrapped item whose first line is `- 2026-12-22: Amended by CI-DEDUP: the macOS job` and whose next line is `  now skips AC06 on docs-only pull requests.` (item 8)
- **When** `specone trace CLI-TRACE --json` reads the spec
- **Then** CLI-TRACE-AC04 is amended by `FLOW-SHIP-AC02` (item 1), `FLOW-SHIP-AC02` again is not added twice, and then `FLOW-SHIP-AC03` (item 3); CLI-TRACE-AC03 by `CI-DEDUP` and `EARLY-SYNC` (item 2); CLI-TRACE-AC06 by `CI-DEDUP` (item 8)
- **And** items 4 to 7 tie nothing to any AC: AC09 is no AC of the spec, `SPEC-CLI-TRACE-AC05` is another ID, "the product owner" and `NO-SUCH-SPEC` are no spec IDs, and a spec never amends itself
- **And** `AC03` right after `/` in item 3 belongs to the source (`FLOW-SHIP-AC03`), not to CLI-TRACE
- **And** each AC's list keeps the order of the History items, each source once

### AMENDED-BY-AC02: `specone context` lists the amending specs per AC

- **Given** the spec of AC01
- **When** `specone context CLI-TRACE --json` runs, with and without `--role`
- **Then** each row of `spec.acs` has `amended_by`, the list from AC01; an AC that no line amends has `[]`
- **And** the text form prints one line per amended AC, such as `  CLI-TRACE-AC04 amended by FLOW-SHIP-AC02, FLOW-SHIP-AC03`, and no line for the other ACs
- **And** `specone context --brief` is unchanged, and the output validates against `docs/schemas/context-1.schema.json`

### AMENDED-BY-AC03: `specone trace` lists the amending specs per AC

- **Given** the spec of AC01 and a second spec with no amend lines
- **When** `specone trace --json` runs, and `specone trace CLI-TRACE` without `--json`
- **Then** each row of `specs[].acs` has `amended_by` as in AC02, and every AC of the second spec has `[]`
- **And** the text line of an amended AC ends with ` (amended by FLOW-SHIP-AC02, FLOW-SHIP-AC03)`; other AC lines are as today
- **And** `tested`, `total` and the exit code do not change, and the output validates against `docs/schemas/trace-1.schema.json`

### AMENDED-BY-AC04: validate warns about an amend line it cannot read

- **Given** a spec `OLD` with ACs AC01 and AC02, and a spec `NEW` whose `state.json` state is `spec_review`
- **And** `OLD`'s History has `- 2026-12-23: Amended by NEW: the done step now ...` (no AC named) on line 40
- **When** `specone validate OLD --json` runs
- **Then** it reports one `amend_line_no_ac` warning for `OLD`, with `line` 40 and the message "History line amended by NEW names no AC of OLD", and the hint "Name the ACs it changes, such as `OLD-AC01`, or write `no AC changed`."
- **And** there is no warning when the line names `OLD-AC02` or `AC02`, or contains "no AC changed" in any letter case
- **And** there is no warning when every source of the line is `done` or `cancelled`, has no `state.json` or a state that cannot be read, or is no spec; so the 42 older lines that name no AC stay quiet
- **And** the exit code is the same as without the warning

## Constraints and non-goals

- Amend line: a History item that starts `- YYYY-MM-DD: Amended by ` or `- YYYY-MM-DD: Changed by ` (case-sensitive), then one or more source IDs joined by `, ` or ` and `. A source is a spec ID in the project, other than the spec itself. A source written `X-ACnn` or `X-ACnn/ACmm` keeps its AC part: `X-ACnn`, `X-ACmm`. Other History lines are left alone.
- An AC named in the line is the spec's full AC ID (`CLI-TRACE-AC04`) or the short form (`AC04`). Either must have a heading in this spec. A full ID counts only when no letter, digit or `-` is right before it. A short form counts only when no letter, digit, `-`, `_` or `/` is right before it. This follows the leftmost-longest rule of CLI-TRACE-AC02. The ID uses the spec ID without its `.<number>` suffix.
- A wrapped item goes on until the next `- ` item, the next `## ` heading or the end. Its lines are joined with one space, as `specone amend` reads them (SPEC-AMEND). Lines in fenced code are left out, and only the first `## History` section counts, as the spec parser does today. A spec with no History has no amend lines.
- Best effort for old lines: today 93 amend lines in 48 specs; 51 lines name an AC and 42 do not. A line that names no AC is not shown per AC. There is no spec-level field (owner asked for one field per AC). Recommended default, to confirm at approval.
- The warning covers only lines whose source has a `state.json` and is not `done` or `cancelled`. This is the in-progress rule of REQ-WORDING. So it fires while a spec writes its amends, and old lines never add noise.
- The 14 lines that warn today (in CLI-INIT, CLI-METRICS, CLI-WORKFLOW, CI-QUEUE-MACOS, DONE-LEAN, FULL-DIFF, GUARD-COVERAGE, REVIEW-REUSE, SKILL-DONE, SKILL-SPEC, SKILL-VERIFY and UPGRADE-TEST) get the AC IDs they change, or `no AC changed`, in the build. Only the AC list is added; the meaning stays. Recommended default, to confirm at approval.
- `specone amend` writes its own History line (`<ID>-AC01 amended: <reason>`) in the spec it changes. That line has no source, so it is not an amend line here.
- One place per output: `spec.acs[].amended_by` in context (not in its `trace` rows) and `specs[].acs[].amended_by` in trace. `specone map`, `status` and `context --brief` are unchanged.
- The list shows who amended the AC, not the new rule. The reader opens the source spec for the rule; the CLI never merges text.
- Standard: the IETF RFC series marks a changed document with an "Updated by" header (RFC 7322), and Python PEPs use "Superseded-By" (PEP 1). OpenSpec instead rewrites the spec when a change is archived; specone keeps frozen ACs, so it points to the change instead.
- Docs, with no test of their own: `docs/spec-format.md` gives the amend line form below (`- YYYY-MM-DD: Amended by <SPEC>[-ACnn]: <ID>-ACnn[, <ID>-ACnn]: <what changed>. AC text unchanged.`, `Changed by` read the same way, `no AC changed` for a line that changes no AC); `docs/cli-json.md` names `amended_by` and `amend_line_no_ac`. Both schemas require `amended_by` as an array of strings on each AC row; AC02 and AC03 validate against them.
- This spec is the one place that defines the History amend-line form; LEGACY-BASELINE and other specs refer to it.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency, no new command and no new flag. The parse is part of the spec parser, so context, trace and validate share one function.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-CONTEXT-AC01 (the parsed ACs gain `amended_by`) and CLI-TRACE-AC04 (the report gains `amended_by` per AC). Each has a History line now.

## Glossary

- **Amend line**: a History line in an older spec that says a later spec changed it, in the form above.
- **Source**: the later spec (or one of its ACs) named after `Amended by` or `Changed by`.
- **Short form**: an AC ID without its spec ID, such as `AC04`.
- **In progress**: a spec with a `state.json` whose state is not `done` or `cancelled` (REQ-WORDING).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner put proposal P2 of docs/proposals/2026-12-23-spec-protection.md into v0.32).
- 2026-12-23: Redundancy pass: AC05 (docs and schema text test) and its Requirement cut to a Constraint; the schemas are checked by AC02 and AC03; this spec is the one owner of the amend-line form.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-amended-by.md.
