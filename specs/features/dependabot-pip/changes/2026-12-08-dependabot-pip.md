# Change note: Dependabot also watches the Python dev tools (DEPENDABOT-PIP)

- Type: feature
- Date: 2026-12-08
- Spec: `specs/features/dependabot-pip/spec.md`
- Commit range: 4abc152..HEAD

## What changed

Dependabot now also opens update pull requests for the Python dev tools in
`requirements-dev.txt` (ruff, mypy, coverage), weekly and only for releases
at least 14 days old, the same rule as for GitHub Actions (D0013).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DEPENDABOT-PIP-AC01 | new | `plugin/cli/tests/test_dist.py` |

## Decisions made during the work

- The old test `test_INSTALL_ANY_TOOL_AC04_dependabot_watches_github_actions_only`
  was replaced by the DEPENDABOT-PIP-AC01 test; no approved AC required
  "GitHub Actions only".
- No waivers and no forced moves.

## Follow-ups

- If a Dependabot pip update leaves the hashes stale, CI fails on that pull
  request (`--require-hashes`); refresh the hashes by hand.
