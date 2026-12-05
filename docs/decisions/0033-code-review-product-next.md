# 0033: The spec-aware code review product is the next focus

- Status: accepted
- Date: 2026-12-01
- Decided by: product owner
- Amendment (2026-12-02): items 2 and 3 are changed by
  [D0038](0038-review-is-free-and-in-specone.md): the Action is free (no
  paid App planned) and lives in this repo as `review/`, not in a separate
  repo.

## Decision
1. **Timing:** after Steps 1.2 and 1.3 land and are verified (the reviewer
   needs their findings, trace and stack code), focus switches to the code
   review product. fspec Steps 1.4 to 1.7 continue later, or in parallel
   only where they help the reviewer.
2. **Form:** a GitHub Action first: runs in the customer's CI with their
   own LLM API key, posts inline PR review comments and uploads SARIF to
   GitHub code scanning. No servers for us to host. A hosted GitHub App
   (paid SaaS) follows once review quality is proven.
3. **Repo:** a separate private repository (D0011), created locally at
   `/Users/mamun/fspec-review`, with its own brief, decisions, specs and CI.
   It depends on fspec's public contracts (CLI JSON, SARIF findings, spec
   format), never the reverse. The owner adds the GitHub remote.
4. **Differentiator:** reviews code against the spec's acceptance criteria
   (which ACs this PR touches, whether they are tested and implemented, and
   anything no AC asked for), not only against the code, which CodeRabbit
   and Greptile do not do (`docs/research/landscape.md`).
