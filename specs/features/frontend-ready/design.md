# Design: Frontend-ready specone (FRONTEND-READY)

## Host plan

None.

## Approach

AC01: `stack/detect.py` gets `ui_runner_missing(root, ref, files,
dependencies)`: for a `frontend-web` app with Node, it looks for a runner
package in the app's dependencies or devDependencies, or in the workspace root
`package.json`, and for a runner command in the app's `test` script. When
none is found, `detect_app` adds the `ui_test_runner_missing` warning after
`no_test_command`. The warning code joins `WarningCode`, the stack schema
and docs/cli-json.md.

AC02, AC03: the init skill's stack step and the spec skill's knowledge step
read the warning and ask one question; the spec skill's writing step keeps
UI ACs to checkable behaviour. `make skills` refreshes the portable copies.

AC04: `workflow.COLLECTION_SIGNATURES` gains the Vitest load messages, and
a regex matches a `SyntaxError` on the line right after a Vitest file-level
`FAIL <file> [ <file> ]` header.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/stack/detect.py, plugin/cli/src/specone/stack/model.py | warning | FRONTEND-READY-AC01 |
| docs/schemas/stack-1.schema.json, docs/cli-json.md | warning code | FRONTEND-READY-AC01 |
| plugin/skills/init/SKILL.md, plugin/skills/spec/new-spec.md (+ portable copies) | ask; checkable UI ACs | FRONTEND-READY-AC02, FRONTEND-READY-AC03 |
| plugin/cli/src/specone/workflow.py | load-error signatures | FRONTEND-READY-AC04 |
| plugin/cli/tests/test_frontend_ready.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`json`, `re`) | 3.11+ | plugin/cli/pyproject.toml |

## New dependencies

None.

## Tasks

### Phase 1: frontend
- [x] 1.1 Write failing tests for every AC (covers: FRONTEND-READY-AC01, FRONTEND-READY-AC02, FRONTEND-READY-AC03, FRONTEND-READY-AC04)
- [x] 1.2 The warning in stack detect and the load-error signatures (covers: FRONTEND-READY-AC01, FRONTEND-READY-AC04; reuse: `detect_app` (plugin/cli/src/specone/stack/detect.py:220), `collection_error` (plugin/cli/src/specone/workflow.py:1585))
- [x] 1.3 The init and spec skills; `make skills` (covers: FRONTEND-READY-AC02, FRONTEND-READY-AC03; reuse: the init "Confirm the stack" step (plugin/skills/init/SKILL.md:93))
