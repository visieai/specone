# Patterns from FRICTION-FIXES

## How to drop a duplicate AC mention inside one test

- Use: `plugin/cli/src/specone/trace.py:601` (`scan_tests`): remember the indent and AC IDs of a test-start line (`def`, `it(`, `test(`), and skip a comment line deeper than it that names the same AC; any line at or below that indent ends the test. Filter at scan time, so every consumer sees one mention.
- Paths: `plugin/cli/src/specone/trace.py`

<!-- source: plugin/cli/src/specone/trace.py:601, updated: 2026-12-11 -->
