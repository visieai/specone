# A leaner, more standard build flow (from the SKILL-TICKET proof)

**Status: proposed 2026-12-06; waits for the owner (D0034).** Keeps the flow
idea -> spec -> approve ACs -> plan -> failing tests -> code -> review ->
verify -> done. Changes only the work between the steps. Complements
`2026-12-06-simpler-specone.md` (docs and concepts) and
`2026-12-06-self-build-friction.md` (CLI bugs).

## Headline: four visible steps, same proof

Other spec-driven tools show 3 to 4 steps (OpenSpec: proposal, apply,
archive; Kiro: requirements, design, tasks, implement). specone shows 9.
Its extra value is the proof (hash-locked ACs, recorded red/green, recorded
findings), and that needs recorded checkpoints, not visible steps.

```
1. Spec      idea -> spec + spec review              (agent)
2. Approve   owner approves the ACs                  (the one human gate)
3. Build     plan* -> failing tests -> code -> check (agent loop)
4. Ship      one review -> fixes -> PR text          (agent + CLI)
```

- Build absorbs plan (*only with 2+ code tasks) and verify: the loop ends
  with the app's `check` command (what CI runs) and
  `validate --require-tests`.
- Ship absorbs review, spec sync and done: one review of the final diff by
  two reviewers, spec compliance and security (security always stays its
  own reviewer: it found F3), fixes through red/green and a re-review of
  the fix diff only, then `specone pr` writes the PR text (item 6).
- The CLI states (`planned`, `reviewing`, `verifying`) and guards stay as
  internal checkpoints: no approved state-machine AC changes; skills and
  docs change.
- Estimate for SKILL-TICKET: about 6 agent runs instead of 16. The token
  saving is not measured yet (re-measure after the change).

## What the proof measured

SKILL-TICKET: 2 ACs, about 10 lines of skill text plus tests, full lane.

| Measure | Value | Source |
|---|---|---|
| Subagent tokens | 332,108 | `specs/features/skill-ticket/metrics.json` |
| Approval to done | 1 h 54 min | state history |
| Agent runs | 16 (spec review 1, plan 1, tests 2, code 2, reviews 9, sync 1) | this run |
| Reviews of the same change | 5 | task, end x2 lenses, fix re-review, HEAD re-review |
| Real defects found | spec review 6 (AC split, edge cases), review 2 (F1/F2), 1 accepted (F3) | metrics |
| Missed | lint E501; CI would have failed | `0538c3d` |

The spec review and the red/green proof found or prevented real problems.
Most of the cost came from repeated reviews and from text the done step wrote
by hand.

## Proposed changes, by step

1. **Lane (right-size).** The quick-lane file count leaves out generated
   copies (`make skills` output) and test files. SKILL-TICKET would then be
   1 source file and fit the quick lane (no plan). Note: today's quick lane
   uses one reviewer for both lenses (v0.5, D0047); F3 came from the
   dedicated security reviewer, so the A/B gate below should check whether
   the quick lane needs its own security reviewer again.
   Change: CLI-WORKFLOW lane check. Expected: fewer agents on small changes.
2. **Plan.** Skip `design.md` when the change has one code task. The quick
   lane already works this way. A "run a generator" step belongs inside a
   code task, never as a task of its own.
3. **Tests -> code: add refactor (standard TDD).** After green, an optional
   refactor pass, then the same green command again. Red, green, refactor
   is the standard cycle; today the flow stops at green.
4. **Review once, on the final diff.**
   - Run task reviews only with 3 or more code tasks (today: 2).
   - After fix mode, re-review only the fix diff (`base` = last review),
     still with both lenses.
   - "Review at HEAD" ignores commits that touch only `specs/<id>/` and
     `.specone/` (state, metrics, change note), so recording progress never
     forces a re-review.
   Change: CLI-FINDINGS-AC05, CLI-CONTEXT-AC06 / done guard.
5. **Verify = what CI runs.** Each app gets one `check` command (here:
   `make check`); verify runs it plus `validate --require-tests`. Local
   verify and CI can then never disagree. Change: SKILL-VERIFY, config.
6. **Done: the CLI writes the facts, the agent writes the words.** A new
   `specone pr <ID> --write` renders `pr.md` and the change-note skeleton
   from trace, runs, findings, waivers, metrics and the `ticket:` field.
   The agent fills only "What changed" and the decisions. Follows rule 7 of
   CLAUDE.md. Change: new CLI-PR spec; SKILL-DONE shrinks.
7. **Commits: squash on merge.** Keep the `test:`/`feat:` commits on the
   branch as the red/green proof, but merge the PR with squash so `main` gets
   one Conventional Commit per spec. The `chore(...): record ...` commits
   then never reach `main`. Change: docs and repo setting only.
8. **Measure every build the same way.** Record the orchestrating session's
   tokens too, and set budgets to check against: quick lane 60k, full lane
   150k for up to 3 ACs. A build over budget is reported, not blocked.
   Change: CLI-METRICS.

## Acceptance gate (decide by measurement, not by this estimate)

The evidence is one feature. Before the lean flow replaces the current one:
run the existing A/B tasks (hidden tests; `docs/research/ab-v05-2026-12-05.md`
method) on v0.8 and on the lean branch, both sides, 1 run each. Adopt only
if the hidden-test pass rate, regressions and real findings are no worse
and tokens and time go down. Otherwise keep v0.8's flow for the failing
part.

## Order (smallest risk first)

1. Items 5 and 7: config and docs; would have caught the lint miss.
2. Items 4 and 1: the largest token savings.
3. Item 6: new CLI command, its own spec.
4. Items 2, 3 and 8.

Then re-run one small real feature and compare it with this table.

## Not proposed

- Dropping the spec review or the red/green proof: they found the real
  defects here.
- Merging plan into spec, or approving the plan: approving the ACs is
  enough.
