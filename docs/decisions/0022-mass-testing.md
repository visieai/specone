# 0022: Test at scale: many fixtures, real public repos, repeated runs

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner ("do a mass test, widely")

## Decision
Besides unit tests, fspec is tested at scale in three ways:

1. **Fixture matrix (CI).** Synthetic projects covering each supported shape:
   Python with requirements only (pinned and unpinned), pyproject (PEP 621),
   Poetry, uv, Pipfile, Dockerfile-only runtime (kothokai-backend shape),
   FastAPI, Django, Flask; Node with npm, pnpm and yarn; a monorepo; broken
   and empty manifests. Every CLI command runs on every fixture.
2. **Real-world corpus (on demand, read-only).** `evals/corpus/` lists public
   repositories (target: 50+, mixed Python and Node). A script shallow-clones
   them into a temporary folder and runs `fspec stack detect`, `fspec init
   --dry-run` and `fspec validate` on each, recording crashes, wrong
   versions and timings. Spec files from public repos (for example the
   SpecMine corpus from arXiv 2608.25202) are used to fuzz the spec parser:
   it must never crash. Network clones need approval each time they run.
3. **Repeated agent evals.** Each plugin eval runs N times (default 5) and
   reports a pass rate; a skill is accepted at 80% or more.

Phase 1 exit adds: the fixture matrix passes, the corpus run has zero
crashes, and agent evals meet the pass-rate bar.
