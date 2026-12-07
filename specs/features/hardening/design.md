# Design: Review and proof hardening (HARDENING)

## Host plan

None.

## Approach

AC01: `context.secret_renames(project, base, end=None)` reads `git diff
--name-status -z -M -C` (and `git status --porcelain -z` for staged
renames) and returns both paths of every rename or copy where either path is
on the secret list. `findings._scope` adds them to `changed_files` and
`secret_files` for every mode, so neither path is diffed.

AC02: `workflow.ignored_loaders(project)` lists ignored files from `git
ls-files -z --others --ignored --exclude-standard --directory` whose name is
a test-loader name (ignored folders such as `.venv` and `node_modules` come
back as one folder entry, so files inside them are never listed). `testrun`
stores the list in the run as `ignored_loaders` and warns in the text.

AC03: `findings.spec_ac_sha256(spec)` hashes `approve.spec_hash(spec)` and
`approve.test_hash(spec)`. The recorded review stores it as `ac_sha256`;
`review_at_head` and the scope's `spec_changed` compare it when present and
fall back to `spec_sha256`.

AC04: `branch_files` takes the spec's local branch ref (`feat/`, else
`fix/`) when it is not checked out and counts `git diff --name-only
<merge-base> <ref>`; the checked-out branch keeps today's count.

AC05: the code already behaves so; tests pin it and CLI-TRACE gets a
History line.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/context.py | `secret_renames` | HARDENING-AC01 |
| plugin/cli/src/specone/findings.py | secret renames in scope; `ac_sha256` | HARDENING-AC01, HARDENING-AC03 |
| plugin/cli/src/specone/workflow.py | `ignored_loaders` in testrun; `review_at_head`; `branch_files` by ref | HARDENING-AC02, HARDENING-AC03, HARDENING-AC04 |
| docs/schemas/state-1.schema.json, docs/schemas/move-1.schema.json, docs/schemas/testrun-1.schema.json, docs/cli-json.md | `ignored_loaders`, `ac_sha256` | HARDENING-AC02, HARDENING-AC03 |
| plugin/cli/tests/test_hardening_batch.py, plugin/cli/tests/test_trace.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git `diff -M -C --name-status -z`, `ls-files --others --ignored --directory` | git 2.x | git-diff(1), git-ls-files(1) |

## New dependencies

None.

## Tasks

### Phase 1: hardening
- [x] 1.1 Write failing tests for every AC (covers: HARDENING-AC01, HARDENING-AC02, HARDENING-AC03, HARDENING-AC04, HARDENING-AC05)
- [x] 1.2 Secret renames in every scope (covers: HARDENING-AC01; reuse: `_status_paths` (plugin/cli/src/specone/context.py:1030), `_scope` (plugin/cli/src/specone/findings.py:1602))
- [x] 1.3 Ignored loaders, review hash and branch count (covers: HARDENING-AC02, HARDENING-AC03, HARDENING-AC04, HARDENING-AC05; reuse: `review_at_head` (plugin/cli/src/specone/workflow.py:751), `branch_files` (plugin/cli/src/specone/workflow.py:1344), `spec_hash` (plugin/cli/src/specone/approve.py:108))
