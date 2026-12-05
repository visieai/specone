---
id: REVIEW-MAP
title: Map a pull request to specs and ACs
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [ACTION-IO]
last_reviewed: 2026-12-01
---

# Map a pull request to specs and ACs

## Purpose

Before any AI runs, specone-review works out which specs and acceptance
criteria (ACs) a pull request touches. It uses specone's own commands
(`specone map`, `validate` and `trace`), so this step is exact, repeatable
and costs no tokens. The result decides what the AI looks at, which keeps
reviews focused and cheap.

## Users and scenarios

- A developer changes `src/auth.py`; the review knows this is the code of
  spec LOGIN and looks at LOGIN's ACs.
- A developer deletes a test; the review sees that LOGIN-AC02 lost its only
  test.
- A developer edits a spec; the review lists which ACs were added, changed
  or removed.

## Requirements

- When a changed file matches a spec's `code:` or `tests:` paths, the system shall list that spec and its ACs as touched.
- When test files change, the system shall compare AC-to-test links between base and head.
- When a `spec.md` changes, the system shall list its added, changed and removed ACs by ID.
- When a changed file matches no spec, the system shall list it once in the summary as not covered.
- When the same diff is mapped twice, the system shall give the same result.

## Acceptance criteria

### REVIEW-MAP-AC01: Changed code to specs and ACs

- **Given** a pull request that changes a file matching the `code:` paths of spec LOGIN
- **When** the mapping step runs
- **Then** LOGIN and all its ACs are listed as touched, with the changed hunks attached to the spec
- **And** the result comes from `specone map --json` when available, or else from reading each spec's front matter

### REVIEW-MAP-AC02: Test links on base and head

- **Given** a pull request that adds, changes or deletes test files
- **When** the mapping step runs
- **Then** `specone trace --json` runs on base and on head, and every AC that gained or lost a test is listed with the test files involved

### REVIEW-MAP-AC03: Changed specs

- **Given** a pull request that changes a `spec.md`
- **When** the mapping step runs
- **Then** the ACs added, changed and removed are listed by ID, with each AC's hash at base and at head
- **And** each changed AC records whether it was approved on the base branch, meaning the base state file `<spec folder>/state.json` has `approval.ac_hashes[<AC ID>]`, and whether `specone validate --json` at head reports `approval_stale` for its spec

### REVIEW-MAP-AC04: Files no spec covers

- **Given** changed files that match no spec
- **When** the review is posted
- **Then** they appear once, as one list in the summary, with no inline comments
- **And** files matching these globs are skipped and not listed: lock files (`**/*.lock`, `**/package-lock.json`, `**/pnpm-lock.yaml`, `**/go.sum`), vendored files (`vendor/**`, `third_party/**`, `**/node_modules/**`) and generated files (`dist/**`, `build/**`, `**/*.min.js`, `**/*.min.css`, `**/*_pb2.py`, `**/*.pb.go`)
- **And** files under `.specone/` and each feature's own spec folder (`<specs_path>/<feature>/**`) are skipped and not listed

### REVIEW-MAP-AC05: Spec format problems

- **Given** a touched spec that `specone validate --json` reports errors for
- **When** the mapping step runs
- **Then** the errors are listed in the summary under that spec, and the other touched specs are still reviewed

### REVIEW-MAP-AC06: Exact and free

- **Given** the same base, head and specs
- **When** the mapping step runs twice
- **Then** both results are identical and the step makes no LLM call

## Constraints and non-goals

- Uses only specone's public JSON contracts (specone D0011); never imports specone code.
- No AI guesses which spec a file belongs to in v1.
- Specs from other tools are read only through `specone adopt`, when specone ships it.

## Glossary

- **Touched AC:** an AC whose spec's code or tests changed in the pull request, or whose text changed.
- **Base and head:** the target branch commit and the pull request's latest commit.
- **AC hash:** the hash specone computes for one AC's heading and Given/When/Then lines; an approval stores one per AC (specone CLI-APPROVE-AC01).

## Open questions

- [x] `specone map` is a proposal in specone (2026-12-01-fspec-map). If the owner does not accept it, do we read front matter ourselves? **Decided 2026-12-01:** yes, through the public spec format; switch to `specone map` once it exists.

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: "approved on base" uses specone's per-AC approval hashes and `approval_stale` (AC03); skipped files listed as globs (AC04).
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-04: AC04 excludes specone runtime files and each feature's own spec-folder files (accepted follow-up item 1).
- 2026-12-05: Changed by owner decision D0045 (per-spec files in the spec folder): AC03, the base state file is `<spec folder>/state.json`; no fallback to the old path.
