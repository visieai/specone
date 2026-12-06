# v0.8.0 repository review findings (2026-12-06)

## Scope and method

Reviewed the `feat/v0.8` checkout at `8b53b85` (`release: v0.8.0`), including
the CLI, plugin, review Action, release/CI workflows, current progress notes,
and prior validation evidence. Follow-up work is on `feat/skill-ticket`. The
v0.7 security report is historical evidence, not a fresh security audit of
v0.8 changes.

## Findings

### F1 — Agent eval scenarios could fail because fixture lint state was stale

**Status: Fixture and check issues fixed in `feat/skill-ticket`; one live scenario was re-evaluated from its captured transcripts.**

The `done` and `review` scenario setup now removes the fixture's unavailable
lint and typecheck commands before preparing each scenario. Their target
behaviors do not exercise those checks. The `verify` scenarios keep their
working lint fixture because they explicitly test verification behavior.

**Evidence:** 18 scenario setup files changed under `evals/done/` and
`evals/review/`; all parse as TOML. `make check`, the elevated `make mass`,
and `make bench` passed. A five-run live sample of `done/03-knowledge-full-lane`
produced 1/5 under its old checks. Captured transcripts show two additional
stale-check problems: the command check missed valid `$S` CLI aliases, and a
transcript check required a common-knowledge proposal even though the fixture
has no common-knowledge candidate. The alias matcher now accepts `$S`, and the
unsupported transcript check is removed. Reapplying the corrected checks to the
captured outcomes gives 4/5; one run still failed to start the required curator
subagent. The five-run scenario was not repeated after these check corrections.

**Next action:** Re-run the corrected scenario at the next eval checkpoint and
triage the remaining curator-subagent miss if it recurs.

### F2 — v1.0 proof gates remain incomplete

**Status: Feature implemented; proof remains incomplete.**

The owner-selected ticket-reference feature has an approved spec and local
implementation on `feat/skill-ticket`; its focused tests pass. The feature is
still in `reviewing`: a security finding about copying raw markup into the PR
body needs an owner decision because changing it would alter the approved
exact-copy behavior. The broader v1.0 gate also includes platform CI, paid eval
pass rates, the mass feature A/B gate, and the review Action running on a real
PR. The review smoke job is conditional on the
`SPECONE_REVIEW_SMOKE` repository variable, and its workflow definition alone
does not show that it has run.

**Evidence:** [docs/PROGRESS.md](../PROGRESS.md#L18-L27) and
[docs/PROGRESS.md](../PROGRESS.md#L303-L308); [CI workflow](../../.github/workflows/ci.yml#L56-L76)
has the smoke job disabled unless the variable is enabled.

**Next action:** Resolve the open security finding, finish the feature review,
verification and done steps, then track each remaining gate with a dated
artifact or CI run. Keep unrun gates explicitly marked as unverified rather
than inferred from unit or fixture coverage.

### F3 — Current CI does not cover Windows, and macOS Action smoke is opt-in

**Priority: Low — platform confidence**

The main check matrix runs Python 3.11 and 3.15 on Ubuntu only. macOS appears
only in the optional review smoke matrix; Windows is absent. The roadmap's v1.0
criteria explicitly call for green CI on Linux, macOS, and Windows, so this is
an open gate rather than a v0.8 release defect.

**Evidence:** [CI workflow](../../.github/workflows/ci.yml#L12-L21) and
[docs/PROGRESS.md](../PROGRESS.md#L303-L306).

**Next action:** Add or schedule platform validation before claiming the v1.0
platform gate is met, including the Windows launcher/runtime behavior.

## Positive evidence and limits

- Version references inspected for the CLI, review package, plugin, Spec Kit
  extension, README, install docs, and changelog consistently identify v0.8.0.
- Local `make check` passed: lint and strict mypy passed; 1,384 CLI tests and
  981 review tests passed; branch coverage was 95% for each package.
- Local `make mass` passed: 18 fixtures, 321 fuzz cases, and the mass, agent,
  corpus and A/B tool test groups passed. The first sandboxed attempt stalled
  because a Node test fixture binds to loopback; the completed run was approved
  outside the sandbox.
- Local `make bench` passed its four command thresholds (validate, status,
  context, next). No GitHub CI run was queried.
- The local `feat/v0.8` branch reports its upstream as gone; the current feature
  branch has no upstream. No remote fetch, push, live Action run, or deployment
  check was performed.
- The v0.7 report found no open high or critical security findings, but it
  audited v0.6 code. No new exploitable security issue was confirmed in this
  static pass; this statement is not a v0.8 security sign-off.
- No production correctness defect was confirmed during this review. The
  remaining findings concern unfinished validation evidence and release gates.

## Suggested order

1. Resolve the ticket markup finding and complete the real-feature proof.
2. Run the v0.8 CI/release checks and record the actual result.
3. Complete the real-PR, platform, paid-eval, and mass-feature
   gates before making the v1.0 proof claim.
