# Change note: A review can re-report a known finding under its ID (FINDING-SAME-AS)

- Type: feature
- Date: 2026-12-09
- Spec: `specs/features/finding-same-as/spec.md`
- Commit range: 2775e4e..HEAD

## What changed

A reviewer finding passed to `specone findings add` may carry
`"same_as": "F8"` to say it is stored finding `F8` reported again, even under
another slug. `F8` then takes the reported slug, line, AC, summary, severity
and other fields, is reopened if it was fixed, counts as reported in that
run (so the close step does not mark it fixed), and no new ID is added.
Later runs match it by its new key. `same_as` is input only and never
stored; null counts as absent; `specone audit` input does not accept it.

Every `same_as` of a run is checked before anything is written. A value
that is not a string `F<number>`, names no stored finding, names one of
another lens, file or task, names a waived or accepted finding, is used
twice, or would give the finding the key of another stored finding (or of
another `same_as` finding in the same run) makes the command exit 2 with a
`specone.error/1` message starting `bad_same_as:` that names the reported
finding and the reason; nothing from that run is recorded.

The review step (and its portable copies) gives each reviewer the open
findings' IDs from `specone findings scope` (or `findings list`) and tells it
to set `same_as` when it reports one of them again; the second pass keeps
`same_as`, and both reviewer agents (and their reference copies) describe the
field. `docs/cli-json.md` and the `findings` items of
`docs/schemas/findings-1.schema.json` gain the optional field.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| FINDING-SAME-AS-AC01 | new | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC02 | new | `plugin/cli/tests/test_finding_same_as.py` |
| FINDING-SAME-AS-AC03 | new | `plugin/cli/tests/test_skill_review.py` |

## Decisions made during the work

- `specone.error/1` has no `code` field (a code field needs
  `specone.error/2`, CLI-CORE), so the code `bad_same_as` starts the error
  message.
- In one run, a finding without `same_as` that uses the old key of a
  finding moved by `same_as` is a new finding (documented in
  `docs/cli-json.md`, pinned by a test). Verify's spec sync named this and
  the second pass keeping `same_as` as behavior no AC states word for word;
  both follow from AC01 and AC03 and were kept.
- No waivers, no forced moves, no new dependencies.

## Follow-ups

- Optional: state the same-run old-key case in the spec's AC01 text through a proposal.
