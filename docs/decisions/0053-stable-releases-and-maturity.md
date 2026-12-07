# 0053: Stable releases and maturity levels before 1.0

- Status: accepted (item 3 changed by D0054)
- Date: 2026-12-07
- Decided by: product owner ("want to stable release not actually mean
  separate version"; then "do those as stable, can do with v0.10")
- Changes: `docs/contract.md` (adds maturity levels and which version to install);
  extends D0048 (incremental releases) and D0052 (1.0 gates)

## Problem
Users want to know which build to trust and which parts will not change,
but 1.0 is still some gates away (D0052). The version number alone says only
"0.x, may change".

## Decision
1. **No extra channel (owner: "make simple").** Installs use a tag (one
   release) or `dist` (the newest release). There is no `stable` branch.
2. **"Stable" is a label:** a release is stable when CI is green on it,
   `make check` passed on a clean tree and no blocker or major finding is
   open. The docs name the latest stable release (now v0.10.0).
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
- Each release updates one line: the latest stable release in the
  README and `docs/contract.md`.
- A `stable` branch was created briefly on 2026-12-07 and removed the same
  day for simplicity.
