# 0023: Guided next steps, a context-aware help, and speed by batching

- Status: accepted; Amendment partly superseded by 0032 (`kb` and `reverse`
  are outside the six use cases); partly superseded by 0040 (the command list of owner plan 2026-12-02, B)
- Date: 2026-11-30
- Decided by: product owner

## Context
The product owner wants users to only write the spec idea and then be
guided ("implement next?"), a help command that does not overwhelm with
every command, and the whole thing to be as fast as possible.

## Decision
1. **Every user command ends with one suggested next step** (and offers to
   run it), for example "Spec PWRESET is approved. Build it now?" The
   suggestion is computed by the CLI (`fspec next`), not guessed by the
   model.
2. **`/fspec:help`** is context-aware: it reads the project's state and says
   what to do now, showing only the main commands (`spec`, `build`, `fix`,
   `secure`, `status`) plus `init` when fspec is not set up. Advanced
   commands (`validate`, `kb`, `reverse`) appear only with `/fspec:help all`.
   Internal steps (plan, implement, review, verify, done) are never listed;
   they run inside `/fspec:build`.
3. **Speed:**
   - **One call for context:** `fspec context <id> --json` returns the parsed
     spec, state, trace, app config, the list of relevant knowledge files
     and the next allowed actions in one call, so a skill does not make
     many separate calls.
   - **Batched questions:** independent questions are asked together (up to
     4 at once, each with a suggested answer); questions that depend on an
     earlier answer are asked after it. This replaces "one question at a
     time" from the kickoff prompt.
   - **Parallel work:** independent agents run in parallel (validation with
     product-owner review preparation, review lenses, knowledge drafting
     per file).
   - **Fast CLI:** typical commands finish in under 300 ms on a project with
     200 specs.

## Amendment (2026-11-30, spec review)

In Phase 1, `/fspec:help all` adds `init` and `validate` (the advanced
commands that exist in Phase 1). `kb` and `reverse` are listed once they
exist (Phase 2 and 3).
