---
id: ACTION-IO
title: Action packaging, inputs and outputs
status: active
owner: akmamun
app: action
code: [review/src/specone_review/inputs.py]
tests: []
depends_on: []
last_reviewed: 2026-12-12
---

# Action packaging, inputs and outputs

## Purpose

Teams add specone-review to a workflow with one `uses:` line. The action is a
composite action in Python (decision 0002). It installs pinned versions of
specone and specone-review, reads its inputs, runs the review once and sets
outputs that later steps can use. Clear inputs with safe defaults let a team
start without reading long docs.

## Users and scenarios

- A maintainer copies the example workflow, adds an API key secret and gets
  a review on the next pull request.
- A later workflow step reads `blockers-count` to decide what to do next.
- A team sets `fail-on: never` while it tries the action out.
- A Dependabot pull request runs without the API key secret; the action
  still runs the checks that need no LLM.

## Requirements

- When the action runs, the system shall install pinned specone and specone-review versions and run one review.
- When an input is missing, the system shall use the default listed in ACTION-IO-AC02.
- When an input has an invalid value, the system shall stop before any LLM call and name the input.
- When a run finishes, the system shall set every output listed in ACTION-IO-AC04.
- When a counted finding is at or above `fail-on`, the system shall fail the job after posting.
- When the API key is empty or the token cannot write to the pull request, the system shall run what it can and say what it skipped.

## Acceptance criteria

### ACTION-IO-AC01: One composite action that runs anywhere

- **Given** a workflow that uses the action on a Linux, macOS or Windows runner
- **When** the job runs
- **Then** the action sets up Python, installs specone-review from the action's own checkout and the specone version pinned in the release, and runs `specone-review` once
- **And** every third-party action it uses is pinned to a full commit SHA

### ACTION-IO-AC02: Inputs and defaults

- **Given** a workflow that sets only `api-key` and `llm-model`
- **When** the action runs
- **Then** these defaults apply: `llm-provider: anthropic`, `github-token` = the job token, `mode: both`, `specs-path` = `specs_dir` from `.specone/config.toml` or else `specs/features`, `min-severity: major`, `max-comments: 10`, `reproduce: 2`, `fail-on: blocker`, `sarif: true`, `correctness: false`, `state-ref: refs/specone-review/state`, `budget-usd: 1.00`, `max-input-tokens: 200000`, `max-files: 300` and `max-diff-lines: 5000`
- **And** `llm-model` has no default: in `mode: publish`, and in `mode: both` when `api-key` is set, a missing `llm-model` is an invalid input (ACTION-IO-AC03)
- **And** `llm-provider` is `anthropic` or `openai` (any OpenAI-compatible endpoint), and `llm-base-url` defaults to that provider's public API URL (`https://api.anthropic.com` or `https://api.openai.com/v1`)

### ACTION-IO-AC03: Invalid inputs stop early

- **Given** an input with an invalid value, such as `max-comments: -1` or `mode: deploy`
- **When** the action starts
- **Then** it exits with an error that names the input and its allowed values or format
- **And** `llm-provider` accepts `anthropic` or `openai`; `mode` accepts `both`, `analyze` or `publish`
- **And** `min-severity` accepts `blocker`, `major`, `minor` or `nit`; `fail-on` accepts those values or `never`
- **And** `sarif` and `correctness` accept `true` or `false`; `reproduce` accepts `1` or `2`
- **And** `max-comments` is a whole number of at least 0; `max-input-tokens`, `max-files` and `max-diff-lines` are whole numbers of at least 1
- **And** `budget-usd` is a finite amount in US dollars of at least 0
- **And** `llm-base-url` starts with `https://`; `specs-path` is inside the repository and contains no `..`
- **And** `state-ref` is a valid Git ref under `refs/`, not under `refs/heads/`, `refs/tags/`, `refs/pull/` or `refs/remotes/`
- **And** when `llm-model` is required but missing, the error names that input and says it is required
- **And** no LLM call and no GitHub write call is made

### ACTION-IO-AC04: Outputs

- **Given** a run that finished, reviewed or reused
- **When** a later step reads the outputs
- **Then** `findings-count`, `blockers-count`, `acs-touched`, `acs-untested`, `cost-usd`, `reused`, `sarif-file` and `review-url` are all set, with `sarif-file` empty when `sarif: false`

