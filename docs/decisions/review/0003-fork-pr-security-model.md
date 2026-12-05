# 0003: Fork pull request security model

- Status: accepted (by the product owner, 2026-12-01)
- Date: 2026-12-01
- Decided by: product owner, on the lead engineer's proposal

## Context
Fork pull requests get no secrets and a read-only token under
`pull_request`. `pull_request_target` has secrets but running PR code there
is a "pwn request", and GitHub blocks it by default in public repos from
2026-12-02. `workflow_run` has secrets and write tokens; artifacts from the
first run are untrusted data (research, 1.2 and 4.7).

## Decision
1. **Same-repo pull requests:** one `pull_request` job runs the whole
   review (`mode: both`).
2. **Fork pull requests:** two jobs.
   - `pull_request` job (`mode: analyze`): no secrets, `contents: read`
     and `pull-requests: read` (it reads review threads; it writes nothing).
     It runs only the checks that need no LLM, applies `fail-on` to them
     (the only gate for fork pull requests in v1, since v1 creates no
     check runs), and uploads the diff, the changed spec and test files,
     and fspec JSON output as an artifact.
   - `workflow_run` job (`mode: publish`): runs from the base branch's
     workflow file, with the API key and write permissions. It trusts
     nothing in the artifact: it matches the artifact's head SHA to
     `workflow_run.head_sha`, finds the pull request through the API,
     rebuilds the diff and the fspec results itself from GitHub and the
     base checkout (reading files as data), and rejects an artifact that
     differs. Then it runs the LLM checks and posts (FORK-PUBLISH).
   - A fork pull request reviewed by a `mode: both` job makes no LLM call:
     fork content never reaches the model in a job that holds the key
     (FORK-SECURITY-AC08).
3. **Never `pull_request_target`.** The action refuses to run under it.
4. **Never execute PR content.** The tool reads files as data. It never
   runs project code, install scripts, tests, or anything from the
   artifact.
5. **Prompt injection:** PR text and code are quoted as data in prompts;
   the model has no tools; every finding passes schema validation before
   posting; PR title and body reach scripts through environment variables,
   never `${{ }}` inside `run`.
6. Each job has the least permissions it needs (`docs/PROJECT_BRIEF.md`,
   section 4.2).

## Consequences
- Fork PRs need two workflow files; we ship a copy-paste example.
- LLM findings do not gate fork PRs in v1. Gating them needs a check run
  (`checks: write`); not in v1, revisit if maintainers ask (decision 0006).
- Fork pull requests get the LLM checks by default in the publish job,
  capped by `budget-usd` (decision 0006).
- The fork's analyze job runs the PR's own workflow file, so a fork that
  edits it can skip the gate; maintainers review workflow changes.
- The findings store (0004) is written only by trusted runs: the
  `workflow_run` job and same-repo `pull_request` jobs.

## History
- 2026-12-01: Accepted by the product owner.
- 2026-12-01: Changed by owner-accepted recommendation (`docs/PROGRESS.md`
  owner question 16): the analyze job also has `pull-requests: read`.
- 2026-12-01: Changed by owner-accepted recommendation
  (`docs/proposals/2026-12-01-e2e-review-followups.md` item 4): no LLM call
  on a fork pull request in `mode: both`.
