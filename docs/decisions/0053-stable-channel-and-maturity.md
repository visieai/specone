# 0053: A stable channel and maturity levels before 1.0

- Status: accepted
- Date: 2026-12-07
- Decided by: product owner ("want to stable release not actually mean
  separate version"; then "do those as stable, can do with v0.10")
- Changes: `docs/contract.md` (adds maturity levels and release channels);
  extends D0048 (incremental releases) and D0052 (1.0 gates)

## Problem
Users want to know which build to trust and which parts will not change,
but 1.0 is still some gates away (D0052). The version number alone says only
"0.x, may change".

## Decision
1. **Release channels.** Besides tags and `dist` (the newest release), a
   `stable` branch points at the last release promoted as stable. It moves
   only when a release passes the stable gate and the owner promotes it,
   and it is always a `dist` build of a tagged release, never unreleased
   work. v0.10.0 is the first stable release.
2. **Stable gate:** CI green on the release, `make check` on a clean tree,
   no open blocker or major finding, and the owner's promotion.
3. **Maturity levels.** Each part is stable or beta (table in
   `docs/contract.md`). Stable parts keep the semver promise now: a breaking
   change needs a deprecation note in one minor release first. Beta parts
   may change in any minor release. The core (spec format, `state.json`,
   `metrics.json`, findings, CLI JSON, config keys, the user commands, the
   done refusal codes) is stable since v0.10.0; the review Action, other AI
   tools, the Spec Kit and Superpowers integration and lean-flow behaviour
   are beta.
4. Stricter proof guards (D0051) are not a break of a stable part; they are
   listed under **Changed** with the step to take.
5. 1.0 stays a separate milestone (D0052): the whole product stable.

## Consequences
- Promoting a release is one step: move `stable` to that release's `dist`
  commit (`git push origin <dist-sha>:refs/heads/stable`), done by the
  owner or on the owner's word.
- The `stable` branch should be protected like `dist` (G10).
- Docs name `#stable` / `@stable` next to `#dist` / `@dist`.
