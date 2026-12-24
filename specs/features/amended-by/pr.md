feat(AMENDED-BY): Show which later specs amend each AC

## What changed

- `specone context` and `specone trace` list `amended_by` for each AC, read from History amend lines.
- `specone validate` warns `amend_line_no_ac` for an in-progress spec's amend line it cannot tie to an AC.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| AMENDED-BY-AC01 | Amend lines are read from History | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC02 | `specone context` lists the amending specs per AC | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC03 | `specone trace` lists the amending specs per AC | plugin/cli/tests/test_amended_by.py |
| AMENDED-BY-AC04 | validate warns about an amend line it cannot read | plugin/cli/tests/test_amended_by.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=AMENDED-BY` (in `plugin/cli`) | 2 | 2026-12-23T07:06:15Z |
| green | `make -C ../.. test-spec SPEC=AMENDED-BY` (in `plugin/cli`) | 0 | 2026-12-23T07:15:15Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-amended-by.md](changes/2026-12-24-amended-by.md)
