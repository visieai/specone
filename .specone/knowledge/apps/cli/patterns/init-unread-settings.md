# Patterns: INIT-UNREAD-SETTINGS

## How we warn about config keys nothing reads (init)

- Use: `plugin/cli/src/specone/init.py:456` (the `_UNREAD_SETTINGS` table of (table, key, label))
- Helper: `_unread_settings` in `plugin/cli/src/specone/init.py` (one `unread_setting` warning per key present; `run` appends them at line 1236, only when a config exists)
- Paths: `plugin/cli/src/specone/init.py`

To flag another unread key, add a row to the table. Existing configs are warned about, never rewritten; a key in the stable contract (`[reviewers] code`) is only warned, not dropped.

<!-- source: plugin/cli/src/specone/init.py:456, updated: 2026-12-09 -->
