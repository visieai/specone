# specone-review: project brief

- Version: 0.3 (Phase 0 done: ACs approved, open questions decided)
- Owner: akmamun
- Date: 2026-12-01
- Source decisions: D0011, D0015, D0030, D0031, D0033, D0034, D0038; the
  review record `docs/decisions/review/0001` to `0006`
- Research: `docs/research/review-product-research.md`
- 2026-12-02: moved into this repo as `review/` and made free (D0038);
  section 5 and the v2 line in section 8 changed to match.

## 1. The product

specone-review reviews a pull request against the project's specs. specone
specs hold acceptance criteria (ACs) with IDs, such as `LOGIN-AC02`. For
each pull request, specone-review answers four questions:

1. Which ACs does this change touch?
2. Is each touched AC implemented?
3. Is each touched AC tested (a test mentions its ID)?
4. What did the change do that no AC asked for?

It also reports when code and spec drift apart, and it can run a small,
optional correctness check.

## 2. Target users

- **Teams that already use specone** (or a tool specone can read, through
  `specone adopt`). They want the pull request gate to check the spec, not
  only the code.
- **Maintainers of open-source repos** who get fork pull requests and want
  a safe review that does not leak secrets.
- **Tech leads** who want fewer, better review comments that do not come
  back after they were answered.

## 3. The differentiator

- **Reviews against ACs.** CodeRabbit, Greptile, Qodo and Copilot review
  the code, and at most compare it with a linked ticket. None reads a
  versioned spec with AC IDs or checks AC-to-test links (research, section 3).
- **Stable, converging reviews (specone D0034).** Every finding has a stable
  fingerprint. A finding that was fixed, accepted or waived is never raised
  again for unchanged code. A new push is reviewed only for what changed.
  Unchanged code and spec reuse the last result with no LLM call. A finding
  is posted only when a second independent pass finds it too. Competitors
  document the opposite: Copilot "may repeat the same comments again, even
  if they have been dismissed".

## 4. v1 scope: a GitHub Action

- **Composite action, Python** (decision 0002): `actions/setup-python`,
  then `pip install` of specone-review from the action's own checkout and
  of a pinned specone, then one `specone-review` command. Works on Linux, macOS and Windows runners. No
  container image and no server for us to host.
- Runs in the user's own CI with their own LLM API key:
  Anthropic or any OpenAI-compatible endpoint, called over HTTPS with the
  standard library (decision 0006).
- Reads files as data only. It never runs project code, install scripts or
  tests.

### 4.1 Fork pull request security model (decision 0003)

- **Same-repo pull requests:** one `pull_request` job does everything.
- **Fork pull requests:** two jobs.
  1. `pull_request` job: no secrets, read-only token. It runs the
     checks that need no LLM, fails the job on those findings (the only
     gate for fork pull requests in v1), and uploads the diff and their
     JSON output as an artifact.
  2. `workflow_run` job: has the API key and a write token. It finds the
     pull request through the API, rebuilds the diff and the specone results
     itself (reading files as data, never running them), uses the artifact
     only as a hint and a tamper check, runs the LLM checks and posts the
     review (FORK-PUBLISH).
- **No `pull_request_target`.** GitHub blocks it by default in public repos
  from 2026-12-02, and checking out PR code under it is the classic
  "pwn request".

### 4.2 Permissions

Default token read-only; each job raises only what it needs:

| Job | Permissions |
|---|---|
| Same-repo `pull_request` | `contents: write`, `pull-requests: write`, `security-events: write` (`actions: read` on private repos) |
| Fork `pull_request` (analyze) | `contents: read`, `pull-requests: read` |
| `workflow_run` (publish) | `contents: write`, `pull-requests: write`, `security-events: write`, `actions: read` |

The analyze row gained `pull-requests: read` on 2026-12-01 (changed by
owner-accepted recommendation, `docs/PROGRESS.md` owner question 16): the
analyze job reads review threads, so a finding waived there does not fail a
fork pull request (FINDINGS-STORE-AC05). It still writes nothing.

`contents: write` is needed only to update the findings store ref
(`refs/specone-review/state`, decision 0004). GitHub cannot limit it to that
ref: the token can push to any branch. A team that does not want this
gives `contents: read`; the store then falls back to hidden comment
markers (FINDINGS-STORE-AC06).

