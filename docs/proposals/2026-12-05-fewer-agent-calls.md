# A faster specone: fewer and cheaper agent calls (for the next checkpoint)

**Status: accepted 2026-12-05.** Target: the next 0.x release, after an
A/B measurement.

## Problem

specone's proof costs too much. In the first valid A/B pilot
(`docs/research/ab-pilot-2026-12-05.md`, 6 tasks, 1 run per side, side A
truly plain):

| | A (plain) | B (specone) |
|---|---|---|
| Hidden tests passed | 85% | 89% |
| Tokens | 1.2 M | 39.1 M (about 33x) |
| Time | 3.8 min | 70 min (about 19x) |
| Fresh agents started | 0 | 72 (12 per run on average; up to 25) |

The steps are right (D0040): the spec says what, the plan says how, failing
tests prove each test checks something, review catches what tests miss,
verify proves it all passes. The cost is in the number of agent calls per
step and in what each one is given, not in the steps.

## Recommendation

Keep every step and every proof (approved ACs, red then green, review,
verify, the knowledge record). Cut agent calls, context and model cost
where they add nothing. In order, lowest risk first:

0. **Leaner specs.** One AC per behaviour: differences between delivery
   surfaces (such as web chat and WhatsApp) or variants go under that AC
   or into Constraints, and a stated default in
   Constraints is preferred over a new AC. The spec-reviewer suggests
   folding an edge case into an existing AC or Constraints before it
   suggests a new AC, and flags ACs that describe the same behaviour.
   Fewer ACs means fewer tests, task reviews and tokens in every later
   step. (Seen on 2026-12-05: CHANNEL-TYPING grew from 5 to 7 ACs from
   review findings and was folded back to 4 with the same behaviour.)

1. **Quick lane: combine the two review lenses, not review and verify.**
   Today the quick lane runs two fresh reviewers (spec compliance,
   security), their second-pass verify-mode reviewers, then the verify
   step. For a change of at most 2 ACs and 3 files (D0017), one fresh,
   read-only reviewer can check both lenses and return separate findings
   per lens. Keep verify in a separate context, with the CLI still running
   tests, lint and type checks. Preserve a second independent pass for
   blockers and majors (D0034 item 2). This tests whether combining the
   lenses saves cost without having one agent review and verify its own
   work.
2. **Skip the end review only when task reviews cover the whole diff.** With
   review next to the build (D0040 C.6), every task's commit is reviewed.
   When every code task has a task review, no blocker or major is open,
   and nothing changed after the last task review (the CLI can compare
   commits), the end review may record "covered by task reviews" only for
   a single code task. For multiple tasks, keep the whole-diff review when
   tasks changed overlapping files (the CLI checks this); otherwise the
   reviewer records the reason the task reviews cover the combined diff. The security lens
   must cover every changed line at least once.
3. **Knowledge without an agent when nothing is new.** When the branch
   changed only tests, or the implementation reused existing documented
   patterns without adding a helper or learning, the lead may record
   "nothing new" with a specific reason through `specone knowledge record
   --nothing-new`. File lists and `specone map` can identify candidates,
   but cannot establish by themselves that nothing was learned. Keep the
   curator for changes to production code unless the lead can cite the
   existing knowledge entry that covers the implementation.
4. **Smaller context per agent.** Each fresh agent gets only what its step
   needs: `specone context --task` already scopes a task; extend it so
   reviewers get the diff and the ACs it touches, not every knowledge file,
   and so the plan step gets the module notes of the files it plans for
   only. Keep required security and stack-dependency context for the
   security lens. Measure context tokens and findings before lowering the
   D0027 default; do not lower the budget until the scoped context is shown
   to retain relevant findings.
5. **A model per agent.** Use a faster, cheaper model for the simple jobs
   (spec review, knowledge, the verify spec sync) and the strong model for
   planning, tests and code. This is real work: `specone init` writes
   `[models] default` and `reviewer` today, but nothing reads them, and
   every agent file says `model: inherit`. Either wire `[models]` into the
   skills that start agents, or set `model:` per agent file; remove the
   unused setting if neither is done before 1.0.
