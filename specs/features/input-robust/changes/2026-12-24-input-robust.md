# Change note: Robust input and clear errors (INPUT-ROBUST)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/input-robust/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: no findings.

## What changed

Fixes from the 0.31.0 command check: INPUT-ROBUST-AC01 a leading UTF-8 BOM in a spec or config is ignored; INPUT-ROBUST-AC02 one broken spec no longer stops `status` and `next` (they warn and name the file); INPUT-ROBUST-AC03 a duplicate spec ID is refused by every per-spec command; INPUT-ROBUST-AC04 `map --fill` refuses front matter it cannot parse; INPUT-ROBUST-AC05 two findings with the same key in one input are refused; INPUT-ROBUST-AC06 usage messages name the real cause; INPUT-ROBUST-AC07 `--json` alone and `--version --json` print one JSON document; INPUT-ROBUST-AC08 `init` and `context` say what they did; INPUT-ROBUST-AC09 the review Action refuses bad input without a traceback.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| INPUT-ROBUST-AC01 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC02 | new | plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_input_robust.py, plugin/cli/tests/test_json_contract.py |
| INPUT-ROBUST-AC03 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC04 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC05 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC06 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC07 | new | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_input_robust.py, plugin/cli/tests/test_json_contract.py |
| INPUT-ROBUST-AC08 | new | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC09 | new | review/tests/test_input_robust.py |

## Decisions made during the work

- CLI-CORE-AC01/AC02, CLI-HARDENING-AC06, CLI-WORKFLOW-AC06 and CLI-INIT-AC03 were amended.
- AC02 amended (owner 2026-12-23, review F1): with no warnings, `status --json` has no `warnings` key, so the FAST-STATUS-AC02 outputs stay.
- Front matter `test` changed to `make -C ../.. test-spec SPEC=INPUT-ROBUST` in the final audit (AC text unchanged).
- No waivers and no forced moves.

## Follow-ups

- None.
