feat(REVIEW-HARDEN): Review Action with a safe install, retries and cheaper prompts

## What changed

The review Action's secret filter follows the grown secret list (SECRET-LIST): path and folder rules, and `[secrets] files` entries from the base and head config, keep secret files and values away from the model provider (AC08 amended). One leading slash now anchors an entry, as in the CLI (fixed test-first).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| REVIEW-HARDEN-AC01 | Install never imports from the checkout | `review/tests/support/cli_hash.py`, `review/tests/test_review_harden.py`, `review/tests/test_review_secrets.py` |
| REVIEW-HARDEN-AC02 | GitHub server and network errors are retried safely | `review/tests/test_clients.py`, `review/tests/test_findings_store.py`, `review/tests/test_partial_runs.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC03 | A GraphQL permission refusal takes the read-only path | `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC04 | The diff sits in the cached prompt prefix | `review/tests/support/eval_llm.py`, `review/tests/test_cost_noise.py`, `review/tests/test_review_checks.py`, `review/tests/test_review_harden.py`, `review/tests/test_review_map.py` |
| REVIEW-HARDEN-AC05 | The OpenAI input count is an estimate in tokens | `review/tests/test_cost_noise.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC06 | The store keeps at most 100 pull requests | `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC07 | Blobs are read in batches, and a missing one is an error | `review/tests/test_clients.py`, `review/tests/test_review_harden.py` |
| REVIEW-HARDEN-AC08 | No secret goes to the model provider | `review/tests/test_review_secrets.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `PYTHONPATH=src python3 -m unittest` | 1 | 2026-12-23T00:48:45Z |
| green | `PYTHONPATH=src python3 -m unittest` | 0 | 2026-12-23T06:03:05Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-review-harden.md](changes/2026-12-24-review-harden.md)
