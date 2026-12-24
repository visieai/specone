---
id: DEPENDABOT-PIP
title: Dependabot also watches the Python dev tools
status: active
owner: akmamun
app: cli
code: [.github/dependabot.yml]
test: make -C ../.. test
tests: [plugin/cli/tests/test_dist.py]
depends_on: []
last_reviewed: 2026-12-08
---

# Dependabot also watches the Python dev tools

## Purpose

specone's development tools (ruff, mypy and coverage) are pinned with
hashes in `requirements-dev.txt`. Dependabot today watches only GitHub
Actions, so nobody is told when one of these tools has a new version or a
security fix. This spec makes Dependabot also open update pull requests for
them, with the same weekly schedule and 14-day release-age rule as for
GitHub Actions (D0013).

## Users and scenarios

- The maintainer gets a Dependabot pull request when a pinned dev tool has a
  version at least 14 days old, with the new version and hashes; CI checks
  it like any other pull request.

## Requirements

- When a dev tool in `requirements-dev.txt` has a newer release at least 14
  days old, the system shall open an update pull request for it.

## Acceptance criteria

### DEPENDABOT-PIP-AC01: Dependabot watches the pip dev tools

- **Given** `.github/dependabot.yml`
- **When** it is read
- **Then** it has a `pip` entry for the repository root (where
  `requirements-dev.txt` is) with a weekly schedule and a 14-day cooldown,
  and keeps the existing `github-actions` entry for `/` and `/review`
  unchanged

## Constraints and non-goals

- The CLI and the review Action keep no runtime dependencies; only the
  dev tools are watched.
- The cooldown matches the existing GitHub Actions entry (14 days, D0013).
- If a Dependabot update ever leaves the hashes stale, CI fails on that
  pull request (`--require-hashes`) and the maintainer refreshes them; no
  extra tooling is added for that.
- No new dependency.

## Glossary

- **Cooldown**: how many days Dependabot waits after a release before it
  proposes it.

## Open questions

## History

- 2026-12-08: Created (owner: "yes add gap 4 to the batch").
- 2026-12-08: Done (quick lane); change note changes/2026-12-08-dependabot-pip.md.
- 2026-12-24: DOCS-SITE-AC05 adds a second `pip` entry for `/docs`; the AC01 test now groups `pip` entries and still requires the root one (AC text unchanged).
