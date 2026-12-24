---
id: FINDINGS-STORE
title: Stable finding fingerprints and the findings store
status: draft
owner: akmamun
app: action
code: []
tests: []
depends_on: [REVIEW-CHECKS]
last_reviewed: 2026-12-01
---

# Stable finding fingerprints and the findings store

## Purpose

Most AI reviewers repeat comments that people already answered. specone-review
gives every finding a fingerprint that stays the same when code moves. It
remembers each finding's status in a store kept in the repository. A
finding that was accepted or waived is never posted again for the same
code or the same AC text (decision 0004, specone D0034).

## Users and scenarios

- A developer moves a function to other lines of the same file; its finding
  keeps the same fingerprint and is not posted twice.
- A maintainer replies `/specone waive not needed for the beta`; the finding
  does not come back on later pushes or in later pull requests.
- A maintainer waives "LOGIN-AC02 has no test"; the waiver ends when
  someone changes the text of LOGIN-AC02.
- Two pull requests are reviewed at the same time; neither loses the
  other's statuses.

## Requirements

- When a finding is recorded, the system shall give it a fingerprint that does not depend on line numbers.
- When a run starts, the system shall read the store; when a trusted run ends, it shall write it.
- When a finding is accepted or waived, the system shall not post it again for the same code or AC text.
- When the system reads hidden markers, it shall trust only comments written by the action's own account.
- When the store cannot be read or written, the system shall use its hidden comment markers instead.
- When two runs write the store at once, the system shall keep both runs' changes.

## Acceptance criteria

### FINDINGS-STORE-AC01: Fingerprint of a code finding

- **Given** a finding with a code location
- **When** its fingerprint is computed
- **Then** it is the SHA-256 of lens, rule, file path, the code it points at with whitespace collapsed, and the AC ID
- **And** moving the same code to other lines gives the same fingerprint, while changing any of those parts gives a new one

### FINDINGS-STORE-AC02: Fingerprint of an AC-level finding

- **Given** a finding with an AC ID but no code location, such as `ac-tested` for LOGIN-AC02 or `spec-drift` on the changed text of an approved AC
- **When** its fingerprint is computed
- **Then** it is the SHA-256 of lens, rule, spec file path, the AC hash (the hash specone computes for that AC's text) and the AC ID
- **And** for example, a waived "LOGIN-AC02 has no test" is not posted again while LOGIN-AC02's text is unchanged, in this or any later pull request, and is posted again once its text changes, because the fingerprint changes

### FINDINGS-STORE-AC03: Store on a git ref

- **Given** a trusted run (a same-repo `pull_request` run or the `workflow_run` publish job)
- **When** the run ends
- **Then** the store file on `state-ref` holds, for each fingerprint, status, who, reason, SHA and date
- **And** a fork `analyze` run never writes the ref

### FINDINGS-STORE-AC04: Status changes

- **Given** recorded findings
- **When** the next run reads the pull request
- **Then** a new finding is `open`; an open finding becomes `fixed` only when the code its fingerprint points at no longer exists at head, or when the check that needs no LLM that raised it now passes; otherwise it stays `open`, even if an LLM pass did not report it this time
- **And** a thread resolved by a user with write access is `accepted`; a `/specone waive <reason>` reply by such a user is `waived` with name, reason and date
- **And** replies and resolutions from users without write access, and from the action's own account, change nothing

### FINDINGS-STORE-AC05: Never re-raised

- **Given** a fingerprint with status `accepted` or `waived`
- **When** a later run in this or another pull request finds it again
- **Then** it is not posted; it is counted as "settled" in the summary
- **And** a `fixed` fingerprint that comes back (for example after a revert) is reopened as `open`

### FINDINGS-STORE-AC06: Trusted markers and fallback

- **Given** comments on the pull request that hold `<!-- specone-review:... -->` markers
- **When** any run reads markers (for statuses, duplicate checks, the last reviewed SHA or the reuse key)
- **Then** only markers in comments whose author ID is the account the action posts as (`github-actions[bot]` for the job token) are read; a user comment that holds a valid marker is ignored
- **And** when the state ref is missing or cannot be read, statuses are rebuilt from those trusted markers and their thread states, and the summary says the store was not used; a read that is still rate limited, or still meets a server error (500 to 599) or no response, after 3 retries instead ends the run before the LLM step as a partial run (PARTIAL-RUNS-AC02, REVIEW-HARDEN-AC02)

### FINDINGS-STORE-AC07: Concurrent writes

- **Given** two trusted runs that end at the same time
- **When** both update the store
- **Then** the ref update only succeeds if the ref did not move; otherwise the run re-reads, merges and retries, up to 3 times; after 3 failed retries it keeps its statuses only in its markers and the summary says the store was not updated
- **And** when both runs changed the same fingerprint, the merge keeps `waived` over `accepted` over `fixed` over `open`, and for the same status the newest date; after both runs, the store holds the entries of both

## Constraints and non-goals

- The store holds fingerprints, statuses, names and reasons only; never code, prompts or secrets.
- No database and no server in v1.
- Line numbers alone never identify a finding (specone D0034).
- Once specone's CLI-FINDINGS defines fingerprints (D0034), specone-review uses specone's definition, so the two never split apart.

## Glossary

- **Fingerprint:** a stable ID for a finding, used to recognise it again.
- **AC hash:** the hash specone computes for one AC's heading and Given/When/Then lines (CLI-APPROVE `ac_hashes`).
- **Trusted run:** a run whose workflow comes from the repository itself and holds a write token.
- **State ref:** a git reference (like a branch name) that holds only the store file.

## Open questions

- [x] Who may waive or accept: anyone with write access, or only maintainers? **Decided 2026-12-01:** write access, the same rule GitHub uses to dismiss code scanning alerts.
- [x] Does v1 need the state ref, or only the action's own markers in each pull request (simpler, D0021, but waivers then do not carry to other pull requests)? **Decided 2026-12-01:** keep the ref, because no re-raise across pull requests is a core promise (D0034); markers stay the fallback.
- [x] specone's CLI-FINDINGS has no fingerprint rule yet. Do we propose the formulas in AC01 and AC02 to specone as its definition? **Decided 2026-12-01:** yes, before specone Step 1.2 is built.

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: AC-level fingerprint (AC02); `fixed` no longer depends on an LLM pass and the action's own replies change nothing (AC04); markers trusted only from the action's account (AC06); retry fallback and merge rule (AC07). ACs renumbered (not yet approved).
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: R1 review: the "moves a function" scenario now says other lines of the same file, as AC01 puts the path in the fingerprint. Scenario text only, no AC change; owner sign-off pending.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-21: FINDINGS-STORE-AC06 narrowed by REVIEW-HARDEN-AC02 (owner approval of REVIEW-HARDEN, D0034): a state ref read that still meets a server error (500 to 599) or no response after 3 retries ends the run before the LLM step with the `github_error` partial, as a rate limit that stays (PARTIAL-RUNS-AC02); the fallback to trusted markers stays for a missing ref, a refused read (403) and an unreadable store. AC text unchanged.
- 2026-12-23: AC06 updated to today's behavior before baseline approval: a state ref read still rate limited, or still meeting a server error or no response, after 3 retries ends the run as partial instead of falling back to the markers (REVIEW-HARDEN-AC02).
