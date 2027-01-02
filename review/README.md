# specone review Action

A free GitHub Action that reviews each pull request against the acceptance
criteria (ACs) in your specone specs. It shows which ACs the change
touches, whether they are implemented and tested, and what changed that no
AC asked for. Reviews are stable: a finding that was fixed, accepted or
waived is not raised again for unchanged code.

- **Free**, MIT licensed like the rest of specone. It runs in your own CI
  with your own LLM API key; you pay only your LLM provider. There is no
  paid tier. A paid review with our own hosted model may come later as a
  separate option; nothing in this Action depends on it.
- It lives in the specone repo's `review/` folder and calls the specone
  CLI through its `--json` output, the same contract any user has.

**Status:** stable since v0.10.0. Its inputs, outputs and publishing do not
break without notice ([what is stable](../docs/contract.md)). Its release
tags follow specone's releases (`v0.36.0`). Its tests cover the whole run;
it has not yet run on a real pull request of this repository.

## Quick start

**1. Have specone specs with approved ACs.** Set up specone (see the
[README](../README.md#quick-start)) and write a spec with `/specone:spec`.
The Action reads `specs/features/` (or `specs_dir` in
`.specone/config.toml`). A repository without specs passes with a note on
how to add one.

**2. Add your LLM API key** in GitHub: Settings, Secrets and variables,
Actions.

- Secret `SPECONE_REVIEW_API_KEY`: your LLM provider's API key.
- Variable `SPECONE_REVIEW_LLM_MODEL`: a model ID your provider accepts.
  With `llm-provider: anthropic` (the default) that is an Anthropic model
  ID; with `llm-provider: openai`, a model of any OpenAI-compatible
  endpoint (`llm-base-url`, https only).

**3. Add the workflow.** Save this as `.github/workflows/specone-review.yml`:

```yaml
name: specone-review
on:
  pull_request:
permissions:
  contents: read
concurrency:
  group: specone-review-${{ github.event.pull_request.number }}
  cancel-in-progress: true
jobs:
  review:
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    permissions:
      contents: write
      pull-requests: write
      security-events: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
      - uses: visieai/specone/review@v0.36.0
        with:
          api-key: ${{ secrets.SPECONE_REVIEW_API_KEY }}
          llm-model: ${{ vars.SPECONE_REVIEW_LLM_MODEL }}
```

This reviews pull requests from branches of your own repository. For pull
requests from forks, use the two files in [`examples/`](examples/) instead
(see [Fork pull requests](#fork-pull-requests)). Teams with a strict
supply-chain policy can replace `@v0.36.0` with the release's full commit
SHA.

**4. Open a pull request.** The Action posts one review with an AC table
and inline comments, uploads SARIF to code scanning and writes a job
summary. The job fails when a finding is at or above `fail-on` (default
`blocker`, for example an approved AC changed without re-approval).

## What to do with a finding

- **Fix it**: the next run replies "Fixed in <sha>" and resolves the thread.
- **Accept it**: resolve the thread (needs write access).
- **Waive it**: reply `/specone waive <reason>` on its thread (needs write
  access).

A waived or accepted finding is not raised again while its code (or, for
an AC-level finding, its AC text) is unchanged.

## Without an API key

Dependabot pull requests get no secrets, and you may not have added the
key yet. Then the Action makes no LLM call. It still runs the checks that
need no LLM (`ac-tested`, and `spec-drift` for an approved AC changed
without re-approval). The summary says "LLM checks skipped: no API key",
and the job fails only if those findings reach `fail-on`. The model
variable is not needed either.

## What the model sees

A request to your LLM provider holds the spec's text, one AC, the spec's
changed hunks, the linked test files and the stack summary. Files whose name
is on specone's secret denylist (such as `.env` or `*.pem`) are left out.
Values that look like secrets, such as keys, tokens and passwords, become
`***`.

## Cost

You pay your LLM provider per run. `budget-usd` (default `1.00`) caps the
spend of one run for a model with a known price. For any other model the
cost shows "unknown", and only `max-input-tokens` limits spend. The Action
reuses an earlier review when nothing it reads changed.

Known prices (official pages, checked 2027-01-02): `claude-fable-5-2`,
`claude-opus-5-6`, `claude-sonnet-5-6`, `claude-opus-5-5`,
`claude-sonnet-5-5`, `gpt-6.3-astra`, `gpt-6.2-astra`, `gpt-6.2-sol`,
`gpt-6.1-terra` and `gpt-6-luna`. The table is in
`src/specone_review/budget.py` and is checked again at each release.

## Inputs

| Input | Default | What it does |
|---|---|---|
| `api-key` | empty | LLM provider API key; empty: only the checks that need no LLM run |
| `llm-provider` | `anthropic` | `anthropic` or `openai` (any OpenAI-compatible endpoint) |
| `llm-base-url` | provider's public API | API base URL, https only |
| `llm-model` | none | Model ID; required in `mode: publish`, and in `mode: both` when `api-key` is set |
| `github-token` | the job token | Token for the review, SARIF and the findings store |
| `mode` | `both` | `both`, or `analyze` + `publish` for the two-job fork setup |
| `specs-path` | `specs_dir` from `.specone/config.toml`, else `specs/features` | Where the specs live |
| `min-severity` | `major` | Lowest severity posted inline: `blocker`, `major`, `minor`, `nit` |
| `max-comments` | `10` | Most inline comments per run |
| `reproduce` | `2` | LLM passes that must agree before a finding counts: `1` or `2` |
| `fail-on` | `blocker` | Fail the job at or above this severity, or `never` |
| `sarif` | `true` | Upload SARIF to code scanning |
| `correctness` | `false` | Also look for likely bugs (one extra LLM call per spec) |
| `state-ref` | `refs/specone-review/state` | Git ref holding the findings store (the state of at most 100 pull requests is kept; a pruned pull request is reviewed in full again) |
| `budget-usd` | `1.00` | Most LLM spend per run (needs a known model price); with `llm-provider: openai` input tokens are estimated as bytes divided by 3, so a run may pass it by at most one call |
| `max-input-tokens` | `200000` | Most input tokens per run; with `llm-provider: openai` input tokens are estimated as bytes divided by 3, so a run may pass it by at most one call |
| `max-files` | `300` | Most changed files reviewed; more gives a partial review |
| `max-diff-lines` | `5000` | Most changed lines reviewed; more gives a partial review |

## Outputs

| Output | Value |
|---|---|
| `findings-count` | Open findings of this run |
| `blockers-count` | Counted findings of severity blocker |
| `acs-touched` | IDs of the ACs the pull request touches, one per line |
| `acs-untested` | Touched ACs no test mentions, one per line |
| `cost-usd` | LLM cost of the run in US dollars; `0` with no LLM call, `unknown` for a model with no known price |
| `reused` | `true` when an earlier review of the same inputs was reused |
| `sarif-file` | Path of the SARIF file; empty with `sarif: false` and in `mode: analyze` |
| `review-url` | Link to the posted or updated review, if any |

## Fork pull requests

Anyone can open a pull request from a fork, so its content is treated as
hostile: specone-review never gives fork code a secret and never runs it.
Copy both example workflows into `.github/workflows/`:

- `examples/specone-review.yml` (`on: pull_request`): the `review` job runs
  for pull requests from a branch of this repository and maps, checks and
  posts in one job (`mode: both`). The `analyze` job runs for fork pull
  requests with no secrets, `contents: read` and `pull-requests: read`
  only (`mode: analyze`): it
  makes no LLM call and no GitHub write, runs the checks that need no LLM
  and uploads an artifact.
- `examples/specone-review-publish.yml` (`on: workflow_run`): the `publish`
  job runs in this repository's trusted context after the analyze job. It
  uses the artifact only as a hint, rebuilds the data itself, runs the LLM
  checks and posts the review.

What to know:

- **Gate limit:** on a fork pull request only the checks that need no LLM
  (`ac-tested`, and `spec-drift` for an approved AC changed without
  re-approval) can fail the check. The publish job posts LLM findings, and
  they never fail a fork pull request. The analyze job reads review
  threads (`pull-requests: read`), so a finding waived in a thread does not
  fail it.
- **Re-approval from a fork:** a fork controls its own
  `<spec folder>/state.json`, so a re-approval committed in a fork pull
  request does not count: a changed approved AC raises the `spec-drift`
  blocker until the base branch holds the new AC hash. See "Approvals in
  the pull request" below for same-repository pull requests.
- **`mode: both` on a fork pull request** makes no LLM call, so fork
  content never reaches the model in a job that holds the API key; only the
  checks that need no LLM gate it. Use the two files
  above.
- **`pull_request_target` is refused:** the action exits with an error
  before reading any input, secret or pull request file. That event would
  run with the secrets on pull request code; use the two files above.
- **Workflow edits:** on a fork pull request the analyze job runs the
  workflow file as the fork changed it, so a fork that edits it can skip
  the gate. Review changes to workflow files; GitHub shows them in the
  pull request diff.
- **Publish-side checks:** the publish job trusts nothing in the
  artifact. It finds the pull request through the GitHub API. It rebuilds
  the diff (GitHub's compare) and the specone results from git objects of
  the base checkout. It rejects the artifact when:
  - it is over 10 MiB or fails the schema;
  - it does not match the triggering run's head commit and head repository;
  - its diff, `omitted.files` or trace differ from the rebuild.

  A rejection posts nothing, writes no findings store and makes no LLM
  call. The publish job fails with `artifact rejected: <check> check failed
  on field <field>: ...`.
- **Same limits in both files:** the artifact records the analyze job's
  `max-files` and `max-diff-lines`; the publish job rejects it when its own
  values differ. Set both inputs the same in the two workflow files (or
  leave both at the defaults).
- **Private repositories:** the examples check out with
  `persist-credentials: false`. An authenticated `git fetch` from a
  private `origin` needs `persist-credentials: true`, and the review job
  then also needs `actions: read`. The publish job fetches the fork's head
  commit by SHA, so on a private repository set `persist-credentials: true`
  in its checkout; it checks out only the base branch and runs no pull
  request code.
- **Approvals in the pull request:** on a pull request from a branch of
  this repository, spec-drift counts an AC as re-approved when the head
  `<spec folder>/state.json` holds its new hash. That file is part of the
  pull request, so protect `specs/**/state.json` with a CODEOWNERS entry
  and required reviews. Then an approval lands only with a maintainer's
  review. Renaming a spec's `id` never hides a changed approved AC: it is
  reported as stale.
- **Shared account:** with the job token, the action posts as
  `github-actions[bot]`, like every workflow that uses `GITHUB_TOKEN`.
  Another workflow that copies pull request text into its comments posts
  as the same account, so its comments could carry fake specone markers.
  If other workflows post comments, give specone-review a GitHub App token.
- **Self-hosted runners:** hardening them is your job; follow GitHub's
  [security hardening guide for self-hosted runners][gh-runners].
- The example files use `visieai/specone/review@RELEASE_SHA`: replace it
  with `v0.36.0` or that release's full commit SHA.

## Depends on

specone public contracts only (CLI `--json` output, spec format, SARIF
findings). The CLI never imports this folder.

## For maintainers (developers of this Action)

Python 3.11+, standard library only at run time. From the repo root, run
`make setup` once, then `make check` (what CI runs). The contract tests use
the repo's own CLI (the root `specone` launcher); set `SPECONE_EXE` to test
another build. The evaluation suite is described in
[`evals/README.md`](evals/README.md); run its commands from this folder.

The `review-smoke` job in this repository's CI runs the Action in
`mode: analyze` on Linux on pull requests when the repository variable
`SPECONE_REVIEW_SMOKE` is `true`; otherwise it is skipped. The review tests
run on macOS in the `os-tests` job on every push to `main` and on the manual
run.

### Read first

- [`docs/review/PROJECT_BRIEF.md`](../docs/review/PROJECT_BRIEF.md): what the Action does and why
- [`docs/PROGRESS.md`](../docs/PROGRESS.md): where we are now
- [`ARCHITECTURE.md`](ARCHITECTURE.md): module map and interfaces
- [`docs/decisions/review/`](../docs/decisions/review/): the Action's own decision record
- `specs/features/` (repo root): its specs, app `action`
- [`docs/research/review-product-research.md`][research]: the research
  behind the Action

[research]: ../docs/research/review-product-research.md
[gh-runners]: https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions#hardening-for-self-hosted-runners
