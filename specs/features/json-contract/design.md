# Design: Every JSON output matches its schema (JSON-CONTRACT)

## Host plan

None.

## Approach

- AC01: schemas only. `move-1` `state` and `state-list-1` `specs[]` get the keys `state-1` has and they lack (`last_sync`; `approval.test_hash`, `approval.test_field_hashes`; `history[].no_behavior_change`). No output key changes. A test compares the three record schemas key by key (top level, `approval`, `history[]`, `runs[]`, `last_review`).
- AC02: `findings-scope-1` `last_review` gets `task_reviews` (object; values string or null), the key `findings add --task` already writes.
- AC03: one test builds a temporary git project and runs one command per `specone.<name>/1` row of `docs/cli-json.md` whose command starts with `specone `, in-process with `--json`, and checks each output with `tests/schema_check.py` and `ok == (exit == 0)`. `pr` and `audit` run their offline path or refusal. A table schema with no run fails the test by name.
- AC04: `superpowers hook` sets `config_errors_ok`; `cli.main` then turns a config load error into a bare project (the hook never uses it). `hook_context` already names the error for a plan file and adopts nothing.
- AC05: `findings add` loads the spec's state before anything is written, so an unreadable `state.json` fails first (exit 1, `specone.error/1` naming it) and both files stay byte-identical; same for `--task`.

Rejected: filtering printed state keys in code (the CLI writes only keys `state-1` allows; the schemas were behind).

## Files to change

| File | Change | ACs |
|---|---|---|
| docs/schemas/move-1.schema.json | add missing record keys | JSON-CONTRACT-AC01 |
| docs/schemas/state-list-1.schema.json | add missing record keys | JSON-CONTRACT-AC01 |
| docs/schemas/findings-scope-1.schema.json | `last_review.task_reviews` | JSON-CONTRACT-AC02 |
| docs/cli-json.md | name `last_sync` and `task_reviews` | JSON-CONTRACT-AC01, JSON-CONTRACT-AC02 |
| plugin/cli/src/specone/cli.py | bare project when the hook's config fails to load | JSON-CONTRACT-AC04 |
| plugin/cli/src/specone/superpowers.py | hook sets `config_errors_ok` | JSON-CONTRACT-AC04 |
| plugin/cli/src/specone/findings.py | load state before `add` writes | JSON-CONTRACT-AC05 |
| plugin/cli/tests/test_json_contract.py | New: AC tests | JSON-CONTRACT-AC01, JSON-CONTRACT-AC02, JSON-CONTRACT-AC03, JSON-CONTRACT-AC04, JSON-CONTRACT-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `json`, `subprocess`, `tempfile` | python >=3.11 | stack.md |
| `tests.schema_check.check` | in repo | plugin/cli/tests/schema_check.py:121 |
| `tests.support.run_cli` | in repo | plugin/cli/tests/support.py:128 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_json_contract.py)

- [x] 1.1 State outputs with every field, schema key comparison, findings scope task_reviews (covers: JSON-CONTRACT-AC01, JSON-CONTRACT-AC02; reuse: json_out (plugin/cli/tests/flow_support.py:190))
- [x] 1.2 Command matrix over the cli-json table (covers: JSON-CONTRACT-AC03; reuse: check (plugin/cli/tests/schema_check.py:121))
- [x] 1.3 Hook with invalid config, findings add with unreadable state (covers: JSON-CONTRACT-AC04, JSON-CONTRACT-AC05; reuse: run_cli (plugin/cli/tests/support.py:128))

### 2. Code

- [x] 2.1 Schema keys and doc lines (covers: JSON-CONTRACT-AC01, JSON-CONTRACT-AC02, JSON-CONTRACT-AC03; reuse: state-1 record (docs/schemas/state-1.schema.json))
- [x] 2.2 Hook exits 0 on a config error (covers: JSON-CONTRACT-AC04; reuse: hook_context (plugin/cli/src/specone/superpowers.py:150))
- [x] 2.3 findings add checks the state first (covers: JSON-CONTRACT-AC05; reuse: load_state (plugin/cli/src/specone/state.py:490))

## Risks

- The AC03 matrix runs about 30 commands; kept in-process to stay fast.
