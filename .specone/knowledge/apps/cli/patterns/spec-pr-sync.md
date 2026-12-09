# Patterns from SPEC-PR-SYNC

## How the CLI calls an external program such as `gh`

- Use: `plugin/cli/src/specone/approval.py:114` (the canonical example): `_Gh` finds the program once, checks `gh auth status`, then runs `gh api` with an argv list and never a shell. It parses stdout as JSON (`--paginate` prints one value per page back to back, see `_json_values`). It checks each field with `isinstance` and each sha, login or URL with `re.fullmatch` before use (`plugin/cli/src/specone/approval.py:206`). If any check fails, it refuses with `gh_bad_output`.
- Helper: `find_program` in `plugin/cli/src/specone/secrets.py` (PATH only, never the current folder) and `run_quietly` in `plugin/cli/src/specone/secrets.py` (argv, opens no files, drains both pipes)
- Paths: `plugin/cli/src/specone/**/*.py`

<!-- source: plugin/cli/src/specone/approval.py:114, updated: 2026-12-10 -->

## How a test fakes `gh` (no network)

- Use: `plugin/cli/tests/test_spec_pr_sync.py:97` (the canonical example): `FakeGh(tmp)` writes a Python fake and a `gh` wrapper (`gh.cmd` on Windows) that runs it with `-I`. Put it first on PATH with `mock.patch.dict(os.environ, self.gh.env())` (`plugin/cli/tests/test_spec_pr_sync.py:266`). Set answers with `route("auth status" | "api <endpoint>", body, exit_code=, raw=)` and read the logged argv with `calls()`.
- Paths: `plugin/cli/tests/**/*.py`

<!-- source: plugin/cli/tests/test_spec_pr_sync.py:97, updated: 2026-12-10 -->

## How the guard catches a human-only command on a line it cannot split

- Use: `plugin/cli/src/specone/guard.py:161` (the canonical example): `_raw_human_only` strips quotes and backslashes, starts at the first `specone` word on each line and searches once for a keyword (`RAW_KEYWORD`). For a two-word command it searches for the first word and then the second after it (`RAW_APPROVAL` then `RAW_IMPORT`, `plugin/cli/src/specone/guard.py:156`). This keeps the check linear (CWE-407). A new two-word human-only command needs an entry in `HUMAN_ONLY` (`plugin/cli/src/specone/guard.py:139`) and a raw-line pair like this one.
- Paths: `plugin/cli/src/specone/guard.py`

<!-- source: plugin/cli/src/specone/guard.py:161, updated: 2026-12-10 -->
