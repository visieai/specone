feat(REVIEW-REUSE): Reuse a spec's last review when a change does not touch its files

## What changed

- `specone findings scope <ID>` reuses a spec's last end review when the files changed since are outside the spec's `code`, `tests` and own folder and its ACs are unchanged, using REVIEW-SCOPE's kept-file rule (files the spec's commits changed or that name its AC IDs still block reuse).
- A spec with no `code` and no `tests` may reuse; `changed_files` lists the kept files and `left_out` counts the rest.
- The done guard accepts a review that `findings scope` would reuse, with one git diff per commit.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-REUSE-AC01 | Reuse when the change is outside the spec's files | plugin/cli/tests/test_review_reuse.py, plugin/cli/tests/test_review_skip.py |
| REVIEW-REUSE-AC02 | No reuse when the spec's files or proof inputs change | plugin/cli/tests/test_review_reuse.py |
| REVIEW-REUSE-AC03 | The done guard accepts a reusable review | plugin/cli/tests/test_done_shared_files.py, plugin/cli/tests/test_hardening_batch.py, plugin/cli/tests/test_review_reuse.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `cd plugin/cli && PYTHONPATH=src ../../.venv/bin/python -m unittest tests.test_review_reuse` | 1 | 2026-12-22T16:21:16Z |
| green (last) | `make -C ../.. test-spec SPEC=REVIEW-REUSE` | 0 | 2026-12-23T11:38:22Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: 4 findings; by severity: blocker 0, major 1, minor 3, nit 0; by lens: spec-compliance 4; open 0, fixed 4, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-review-reuse.md](changes/2026-12-24-review-reuse.md)