6. **Parallel independent tasks (last).** Plan tasks that touch no common
   file run at the same time, each in its own fresh agent. Today tasks
   run one after another (Phase 1); review next to the build only overlaps
   one task's review with the next task's code. This is the largest change
   (the scope lock and per-task commits assume one task at a time), so it
   comes after the others are measured.

## v0.5.0 scope and order

Build items **0, 4, 5, then 1** for v0.5.0: leaner specs, smaller
role-specific context, per-agent models, then combined quick-lane review
lenses. Item 0 is already implemented. Keep verify separate from review,
and keep the second independent pass for blockers and majors.

Defer items **2, 3 and 6** (skipping end reviews, skipping the curator,
and parallel tasks) to a later checkpoint. They change review coverage,
knowledge capture and task coordination; they are not required to deliver
the v0.5 speed improvement.

## Measure before release (lean)

The security task's 0/3 in the pilot is already explained and fixed: the
security flow over-fixed other endpoints (fixed in v0.4.0, PR #14,
SKILL-SECURE-AC05). Measure the changes together first, cheaply:

- Run the current release and the changed version side by side on the
  same six A/B tasks, side B only, 1 run each (about 2 hours in all).
  Use v0.4.0 as the baseline and the v0.5.0 candidate as the changed
  version. Keep the Claude CLI, task prompts, scripted answers and run
  limits fixed; the candidate's per-agent model routing is part of the
  change being measured. Run each task as a baseline/candidate pair and
  alternate which version runs first across tasks.
- Treat this one-run comparison as a release screening gate, not a stable
  quality estimate. Record the exact version and model used for each run.
  The runner must report zero agent errors; an errored run has no score.
- Record per task: agent starts, tokens, time, hidden-test results,
  regressions, AC trace, red/green and reproduced review findings.
- If any task regresses or a gate fails, stop release and repeat that task
  three times on both versions to diagnose it. Investigate the security
  task first. Do not average away a security regression.

- Gate: hidden-test results not worse than the current release in the same
  batch, no new regression, every AC still traced with red then green.
- Gate: the security task must not repeat the pilot's 0/3 result.
- Goal: at least half the tokens and half the time of the pilot's side B,
  without reducing reproduced findings or AC trace coverage.

Before tagging v0.5.0, run `make skills` and confirm every generated
portable copy matches its source. Then pass `make check`, `make mass`,
`specone validate --require-tests` and the plugin/tool checks available in
CI. Synchronize every package version and the Unreleased changelog entry
per `CONTRIBUTING.md`; review the final diff and confirm the worktree
contains no unrelated changes.

## Expected impact and trade-offs

- Expected benefit: fewer ACs, review starts and repeated context, and a
  cheaper model for simple jobs, should reduce tokens and time. No savings
  estimate is confirmed yet.
- Trade-off: combined review lenses may reduce independent scrutiny, and
  skipped whole-diff reviews may miss interactions. Keep verification
  separate, preserve second-pass reproduction for blockers and majors, and
  retain whole-diff review where task boundaries do not cover integration
  risk.
- Leaner specs and context scoping have the lowest workflow risk; context
  scoping must keep the inputs each lens needs (security dependency
  context). Parallel tasks have the highest and come last.

## Affected (approved text that would change, with History lines)

- SKILL-SPEC and SKILL-SPEC-REVIEW: the drafting rule and the
  spec-reviewer's folding rule (item 0).
- Agent files and the skills that start agents: model per agent (item 5).
- SKILL-IMPLEMENT and CLI-CONTEXT: parallel independent tasks (item 6).
- SKILL-REVIEW: AC01 (combine review lenses; define when task reviews
  cover the end review; preserve independent verification).
- SKILL-DONE: AC02 knowledge step (document the lead's evidence and reason
  when recording "nothing new" without the curator).
- SKILL-BUILD / SKILL-IMPLEMENT: the order of steps in the quick lane.
- CLI-CONTEXT: smaller role-specific context (item 4); defer any default
  budget change until measured.
- D0040 items C.2 (a fresh agent per step) and C.6 (review next to the
  build) get an amendment for items 1 and 2.

## Not proposed

- Removing a step: failing tests first, review and verify are the proof.
- Merging the test-writer and implementer: keeping them apart is what
  stops the code writer from bending the tests.
- Reviewing a task before its code exists: a task's review needs its code
  first.
