# Patterns: INIT-DEFAULT-QUIET

## How init skips its own default value when warning about unread settings

- Use: `plugin/cli/src/specone/init.py:490` (`_unread_settings` skips `[reviewers] code` only when it is a str equal to `DEFAULT_CODE_REVIEWER`)
- Helper: `DEFAULT_CODE_REVIEWER` in `plugin/cli/src/specone/init.py` (line 93; `CONFIG_TAIL` writes it at line 106, so the template and the check share one source)
- Paths: `plugin/cli/src/specone/init.py`

Supersedes the note in `patterns/init-unread-settings.md` that `[reviewers] code` is always warned about. Now only a value other than init's own is warned about (another string, other case, or not a string). Keys init never writes (`autonomy`, `[dependencies]`, `[agents] max_failed_attempts`) have no default and always warn. To give another key a default, define one constant that both the template and the skip check use. The config is never rewritten. A rerun of init on its own config gives no `unread_setting` warning (`evals/mass/runner.py:338`, `RERUN_WARNINGS = ()`).

<!-- source: plugin/cli/src/specone/init.py:490, updated: 2026-12-09 -->
