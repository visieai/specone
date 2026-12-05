# 0024: Specs anyone can read, and a brainstorm mode

- Status: accepted
- Date: 2026-11-30
- Decided by: product owner

## Decision
1. **Readable by every developer, junior to senior.** Specs use plain words
   and short sentences (aim for under 25 words). The Purpose explains the
   feature to someone new to the project. Domain terms are explained in an
   optional `## Glossary` section. ACs describe behavior a user or caller can
   observe, not implementation details. The product-owner review checks
   readability as well as testability.
2. **Brainstorm mode.** When the user is still exploring (`/fspec:spec` with
   a rough idea, or the user says they want to brainstorm), fspec first
   offers 2 or 3 options with their trade-offs and a recommendation, the
   user picks or mixes, and fspec then writes the spec from the chosen
   option, records the options it rejected under Constraints and non-goals,
   and suggests the next step (D0023).
3. fspec's own specs follow the same rules.
