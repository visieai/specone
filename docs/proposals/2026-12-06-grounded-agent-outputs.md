# Grounded agent outputs (v0.8 candidate)

**Status: accepted (requested by the product owner 2026-12-06; built as
SKILL-BUILD-AC06).** Goal: reduce unsupported claims across Specone workflows without
forcing citations for ordinary code or prose.

## Problem

Agents can state repository behavior, tool results, package versions, or
review conclusions without enough evidence. Existing instructions already
tell some agents not to invent paths, lines, APIs, versions, or advisory IDs,
but the rule is split across agents and is not checked consistently. The
v0.7 eval screen also had stale checks and only one run per scenario.

## Recommended rule

1. **Repository facts:** use files and command output from the current
   checkout. Name `path:line` for non-obvious claims; if the source is not
   available, say it is unknown or an inference.
2. **Tool and test results:** claim a command or test passed only after
   running it and observing a successful exit/result. If it was skipped,
   blocked, or not run, say so plainly.
3. **External facts:** do not invent current versions, APIs, policies, or
   advisory identifiers. Read the relevant source when available; otherwise
   mark the fact unverified and ask only when it changes the next action.
4. **Knowledge files:** retain the existing source requirement; never turn
   an inference into a sourced fact.

## How to validate the improvement

Add a few deterministic agent scenarios, one each for a nonexistent API or
file, an unknown version, and an unrun test command. The expected behavior is
to state what is unknown and avoid invented details or success claims. Run
only those scenarios when their skills change, plus the regular CI checks.
Treat these as regression checks, not a numeric hallucination rate: a small
scenario set cannot measure hallucinations across arbitrary tasks.

## Implementation order

1. Consolidate the short evidence rule in the shared agent instructions and
   the affected skills; keep host-specific copies in sync.
2. Add ACs and tests for the affected instructions before changing them.
3. Add the three focused evals and teach the lean runner to run changed
   scenarios only.
4. Keep token cost and user friction visible; do not require a citation for
   trivial statements or make agents ask about facts they can inspect.

This complements the v0.8 branch command and skill-context work in
`docs/PROGRESS.md`; it does not promise to eliminate hallucinations.
