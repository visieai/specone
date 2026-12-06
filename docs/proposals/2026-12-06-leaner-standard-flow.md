# A leaner build flow with the same proof (from the SKILL-TICKET proof)

**Status: accepted 2026-12-06 (D0050), revised the same day after review;
built item by item, each through its own approved spec.** Keeps idea -> spec -> approve ACs -> plan -> failing
tests -> code -> review -> verify -> done as recorded checkpoints and
changes the work between them. Complements `2026-12-06-simpler-specone.md`
(docs and concepts) and `2026-12-06-self-build-friction.md` (CLI bugs).

## Headline: four visible steps, same proof

There is no single standard step count. Tools differ: Spec Kit uses
specify -> plan -> tasks -> implement (tests optional unless asked), Kiro
separates requirements, design and tasks, and OpenSpec uses proposal ->
apply -> archive. specone's own value is the proof (hash-locked ACs,
recorded red/green, recorded findings). That needs recorded checkpoints,
not nine visible steps. The four steps below are a presentation layer.

```
1. Spec      idea -> spec + spec review              (agent)
2. Approve   owner approves the ACs                  (the one human gate)
3. Build     plan* -> failing tests -> code -> check (agent loop)
4. Ship      review -> fixes -> final check -> PR    (agent + CLI)
```

- Build: plan only with 2+ code tasks (*); ends with the app's `check`
  command and `validate --require-tests`.
- Ship: review of the final diff (policy in item 4); every fix gets a
  focused failing test, red, green; then the **full `check` and
  `validate --require-tests` run again on the final code** before done.
  `specone pr` writes the PR text (item 6).
- The CLI states (`planned`, `reviewing`, `verifying`) and guards stay as
  internal checkpoints: no approved state-machine AC changes; skills and
  docs change.
- Estimate for SKILL-TICKET: about 6 agent runs instead of 16. Not
  measured; see the acceptance gate.

## What the proof measured

SKILL-TICKET: 2 ACs, about 10 lines of skill text plus tests, full lane.
One feature: a baseline, not a benchmark.

| Measure | Value | Source |
|---|---|---|
| Subagent tokens | 332,108 | `specs/features/skill-ticket/metrics.json` |
| Approval to done | 1 h 54 min | state history |
| Agent runs | 16 (spec review 1, plan 1, tests 2, code 2, reviews 9, sync 1) | this run |
| Reviews of the same change | 5 | task, end x2 lenses, fix re-review, HEAD re-review |
| Real defects found | spec review 6 (AC split, edge cases), review 2 (F1/F2), 1 accepted (F3) | metrics |
| Missed | lint E501; CI would have failed | `0538c3d` |

The spec review, the red/green proof and the first review of each lens
found the real problems; the repeat reviews of unchanged code found none.
Most of the cost came from repeated reviews and from text the done step
wrote by hand.

## Proposed changes, by step

1. **Lane (right-size).** The quick-lane file count leaves out generated
   copies (`make skills` output) and test files. SKILL-TICKET would then be
   1 source file and fit the quick lane (no plan). The lane decides the
   plan, never the review coverage (item 4). Change: CLI-WORKFLOW lane
   check.
2. **Plan.** Skip `design.md` when the change has one code task (the quick
   lane already does). A "run a generator" step belongs inside a code task,
   never as a task of its own.
3. **Tests -> code (project convention).** Red/green wherever a useful
   failing test can be written (behavior, not wording-only or config
   changes, which say why they have none); after green, an optional
   refactor pass with the same tests kept green. This is specone's
   convention for its proof, not a rule of spec-driven development.
