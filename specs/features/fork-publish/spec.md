---
id: FORK-PUBLISH
title: Trusted publish job for fork pull requests
status: draft
owner: akmamun
app: action
code: [review/src/specone_review/fork.py, review/examples/specone-review-publish.yml]
tests: [review/tests/test_fork_publish.py]
depends_on: [FORK-SECURITY, REVIEW-MAP]
last_reviewed: 2026-12-01
---

# Trusted publish job for fork pull requests

## Purpose

For a fork pull request, the `workflow_run` publish job holds the API key
and a write token, but everything the fork's analyze job uploaded could be
forged. So the publish job trusts nothing in the artifact. It finds the
pull request through the GitHub API, rebuilds the diff and the specone
results itself, and uses the artifact only as a hint (decision 0003).

## Users and scenarios

- A maintainer of a public repo gets an LLM review on a fork pull request
  without trusting anything the fork produced.
- An attacker uploads an artifact whose trace says every AC is tested; the
  publish job rejects it and posts nothing.

## Requirements

- When `mode: publish` runs, the system shall find the pull request through the GitHub API from the triggering run's head SHA and head repository.
- When `mode: publish` runs, the system shall rebuild the diff, the specone map, validate and trace results, and the base approval status itself, reading files as data only.
- When the artifact fails the schema or size limit, or differs from what the publish job rebuilt, the system shall reject it and post nothing.

## Acceptance criteria

### FORK-PUBLISH-AC01: Find the pull request

- **Given** a `workflow_run` job with `mode: publish` and an artifact
- **When** it starts
- **Then** the artifact's head SHA must equal `workflow_run.head_sha` and come from `workflow_run.head_repository`
- **And** the pull request is found through the API (`GET /repos/{owner}/{repo}/commits/{sha}/pulls`, or else open pull requests by head owner and branch); it must be open, target this repository, and have the artifact's head SHA as its head; otherwise the artifact is rejected

### FORK-PUBLISH-AC02: Rebuild the data

- **Given** a pull request found by FORK-PUBLISH-AC01
- **When** the publish job prepares the review
- **Then** it gets the diff from GitHub (`compare` base...head for the head SHA), fetches the touched files, and runs `specone map`, `validate` and `trace` itself on them, reading them as data and never running them
- **And** whether an AC was approved on the base branch is read from the base branch checkout, never from the artifact; findings, the gate and the store use only this rebuilt data

### FORK-PUBLISH-AC03: Reject a bad artifact

- **Given** an artifact that fails the schema, is over 10 MB, fails FORK-PUBLISH-AC01, or whose diff or trace differs from the rebuilt one
- **When** the publish job checks it
- **Then** it posts nothing, writes nothing to the store, and fails with an error that names the failed check and the artifact field

## Constraints and non-goals

- The publish job runs from the base branch's workflow file and never checks out or runs the pull request's code.
- The artifact is kept only as a hint and a tamper check, because the analyze job's results also gate the pull request (FORK-SECURITY-AC03).

## Glossary

- **`workflow_run`:** a GitHub event that runs a workflow from the base branch after another workflow finishes; it has secrets even when the first run did not.
- **Rebuilt data:** the diff and specone results the publish job makes itself from GitHub and the base checkout.

## Open questions

## History

- 2026-12-01: Created from FORK-SECURITY-AC03 during review: the publish job now finds the pull request through the API and rebuilds the data instead of trusting the artifact.
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
