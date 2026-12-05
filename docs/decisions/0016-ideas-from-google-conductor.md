# 0016: Ideas adopted from Google's Conductor

- Status: accepted; partly superseded by 0031 (item 2: plan and implement
  defer to the host's plan when one exists)
- Date: 2026-11-30
- Decided by: product owner (asked for inspiration from Google's spec-driven
  approach); selection proposed by the lead engineer

## Context
Google's Conductor (Gemini CLI extension, Dec 2025; now a cross-tool plugin)
is a spec-driven workflow: project context files (product, tech stack,
workflow), then per-feature "tracks" with `spec.md` and a `plan.md` task
checklist, an implement step that checks tasks off, revert by track, phase
or task using git history, and automated reviews of code against spec and
plan. Sources: developers.googleblog.com (Conductor posts),
github.com/gemini-cli-extensions/conductor.

## Decision
fspec adopts three ideas, in its own form:

1. **Product and workflow context.** `fspec init` also creates, per app,
   `product.md` (what the product is, who uses it, goals) and `workflow.md`
   (how this team works: branching, test and coverage expectations, commit
   rules). `stack.md` already covers the tech stack.
2. **A task checklist in the plan.** `design.md` gets a `## Tasks` section:
   phases with `- [ ]` tasks, each naming the ACs it serves. The implement
   step checks tasks off as it goes, so work resumes at task level, not
   only spec level. `fspec status` shows task progress.
3. **Revert by spec or task.** Commits made by fspec carry `Spec: <ID>` and
   `Task: <n>` trailers, so a later `fspec revert <id> [--task n]` can find
   and revert exactly that work (Phase 3; it never runs without approval).

fspec keeps what Conductor does not have: stable AC IDs with CLI-enforced
test traceability, a product-owner review of the spec, version, dependency
and conflict gates, a knowledge base that learns after each feature, and
metrics including token cost (D0014). We do not copy Conductor's file
names, commands or text.
