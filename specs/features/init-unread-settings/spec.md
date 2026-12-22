---
id: INIT-UNREAD-SETTINGS
title: specone init does not write settings nothing reads
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, CHANGELOG.md, docs/PROJECT_BRIEF.md, docs/cli-json.md, docs/guide.md, docs/schemas/init-1.schema.json]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-09
---

# specone init does not write settings nothing reads

## Purpose

`specone init` writes `.specone/config.toml` with some settings that no part
of specone reads yet: `autonomy`, `[reviewers] code`, the whole
`[dependencies]` table and `[agents] max_failed_attempts`. They are marked
"Not read by specone yet" in comments, but users still read them as working
settings. This change stops writing them for new projects and warns about them
in existing ones.

## Acceptance criteria

### INIT-UNREAD-SETTINGS-AC01: New configs hold only settings that work

- **Given** a project without `.specone/config.toml`
- **When** `specone init` writes it
- **Then** it contains none of `autonomy`, `[dependencies]` and
  `[agents] max_failed_attempts`; a test compares the written keys with a
  fixed list of keys the CLI or skills read

### INIT-UNREAD-SETTINGS-AC02: Existing configs are warned, not changed

- **Given** an existing config with any of those settings, or with
  `[reviewers] code`
- **When** `specone init` runs again
- **Then** the file is unchanged, and init warns `unread_setting` (in the text
  output and in the `--json` warnings list) naming each such key and saying it
  has no effect yet; a config that does not parse is handled as today

## Constraints and non-goals

- Not a breaking change: existing files keep working and absent keys are
  accepted. `[reviewers] code` stays written (it is in the stable contract,
  `docs/contract.md`) and is only warned about; removing it would be a
  proposal (D0034, D0054).
- Keys are found by parsing with `tomllib`. The new warning code is added to
  `docs/cli-json.md` and the init schema; CHANGELOG notes it under Changed.
- Docs changed: `docs/guide.md` settings section and `docs/PROJECT_BRIEF.md`
  config listing (marking the keys as not read).
- No new dependency.

## History

- 2026-12-09: Created (owner: "also other fixes do"; follow-ups from the 2026-12-09 audits).
- 2026-12-09: Spec review applied: [reviewers] code kept (stable contract) and only warned, tomllib parsing, warning in text and JSON, docs listed, testable key list.
- 2026-12-09: Done (full lane); change note changes/2026-12-09-init-unread-settings.md.
- 2026-12-23: AC02 amended by INIT-DEFAULT-QUIET (owner-approved with that spec). AC text unchanged.
