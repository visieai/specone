fix(JSON-CONTRACT): Every JSON output matches its schema; two commands keep their exit promises

## What changed

- State and findings-scope `--json` outputs match their schemas with every field set; one test checks each documented command's real output.
- `superpowers hook` exits 0 with an invalid config.
- `findings add` writes nothing when it fails.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| JSON-CONTRACT-AC01 | State outputs match their schemas with every field set | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC02 | findings scope allows task_reviews | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC03 | One test checks each documented command's real output | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC04 | superpowers hook exits 0 with an invalid config | plugin/cli/tests/test_json_contract.py |
| JSON-CONTRACT-AC05 | findings add writes nothing when it fails | plugin/cli/tests/test_json_contract.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=JSON-CONTRACT` (in `plugin/cli`) | 2 | 2026-12-23T07:01:45Z |
| green | `make -C ../.. test-spec SPEC=JSON-CONTRACT` (in `plugin/cli`) | 0 | 2026-12-23T18:08:56Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-json-contract.md](changes/2026-12-24-json-contract.md)
