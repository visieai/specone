# 0021: Principles: spec-anchored, simple, grounded in the real code

- Status: accepted; amended 2026-12-01 (see Amendment); partly superseded
  by 0031 (item 3: "otherwise split"; spec splitting is dropped) and 0030
  (item 5: the comparison with plain prompting is the A/B benchmark)
- Date: 2026-11-30
- Decided by: product owner (goals); grounded in published work, selected by
  the lead engineer

## Context
The product owner's goal: spec-driven development that beats random
prompting by producing quality, low-bug code with good architecture,
without overwhelming users and without overengineering, using real
knowledge taken from the project's own code and files.

Published work consulted (2026-11-30):
- Böckeler, "Understanding Spec-Driven Development: Kiro, spec-kit, and
  Tessl" (martinfowler.com) and the Thoughtworks Technology Radar: three
  levels of SDD (spec-first, spec-anchored, spec-as-source); the main risk
  is heavy markdown for small changes.
- "Spec-Driven Development as Prescribed and as Practiced" (arXiv
  2608.25202): interviews with 21 practitioners and 266 repositories; specs
  decay and drift from the code.
- "Spec Kit Agents: Context-Grounded Agentic Workflows" (arXiv 2604.05278):
  grounding agents in repository context improved quality while keeping
  tests compatible.
- "Spec-Driven Development: From Code to Contract" (arXiv 2602.00180):
  practitioner guide to the three levels.
(Preprint details to be re-checked before citing them in public docs.)

## Decision
1. **Spec-anchored.** Specs live next to the code and are kept true: verify
   checks spec sync, `last_reviewed` is updated, and drift detection follows
   (Phase 2 warning when a spec's `code` paths changed after
   `last_reviewed`). fspec does not aim for spec-as-source.
2. **Simplest design that satisfies the ACs.** Plans follow the project's
   existing patterns. Every new file, abstraction, layer or option names the
   AC that needs it. The spec-compliance reviewer reports code that no AC
   needs. (SKILL-PLAN, SKILL-REVIEW.)
3. **Not overwhelming.** Short specs (at most 7 ACs, otherwise split), the
   quick lane for small changes (D0017), few commands (D0006), questions
   only when needed.
4. **Grounded knowledge.** Knowledge is drafted from the project's real
   files and every entry cites its source path. Anything not found in the
   files is asked or left as a TODO, never invented. Agents load only the
   files related to the spec (its `code` paths, tests and the relevant
   knowledge files). (SKILL-INIT, SKILL-SPEC.)
5. **Measure it.** Metrics (rework loops, findings, coverage, tokens) show
   whether fspec beats prompting; the pilot and mass tests (D0022) compare
   them.

## Amendment (2026-12-01, product owner, cleanup proposal item 13)

Item 3: "at most 7 ACs, otherwise split" now reads "at most 7 ACs,
otherwise split by hand into separate specs". fspec only warns; it never
splits a spec itself (D0031 item 3).
