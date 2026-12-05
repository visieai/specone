# 0041: Windows CI not required for v0.1.0

- Status: accepted
- Date: 2026-12-04
- Decided by: product owner (requested to skip Windows CI while keeping the
  project-local `.specone/bin/specone.cmd` launcher and documentation)

## Context

The accepted v0.1.0 follow-up added a Windows project-local `.cmd` launcher,
static tests, and a Windows CI verification step. The owner decided Windows
CI is not needed for this release.

## Decision

1. Keep the project-local `.specone/bin/specone.cmd` launcher, Windows
   documentation, and static launcher tests.
2. Do not run or require Windows CI for v0.1.0. Remove the dedicated Windows
   job and omit Windows from the optional review-smoke matrix.
3. Keep the Claude-specific H.2 release gate unchanged.

## Consequences

- The Windows launcher remains unverified at runtime; this is not a v0.1.0
  release blocker.
- The CI workflow tests on Linux; the optional review smoke tests on Linux and
  macOS.
- This decision does not change the longer-term cross-platform goal.
