# Patterns from GUARD-WINDOWS

## How the guard reads drive paths

- Use: In `guard.py`, test a path with `_absolute` (a `/` path or a drive path `C:\x`, `c:/x` on any OS), never `posixpath.isabs`; join with `_join` so a drive path stands alone in `/` form; split a word at `:` with `_colon_pieces` (never at a drive colon). `_realpath` returns `/` form on Windows; outside Windows a drive path stays as it is unless a real entry named like its drive exists, then its links are followed (review F1). `_bash_writes` turns the working folder into `/` form once (GUARD-WINDOWS-AC01, AC02).
- Paths: `plugin/cli/src/specone/guard.py`

<!-- source: plugin/cli/src/specone/guard.py:108, updated: 2026-12-24 -->
