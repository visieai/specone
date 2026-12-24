fix(INPUT-ROBUST): Robust input and clear errors

## What changed

Fixes from the 0.31.0 command check: INPUT-ROBUST-AC01 a leading UTF-8 BOM in a spec or config is ignored; INPUT-ROBUST-AC02 one broken spec no longer stops `status` and `next` (they warn and name the file); INPUT-ROBUST-AC03 a duplicate spec ID is refused by every per-spec command; INPUT-ROBUST-AC04 `map --fill` refuses front matter it cannot parse; INPUT-ROBUST-AC05 two findings with the same key in one input are refused; INPUT-ROBUST-AC06 usage messages name the real cause; INPUT-ROBUST-AC07 `--json` alone and `--version --json` print one JSON document; INPUT-ROBUST-AC08 `init` and `context` say what they did; INPUT-ROBUST-AC09 the review Action refuses bad input without a traceback.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| INPUT-ROBUST-AC01 | A leading BOM is ignored | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC02 | One broken spec does not stop status and next | plugin/cli/tests/test_cli_hardening.py, plugin/cli/tests/test_input_robust.py, plugin/cli/tests/test_json_contract.py |
| INPUT-ROBUST-AC03 | A duplicate spec ID is refused by every per-spec command | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC04 | map --fill refuses front matter it cannot parse | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC05 | Two findings with the same key in one input are refused | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC06 | Usage messages name the real cause | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC07 | `--json` without a command and `--version --json` print one JSON document | plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_input_robust.py, plugin/cli/tests/test_json_contract.py |
| INPUT-ROBUST-AC08 | init and context say what they did | plugin/cli/tests/test_input_robust.py |
| INPUT-ROBUST-AC09 | The review Action refuses bad input without a traceback | review/tests/test_input_robust.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=INPUT-ROBUST` | 2 | 2026-12-23T05:20:09Z |
| green (last) | `make -C ../.. test-spec SPEC=INPUT-ROBUST` | 0 | 2026-12-23T13:09:21Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-input-robust.md](changes/2026-12-24-input-robust.md)
