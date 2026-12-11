# Patterns: PATTERNS-PER-SPEC

## How we tell if a knowledge file holds pattern entries

- Use: `plugin/cli/src/specone/context.py:536` (the canonical example)
- Helper: `is_patterns_file` in `plugin/cli/src/specone/knowledge.py`, with the folders from `knowledge_folders` in `plugin/cli/src/specone/context.py`
- Paths: `plugin/cli/src/specone/knowledge.py`, `plugin/cli/src/specone/context.py`

<!-- source: plugin/cli/src/specone/knowledge.py:571, updated: 2026-12-09 -->
