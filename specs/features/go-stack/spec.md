---
id: GO-STACK
title: specone recognises Go projects
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/stack/, plugin/cli/src/specone/workflow.py]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-STACK, CLI-INIT]
last_reviewed: 2026-12-12
---

# specone recognises Go projects

## Purpose

specone detects Python and Node apps only (stack/python.py, stack/node.py). In a
Go project the owner has to set the test command by hand, nothing about Go is
written to stack.md, and a Go build failure can count as a normal failing test
run. This change makes `specone init` and `specone testrun` understand Go.

## Acceptance criteria

### GO-STACK-AC01: init detects a Go app

- **Given** an app folder with a `go.mod`
- **When** `specone init` (or `specone stack detect`) runs
- **Then** the app is detected as Go: the Go version from the `go` line (and
  `toolchain` when present), the module path, test command `go test ./...`,
  lint command `go vet ./...`, and test files `**/*_test.go`, written to
  stack.md like the Python and Node apps; a folder with no `go.mod` is not Go

### GO-STACK-AC02: A Go build failure is not a valid red run

- **Given** a `go test` run whose output shows the package did not build
  (`[build failed]`, `[setup failed]`) or found no tests
- **When** `specone testrun` records it
- **Then** it is a collection error (not a matched red run), as pytest exit
  codes 2-5 are today; a run where tests ran and failed is a normal failure

### GO-STACK-AC03: Go test names prove ACs

- **Given** a Go test named like `TestTICKET_TAGS_AC01_trims_spaces`, or a
  `_test.go` comment naming `TICKET-TAGS-AC01`
- **When** `specone validate --require-tests` or `specone trace` runs
- **Then** the test counts for that AC

## Constraints and non-goals

- Reads `go.mod` as text; Go itself is never run by detection.
- Monorepos with several `go.mod` files: one app per module folder.
- No new dependency.

## History

- 2026-12-12: Created (owner: "do support for go").
