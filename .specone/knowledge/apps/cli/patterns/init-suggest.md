# Patterns (cli): INIT-SUGGEST

## init sets a Claude Code default only when the key is absent

- Use: `claude_settings_file` in `plugin/cli/src/specone/init.py` adds `promptSuggestionEnabled: true` only when the key is missing, and leaves a symlink or non-object file alone (as for the deny rules).
<!-- source: plugin/cli/src/specone/init.py:739, updated: 2026-12-11 -->
