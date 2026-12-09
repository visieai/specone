# Design: status, validate and context read each spec's files once (FAST-STATUS)

## Host plan

None.

## Approach

- trace.scan_tests: prefix check becomes a set lookup over the prefix lengths (same result); skip find_ac_refs when the text or line has no `AC` (an ID needs `_AC_WORD_RE`, uppercase).
- validate.CheckContext gets a per-call `cache` (ReadCache: states, scans; compare=False, default empty). Errors are cached and raised again. trace.context_scan(ctx, check_syntax) fills `scans`. approve, trace and knowledge checks read through it, so state.json is read once and the tree walked once per validate call.
- state.load_state/state_path/record_file/spec_folder take an optional `spec=`. spec_folder uses it only when spec.id == ID, the guess folder is not a symlink and spec.path == guess/spec.md; otherwise the old lookup. status and the validate cache pass it.
- Caches live in one call; validate, status and context write no files.
- context: `build_context` reads design.md twice (load_design, then file_tokens for the token count); it counts the tokens of the design text already read (same estimate): `Design` keeps the text `load_design` read (a `text` field, not compared or shown).
- Rejected: lru_cache or module-wide maps (spec forbids them); passing state through the Check signature (breaks register_check users).
- Risk: `context --task` with a root app walks the tree again (context.py:406); out of scope.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/trace.py | prefix set, AC skip, context_scan, cached state in _from_state_reached | FAST-STATUS-AC01, FAST-STATUS-AC02 |
| plugin/cli/src/specone/validate.py | ReadCache field on CheckContext | FAST-STATUS-AC01 |
| plugin/cli/src/specone/state.py | optional spec= through load_state..spec_folder | FAST-STATUS-AC01, FAST-STATUS-AC02 |
| plugin/cli/src/specone/approve.py | _approval_check uses cache | FAST-STATUS-AC01 |
| plugin/cli/src/specone/knowledge.py | _plan_check uses cache | FAST-STATUS-AC01 |
| plugin/cli/src/specone/status.py | spec_status passes spec= | FAST-STATUS-AC01 |
| plugin/cli/src/specone/workflow.py | Design keeps the text load_design read | FAST-STATUS-AC01 |
| plugin/cli/src/specone/context.py | design.md tokens from the text already read | FAST-STATUS-AC01, FAST-STATUS-AC02 |
| CHANGELOG.md | bench before/after, extra files | FAST-STATUS-AC01 |
| plugin/cli/tests/test_fast_status.py | New: read-count and golden tests | FAST-STATUS-AC01, FAST-STATUS-AC02 |
| plugin/cli/tests/fixtures/fast_status/ | New: fixture project and goldens | FAST-STATUS-AC01, FAST-STATUS-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (dataclasses.field, unittest.mock.patch, os.open, io.open) | >=3.11 | stack.md |
| No third-party packages | 0 deps | stack.md |

## New dependencies

None.

## Tasks

### Phase 1: tests

- [x] 1.1 Write failing tests for FAST-STATUS-AC01: fixture with several specs (incl. a late state), design.md and test files; via run_cli, count opens of each state.json, design.md and test file (wrap os.open and io.open) and walk_files calls on the root (specone.trace, specone.context) for status, validate (incl. --require-tests --from-state) and context; each at most 1 (covers: FAST-STATUS-AC01)
- [x] 1.2 Write tests for FAST-STATUS-AC02: capture goldens (exit code, --json, text; root path and times masked) from the unchanged code into fixtures/fast_status/, also after `state set` in the same process; compare (covers: FAST-STATUS-AC02)

### Phase 2: code

- [x] 2.1 scan_tests: prefix set lookup and AC skip (covers: FAST-STATUS-AC01, FAST-STATUS-AC02; reuse: _not_tests_prefixes (plugin/cli/src/specone/trace.py:525))
- [x] 2.2 state: spec= keyword, same folder choice (covers: FAST-STATUS-AC01, FAST-STATUS-AC02; reuse: spec_folder (plugin/cli/src/specone/state.py:263))
- [x] 2.3 validate: ReadCache on CheckContext, state lookup per ID (covers: FAST-STATUS-AC01; reuse: load_state (plugin/cli/src/specone/state.py:403))
- [x] 2.4 trace: context_scan; _trace_check and _from_state_reached use the cache (covers: FAST-STATUS-AC01; reuse: scan_tests (plugin/cli/src/specone/trace.py:551))
- [x] 2.5 approve._approval_check and knowledge._plan_check use the cache (covers: FAST-STATUS-AC01; reuse: CheckContext (plugin/cli/src/specone/validate.py:92))
- [x] 2.6 status.spec_status passes spec= (covers: FAST-STATUS-AC01; reuse: load_state (plugin/cli/src/specone/state.py:403))
- [x] 2.7 context: design.md read once in build_context (covers: FAST-STATUS-AC01, FAST-STATUS-AC02; reuse: file_tokens (plugin/cli/src/specone/context.py:120))

### Phase 3: wrap-up

- [ ] 3.1 make check green; record make bench medians before and after, and approve.py/knowledge.py, in CHANGELOG.md (covers: FAST-STATUS-AC01, FAST-STATUS-AC02; new pattern: docs only, no helper)
