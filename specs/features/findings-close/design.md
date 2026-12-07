# Design: A finding closes only when its code changed (FINDINGS-CLOSE)

## Host plan

None.

## Approach

`findings add` computes, once per run, the HEAD commit and a "feature
state" hash (HEAD plus every uncommitted feature file, as
`context.uncommitted_files` lists them, with its content hash). `merge`
gets a `baseline_of(finding)` callback and a `closer` record:

- every finding this run reports gets `baseline` = `{"file_sha256": <hash or
  null when missing>}` for a file finding, or `{"tree": <feature state>}`
  for an AC-only one; a fixed finding reported again reopens with
  `fixed_at` and `fixed_by` set to null (AC05);
- an open finding of the same lens and task that is not reported is closed
  only when its current baseline differs from the stored one (AC01-AC03);
  a stored baseline of the wrong shape keeps it open (`baseline unknown`);
  a finding with no `baseline` key (older) is compared through git with the
  last commit at or before `first_seen` (`git log -1 --before`), and with
  no such commit or outside git it closes as before (AC06);
- a closed finding gets `fixed_by` = `{lens, task, at, commit}` (AC04).

`merge` returns the kept-open list, and the result has `kept_open`
(`{id, reason}`, empty for waive and accept); every finding in the output
has `fixed_by` (null unless fixed). A file over 8 MB or a secret file is
hashed from its size and modification time, never opened. A commit from the
findings file is checked with `secrets.COMMIT_RE`.

Rejected: a commit-only baseline (misses files already uncommitted when the
finding was recorded); keeping the first-seen baseline after a re-report
(a reopened finding could close again with no new change).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | baselines, close rule, `fixed_by`, `kept_open` | FINDINGS-CLOSE-AC01, FINDINGS-CLOSE-AC02, FINDINGS-CLOSE-AC03, FINDINGS-CLOSE-AC04, FINDINGS-CLOSE-AC05, FINDINGS-CLOSE-AC06 |
| docs/schemas/findings-1.schema.json, docs/cli-json.md | `baseline`, `fixed_by`, `kept_open` | FINDINGS-CLOSE-AC01, FINDINGS-CLOSE-AC04 |
| plugin/cli/tests/test_findings_close.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`hashlib`) | 3.11+ | plugin/cli/pyproject.toml |

## New dependencies

None.

## Tasks

### Phase 1: close rule
- [x] 1.1 Write failing tests for every AC: unchanged file keeps a finding open, a changed or deleted file closes it, AC-only findings, `fixed_by`, the baseline reset on re-report, older findings and invalid baselines (covers: FINDINGS-CLOSE-AC01, FINDINGS-CLOSE-AC02, FINDINGS-CLOSE-AC03, FINDINGS-CLOSE-AC04, FINDINGS-CLOSE-AC05, FINDINGS-CLOSE-AC06)
- [x] 1.2 Implement baselines, the close rule, `fixed_by` and `kept_open`; update the schema and cli-json.md (covers: FINDINGS-CLOSE-AC01, FINDINGS-CLOSE-AC02, FINDINGS-CLOSE-AC03, FINDINGS-CLOSE-AC04, FINDINGS-CLOSE-AC05, FINDINGS-CLOSE-AC06; reuse: `merge` (plugin/cli/src/specone/findings.py:494), `uncommitted_files` (plugin/cli/src/specone/context.py), `secrets.COMMIT_RE`)
