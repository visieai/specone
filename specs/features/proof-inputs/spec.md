---
id: PROOF-INPUTS
title: Test commands and config cannot change unseen after approval or review
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/approve.py, plugin/cli/src/specone/tools.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/findings.py, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-APPROVE, CLI-WORKFLOW, CLI-FINDINGS]
last_reviewed: 2026-12-07
---

# Test commands and config cannot change unseen after approval or review

## Purpose

specone's proof rests on the commands that run the tests: the spec's own
`test` and `tests` front matter, and the `test`, `check`, `lint` and
`typecheck` commands in `.specone/config.toml`. Today an agent can change
them after the owner approved the spec, or after the review, and nothing
notices. This has happened in real builds: a `test` command was added after
approval, and `check` values changed after a review. A command such as
`test: "true"` would then pass every run. This spec makes approval cover the
spec's test fields, and makes `.specone/config.toml` count as a feature
file, so a change to either needs a new approval, or a new review and verify
(decision D0051, item 3).

## Users and scenarios

- An owner approves a spec. Later the agent changes its `test` command; the
  spec is stale until the owner approves again.
- An agent edits the `check` command in `config.toml` during a build. The
  change shows in the review, and done needs a verify run and review after
  it.

## Requirements

- When an approved spec's `test` or `tests` front matter changes, the
  system shall treat the approval as stale, as it does for a changed AC.
- When `.specone/config.toml` changes, the system shall treat it like any
  other feature file for review, verify and done.

## Acceptance criteria

### PROOF-INPUTS-AC01: Approval covers the spec's test fields

- **Given** a spec whose `approval` record has a `test_hash`
- **When** its front matter `test` or `tests` is added, edited or removed
- **Then** `specone validate` reports the error `approval_stale` and its
  message names each changed field (`test`, `tests` or both); moves are
  refused exactly as for a changed AC; after `specone approve`, the new
  `test_hash` matches and the spec is no longer stale

### PROOF-INPUTS-AC02: Older approvals get a baseline from git

- **Given** a spec whose `approval` record has no `test_hash` (approved
  before this change)
- **When** it is validated or moved
- **Then** the baseline is the `test` and `tests` values in `spec.md` at
  the last commit at or before `approval.at`; when the current values
  differ, `approval_stale` is reported as in AC01; outside git, or with no
  such commit, the spec is not reported stale; the next `specone approve`
  records `test_hash`

### PROOF-INPUTS-AC03: Uncommitted config blocks done

- **Given** a spec in `verifying`
- **When** `.specone/config.toml` has uncommitted changes and done is
  requested
- **Then** done is refused with the forceable refusal `done_uncommitted`
  naming `.specone/config.toml`; verify runs and end reviews recorded while
  it was uncommitted have `dirty` true and do not count, so after the
  change is committed done is still refused, naming the missing verify run
  and end review

### PROOF-INPUTS-AC04: Config changes are reviewed, with secrets masked

- **Given** a spec whose last review was recorded before a commit that
  changed `.specone/config.toml`
- **When** `specone findings scope <ID>` runs (also with `--task <n>`)
- **Then** `changed_files` lists `.specone/config.toml`, `reuse` is false,
  and the diff file includes its change, with values on lines that match
  the secret patterns of CLI-FINDINGS-AC01 and AC04 replaced by `***` and
  the key names kept

### PROOF-INPUTS-AC05: A committed config change needs a new verify and review

- **Given** a spec in `verifying` with a passing verify run and an end
  review at commit C
- **When** a later commit changes only `.specone/config.toml` and done is
  requested
- **Then** done is refused, naming the missing verify run and the missing
  end review at the current commit; after a new verify run and end review
  at that commit, done is allowed

## Constraints and non-goals

- This spec amends CLI-APPROVE-AC01 (new approval field `test_hash`),
  CLI-WORKFLOW-AC03 and AC08, and CLI-FINDINGS-AC05 (`.specone/config.toml`
  is a feature file). Each amended spec gets a History line citing D0051
  item 3.
- `test_hash` is the SHA-256 of the parsed `test` string and `tests` list
  (in file order) as compact JSON. A quoting change alone does not change
  it; reordering `tests` does. The AC hashes and their meaning do not
  change. The approval also records `test_field_hashes`, one hash per
  field, used to name the field that changed.
- `.specone/config.toml` counts for review, verify and done, and for
  per-task review scope. It does not count toward the quick-lane
  `max_files` limit, so `specone init` does not use up the file budget.
- A `config.toml` written by `specone init` or an upgrade on the spec's
  branch counts like any edit: commit it, then verify and review again.
- Only `.specone/config.toml` changes status. The rest of `.specone/**`,
  caches, and a spec's `state.json` and `metrics.json` stay excluded.
- Masking applies to the `config.toml` part of the review diff. Masking the
  whole diff is a separate proposal.
- Non-goal: other front matter fields (`code`, `depends_on`, `ticket`) stay
  outside the approval.
- No new dependency.

## Glossary

- **Front matter:** the `---` block at the top of `spec.md` with the spec's
  fields.
- **Feature file:** a changed file that counts for review, verify and done.
  Not feature files: the files `specone init` writes except
  `.specone/config.toml`, caches and installed packages, and a spec's
  `state.json` and `metrics.json`.
- **Verify run:** a recorded run of the app's checks (`specone testrun
  --phase verify`).
- **End review:** the review of the whole change recorded with `specone
  findings add`.
- **Done:** the last state; the CLI's done guard decides whether a spec may
  enter it.
- **Stale approval:** an approval whose recorded hashes no longer match the
  spec; the spec needs `specone approve` again.

## Open questions

## History

- 2026-12-07: Created (owner: "do", start D0051 with item 3).
- 2026-12-07: Spec review findings applied: AC01 names `test_hash` and the
  hash rule; AC02 takes a git baseline (D0051 consequence); AC03 made
  observable; AC04 masks secrets in the config diff; new AC05 for a
  committed config change; amended specs named; glossary fixed.
