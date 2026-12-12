---
id: GO-AUDIT
title: specone audit checks Go modules
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/cli/src/specone/stack/]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-AUDIT, GO-STACK]
last_reviewed: 2026-12-12
---

# specone audit checks Go modules

## Purpose

`specone audit` (and `/specone:security`) checks Python and npm dependencies
against OSV. Go modules are skipped, so a Go project gets no dependency check.

## Acceptance criteria

### GO-AUDIT-AC01: Go module versions are checked

- **Given** a Go app with `go.sum` (or `require` lines in `go.mod`)
- **When** `specone audit` runs
- **Then** each module and version is checked in OSV with the ecosystem `Go`,
  and advisories are reported like Python and npm ones (same fields, fixed
  versions when known)

### GO-AUDIT-AC02: Missing or odd versions do not fail the audit

- **Given** a Go app with no `go.sum`, a pseudo-version
  (`v0.0.0-20240101000000-abcdef123456`), or a `replace` to a local path
- **When** `specone audit` runs
- **Then** pseudo-versions are queried as written, local replacements are
  skipped with a note, and no `go.sum` gives a warning, not an error

## Constraints and non-goals

- Uses the existing OSV client; no Go toolchain needed; no new dependency.

## History

- 2026-12-12: Created (owner: "do support for go").