### 4.3 Outputs

- **One review per run** with `event: COMMENT` (never `APPROVE` or
  `REQUEST_CHANGES` in v1). Inline comments sit on changed lines only. The
  body holds an AC table, counts by severity, cost, and "N earlier findings
  still open, M fixed".
- **SARIF upload** to GitHub code scanning (category `specone-review`), with
  our fingerprint in `partialFingerprints.primaryLocationLineHash`.
- **Job summary** (the run's check summary page) with the same AC table.
  The action fails the job when a counted finding at or above `fail-on` is
  open (ACTION-IO-AC05). On fork pull requests only the checks that need no
  LLM gate, in the analyze job; there are no check runs in v1.
- **Hidden markers** in every comment (`<!-- specone-review:... -->`) so the
  next run can find, update or resolve its own comments. Only markers in
  comments written by the action's own account are read.

### 4.4 Noise and cost control

- Deterministic first: mapping, validate and trace cost zero tokens and
  set the scope.
- The LLM sees only the touched ACs, their hunks and their linked tests.
- Defaults: `min-severity: major`, `max-comments: 10` (the rest go to the
  summary), two-pass reproduction on.
- Hard stops: `budget-usd` (checked before each call against its
  worst-case cost), `max-input-tokens`, `max-files` and `max-diff-lines`.
  On a stop, an LLM error or a GitHub rate limit the review is posted as
  partial, with a note (PARTIAL-RUNS).
- Every run reports `cost-usd`.

## 5. License and cost (D0038)

- **The Action is free**, under the same MIT license as the rest of this
  repo. The user pays their LLM provider directly.
- No paid tier is planned; the hosted GitHub App idea (review decision
  0005) is dropped until the owner raises it again.

## 6. Dependencies on specone public contracts

specone-review depends on specone; specone never depends on specone-review (D0011).
It calls the specone CLI with `--json` and reads only documented contracts:

| specone contract | Used for | specone status |
|---|---|---|
| `specone validate --json` (`specone.validate/1`) | spec format problems in specs the PR touches | Step 1.1 |
| `specone trace --json` (`specone.trace/1`) | AC-to-test links on base and head | Step 1.1 |
| Findings format + SARIF writer (CLI-FINDINGS) | finding fields, severity to SARIF level | Step 1.2 |
| `specone state get --json` (`specone.state/1`, CLI-STATE) and `<spec folder>/state.json` | whether an AC was approved on base (`approval.ac_hashes`) | Step 1.2 |
| `approval_stale` issue in `specone validate --json` (CLI-APPROVE) | an approved AC changed without re-approval | Step 1.2 |
| `specone stack detect --json` (CLI-STACK) | language, framework, test-file conventions for prompts | Step 1.3 |
| `specone map --json <files>` (proposed, `docs/proposals/2026-12-01-fspec-map.md` in specone) | changed files to spec IDs and ACs | not yet accepted |

If `specone map` is not accepted, specone-review reads spec front matter
(`code:` and `tests:` globs) itself through the spec-format contract.

## 7. Evaluation plan

- **Corpus:** specone's own fixtures plus seeded pull requests: an AC's test
  deleted, an AC implemented wrongly, unrequested behavior added, an
  approved AC changed, and clean pull requests that must get 0 comments.
- **Targets:** median over 3 runs of precision of posted comments at
  least 80% (a comment is correct when it matches a labelled finding);
  recall at least 60% per defect type; AC verdict accuracy against human
  labels reported.
- **Stability tests:** with reuse on, the same SHA twice makes 0 LLM calls
  and posts 0 new comments; an unrelated push (only files no spec covers)
  gives zero new comments; moved code keeps its fingerprints; a waived
  finding never comes back. With reuse off, the agreement rate of two fresh
  runs is at least 80%.
- **Baselines:** PR-Agent (MIT) with the same model and key, and a
  plain-prompt reviewer (specone D0030 style).
- **Dogfood** on specone itself and the kothokai-backend pilot before any
  Marketplace listing. Results are published, losses included.

## 8. Roadmap (summary)

- **Phase 0 (done 2026-12-01):** design: brief, decisions, v1 specs, owner approval.
- **v1: GitHub Action.** Built after specone Steps 1.2 and 1.3 land (D0033).
- No v2 is planned for now (D0038).

Details: `docs/ROADMAP.md`.
