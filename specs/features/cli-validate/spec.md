---
id: CLI-VALIDATE
title: Validate spec format
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/spec.py, plugin/cli/src/specone/validate.py, plugin/cli/src/specone/frontmatter.py]
tests: [plugin/cli/tests/test_validate.py, plugin/cli/tests/test_spec_format.py]
depends_on: [CLI-CORE, CLI-PROJECT]
last_reviewed: 2026-12-02
---

# Validate spec format

## Purpose

Specs are the source of truth, so format mistakes must be caught by code before any person or agent reviews them. `specone validate` checks every spec the same way each time. It reports each problem with the file, the line and what to change, so it is easy to fix.

## Users and scenarios

- The spec skill runs `specone validate <id> --json` after drafting and fixes what it reports.
- CI runs `specone validate` on every pull request.
- A developer runs `specone validate LOGIN` to check one spec.

## Requirements

- When `specone validate` runs, the system shall check every spec in `specs_dir`, or only the IDs given.
- When a spec breaks a format rule, the system shall report an error with the file, the line where possible, and what to change.
- When an ID argument matches no spec, the system shall report the error `unknown_spec` naming that ID.
- When a `spec.md` cannot be read or is not valid UTF-8, the system shall report an error for that file and still check the other specs.
- When `specs_dir` is missing or holds no specs, the system shall report the warning `no_specs` and exit 0.
- When only warnings are found, the system shall exit 0.

## Acceptance criteria

### CLI-VALIDATE-AC01: Front matter, ID and required sections

- **Given** a spec without front matter; or missing `id`, `title`, `status` or `owner`; or with front matter syntax outside the supported subset (D0008), such as a nested mapping; or an `id` that is not uppercase words joined by hyphens with 2 to 40 characters and an optional `.<number>` suffix (D0010); or a folder name that is not the lowercase ID; or a `status` that is not `draft`, `active` or `deprecated`; or missing the Purpose, Acceptance criteria or Constraints and non-goals section; or an Acceptance criteria section with no AC heading in a spec that is not `deprecated` (`acs_missing`)
- **When** `specone validate` runs
- **Then** it reports one error per problem, naming the file, the item and the line number when there is one; it does not crash; and it exits 1

### CLI-VALIDATE-AC02: AC headings and duplicate AC IDs

- **Given** a `###` heading in the Acceptance criteria section without an AC ID, or with an AC ID whose prefix is not the spec's root ID; or the same AC ID twice in one spec or in two specs
- **When** `specone validate` runs
- **Then** it reports an error with the line number for each bad heading, and one error listing every location of each duplicate

### CLI-VALIDATE-AC03: Given, When, Then

- **Given** an AC that lacks a Given, a When or a Then line (keywords matched without regard to case, list markers and bold allowed, And and But lines continue the previous keyword)
- **When** `specone validate` runs
- **Then** it reports an error naming the AC and the missing keywords

### CLI-VALIDATE-AC04: Open questions

- **Given** a spec with lines `- [ ]` under Open questions
- **When** `specone validate` runs
- **Then** it reports an error when the spec status is `active` and a warning when it is `draft`

### CLI-VALIDATE-AC05: Report format

- **Given** spec A with one error and one warning, spec B that is valid, and spec C whose `spec.md` is not valid UTF-8
- **When** `specone validate A B C NOPE --json` runs
- **Then** the output matches `specone.validate/1` with `issues` as a list of `{severity: error|warning, code, spec_id, file, line (integer or null), message, hint}` and `counts` as `{errors, warnings, specs}`; A has its two issues, B has none, C has one error, `NOPE` has the error `unknown_spec` and its message lists known IDs; the exit code is 1; and when only warnings are found the exit code is 0

### CLI-VALIDATE-AC06: Open spec format v1

- **Given** `docs/spec-format.md` (spec format version 1) and `docs/schemas/spec-format-1.schema.json`
- **When** the tests compare them with the validator
- **Then** the schema's required fields, `status` values and `id` pattern are the validator's; the doc's front matter table lists exactly the schema's fields and marks the required ones; the doc names the required sections, Given/When/Then, History, how tests cite AC IDs and the commit format; the doc's example spec passes `specone validate` and the schema; every spec in this repository passes the schema; and a front matter field `test` that is not one non-empty command is the error `test_invalid`

## Constraints and non-goals

- Must not run or import anything from the project being validated. The `test_syntax_error` check (CLI-TRACE-AC05) only parses file text.
- Known issue codes in Phase 1 include `unknown_spec`, `no_specs` and `approval_stale`, plus the trace issues in CLI-TRACE-AC03.
- `specone validate` also reports `approval_stale` (CLI-APPROVE-AC02) and the state-aware untested-AC errors (CLI-APPROVE-AC03). Those rules live in CLI-APPROVE: approve.py registers an extra check with validate, so validate.py never imports approve.py. Without that check, validate still works.
- The trace checks (CLI-TRACE-AC03) reach validate the same way: trace.py registers its checks with validate through the same hook approve.py uses, so validate.py never imports trace.py.
- Speed: see the CLI-CORE Constraints; the benchmark is QA-MASS-AC05.
- Non-goal: judging AC quality (testability, ambiguity, readability). That is the spec-reviewer agent's job.

## Glossary

- **Front matter**: the block between the two `---` lines at the top of `spec.md`. It holds `key: value` and `key: [a, b]` lines only.
- **Issue code**: a short fixed name for a kind of problem, such as `unknown_spec`, that tools can match on.
- **Root ID**: the spec ID without a `.<number>` suffix. `CLI-VALIDATE.1` has the root ID `CLI-VALIDATE`.

## Open questions

## History

- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [1], [8], [45]). AC02 was merged into AC01 and the ACs were renumbered.
- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: ID, folder and status checks merged into AC01; duplicate AC IDs merged into the AC headings AC02; added the CLI-APPROVE check hook and the `approval_stale` issue code).
- 2026-11-30: Final consistency pass (fixed CLI-APPROVE AC references; trace checks register with validate through the same hook as CLI-APPROVE; speed now points to QA-MASS-AC05).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by owner-accepted recommendation (Phase 1 checkpoint Q4b): Constraints note that the syntax check of CLI-TRACE-AC05 only parses text.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS sections E1 and D1)): new AC06 the versioned open spec format, its schema and `test_invalid`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section H.1, recheck round 2 B1): AC01 adds `acs_missing`, so a spec with no AC never validates, is approved or is built.
- 2026-12-02: Prose only (recheck round 3): `docs/spec-format.md` states the `acs_missing` rule and that an AC ID uses the spec ID without its `.<number>` suffix (AC06).
- 2026-12-04: AC05 unknown-spec errors list known IDs (accepted follow-up item 6).
- 2026-12-05: Renamed by owner decision D0046: the `product-owner` agent is now `spec-reviewer` (name only; the state `po_review` and `--po-finding` stay).
