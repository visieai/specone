# 0052: Release 1.0 gates, as updated after v0.9.0

- Status: superseded by D0055 (2026-12-07: no 1.0 plan)
- Date: 2026-12-06
- Decided by: product owner ("want to plan stable release 1.0", then four
  answers, each the recommended option)
- Source: `docs/proposals/2026-12-06-release-plan.md`
- Changes: `docs/proposals/2026-12-05-path-to-1.0.md` section 2 (gates):
  the real-feature project, the eval bar, platforms; D0041 (Windows waived)
  ends for 1.0

## Problem
The path-to-1.0 gates (D0048) were set before the project review. The
planned real feature was dropped, the "full suite once" eval bar (about 700
runs) never fit the usage limits, Windows was waived for 0.x, and the README
lists AI tools that were never tested end to end.

## Decision
1. **Real feature (G2):** a small real feature built with specone on the
   website pilot, after the owner's Vitest commit.
2. **Platforms (G3):** CI adds macOS and Windows jobs running the CLI test
   suite; the D0041 Windows waiver ends for 1.0.
3. **Paid evals (G4):** a named release set of about 20 scenarios, 2 runs
   each, recorded in the release notes; "the full suite once" is dropped.
4. **Other AI tools (G9):** 1.0 promises Claude Code; other tools are
   listed as "compatible, unverified" until each has an end-to-end check.
5. G1 (proof integrity, D0051) also covers B1: verify gets a secret-safe
   diff through the CLI.

## Consequences
- Windows fixes may take a few rounds before 1.0.
- The release set costs about 40 paid runs per release candidate.
- The README's tool list and 1.0 section change to match.
