---
id: CI-DEDUP
title: CI runs each check once; clone tests build their fixture once
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CI-FAST, CI-HYGIENE, TEST-FAST]
last_reviewed: 2026-12-24
---

# CI runs each check once; clone tests build their fixture once

## Purpose

The `check` job runs lint, typecheck and coverage one after another, and lint and `validate-specs` on both Python versions with the same result; `mass` runs its whole fixture matrix on docs-only pull requests. Two slow end-to-end tests each build a git repository with a submodule. This makes every PR slower than it needs to be.

## Requirements

- When CI runs a check whose result does not depend on the Python version, the system shall run it once.
- When a docs-only change is checked, the system shall skip the mass steps while the mass check still reports.
- When the clone tests run, the system shall build their source repository once per test class.

## Acceptance criteria

### CI-DEDUP-AC01: The check job runs each check once

- **Given** `.github/workflows/ci.yml`
- **When** the `check` job runs on Python 3.11 and 3.15
- **Then** the 3.11 entry runs `make check BIN=` (lint, typecheck, coverage and validate-specs in parallel); the 3.15 entry runs typecheck and coverage in parallel only; the coverage floor still applies on both

### CI-DEDUP-AC02: mass skips its steps on a pull request

- **Given** the `mass` job
- **When** CI runs on a pull request
- **Then** `mass` runs on `ubuntu-latest` with no `needs` and no job-level `if:`, and every step after checkout has `if: github.event_name != 'pull_request'`, so its check still reports and any other event runs the steps (CI-SPEED-AC01)

### CI-DEDUP-AC03: The clone tests build their fixture once

- **Given** `plugin/cli/tests/test_tools.py` (the end-to-end clone tests)
- **When** they run
- **Then** the source repository with its submodule is built once per test class, not once per test; every test keeps its assertions and its OS coverage; test_init's clone test stays (it covers the full source on every OS)

## Constraints and non-goals

- Amends CI-HYGIENE-AC02 (`mass` gets `needs: changes`, with the same fail-closed rule as `os-tests`) and CI-FAST's check job; each gets a History line.
- Owner decision 2026-12-22: CI and test speed-ups are their own spec in v0.31. No test is removed; no new dependency.

## Glossary

- **Docs-only change**: a pull request `scripts/ci_changes.py` reports with `code=false`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-21: Created.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-ci-dedup.md.
- 2026-12-23: Amended by CI-SPEED-AC01: CI-DEDUP-AC02: `mass` has no `needs`; its steps skip on every pull request and run on any other event. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CI-DEDUP-AC02 amended by CI-SPEED-AC01: `mass` has no `needs`; its steps skip on every pull request and run on any other event.
- 2026-12-23: CI-DEDUP-AC02 amended: CI-SPEED-AC01: mass has no needs; its steps skip on every pull request and run on any other event
- 2026-12-24: Done (full lane); change note changes/2026-12-24-ci-dedup.md.
