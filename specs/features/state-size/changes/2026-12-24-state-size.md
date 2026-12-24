# Change note: State and metrics files stay readable (STATE-SIZE)

- Type: fix
- Date: 2026-12-24
- Spec: `specs/features/state-size/spec.md`
- Commit range: 3eca73295cf4..HEAD (full lane)
- Review: 2 findings; by severity: blocker 0, major 0, minor 1, nit 1; by lens: spec-compliance 2; open 0, fixed 2, waived 0.

## What changed

Fixes STATE-SIZE-AC01 to STATE-SIZE-AC07. Free text (`--summary`, `--question`, `--note` and the like) over 10,000 characters and a title over 200 are refused with a usage error (exit 2) and nothing is written; so are bytes that are not UTF-8 and control characters such as NUL and ESC. The run history in `state.json` stays bounded while every run a guard or proof check needs is kept (the newest failed green or verify run per command, `cwd` and commit, for the newest 50 commits), so trimming never changes a guard's decision. A write that would make `state.json` or `metrics.json` too large to read is refused and the file stays unchanged. A non-UTF-8 or too deeply nested `.specone/config.toml` gives a clear error naming the file.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| STATE-SIZE-AC01: Free text has a length limit | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC02: `new` refuses a title that is too long | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC03: Titles and free text must be valid UTF-8 without control characters | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC04: The run history stays bounded | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC05: Trimming never changes a guard's decision | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC06: No write makes a file the CLI cannot read | new | plugin/cli/tests/test_state_size.py |
| STATE-SIZE-AC07: A non-UTF-8 config file gives a clear error | new | plugin/cli/tests/test_state_size.py |

## Decisions made during the work

- Spec review applied: runs kept per `dirty` value too, verify checks named, no promise about other files on a refused write. Open questions closed with the owner's recommended answers.
- Review F1 (minor, fixed): trimming keeps a failed run another spec's proof depends on (AC04 amended, owner decision 2026-12-23).
- Audit (owner decision 2026-12-23): AC04 keeps per-commit failed-run spoilers only for the newest 50 commits.
- Review F2 (nit, fixed): `shared_proof.is_failed` is public.
- Front matter `test` changed to `make -C ../.. test-spec SPEC=STATE-SIZE` in the v0.32 final audit; re-approved.
- Amends CLI-METRICS-AC01 (text limit, size refusal).
- No waivers, no forced moves, no new dependency.

## Follow-ups

- None.
