---
id: GO-AUDIT
title: specone audit checks Go modules
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/cli/src/specone/stack/, docs/cli-json.md, docs/schemas/audit-1.schema.json, docs/schemas/init-1.schema.json, docs/schemas/stack-1.schema.json]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-AUDIT, GO-STACK]
last_reviewed: 2026-12-24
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
- **And** a module's `upgrade_to` keeps its leading `v` (AUDIT-INPUTS-AC09)

### GO-AUDIT-AC02: Missing or odd versions do not fail the audit

- **Given** a Go app with no `go.sum`, a pseudo-version
  (`v0.0.0-20240101000000-abcdef123456`), or a `replace` to a local path
- **When** `specone audit` runs
- **Then** pseudo-versions are queried as written, local replacements are
  skipped with a note, and no `go.sum` gives a warning, not an error

## Constraints and non-goals

- Uses the existing OSV client; no Go toolchain needed; no new dependency.
- The modules checked are the go.mod `require` lines (direct and `// indirect`);
  go.sum only confirms a version (`resolved_from`). Querying every go.sum
  version would report modules outside the build (task review, 2026-12-12).
- `specone stack detect` and `specone init` also list the Go dependencies in
  stack-deps.md and can report `lock_missing`.
- Like Python and npm names, every module path (also a private one) is sent
  to OSV.

## History

- 2026-12-12: Created (owner: "do support for go").
- 2026-12-12: Task review: Constraints name the checked modules, the stack-deps side effect and private paths (AC text unchanged).
- 2026-12-13: Done (full lane); change note changes/2026-12-13-go-audit.md.
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC01 (a Go module `upgrade_to` keeps its `v`). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: AUDIT-GO-STDLIB adds a standard-library check from the go.mod `go`/`toolchain` line; the checked modules stay the `require` lines (Constraints). AC text unchanged.
- 2026-12-23: GO-AUDIT-AC01 amended: amended by AUDIT-INPUTS (v0.32 audit input fixes)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-go-audit.md.
