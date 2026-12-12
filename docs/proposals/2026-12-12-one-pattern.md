# One solid pattern per problem, in every app

**Status: accepted 2026-12-12; items 1 to 3 go into v0.21.0 (specs D and E).** First proposed the same day (owner: "if the LLM solves the same feature
different ways, use one solid pattern"). Decide at the next checkpoint
(D0034). Changes no accepted decision or approved AC until accepted.

## What already exists

- The architect must reuse a `patterns` entry or an existing helper, or
  write `new pattern: <why>`; it never plans a second way
  (`plugin/agents/architect.md`).
- The spec-compliance reviewer reports a duplicated helper or a second way
  of doing a known thing as `major` and names the one to reuse
  (`plugin/agents/reviewer-spec-compliance.md`, item 5).
- The done step writes new patterns to
  `.specone/knowledge/apps/<app>/patterns/<spec-id>.md`, with narrow
  `Paths` (PATTERN-PATHS, v0.20).

## Gaps (checked 2026-12-12 on `main`)

1. **The review Action has no patterns.** Only the `cli` app has
   `patterns.md`; the `action` app (`review/`) has none, so the rules above
   have nothing to point at there. The same check is written by hand five
   times: "resolve, then `is_relative_to(root)`" in
   `review/src/specone_review/fork.py:239`, `run.py:704`, `run.py:1116`,
   `store.py:268` and `specone_cli.py:113`.
2. **Old duplicates stay.** Patterns are only written for new specs. Code
   that already does one thing two ways keeps both, for example two git
   helpers in the CLI: `secrets.git`/`git_text`
   (`plugin/cli/src/specone/secrets.py:226,245`) and `workflow.git`
   (`plugin/cli/src/specone/workflow.py:503`).
3. **The implementer is told to follow patterns, but not to stop.** When it
   needs a thing a pattern covers and the pattern does not fit, it has no
   rule to return `blocked` instead of writing a second way.

## Proposal

1. **Seed the action app's patterns** (knowledge only, v0.21 as a fix):
   draft `.specone/knowledge/apps/action/patterns.md` with the
   knowledge-curator from the real code, starting with "read a file from a
   pull request tree" (one helper, used at all five places above).
2. **Remove the known duplicates** (v0.21 as a fix, spec MINORS-CLEANUP and
   a small review-Action refactor): one containment helper in the review
   Action; one git helper in the CLI. Behaviour stays the same; existing
   tests prove it.
3. **Implementer rule** (skill text, v0.21 as a fix in SKILL-WORDING): when
   a `patterns` entry covers the need but does not fit, return `blocked`
   with the reason instead of writing a second way.

Not proposed: an automatic duplicate-code detector. It would be a new
dependency or a large heuristic; the reviewer rule already catches new
duplicates.

## Decision needed

Accept items 1 to 3 into the v0.21.0 batch. Suggested: accept.
