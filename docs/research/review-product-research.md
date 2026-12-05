# Spec-aware PR review: GitHub Action v1 research

> **Record (2026-12-02).** The business and charging notes below are
> superseded by [D0038](../decisions/0038-review-is-free-and-in-specone.md):
> the Action is free and lives in this repo as `review/`.

Date read for every source: 2026-12-01. Sources are reference links (`[x]`) listed at the end.
"Not documented" means the official page did not say. Internal context: D0011 (open core, stable
JSON/SARIF/spec contracts), D0015 (SARIF 2.1.0), D0031 (proof layer), D0033 (Action first, then
hosted App; separate private repo `/Users/mamun/fspec-review`), D0034 (stability: reviews converge).

## 1. GitHub Actions mechanics

### 1.1 Action type for a Python tool
| Type | Runners | Notes |
|---|---|---|
| Docker | Linux only [act-types] | Slowest: "latency to build and retrieve the container" [act-types] |
| JavaScript (`node20`/`node24`) | Linux, macOS, Windows [act-types][meta] | Should be "pure JavaScript"; a Python tool needs a Node shim |
| Composite (`using: composite`) | Linux, macOS, Windows [act-types][meta] | Steps may be `run` (needs `shell`) or `uses`; read inputs via `inputs` context [meta] |

**Pick composite**: `uses: actions/setup-python` then `pip install fspec fspec-review==<pinned>` then
`run: fspec-review ...`. Cross-platform, no image pull, and fspec is already Python. Docker only if we
later need system binaries. Marketplace needs `branding.icon`/`branding.color` [meta].

### 1.2 Triggers and fork PRs
- `pull_request`: runs on the merge commit (`GITHUB_SHA` = merge commit; head is
  `github.event.pull_request.head.sha`). From forks "secrets are not passed" and "`GITHUB_TOKEN` has
  read-only permissions"; first-time contributors may need approval [events]. Write permissions are
  downgraded to read unless an admin enables "Send write tokens to workflows from pull requests" [syntax].
- `pull_request_target`: runs in base default-branch context with base `GITHUB_TOKEN` and secrets
  [prt]. Checking out and executing PR code there is a "pwn request" [prt][pwn]. Checked-out code must be
  "only ever inspected as data and never executed"; `actions/checkout` now needs
  `allow-unsafe-pr-checkout: true` to check out PR code, and that guard does not cover `git fetch` or
  `gh pr checkout` [prt].
- **New policy:** a default policy blocking `pull_request_target` in public repos is in evaluate mode and
  "will enforce it on December 2, 2026"; private/internal repos are unaffected; repos can explicitly allow
  it via an Actions event policy [prt]. A v1 that depends on `pull_request_target` would break by default
  on public repos.
- `workflow_run`: can access secrets and write tokens even if the triggering run could not; artifacts
  from the first run are untrusted data [events][pwn][prt].
- **Safe pattern (Security Lab):** unprivileged `pull_request` job produces artifacts; privileged
  `workflow_run` job downloads them and comments, never executing them [pwn].

### 1.3 Permissions
Keys include `contents`, `pull-requests`, `checks`, `security-events`, `issues`, `actions`, `id-token` [syntax].
- `pull-requests: write`: post reviews/comments [syntax][reviews].
- `security-events: write`: required by every upload-sarif example; `actions: read` also needed on private repos [sarif-up].
- `contents: read`: checkout [sarif-up]. `checks: write`: "permits an action to create a check run" [syntax].
- GitHub advice: default token to read-only, raise per job [secure].

### 1.4 PR review with inline comments
- `POST /repos/{o}/{r}/pulls/{n}/reviews` with `commit_id`, `body`, `event` (`APPROVE`,
  `REQUEST_CHANGES`, `COMMENT`; blank = PENDING), and `comments[]` (`path`, `body`, `position` or
  `line`/`side`/`start_line`/`start_side`) [reviews]. One call posts one batched review (one notification
  burst) instead of N comments.
