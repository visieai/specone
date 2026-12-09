feat(FINDING-SAME-AS): a review can re-report a known finding under its ID

## What changed

A reviewer finding passed to `specone findings add` may carry `"same_as": "F8"` to say it is stored finding `F8` reported again, even under another slug. `F8` then takes the reported slug, line, AC, summary, severity and other fields, is reopened if it was fixed, counts as reported in that run (so the close step does not mark it fixed), and no new ID is added; later runs match it by its new key. `same_as` is input only and never stored; null counts as absent.

Every `same_as` of a run is checked before anything is written: a value that is not a string `F<number>`, names no stored finding, names one of another lens, file or task, names a waived or accepted finding, is used twice, or would give the finding the key of another stored finding (or of another `same_as` finding in the same run) exits 2 with a `specone.error/1` message starting `bad_same_as:`, naming the reported finding and the reason, and records nothing.

The review step and its portable copies give each reviewer the open findings' IDs from `specone findings scope` (or `findings list`) and tell it to set `same_as` when it reports one again; the second pass keeps it, and both reviewer agents and their reference copies describe the field. `docs/cli-json.md` and the findings-1 schema gain the optional field.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| FINDING-SAME-AS-AC01 | A re-reported finding keeps its ID | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC02 | A wrong same_as is refused before any change | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC03 | The review step passes known IDs | `plugin/cli/tests/test_skill_review.py` |

## Red and green

| Phase | Command | Exit code | Started (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` | 2 | 2026-12-09T16:04:23Z |
| green | `make -C ../.. test` | 0 | 2026-12-09T16:28:48Z |
| red (review fixes) | `make -C ../.. test` | 2 | 2026-12-09T16:39:32Z |
| green (last) | `make -C ../.. test` | 0 | 2026-12-09T17:06:27Z |
| verify | `make -C ../.. check` | 0 | 2026-12-09T17:14:34Z |
| verify | `make -C ../.. test` | 0 | 2026-12-09T17:14:34Z |

## Review

Findings: 7 (blocker 0, major 2, minor 3, nit 2); by lens: task 4, spec-compliance 2, security 1. Open 0, fixed 7, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-09-finding-same-as.md](changes/2026-12-09-finding-same-as.md)
