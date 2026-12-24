---
id: SKILL-UPGRADE
title: specone init updates skill copies nobody edited
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/tools.py, scripts/dist.py, CONTRIBUTING.md, Makefile, docs/cli-json.md, docs/schemas/init-1.schema.json, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/templates/skill-releases.json]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [INSTALL-ANY-TOOL]
last_reviewed: 2026-12-09
---

# specone init updates skill copies nobody edited

## Purpose

For AI tools other than Claude Code, `specone init --tools <tool>` copies
specone's skills into the project (for example `.agents/skills/specone-*` for
Codex). After an upgrade, init never overwrites a skill folder that differs
from the new one, because it may hold the team's own edits; it reports a
conflict, and the developer must delete the folders by hand and run init
again. Both pilots on 2026-12-08 needed that manual step for copies nobody had
edited. This change lets init recognise an untouched copy from an earlier
specone release and update it, while edited copies are still left alone.

## Users and scenarios

- A team upgrades specone and runs `specone init --tools codex` (or a plain
  `specone init`, which re-checks the recorded tools): every skill copy that
  still matches an earlier release is updated without a conflict.
- A team that edited a skill copy upgrades: that folder is still reported as
  a conflict and left as it is.

## Requirements

- When a project's skill copy is an untouched copy of an earlier release,
  `specone init` shall replace it with the current skill.
- When a skill copy matches no release, the system shall keep reporting it as
  a conflict and leave it unchanged.

## Acceptance criteria

### SKILL-UPGRADE-AC01: Untouched old copies are updated

- **Given** a project whose `specone-*` skill copy for a tool is an untouched
  copy of that skill in an earlier specone release, and not of the current one
- **When** `specone init --tools <tool>` (or `specone init`, re-checking the
  recorded tools) runs
- **Then** the copy is replaced by the current skill, the item's method is
  `update` (text "updated"; "would update" with `--dry-run`, which writes
  nothing), the path is not listed in the `skills_conflict` warning, and the
  exit code is 0

### SKILL-UPGRADE-AC02: Edited copies are still left alone

- **Given** a skill copy that is not an untouched copy of any release: a file
  changed, added or removed, or files mixed from two releases
- **When** `specone init --tools <tool>` runs
- **Then** its method is `conflict`, it is named in the `skills_conflict`
  warning, and no file in it changes, as before

## Constraints and non-goals

- This narrows INSTALL-ANY-TOOL-AC03 ("init never overwrites a file it did
  not create"): an untouched copy of an earlier release is a copy init wrote,
  so it may be replaced. Approving this spec is the owner's decision to make
  that change (D0034); every other INSTALL-ANY-TOOL-AC03 case and its tests
  stay as they are.
- The release hash list is a generated JSON file shipped with the CLI
  (`plugin/cli/src/specone/templates/skill-releases.json`): for each skill
  name, a list of per-release maps from file path (relative to the skill
  folder) to the SHA-256 of its exact bytes, built by the release build from
  the committed `templates/skills/specone-*` folders at every earlier release
  tag that has them. It is never edited by hand, is included in `dist`, and
  the stale-skills check treats it as generated. No network is used.
- A missing, unreadable or invalid list, or a skill with no entry, means no
  copy counts as untouched: differing copies stay conflicts and init does not
  fail.
- A copy that matches the current skill stays `unchanged` and is not
  rewritten. Comparison is on exact bytes, with no newline normalisation. A
  copy that contains a link or a non-regular file is a conflict.
- A path shared by two tools is planned and updated once. An update writes
  the new folder fully before the old one is removed, so a failure leaves the
  old copy in place.
- Just before replacing a copy, init checks it again; if it changed since
  planning, init leaves it alone and exits 1.
- If removing the old copy fails after the swap, the new skill stays, the old
  copy is kept in a named hidden folder next to it, and init exits 1 naming it.
- `make dist` refuses to build when the committed hash list is missing or
  stale (`scripts/dist.py releases --check`).
- An earlier release is a `v*` tag merged into HEAD and not pointing at HEAD;
  a skill that holds a link at a tag is left out of that tag's entries.
- Only folders named `specone-*` in a tool's skills folder are touched;
  linked skill folders (submodule installs) are unchanged by this spec.
- No new dependency.

## Glossary

- **Skill copy**: a `specone-*` folder that `specone init --tools` wrote into
  an AI tool's skills folder.
- **Untouched copy**: a skill copy whose set of files and their exact bytes
  equal that skill in one earlier release.
- **Release hash list**: the generated file of per-release file hashes that
  init compares a copy with.

## History

- 2026-12-09: Created (pilot friction, `docs/research/pilot-backend-2026-12-08.md`; owner chose "hashes of past releases").
- 2026-12-09: Spec review applied: method `update`, the INSTALL-ANY-TOOL-AC03 change named for the owner's decision, the hash list's file, format and failure cases, comparison edge cases, plain `specone init` included, glossary.
- 2026-12-09: Constraints (owner, after verify's spec sync): the re-check before replacing, a kept old copy when its removal fails, `make dist` refusing a stale list, and what counts as an earlier release.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-skill-upgrade.md.
- 2026-12-22: SKILL-UPGRADE-AC02 amended by INIT-CONFLICT-HELP (owner approval): "no file in it changes" holds only without `--replace-skills`, which moves a conflicting copy to `.specone/backup/skills/` and copies the current skill in. AC text unchanged.
