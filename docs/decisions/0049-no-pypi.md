# 0049: specone is not published on PyPI

- Status: accepted
- Date: 2026-12-06
- Decided by: product owner ("for now avoid pypi"; then "avoid pypi also
  future release not goes to pypi this is not package")
- Changes: D0001 (npm replaced by PyPI later), D0007 and D0039 item 5
  (PyPI later), the PyPI items of a removed release-order proposal, the ROADMAP
  Phase 3 PyPI item

## Problem
Several decisions planned a PyPI release for later. specone is a tool for
AI coding agents, not a library other code imports, and the closest similar
tool (GitHub Spec Kit) also installs from git. A registry release adds a
release step and a permanent name commitment without a user need.

## Decision
1. specone is never published on PyPI. It installs from git: release tags
   (`uv tool install` or `pipx install` with `git+...@vX.Y.Z`), the Claude
   Code plugin marketplace, the `dist` branch, or a git submodule.
2. A package named `specone` on PyPI is not ours. specone's docs and the
   review Action never install specone from PyPI (the review Action already
   refuses it: dependency-confusion risk, ACTION-IO-AC01).
3. `plugin/cli/pyproject.toml` stays: uv and pipx build the CLI from it
   when installing from git.

## Consequences
- No PyPI trusted publishing in the release workflow; one release path.
- The trademark search still matters for the name, not for a registry.
