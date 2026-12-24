# D0058: specone pushes only after the user's yes

- Status: accepted
- Date: 2026-12-23 (records FLOW-SHIP, shipped in v0.31.0 on 2026-12-22)
- Decided by: product owner (FLOW-SHIP approval)
- Changes: the "specone never pushes" lines in `docs/PROJECT_BRIEF.md`,
  `docs/USE_CASES.md` and the `AGENTS.md` template; D0054 item 2
  ("`specone pr` is not built")

## Context

The docs said specone never pushes. FLOW-SHIP (v0.31.0) added
`specone pr <ID>` (`plugin/cli/src/specone/pr.py`). It pushes a done
spec's branch and opens its pull request.

## Decision

1. `specone pr <ID>` runs `git push -u origin <branch>` and `gh pr create`
   for a spec in `done`, never with `--force` (FLOW-SHIP-AC02).
2. The spec and fix skills ask "Push `<branch>` and open a PR?" and run it
   only on yes, in the same run. No skill pushes without that yes. The done
   step never pushes.
3. specone still never merges into the base branch and never deploys.

## Consequences

- The docs say "never pushes without your yes; never merges or deploys".
- D0054 item 2 no longer holds: `specone pr` is built.
