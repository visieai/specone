# Change note: Faster Windows CI: one queue, biggest first, more workers (CI-WINDOWS-FAST)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/ci-windows-fast/spec.md`
- Commit range: 3eca7329..HEAD (on v032)
- Review: no findings.

## What changed

v0.32 changed only CI-WINDOWS-FAST-AC02's text, amended by CI-SPEED-AC03 (which built and proved it): the Windows test step also passes `--shard <n>/2`, on 2 runners. No code changed for this spec.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| CI-WINDOWS-FAST-AC01 | unchanged | plugin/cli/tests/test_ci_windows_fast.py |
| CI-WINDOWS-FAST-AC02 | changed | plugin/cli/tests/test_ci_windows_fast.py, plugin/cli/tests/test_windows.py |

## Decisions made during the work

- Amended through `specone amend` after the owner approved CI-SPEED (D0034). TEST-WORKERS changes the `make test` worker Constraint; CI is unchanged.
- No waivers and no forced moves.

## Follow-ups

- None.
