# Coding agents follow `conventions.md` (for the next checkpoint)

**Status: accepted 2026-12-05** at the checkpoint (owner: "Approve, build
for v0.3.0"). Target: v0.3.0, bundled with the D0046 rename.

## Problem

A team writes its coding rules in `.specone/knowledge/common/conventions.md`
(or an app's knowledge files): for example "booleans start with `is_`" or
"no abbreviations except id, url, db". This is the standard place, like
Kiro's `structure.md`, Spec Kit's constitution and Agent OS's standards.

But the agents that write and review code are not told to follow it:

- `plugin/agents/test-writer.md` and `plugin/agents/implementer.md` say
  only "Follow the patterns the project already uses and the plan in
  `design.md`". `specone context` lists `conventions.md` among the
  knowledge paths, but nothing says to read it.
- `plugin/agents/reviewer-spec-compliance.md` checks `patterns` ("same
  problem, same solution") but says "Do not report style", so a broken
  written rule is never flagged.

So a team's own rule is followed only when an agent happens to open the
file. Behavior (frozen ACs and red/green tests) and patterns
(`patterns.md` plus review) are enforced; written conventions are not.

## Evidence

- The three agent files above (current `main`).
- SKILL-REVIEW-AC01 gives the spec-compliance reviewer the `patterns`
  only; no AC names `conventions.md`.
- The A/B pilot (`docs/research/ab-pilot-2026-12-05.md`, when it
  finishes) shows how often runs drift on the same feature.

## Recommendation

1. **Test-writer and implementer** (SKILL-IMPLEMENT, new line in AC04 or a
   new AC08): each reads the `conventions.md` files in the `knowledge`
   paths from `specone context` before writing, and follows them. Where the
   file a task edits already does it another way, the file's own style wins
   (the starter rule "Follow the existing style of the file you edit" stays).
2. **Spec-compliance reviewer** (SKILL-REVIEW, new line in AC01 or AC03):
   it gets the `conventions.md` paths too, and code that breaks a rule
   written there is a `minor` finding that quotes the rule and names the
   `file:line`. General style that no written rule covers is still not
   reported (linters and the verify step cover it).
3. **No new CLI command, file or config.** `specone context` already
   returns the paths; only the three agent prompts, both skill copies
   (plugin and portable `references/`) and their tests change.
4. Tests first, each naming its AC; a CHANGELOG line under Unreleased.

Suggested new AC text (owner to approve):

- SKILL-IMPLEMENT-AC08: **Given** a project whose knowledge has a
  `conventions.md` with a rule, **When** the test-writer or implementer
  writes code for a task, **Then** its prompt tells it to read every
  `conventions.md` in the `knowledge` paths of `specone context` and follow
  the rules, with the edited file's own style winning where they differ.
- SKILL-REVIEW-AC06: **Given** a change that breaks a rule written in a
  `conventions.md` of the spec's knowledge, **When** the spec-compliance
  review runs, **Then** it records a `minor` finding that quotes the rule
  and names the `file:line`; style no written rule covers is not reported.

## Not proposed

- Making runs produce identical code: no spec tool does this, and two
  correct versions that pass the same tests and follow the same rules are
  equally good.
- A new conventions file or format: `conventions.md` stays as it is.