- `position` "is closing down. Use line instead"; `side` LEFT = deleted, RIGHT = added/context;
  `subject_type: file` comments on a whole file; `line` must be in the diff [comments].
- Outdated: "Not using the latest commit SHA may render your comment outdated"; responses carry
  `original_line`/`original_position` [comments]. Exact null semantics: not documented.
- Suggestions: authors can "Commit suggestion" or batch them; one commit per batch; fork PRs need
  "allow maintainer edits" [feedback][commenting]. The literal ```` ```suggestion ```` fence syntax is not
  shown on those pages (not documented there).
- Limits: max comments per review not documented. Secondary limits: 80 content-creating requests/min and
  500/hour; `GITHUB_TOKEN` 1,000 requests/hour/repo (15,000 on Enterprise Cloud); App installs 5,000 to
  12,500/hour [rate]. The reviews endpoint warns of secondary rate limiting and "triggers notifications" [reviews].

### 1.5 SARIF upload
- `github/codeql-action/upload-sarif@v4` with `sarif_file` and optional `category`; same tool + same
  category on a commit overwrites earlier results; multiple files need distinct categories or
  `runAutomationDetails.id` [sarif-up].
- Private/internal repos need GitHub Code Security or Advanced Security [sarif-up]. Fork-PR upload
  behaviour: not documented; with a read-only token it should be expected to fail [syntax].
- Limits: 10 MB gzipped; 20 runs/file; 25,000 results/run (top 5,000 kept by severity); 1,000 locations
  per result (100 kept) [sarif-spec].
- Fields: `ruleId` must be stable across analyses; `partialFingerprints.primaryLocationLineHash` is the
  only fingerprint used (computed by the action if missing); `level` note/warning/error;
  `security-severity` 0.1-10 for security rules; at least one location [sarif-spec].
- On PRs: a "Code scanning results" check; "new alerts on lines of code changed" appear as annotations
  in Conversation and Files changed; check fails on `error`/`critical`/`high` (configurable); write users
  can dismiss with a reason; fixed alerts close [sarif-pr].

### 1.6 Check runs and annotations (alternative)
Max 50 annotations per request (append via update); levels notice/warning/failure; `message` up to
64 KB; "To create a check run, you must use a GitHub App" [checks] (`GITHUB_TOKEN` with `checks: write`
can create one [syntax]). Workflow-command annotations are capped at 10 warnings + 10 errors per step [checks].
Use checks for a pass/fail gate and summary, not as the main comment channel.

## 2. Publishing and charging
- Marketplace: public repo; one `action.yml` at the root; unique `name`; 2FA; accept the Marketplace
  Developer Agreement; published immediately without review [mkt]. Verified creator badge = GitHub
  partner organization, by request to partnerships@github.com [mkt].
- Versioning: semver tags (`v1.0.1`) plus a moving major tag (`v1`); new major for breaking input changes;
  immutable releases are supported [manage]. Users should pin a full 40-char SHA ("the most stable
  option") [manage][secure].
- Charging: Marketplace paid plans are documented for **Apps** only, need a verified publisher and an
  organization-owned app [mkt-apps]. Paid plans for Actions: not documented. Options for the Action:
  (a) open-core: free Action, paid features unlocked by an offline-verifiable signed license key bound to
  `github.repository_owner` (no server, fits D0033); (b) charge through the later hosted App via Marketplace
  or direct billing. Note the action source must be public to list, so key checks are easy to strip;
  treat the Action as the funnel and the App as revenue.

## 3. Competitors

| | CodeRabbit | Greptile | Qodo (Merge) / PR-Agent | Copilot code review | Graphite Agent |
|---|---|---|---|---|---|
| Install | GitHub authorization, "coderabbitai" bot; R/W checks, code, PRs [cr-gh] | Connect GitHub/GitLab, enable repos [gr-docs] | Qodo: portal + Git app [qd-cr]; PR-Agent: GitHub Action recommended, CLI, webhooks [pra] | Built in; assign Copilot or auto via settings/rulesets [cp] | Graphite app (install page not read: not documented here) |
| Config | `.coderabbit.yaml`; V3 moves path instructions to `.coderabbit/` [cr-cfg] | `.greptile/` (`config.json`, `rules.md`, `files.json`), legacy `greptile.json`; cascades root to leaf [gr-cfg] | `.pr_agent.toml` repo/org/wiki levels [qd-conf] | `.github/copilot-instructions.md`, `.github/instructions/**/*.instructions.md`, `AGENTS.md`, skills [cp] | UI custom prompts; file-based rules pointing at docs; exclusions [gt] |
| Context | Reads AGENTS.md, CLAUDE.md, .cursorrules, copilot instructions, SKILL.md and more [cr-guide] | Graph of files, functions, calls, imports built at sign-up [gr-graph] | Full repo + cross-repo relations; Rule Miner from PR history [qd-cr] | Agentic context gathering on Actions runners; MCP [cp] | Linked docs as context; large files truncated [gt] |
| Requirements | Linked issue assessment (GitHub/GitLab/Jira/Linear/ADO): Addressed / Not / Unclear [cr-issue] | `files.json` can point at API specs [gr-cfg] | "Requirement gaps" vs linked ticket; Figma deviations [qd-cr]; compliance checklists [qd-comp] | none documented | none documented |
| Pricing | $24/$48/$72 per seat/mo annual (Essentials/Team/Advanced); 5-10 reviews/dev/hour; $0.25/file overage; free for public repos [cr-price] | Free 50 credits; Pro $1/credit (base review 1, Plus 3, Apex 10) [gr-price] | Pro Team $30/mo for 2,000 credits, avg ~$1.55/review; no free tier; OSS program [qd-price]; PR-Agent MIT, BYO key [pra] | AI credits: ~$0.25 Lite, ~$1.50 Balanced, ~$10 Max; uses Actions minutes [cp] | Starter $20, Team $40/user/mo annual; unlimited reviews on Team [gt-price] |

**Spec awareness:** none reads a versioned spec with AC IDs or checks AC-to-test traceability. Closest:
CodeRabbit and Qodo judge the PR against a linked **ticket** text [cr-issue][qd-cr]. That is fspec's gap (D0033).

**PR-Agent baseline:** MIT, community-owned after Qodo donated it; `/review` (with `/improve` merged
since v0.50.0), `/describe`, `/ask`; LiteLLM so any provider; PR compression for large PRs; Action skips
`synchronize` by default [pra]. Use it as the open-source quality baseline in evals.

### 3.1 Re-review, resolved threads, duplicates, noise
- **CodeRabbit:** reviews each push "looking at the commits added since the last review"; pauses after 5
  reviewed commits [cr-when]; may auto-resolve a thread with "Addressed in commit" [cr-ovw]; profiles
  quiet/chill/assertive; "Mention a repeated pattern once, at summary level" [cr-noise]. Duplicate
  handling: not documented.
- **Greptile:** `autoReview` open/push/rebase; strictness 1-3; comment types [gr-nit]; learns from
  thumbs/replies, suppresses a type after repeated downvotes [gr-mem]. Its own blog names "too many
  comments" as the problem [gr-blog]. Duplicates on re-review: not documented.
- **Qodo:** persistent comment updated per commit, new items marked "New"; incremental review by
  default; resolved findings shown in place, separately or hidden [qd-persist][qd-cr].
- **Copilot:** reviews once unless "Review new pushes" is on [cp]; "may repeat the same comments again,
  even if they have been dismissed" [cp-use]. Community thread: each push re-scans, 5 rounds, ~3 of ~24
  comments useful, no staff fix [cp-189767].
- **Graphite:** per-rule acceptance and up/down-vote metrics; exclusions [gt]. Re-review: not documented.
- **Evidence on noise:** 12 of 13 review agents had average signal below 60%; agent-only PRs merged
  45.2% vs 68.4% human-only [arxiv]. Practitioner reports call false positives the top complaint (vendor
  and blog sources, weak evidence) [noise-blog].

## 4. Recommendations for v1 (`fspec-review` Action)

### 4.1 Inputs and outputs
Inputs: `llm-provider`, `llm-model`, `api-key` (secret), `github-token` (default `github.token`),
`mode` (`analyze` | `publish` | `both`), `specs-path` (default `specs/`), `min-severity` (default
`major`), `max-comments` (default 10), `max-input-tokens`, `budget-usd`, `reproduce` (default 2),
`fail-on` (default `blocker`), `sarif` (bool), `state-ref` (default `refs/fspec-review/state`),
`license-key` (optional, paid features).
Outputs: `findings-count`, `blockers-count`, `sarif-file`, `acs-touched`, `acs-untested`, `cost-usd`,
`reused` (true when nothing ran), `review-url`.

### 4.2 fspec CLI calls (all `--json`, contracts per D0011)
- `fspec validate --json` (`fspec.validate/1`): spec format issues for specs the PR touches [local:cli-json].
- `fspec trace --json` (`fspec.trace/1`): per-AC test links for base and head; diff = ACs that lost or gained tests.
- `fspec findings add/waive` + SARIF writer (CLI-FINDINGS, Step 1.2): record, validate and serialise findings
  in the D0011 finding format; reuse its SARIF mapping (blocker/major=error, minor=warning, nit=note).
- `fspec stack detect --json` (CLI-STACK, Step 1.3): language/framework/versions for prompts and to choose
  test-file conventions. Both 1.2 and 1.3 are not built yet; D0033 already sequences them first.
- Needed new contract: `fspec map --json <files>` (or a library call) returning spec IDs per changed file.

### 4.3 Mapping changed files to specs and ACs
1. Each spec's front matter has `code:` and `tests:` globs (e.g. `specs/features/cli-findings/spec.md`).
   Changed file matches `code:` -> spec affected; matches `tests:` -> trace re-run for that spec.
2. Changed `spec.md` -> diff AC blocks by ID: added/changed/removed ACs; flag changed approved ACs (D0034).
3. Test files referencing AC IDs (trace) tie tests to ACs.
4. Unmatched source files -> "no spec covers this" (one summary line, not inline comments).
5. Per touched AC, the LLM gets only: AC text, related hunks, linked tests. Lenses: `ac-implemented`,
   `ac-tested`, `unrequested-change` (code no AC asked for), `spec-drift`, plus a small `correctness` lens.

### 4.4 Comment format
One review per run (`event: COMMENT`; never APPROVE in v1). Summary body: AC table
(`AC | touched | tested | verdict`), counts by severity, cost, "N earlier findings still open, M fixed".
Inline comment:
```
**[major] ac-tested · LOGIN-AC02 "Wrong password"**
The new branch in `login()` returns 401 but no test references LOGIN-AC02.
Evidence: src/auth.py:41-48; trace shows LOGIN-AC02 tests: [].
Reproduced: 2/2 passes · fingerprint `ac-tested/9f3c1a` · reply `/fspec waive <reason>` to accept.
```
Suggestion blocks only when the fix is local and mechanical. Hidden HTML marker `<!-- fspec:fp=... -->`
on every comment so later runs can find and update or resolve them.

### 4.5 Noise control
Default `min-severity: major`, cap `max-comments: 10` (rest in summary); only comment on lines in the diff
(`line`/`side`, never `position`) [comments]; spec lenses first, generic code lenses opt-in; require
evidence (file:line or trace result) or drop; two-pass reproduction (4.8); never re-raise (4.8); one
review per run, not N comments, to stay under 80/min [rate]; track acceptance rate per lens like Graphite [gt].

### 4.6 Token cost control
Deterministic first: validate/trace/mapping cost zero tokens and drive scope. Send only touched ACs plus
hunks; skip generated/lock/vendor files; per-PR `max-input-tokens` and `budget-usd` hard stops with a
"partial review" note; full reuse when code+spec hashes match (4.8); cheap model for pass 1 triage, strong
model only to confirm candidates; use provider prompt caching for the stable spec/system prefix
(provider pricing: check at build time). Report `cost-usd` every run. Reference points: Copilot ~$0.25-$10
per review [cp], Qodo ~$1.55 avg [qd-price], Greptile $1-$10 [gr-price].

### 4.7 Security model for fork PRs
- Default workflow: `on: pull_request`, `permissions: contents: read, pull-requests: write,
  security-events: write`. Same-repo PRs get full review.
- Fork PRs: job 1 (`pull_request`, read-only, no secrets) runs deterministic fspec checks and uploads
  diff + JSON as an artifact; job 2 (`workflow_run`, secrets) runs the LLM on that data and posts. Treat
  artifacts as untrusted data, never execute them [pwn][prt]. Do not require `pull_request_target`
  (blocked by default in public repos from 2026-12-02 [prt]).
- The tool never runs project code, install scripts or tests: it reads files as data. Prompt-injection:
  PR text and code are quoted data; the model has no tools that write; outputs pass schema validation
  (`fspec findings add`) before posting. Pass PR title/body via env, never `${{ }}` in `run` [secure].
- Publish a SHA-pinnable release, immutable releases, minimal deps [manage][secure].

### 4.8 Stable reviews (D0034, headline feature)
- **Fingerprint** = hash(lens, rule, path, normalized code snippet of the anchored hunk (whitespace and
  identifiers-neutral), AC ID). Line numbers excluded, so moves do not change it. Also emit SARIF
  `partialFingerprints` with our own key so code scanning matches alerts across commits [sarif-spec].
- **Persistent store**: JSON file of `{fingerprint, status: open|fixed|accepted|waived, by, reason, sha,
  date}` kept on an orphan ref (`refs/fspec-review/state`) written only by trusted (non-fork) runs, plus
  the hidden markers in PR comments as a fallback. Resolving a thread or `/fspec waive` sets `accepted`/
  `waived`; status survives across PRs for unchanged code. Accepted/waived/fixed fingerprints on
  unchanged code are never posted again (Copilot's documented repeat behaviour is the foil [cp-use][cp-189767]).
- **Incremental**: review `last_reviewed_sha..head` only (stored in the summary marker); full review on
  force-push or base change; old open findings on untouched code are carried, not re-asked.
- **Reuse**: key = hash(touched file contents, touched spec/AC hashes, tool version, model, prompt
  version); same key -> repost nothing, output `reused=true`, zero LLM calls.
- **Two-pass reproduction**: two independent passes (different seed/order or model); report only findings
  whose fingerprint or AC+location matches in both; single-pass hits go to a collapsed "unconfirmed" list
  or are dropped. Deterministic checks (trace says no test) skip this and always report.
- Measure churn per D0034: re-raised count (target 0), reopened threads, comments per push.

### 4.9 Evaluation
- Corpus: fspec fixtures (`evals/fixtures/`) plus seeded PRs: delete an AC's test, implement an AC wrongly,
  add unrequested behaviour, change an approved AC, plus clean PRs (must yield 0 comments).
- Metrics: precision (target >= 80% of comments accepted), recall on seeded defects, AC verdict accuracy
  vs human labels, comments/PR, cost/PR, latency, and stability: re-run same SHA -> identical output;
  push an unrelated commit -> zero new comments; move code -> same fingerprints.
- Baselines: PR-Agent with the same model and key [pra]; plain-prompt reviewer (D0030 A/B style).
- Online: track accepted/waived/ignored per lens from thread state and reactions; dogfood on fspec and the
  kothokai-backend pilot before Marketplace listing.

## Sources (read 2026-12-01)
[act-types]: https://docs.github.com/en/actions/sharing-automations/creating-actions/about-custom-actions
[meta]: https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax
[events]: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
[syntax]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[prt]: https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target
[pwn]: https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/
[secure]: https://docs.github.com/en/actions/reference/security/secure-use
[reviews]: https://docs.github.com/en/rest/pulls/reviews
[comments]: https://docs.github.com/en/rest/pulls/comments
[feedback]: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/incorporating-feedback-in-your-pull-request
[commenting]: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/commenting-on-a-pull-request
[rate]: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
[sarif-up]: https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/uploading-a-sarif-file-to-github
[sarif-spec]: https://docs.github.com/en/code-security/code-scanning/integrating-with-code-scanning/sarif-support-for-code-scanning
[sarif-pr]: https://docs.github.com/en/code-security/code-scanning/managing-code-scanning-alerts/triaging-code-scanning-alerts-in-pull-requests
[checks]: https://docs.github.com/en/rest/checks/runs
[mkt]: https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace
[manage]: https://docs.github.com/en/actions/how-tos/create-and-publish-actions/manage-custom-actions
[mkt-apps]: https://docs.github.com/en/apps/github-marketplace/selling-your-app-on-github-marketplace/pricing-plans-for-github-marketplace-apps
[cr-gh]: https://docs.coderabbit.ai/platforms/github-com.md
[cr-cfg]: https://docs.coderabbit.ai/getting-started/configure-coderabbit
[cr-guide]: https://docs.coderabbit.ai/knowledge-base/code-guidelines.md
[cr-issue]: https://docs.coderabbit.ai/issues/pr-validation.md
[cr-when]: https://docs.coderabbit.ai/pr-reviews/when-reviews-run.md
[cr-ovw]: https://docs.coderabbit.ai/guides/code-review-overview.md
[cr-noise]: https://docs.coderabbit.ai/configuration/guides/reduce-noise.md
[cr-price]: https://www.coderabbit.ai/pricing
[gr-docs]: https://www.greptile.com/docs
[gr-cfg]: https://www.greptile.com/docs/code-review/greptile-config.md
[gr-graph]: https://www.greptile.com/docs/how-greptile-works/graph-based-codebase-context.md
[gr-nit]: https://www.greptile.com/docs/code-review/controlling-nitpickiness.md
[gr-mem]: https://www.greptile.com/docs/how-greptile-works/memory-and-learning.md
[gr-blog]: https://greptile.com/blog/make-llms-shut-up
[gr-price]: https://www.greptile.com/pricing
[qd-cr]: https://docs.qodo.ai/code-review
[qd-persist]: https://docs.qodo.ai/code-review/persistent-review-comments.md
[qd-conf]: https://docs.qodo.ai/v1/configuration/what-can-you-configure
[qd-comp]: https://docs.qodo.ai/qodo-documentation/code-review/qodo-merge/features/custom-compliance
[qd-price]: https://www.qodo.ai/pricing/
[pra]: https://github.com/qodo-ai/pr-agent
[cp]: https://docs.github.com/en/copilot/concepts/agents/code-review
[cp-use]: https://docs.github.com/en/copilot/how-tos/use-copilot-agents/request-a-code-review/use-code-review
[cp-189767]: https://github.com/orgs/community/discussions/189767
[gt]: https://graphite.com/docs/ai-review-customization.md
[gt-price]: https://graphite.com/pricing
[arxiv]: https://arxiv.org/abs/2604.03196
[noise-blog]: https://dev.to/pyor/alert-fatigue-comes-for-code-review-16kj
[local:cli-json]: /Users/mamun/coding_agent/docs/cli-json.md
