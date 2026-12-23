# Design: Red and green run only the spec's own tests (RUN-SCOPE)

## Host plan

None.

## Approach

- `workflow.py` gains `narrowed_test(project, spec) -> str | None`: only when
  the spec sets no front matter `test` and the app's `test` is a known
  runner. It splits the app `test` with `shlex.split`, skips leading
  `NAME=value` words and matches the known runners (spec Constraints):
  pytest forms with only `-` options after; unittest forms with nothing
  after; `go test ./...` exactly; `npx jest`, `npx vitest run`, `jest`,
  `vitest run` exactly. Anything else (a shell operator, `npm test`,
  `make test`, an unparsable string) returns None.
- The spec's test files come from `trace.scan_tests(project, load_specs())`
  (the same scan `specone trace` uses): mentions of the spec's own AC IDs,
  in files inside the app folder; paths relative to the app folder, sorted,
  deduplicated, quoted with `shlex.quote` (POSIX) or
  `subprocess.list2cmdline` (Windows). Go replaces the trailing `./...`
  with the sorted package folders (`./<dir>`, `.` for the app root).
  A result longer than 8,000 characters returns None.
- `run_testrun`: for `red`/`green` with no `--cmd`, the narrowed command
  replaces the app `test` and the record gets `scope: "spec"`; a `--cmd`
  whose hash equals the narrowed command's hash also gets `scope`. Verify
  never narrows and never sets `scope` (AC03). A scoped run adds a text note
  naming the narrowed command (AC01).
- AC05: `workflow.py` gains `spec_scoped_test(project, spec) -> str | None`,
  the app's `test_spec` with every `{id}` replaced by the spec ID. In
  `run_testrun` it wins over `narrowed_test` for red/green with no `--cmd`
  and no front matter `test`; a `--cmd` with its hash gets `scope`.
  `_red_green_guard` also counts a run whose `command_sha256` equals the
  resolved command's (runs before AC05 have no `scope`). `load_config`
  refuses an `[[apps]]` `test_spec` that is not a string containing `{id}`.
- `_red_green_guard`: a matched red run counts when it used a configured
  command or has `scope == "spec"`; a matched green counts when it used a
  configured command, `scope == "spec"`, or the red run's command (as
  today). Phase checks keep a `verify` run out. Old runs without `scope`
  follow today's rules.
- Done guard, `test_proven` and VERIFY-ONCE source runs compare by the
  configured command's hash; a narrowed command always differs from the
  app's whole `test` (files appended), so no code change there (AC03 tests
  prove it).
- `scripts/test_spec.py`: the no-file line becomes
  `test-spec: No tests found: ...` (exit 2), an existing collection-error
  signature (AC02).
- Rejected: a new module (one caller); narrowing by `tests:` globs (spec
  says AC citation); narrowing `npm test` (script unknown).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/workflow.py | `narrowed_test`, `spec_scoped_test`, `scope` in testrun, red-green guard | RUN-SCOPE-AC01, RUN-SCOPE-AC02, RUN-SCOPE-AC03, RUN-SCOPE-AC05 |
| plugin/cli/src/specone/project.py | refuse a `test_spec` without `{id}` | RUN-SCOPE-AC05 |
| .specone/config.toml | `test_spec` for the cli app | RUN-SCOPE-AC05 |
| docs/guide.md, docs/contract.md | document `test_spec` | RUN-SCOPE-AC05 |
| scripts/test_spec.py | `No tests found` line on no file | RUN-SCOPE-AC02 |
| docs/schemas/testrun-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/schemas/context-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/schemas/handoff-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/schemas/state-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/schemas/state-list-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/schemas/move-1.schema.json | optional `scope` string in run | RUN-SCOPE-AC01 |
| docs/cli-json.md | list `scope`, narrowing and `test_spec` | RUN-SCOPE-AC01, RUN-SCOPE-AC05 |
| plugin/skills/implement/SKILL.md | red/green cover the spec's own tests; full suite in verify | RUN-SCOPE-AC04 |
| plugin/skills/implement/when-stuck.md | same | RUN-SCOPE-AC04 |
| plugin/skills/fix/SKILL.md | same | RUN-SCOPE-AC04 |
| specs/features/cli-workflow/spec.md | History line (amend, owner re-approves) | RUN-SCOPE-AC01, RUN-SCOPE-AC02 |
| specs/features/run-hash/spec.md | History line (amend, owner re-approves) | RUN-SCOPE-AC02 |
| specs/features/verify-check/spec.md | History line (amend, owner re-approves) | RUN-SCOPE-AC02 |
| plugin/cli/tests/test_run_scope.py | New: tests | RUN-SCOPE-AC01, RUN-SCOPE-AC02, RUN-SCOPE-AC03, RUN-SCOPE-AC04, RUN-SCOPE-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| python `shlex.split`, `shlex.quote`, `subprocess.list2cmdline` (stdlib) | >=3.11 | stack.md; stdlib, no new dependency |

## New dependencies

None.

## Tasks

Phase 1: narrow
- [x] 1.1 Write failing tests: red/green narrow a known runner to the spec's files with `scope`; note names the command; `--cmd` equal hash gets `scope`; full run when front matter `test`, unknown runner, no file or too long; schemas and cli-json list `scope` (covers: RUN-SCOPE-AC01)
- [x] 1.2 Add `narrowed_test` and use it in `run_testrun`; schemas and docs (covers: RUN-SCOPE-AC01; reuse: `scan_tests` (plugin/cli/src/specone/trace.py:598), `configured_tests` (plugin/cli/src/specone/workflow.py:460))

Phase 2: guard
- [x] 2.1 Write failing tests: scoped red then scoped green pass the guard with a different file list; verify-phase scoped run never counts; `test_spec.py` prints `No tests found` and exits 2; verify never narrows; scoped run is no done/skip-proven proof (covers: RUN-SCOPE-AC02, RUN-SCOPE-AC03)
- [x] 2.2 Accept `scope` in `_red_green_guard`; change the `test_spec.py` message (covers: RUN-SCOPE-AC02; reuse: `_red_green_guard` (plugin/cli/src/specone/workflow.py:1187))

Phase 3: skills and specs
- [x] 3.1 Write failing tests: implement and fix skills describe red/green as the spec's own tests and the full suite once in verify; no pre-verify full-suite step (covers: RUN-SCOPE-AC04)
- [x] 3.2 Edit the three skill files; amend History lines in CLI-WORKFLOW, RUN-HASH, VERIFY-CHECK (covers: RUN-SCOPE-AC04; reuse: step 6 and step 8 text (plugin/skills/implement/SKILL.md:114), dated History line format (specs/features/run-hash/spec.md))

Phase 4: test_spec setting
- [ ] 4.1 Write failing tests: red/green run the resolved `test_spec` with `scope`; a `--cmd` with its hash gets `scope` while front matter `test` stays the default; the guard counts an unscoped run of the resolved command; verify never runs it; a value without `{id}` is a config error naming `test_spec` (covers: RUN-SCOPE-AC05)
- [ ] 4.2 Add `spec_scoped_test`, use it in `run_testrun` and `_red_green_guard`; validate `test_spec` in `load_config`; config and docs (covers: RUN-SCOPE-AC05; reuse: `app_for`, `command_sha256` (plugin/cli/src/specone/workflow.py), `load_config` (plugin/cli/src/specone/project.py:60))
