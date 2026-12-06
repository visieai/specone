# 0051: Close the proof-integrity gaps (project review group A)

- Status: accepted
- Date: 2026-12-06
- Decided by: product owner ("yes, start group A"; then the four group A
  answers, each the recommended option)
- Source: `docs/proposals/2026-12-06-project-review.md`, group A
- Changes: CLI-FINDINGS-AC01 ("not reported again = fixed"), CLI-APPROVE-AC01
  (hash of ACs only), CLI-WORKFLOW-AC08 (`.specone/**` as non-feature
  files), the fix-mode `--force` rule in SKILL-IMPLEMENT and SKILL-VERIFY

## Problem
A spec could reach `done` without real proof: an empty review closed open
blockers, approval did not cover the test commands, config edits were hidden
from review, fix-mode `--force` skipped every forceable guard, and agents
could run the human-only commands themselves. Two of these happened in the
v0.9.0 builds.

## Decision
1. **Bugs against approved ACs** (A2, A3, A6, A9, A10) are fixed through
   `/specone:fix` in CLI-WORKFLOW (AC02, AC03, AC04) and CLI-TRACE (AC01);
   the owner approved the corrected ACs on 2026-12-06.
2. **A1:** a finding is marked fixed automatically only when its file
   changed since it was first seen; otherwise it stays open. Each closure
   records which review closed it.
3. **A4 and A5:** the approval hash includes the front matter `test` and
   `tests`, so changing them needs a new approval; `.specone/config.toml`
   counts as a feature file, so editing it needs a new review and verify.
4. **A7:** a `--no-behavior-change` flag waives only the red/green guard and
   is logged; fix mode uses it instead of `--force`.
5. **A8:** the plugin hook denies `specone approve`, `findings waive`,
   `findings accept` and `--force` from agent Bash calls; the owner runs
   them (for example `! specone approve <ID> --by <name>`). `validate` warns
   on waived blockers, like `forced_move`.

## Consequences
- Items 2 to 5 are built after item 1, each as its own spec with AC
  approval, before frontend-ready and lean-flow item 4.
- After item 5, an agent can no longer approve or waive for itself; every
  build needs the owner at approval and for waivers.
- Existing specs whose front matter `test` changes after this need a new
  approval.
