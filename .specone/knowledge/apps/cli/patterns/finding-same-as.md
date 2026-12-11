# Patterns: FINDING-SAME-AS

## How we carry an input-only field through findings add without storing it

- Use: `plugin/cli/src/specone/findings.py:1360` (the canonical example): `_add` pops `same_as` from each input item before `check_findings`, keeping a list aligned with the items; `INPUT_FIELDS` leaves the field out, so `specone audit` input still refuses it as an unknown field.
- Paths: `plugin/cli/src/specone/findings.py`

<!-- source: plugin/cli/src/specone/findings.py:1360, updated: 2026-12-09 -->

## How we carry an error code in specone.error/1

- Use: `plugin/cli/src/specone/findings.py:536` (the canonical example): `specone.error/1` has no code field, so the code is the first word of the message (`bad_same_as: ...`), raised as `SpeconeError(..., exit_code=2)`.
- Paths: `plugin/cli/src/specone/findings.py`

<!-- source: plugin/cli/src/specone/findings.py:536, updated: 2026-12-09 -->

## How we test a text rule in every skill copy

- Use: `plugin/cli/tests/test_skill_review.py:1294` (the canonical example): `SKILL_COPIES` and `REVIEWER_COPIES` list every copy (plugin source, portable template, reference copies), and one subTest per copy checks the same step text, taken with `review_step`.
- Paths: `plugin/cli/tests/test_skill_review.py`

<!-- source: plugin/cli/tests/test_skill_review.py:1294, updated: 2026-12-09 -->
