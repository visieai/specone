# 0042: Remove the repository-root Windows launcher

- Status: accepted
- Date: 2026-12-04
- Decided by: product owner (requested removal of only the root
  `specone.cmd`; keep the project-local launcher)

## Context

The root `specone.cmd` duplicated a Windows entry point for running the CLI
from a checkout or submodule. The project already generates
`.specone/bin/specone.cmd` after initialization.

## Decision

1. Remove only the repository-root `specone.cmd` and stop including it in the
   slim `dist` branch.
2. Keep the root POSIX `specone` launcher. On Windows, bootstrap a submodule
   with `py -3 tools\specone\plugin\cli\bin\specone` (or `python`), then use
   the generated `.specone/bin/specone.cmd` for project commands.
3. Keep the project-local launcher, its template, documentation, and static
   tests. H.2 remains the release gate.

## Consequences

- Windows checkout/submodule bootstrap requires Python explicitly.
- The project-local Windows launcher remains available after `specone init`.
- This removes the root wrapper only; it does not change Windows project
  launcher support or the Windows CI waiver in D0041.
