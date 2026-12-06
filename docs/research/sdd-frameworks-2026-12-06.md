# Spec-driven frameworks compared (2026-12-06)

Checked against each framework's own docs on 2026-12-06 (README, docs site
or skill files). Each row says what those pages state; "not found" means the
pages read do not mention it, not that the feature is absent. Frameworks
change quickly: re-check before citing this in public docs.

## Summary

| | Spec Kit | Kiro | OpenSpec | Superpowers | BMAD (v7) |
|---|---|---|---|---|---|
| Flow | constitution, specify, (clarify), plan, (checklist), tasks, (analyze), implement, converge; "independent entry points, not mandatory phases" | requirements, design, tasks; design-first and bugfix variants; Quick Spec does all three in one pass | explore, propose, review, apply, archive; verify optional | brainstorm, worktree, plan, execute (per-task subagents or inline), finish branch | four activities (clarify, plan, build and verify, learn) that "are not a sequence"; fast lane and full depth |
| Human checkpoints | review each result (guidance); implement asks before going on with unchecked checklists | confirm requirements, then design is generated; Quick Spec has "no approval gates" | review step on the plan; nothing tool-enforced | design approval required before planning; plan review is a prompt; no check-ins during execution except 4 stop conditions | "Approve and continue" locks the intent (full route); a human marks done |
| Tests | optional, generated "when requested"; test-first only as a constitution example | property-based tests "optional by default"; test-first not found | not found (configurable per project) | mandatory TDD: "NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST" | unit tests with the feature; test-first optional (TEA module) |
| Code review | no code review step; converge checks code for gaps against the spec | not found | optional verify scorecard | mandatory after each task and on the whole branch (inline mode: once at the end) | built in: quick (one reviewer) or thorough (four lenses) |
| Recorded evidence | not found | not found | spec deltas archived; `validate` checks structure; archive warns on unfinished tasks | agent-written ledger; `task-done` refuses to record completion when tests fail; no stored record that a test failed first | review block appended to the plan; story stays `built` until a human marks it done |

## What only specone does (in the pages read)

- A hash lock on approved acceptance criteria.
- A stored record that each AC's test failed before the code (the red
  run). Superpowers requires a failing test first, but as an instruction,
  not a stored record.

Other kinds of evidence exist elsewhere: Superpowers' ledger and
`task-done` check, OpenSpec's archive and `validate`, BMAD's review records.

## Patterns relevant to D0050

- A fast path for small changes: BMAD fast lane (one-shot route, 100
  lines or fewer, no plan-approval gate), Kiro Quick Spec, Superpowers
  inline execution with one review at the end.
- Review depth chosen by size or risk: BMAD quick versus thorough review.
- Mandatory test-first is not common: only Superpowers requires it. specone
  treats red/green as its own convention for the proof (D0050).
- Human approval points differ: none (Kiro Quick Spec), design approval
  (Superpowers), plan lock (BMAD), AC approval (specone).

## Sources

- Spec Kit: https://github.com/github/spec-kit ;
  https://github.github.io/spec-kit/ ;
  https://github.com/github/spec-kit/blob/main/spec-driven.md ;
  https://github.github.io/spec-kit/reference/agentic-sdd.html
- Kiro: https://kiro.dev/docs/specs/ ; https://kiro.dev/docs/specs/feature-specs/ ;
  https://kiro.dev/docs/specs/feature-specs/requirements-first/ ;
  https://kiro.dev/docs/specs/bugfix-specs/ ; https://kiro.dev/docs/specs/quick-spec/ ;
  https://kiro.dev/docs/specs/best-practices/ ; https://kiro.dev/docs/specs/correctness/
- OpenSpec: https://github.com/Fission-AI/OpenSpec ;
  https://openspec.dev/docs/quickstart ; https://openspec.dev/docs/cli ;
  https://openspec.dev/docs/customize ; https://openspec.dev/docs/profiles ;
  https://openspec.dev/docs/skills
- Superpowers: https://github.com/obra/superpowers and its
  `skills/{brainstorming,writing-plans,subagent-driven-development,executing-plans,test-driven-development,requesting-code-review}/SKILL.md`
- BMAD: https://github.com/bmad-code-org/BMAD-METHOD ;
  https://docs.bmad-method.org/ ; https://docs.bmad-method.org/start/how-bmad-works/ ;
  https://docs.bmad-method.org/agents/agents/ ;
  https://docs.bmad-method.org/build/build-a-change/ ;
  https://docs.bmad-method.org/build/review-a-change/ ;
  https://docs.bmad-method.org/build/test-completed-work/

## Not read (gaps)

- Spec Kit: quickstart and SDD how-to pages.
- Kiro: design-first, plan mode and analyze-requirements pages.
- OpenSpec: the CLI page's tail was summarized, not quoted (including
  whether archive refuses a failing change); the 2.0 upgrade page.
- Superpowers: the `task-done` script itself (behavior taken from skill
  text), finishing-a-development-branch, using-git-worktrees.
- BMAD: organization sign-offs, learn and adjust, finish an epic; the
  v6.12 docs.
