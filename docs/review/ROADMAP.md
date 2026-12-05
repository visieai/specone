# specone-review roadmap

> **Record (2026-12-02).** Moved with the review Action (D0038). Next steps
> are tracked in [`docs/ROADMAP.md`](../ROADMAP.md) and
> [`docs/PROGRESS.md`](../PROGRESS.md).

Phases run in order. Each step ends with tests that mention AC IDs and an
update to `docs/PROGRESS.md`. Product build starts only after specone Steps
1.2 and 1.3 land and are verified (specone D0033).

## Phase 0: Design (done 2026-12-01)

| Step | Content |
|---|---|
| 0.1 | Repo skeleton, brief, decisions 0001 to 0005, research copy |
| 0.2 | v1 specs (11 specs, 66 ACs after review fixes), validated with `specone validate` |
| 0.3 | Owner review: open questions decided (decision 0006), decisions 0002 and 0003 accepted, ACs approved; dev setup, package skeleton, `docs/ARCHITECTURE.md`, R1 designs |

**Exit:** met for the ACs. Still open in specone: the `map` proposal (the
front-matter fallback is decided, so it does not block Phase 1).

## Phase 1: v1 GitHub Action

Built in four releases. Each release's specs get a `design.md` (every AC
in Tasks) before their build starts; ARCHITECTURE.md is updated first when
an interface changes.

| Release | Specs | Content |
|---|---|---|
| R1 | ACTION-IO, FINDINGS-STORE, REVIEW-MAP | `action.yml`, inputs, outputs, `fail-on` gate, no-spec and degraded runs; fingerprints, store on the state ref, statuses, trusted markers, concurrent writes; mapping through specone `map`/`validate`/`trace` (no AI), data trees from git objects; `FakeGitHub` |
| R2 | REVIEW-CHECKS, REVIEW-INCREMENTAL, COST-NOISE, PARTIAL-RUNS | The four spec lenses and optional correctness (LLM client, stub for tests); incremental review and reuse key; severity filter, comment limit, two-pass reproduction, budget and token stops, cost; LLM errors, GitHub rate limits, size caps |
| R3 | REVIEW-PUBLISH, FORK-SECURITY, FORK-PUBLISH | One batched review, escaping, summary update, fixed-thread replies, SARIF, job summary; refusal of `pull_request_target`, analyze artifact, fork gate, example workflows; trusted publish job that rebuilds the data |
| R4 | EVAL-SUITE | Seeded corpus (30 pull requests), metrics and gate, stability tests, PR-Agent and plain-prompt baselines, published results |
| Dogfood | (all) | Dogfood on specone and the kothokai-backend pilot; fix what they find |

**Exit:** eval gate met (median of 3 runs: precision at least 80%, recall
at least 60% per defect type, 0 comments on clean PRs; 0 re-raised
findings; agreement of fresh runs at least 80%); dogfooding done; owner decides the public
release (license: MIT, D0038).

## Phase 2: dropped

The hosted GitHub App is dropped until the owner raises it again (D0038:
the review Action is free and lives in the specone repo).