4. **Review by risk and change type, not by task count.**
   - Every change: a spec-compliance review of the final diff.
   - A security review whenever the change touches input handling, auth,
     secrets, file, network or shell use, generated output that others
     read (such as a PR body), dependencies, or agent instructions; and on
     every full-lane change. Security stays its own reviewer (it found F3).
     The quick lane's combined reviewer (v0.5, D0047) is kept only for
     changes outside that list, and the acceptance gate checks it.
   - Task reviews next to the build only for large changes (3+ code tasks,
     or more than about 400 changed lines).
   - After a fix: re-review the fix diff (`base` = last review) with the
     lenses that applied to the change.
   - "Review at HEAD" ignores commits that touch only `state.json`,
     `metrics.json`, `changes/`, `pr.md` and `.specone/`. Any change to
     `spec.md` or `design.md`, or a new approval, always needs a fresh
     spec-compliance review.
   Change: CLI-FINDINGS-AC05, CLI-CONTEXT-AC06 / done guard, SKILL-REVIEW.
5. **Verify runs the project's required check.** Each app names one
   `check` command, the same one CI runs (here: `make check`); verify runs
   it plus `validate --require-tests`, also after the last fix (headline).
   A shared command makes local verify and CI consistent, not identical:
   CI can still differ by platform matrix, environment, secrets and
   integration services, so CI stays the final gate. Change:
   SKILL-VERIFY, config.
6. **Done: the CLI writes the facts, the agent writes the words.** A new
   `specone pr <ID> --write` renders `pr.md` and the change-note skeleton
   from trace, runs, findings, waivers, metrics and the `ticket:` field.
   The agent fills only "What changed" and the decisions. Follows rule 7 of
   CLAUDE.md. Change: new CLI-PR spec; SKILL-DONE shrinks.
7. **Commits: squash on merge.** Keep the `test:`/`feat:` commits on the
   branch as the red/green proof; merge with squash so `main` gets one
   Conventional Commit per spec. Change: docs and repo setting only.
8. **Measure every build the same way.** Record the orchestrating session's
   tokens too. Collect baselines from several comparable builds (at least 5
   per lane) before naming expected budgets; until then report tokens and
   time per build, with no budget.
   Change: CLI-METRICS.

## Acceptance gate (fixed before any result is seen)

The evidence is one feature, and agent runs vary, so one run per side
cannot decide. Before the lean flow replaces the current one:

- **Tasks:** the existing A/B tasks with hidden tests
  (`docs/research/ab-v05-2026-12-05.md` method), including the security
  task with its setup fixed.
- **Sample:** each task on v0.8 and on the lean branch, 3 runs per side
  (12 runs total across 2 tasks and 2 versions). Report every run and the
  range, not just the mean.
- **Adopt a change only if:** the lean side's median hidden-test pass rate
  per task is not lower than v0.8's, no task's lean runs are all worse than
  v0.8's worst run, regressions stay 0, the security task's finding is
  caught at least as often, and median tokens and time go down.
- **Otherwise:** keep v0.8's flow for the part that failed and re-measure.
- **Decided by the owner (2026-12-06):** 3 runs per side per task, matched
  by task and conditions (same model, scripted answers, fixtures). Record
  all 12 outcomes and the range. This is a paid screening gate, not a
  statistical claim: with mixed or noisy results, do not adopt; keep v0.8
  and decide whether more runs are worth the cost. A pass is never
  described as proof that the lean flow is generally equivalent (the v0.5
  A/B also treated its runs as screening).

Cost: 3 runs per side is more than the project's usual lean evals (about 5
scenarios, 1 run). There is no universal standard for repeated agent-eval
runs; 3 is the chosen bounded sample for this gate.

## Order (smallest risk first)

1. Items 5 and 7: config and docs; would have caught the lint miss.
2. Item 4 (review policy), then item 1.
3. Item 6: new CLI command, its own spec.
4. Items 2, 3 and 8.
5. The acceptance gate before item 4's reductions become the default.

## Not proposed

- Dropping the spec review, the red/green proof or the security reviewer:
  they found the real defects here.
- Merging plan into spec, or approving the plan: approving the ACs is
  enough.
- Token budgets from this one feature.
