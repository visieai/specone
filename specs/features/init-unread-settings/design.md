# Design: specone init does not write settings nothing reads (INIT-UNREAD-SETTINGS)

## Host plan

None.

## Approach

New configs drop `autonomy`, `[dependencies]` and `[agents] max_failed_attempts`. `[reviewers] code` stays (stable contract). On an existing config, `run` adds one `unread_setting` warning per key that has no effect, built like `_invalid_mode`. It checks `project.config`, which load_config already parsed with tomllib (project.py:71). Bad TOML still raises there (project.py:72). The file is never written.

Rejected: a second tomllib parse (load_config already gives the file's keys, project.py:76); rewriting old configs (spec says warn only); one combined warning (spec asks to name each key).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/init.py | trim CONFIG_HEAD/TAIL; new `_unread_settings`, called in `run` | AC01, AC02 |
| plugin/cli/tests/test_init.py | tests | AC01, AC02 |
| docs/schemas/init-1.schema.json | add `unread_setting` to enum | AC02 |
| docs/cli-json.md | init row: new warning | AC02 |
| docs/guide.md | settings section (line 223) | AC01, AC02 |
| docs/PROJECT_BRIEF.md | config listing: mark keys not read | AC01 |
| CHANGELOG.md | Unreleased / Changed line | AC01, AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `tomllib` (via `load_config`) | python >=3.11 | stack.md; code in plugin/cli/src/specone/project.py:71 |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests in test_init.py: compare the new config's keys with a fixed READ_KEYS list; an old config with the four keys gives one `unread_setting` per key in JSON and text, and the file stays byte-identical (covers: INIT-UNREAD-SETTINGS-AC01, INIT-UNREAD-SETTINGS-AC02)
- [x] 2.1 Trim CONFIG_HEAD/CONFIG_TAIL; add `_unread_settings` and append its warnings in `run` (covers: INIT-UNREAD-SETTINGS-AC01, INIT-UNREAD-SETTINGS-AC02; reuse: `_invalid_mode` (plugin/cli/src/specone/init.py:436) and the bad_mode append (plugin/cli/src/specone/init.py:1205))
- [x] 3.1 Docs: schema enum, cli-json init row, guide.md, PROJECT_BRIEF.md, CHANGELOG Changed (covers: INIT-UNREAD-SETTINGS-AC01, INIT-UNREAD-SETTINGS-AC02; reuse: existing warning-code lists, e.g. docs/schemas/init-1.schema.json:158)