### ACTION-IO-AC05: Fail-on gate

- **Given** open findings after the run
- **When** the action finishes
- **Then** the review and SARIF are posted first; then, if any counted finding is at or above `fail-on`, the job fails with exit code 1 and the log names those findings
- **And** counted findings are every open finding from a check that needs no LLM and every open LLM finding that passed reproduction, whatever `min-severity` and `max-comments` say; unconfirmed findings (COST-NOISE-AC03) never count
- **And** a reused run (REVIEW-INCREMENTAL-AC04) applies the same gate to the findings it carried over; with `fail-on: never` the job passes whatever is found; for fork pull requests the gate runs in the analyze job (FORK-SECURITY-AC03)

### ACTION-IO-AC06: Repository without specs

- **Given** a repository where `specs-path` holds no spec
- **When** the action runs on a pull request
- **Then** it makes no LLM call, writes a job summary that says no specs were found and how to add one, and passes

### ACTION-IO-AC07: No API key or no write access

- **Given** `mode: both` and an empty `api-key` (for example a Dependabot pull request, which gets no Actions secrets)
- **When** the action runs
- **Then** it runs only the checks that need no LLM, the summary says "LLM checks skipped: no API key", and the job does not fail for that reason (the gate in ACTION-IO-AC05 still applies to the findings it has)
- **And** when the pull request comes from a fork, or a GitHub write returns 403 that is not a rate limit, it writes only the job summary, which says "token cannot write to this pull request; use the two-job example for fork pull requests", and the job does not fail for that reason

## Constraints and non-goals

- Composite action only; no Docker image and no JavaScript shim (decision 0002).
- LLM providers in v1: Anthropic and any OpenAI-compatible endpoint, called over HTTPS with the Python standard library (decision 0006).
- Runtime dependencies stay minimal; each new one needs the owner's approval.
- No license-key input in v1 (decision 0005).
- Marketplace listing is not part of v1.

## Glossary

- **Composite action:** a GitHub Action whose steps are shell commands and other actions, defined in `action.yml`.
- **Pinned to a SHA:** referred to by its full 40-character commit ID, so it cannot change under you.
- **Counted finding:** a finding that the fail-on gate looks at (ACTION-IO-AC05).

## Open questions

- [x] Which LLM providers does v1 support? **Decided 2026-12-01:** Anthropic and any OpenAI-compatible endpoint, called over HTTPS with the standard library.
- [x] Should `llm-model` have a default? **Decided 2026-12-01:** no; a model name pinned in the action goes out of date, so the user names it.
- [x] How is specone-review installed: from PyPI, or from the action's own checkout? **Decided 2026-12-01:** from the action's own checkout, so no package registry is needed before the owner decides on public release.
- [x] Marketplace needs a public action repository. Do we keep a thin public wrapper repo later? **Decided 2026-12-01:** decide before the first public release (decision 0005).

## History

- 2026-12-01: Created.
- 2026-12-01: Review fixes: defaults listed in AC02 (no `llm-model` default), gate counting and reused runs in AC05, new AC07 for a missing API key or a read-only token.
- 2026-12-01: ACs approved by the product owner; open questions decided with the suggested answers.
- 2026-12-01: Changes needed by the decided answers (decision 0006): AC01 installs specone-review from the action's own checkout; AC02 adds the `llm-provider` values and the `llm-base-url` input with its default; constraint on LLM providers added.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-e2e-review-followups.md item 3): AC02, a missing `llm-model` is invalid in `mode: publish`, and in `mode: both` only when `api-key` is set (AC07 runs the checks that need no LLM without a key).
- 2026-12-02: Moved from the fspec-review repo into this repo as `review/` ([D0038](../../../docs/decisions/0038-review-is-free-and-in-specone.md)); front matter paths now start with `review/`; "decision 000N" here means [`docs/decisions/review/`](../../../docs/decisions/review/). ACs unchanged.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-11: Review fix: AC03 records the accepted input values and numeric minima enforced by the current validator.
- 2026-12-12: Done (full lane); change note changes/2026-12-12-action-io.md.
