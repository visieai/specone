# Change note: One project check command for verify and done (VERIFY-CHECK)

- Type: feature
- Date: 2026-12-06
- Spec: `specs/features/verify-check/spec.md`
- Commit range: 06d7d5f..HEAD

## What changed

An app can now name the one command its CI runs as `check` in its
`[[apps]]` entry, such as `check = "make check"`. When it is set, verify
runs that command once, plus the spec's own `test` when the spec sets one,
plus `specone validate --require-tests`, and nothing else; unset lint and
typecheck are no longer reported as skipped. The done step then needs a
passing `check` run at the current commit (and a passing run of the spec's
own `test` when set) instead of separate test, lint and typecheck runs.
`specone context` shows the command as `app.check`. Apps without `check`
work exactly as before. specone's own `cli` and `action` apps now run the
root `make check`, so local verify runs what CI runs. This is item 5 of
the lean build flow (D0050).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| VERIFY-CHECK-AC01 | new | plugin/cli/tests/test_context.py |
| VERIFY-CHECK-AC02 | new | plugin/cli/tests/test_skill_verify.py |
| VERIFY-CHECK-AC03 | new | plugin/cli/tests/test_workflow.py |

SKILL-VERIFY-AC01 and CLI-WORKFLOW-AC03 got pointers to these ACs for apps
that set `check`; their behavior without `check` is unchanged.

## Decisions made during the work

- Design: `check` replaces the separate verify runs and the done
  requirement; specone's `cli` and `action` apps set it; the spec's own
  `test` still runs; the default 900 s timeout stays (owner akmamun,
  2026-12-06).
- The config values are `make -C ../.. check` and `make -C .. check`,
  because `specone testrun` runs commands from the app folder and the
  Makefile is at the root (found by the implementer; spec Constraints
  updated, no AC change).
- Review findings F4 (masked command matching, minor, CWE-697) and F5
  (double-quoted `--cmd`, nit, CWE-78) accepted by the owner (akmamun,
  2026-12-06); follow-up in `docs/proposals/2026-12-06-run-matching-by-hash.md`.
- Review findings F2 (done did not need a run of the spec's own `test`) and
  F3 (incomplete CLI-WORKFLOW-AC03 pointer): fixed. F1 (stale value in
  design.md, nit): corrected and accepted.
- Forced move `implementing -> reviewing` at 2026-12-06T12:16:49Z by
  specone: "verify fix check, no behavior change". The first `check` run
  failed on 24 mypy errors in the new test class; the fix moved shared test
  helpers into a base class.

## Follow-ups

- Decide `docs/proposals/2026-12-06-run-matching-by-hash.md`.
- `specone testrun` counted a red run whose command could not start
  (`cd: No such file or directory`, exit 1) as a matched red run; a command
  that fails to start should not count (friction, for a proposal).
