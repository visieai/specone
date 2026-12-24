# Change note: Review Action with a safe install, retries and cheaper prompts (REVIEW-HARDEN)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/review-harden/spec.md`
- Commit range: 3eca7329..6844407c
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

The review Action's secret filter follows the grown secret list (SECRET-LIST): path and folder rules, and `[secrets] files` entries from the base and head config, keep secret files and values away from the model provider (AC08 amended). One leading slash now anchors an entry, as in the CLI (fixed test-first).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| REVIEW-HARDEN-AC01 | unchanged | `review/tests/support/cli_hash.py`, `review/tests/test_review_harden.py`, `review/tests/test_review_secrets.py` |
| REVIEW-HARDEN-AC02 | unchanged | `review/tests/test_clients.py`, `review/tests/test_findings_store.py`, `review/tests/test_partial_runs.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC03 | unchanged | `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC04 | unchanged | `review/tests/support/eval_llm.py`, `review/tests/test_cost_noise.py`, `review/tests/test_review_checks.py`, `review/tests/test_review_harden.py`, `review/tests/test_review_map.py` |
| REVIEW-HARDEN-AC05 | unchanged | `review/tests/test_cost_noise.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC06 | unchanged | `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC07 | unchanged | `review/tests/test_clients.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC08 | changed | `review/tests/test_review_secrets.py` |

## Decisions made during the work

- Waivers: none.

## Follow-ups

- None.
