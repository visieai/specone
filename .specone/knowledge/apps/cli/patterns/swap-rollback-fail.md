# Patterns from SWAP-ROLLBACK-FAIL

## How we handle a swap whose undo also fails

- Use: `plugin/cli/src/specone/tools.py:803` (`_update`: when `os.replace(new, target)` fails and `os.replace(old, target)` fails too, keep the staging folder and raise one error naming the skill, the staging folder relative to the project, `<staging>/old`, the restore move and the skills already updated in this run). On the next run `plan_tools` (`plugin/cli/src/specone/tools.py:704`) makes such a skill a `conflict` that carries `ToolItem.leftover` and never writes it again; `report_lines` and `conflict_warning` name the restore step instead of "exists and differs".
- Helper: `_leftover_staging` in `plugin/cli/src/specone/tools.py` (counts only a target inside the project that is missing or an empty real folder; lists names and checks folders only, opens no file, returns None on `OSError`; the folder must fully match `.<skill>-[a-z0-9_]+` (the `tempfile.mkdtemp` form, so a repo-controlled name with shell syntax never reaches the shown `mv`, CWE-78) and hold a real `old` folder, not a link). Build every restore message with `_restore_how` / `_restore_step` in the same file, so the error and the report say the same move.
- Paths: `plugin/cli/src/specone/tools.py`

<!-- source: plugin/cli/src/specone/tools.py:620, updated: 2026-12-09 -->
