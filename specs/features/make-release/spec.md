---
id: MAKE-RELEASE
title: make release prepares a release commit
status: active
owner: akmamun
app: cli
code: [scripts/release.py, Makefile, CONTRIBUTING.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [RELEASE-GUARD]
last_reviewed: 2026-12-11
---

# make release prepares a release commit

## Purpose

A release changes the version in six files, refreshes the skill release list,
moves the CHANGELOG's Unreleased section under the new version and updates the
release tags named in the docs (CONTRIBUTING, "How changes are made"). Today an
agent does this by hand each time, which took about an hour and about 120k
tokens per release and missed files more than once. This change does it with
one command.

## Acceptance criteria

### MAKE-RELEASE-AC01: One command prepares the release files

- **Given** a clean tree on a branch and a version `X.Y.Z` higher than the
  current one
- **When** `make release VERSION=X.Y.Z` runs
- **Then** the six version places, `skill-releases.json`, the CHANGELOG (the
  Unreleased section becomes `## [X.Y.Z] - <today>` with an empty Unreleased
  above it) and the release tags in README.md, docs/install.md and the other
  docs that name the previous tag are updated, the release-guard tests pass,
  and nothing is committed, pushed or tagged

### MAKE-RELEASE-AC02: Bad input changes nothing

- **Given** a dirty tree, a version that is not `X.Y.Z`, not higher than the
  current one, or an empty Unreleased section
- **When** `make release VERSION=...` runs
- **Then** it exits non-zero with a message naming the problem and changes no
  file

## Constraints and non-goals

- Standard library only; no new dependency.
- CONTRIBUTING's release steps say to run `make release`; the guard and the
  release workflow are unchanged.

## History

- 2026-12-10: Created (owner: "do all"; lean plan item).
- 2026-12-11: Done (full lane, outgrown from quick); change note changes/2026-12-11-make-release.md.
