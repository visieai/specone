# 0030: Prove it: A/B benchmark of fspec versus plain prompting

- Status: accepted; partly superseded by 0040 (about 180 A/B runs, owner plan 2026-12-02, G.3)
- Date: 2026-12-01
- Decided by: product owner ("mass test that spec-driven development
  actually works and gives better results; fix the issues found")

## Decision
1. `evals/ab/` holds two small benchmark apps using only the standard
   library (no installs): a Python JSON API (`http.server`, unittest) and a
   Node app (built-in `http`, `node --test`), each with about 5 feature
   tasks. Every task has **hidden acceptance tests** that neither side sees.
2. Side A gets the plain task prompt. Side B runs `/fspec:spec` then
   `/fspec:build` with scripted answers. Same model, same budget. Each task
   runs 5 times per side.
3. Measured per run: hidden-test pass rate, regressions in the apps'
   existing tests, files changed outside the task's scope, rework loops,
   questions asked, tokens and wall time.
4. Phase 1 exit (with D0022): fspec's hidden-test pass rate is higher than
   the baseline, with no more regressions and no more out-of-scope changes.
   Every gap found becomes a spec fix (`/fspec:fix` once available) and the
   benchmark is re-run.
5. Results are published in `docs/research/ab-results.md`, including the
   runs where fspec loses.
