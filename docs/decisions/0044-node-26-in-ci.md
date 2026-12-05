# 0044: Node 26 in CI through actions/setup-node

- Status: accepted
- Date: 2026-12-05
- Decided by: product owner (chose "Pin Node 26 in CI")

## Context

The first CI run (2026-12-05) failed on GitHub's runner. Its Node 24 does
not accept a folder in `node --test src/todos/`, which the Node test seeds
use and which Node 26 (the eval Dockerfile, the developers' machines)
accepts. The same run also showed a Python 3.11 bug: test helpers loaded
scripts by path without registering them in `sys.modules`, which Python
3.11's dataclasses need; those helpers are fixed.

## Decision

1. The `check` job of `ci.yml` and the `release` job of `release.yml` set
   up Node 26 with `actions/setup-node`, pinned to the commit SHA of v7.1.0
   (the newest release older than 14 days, D0013). Dependabot updates it
   with the other actions.
2. The seeds keep `node --test src/todos/`.

## Consequences

- One new GitHub Action dependency in CI; no runtime dependency.
- The Node seed tests need Node 26 locally; older Node fails them.
