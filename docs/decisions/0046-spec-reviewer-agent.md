# 0046: The product-owner agent is renamed spec-reviewer

- Status: accepted
- Date: 2026-12-05
- Decided by: product owner ("are they product owner? if no we should
  rename"; then "Agent only")
- Changes: the agent name in SKILL-SPEC-REVIEW (AC01 title and text) and
  the agent name in CLI-CONTEXT, CLI-METRICS, CLI-VALIDATE and CLI-WORKFLOW

## Problem
specone's AI agent that reviews a draft spec was called `product-owner`.
Of the popular spec tools only BMAD-METHOD has a Product Owner agent;
GitHub Spec Kit (`/speckit.clarify`, `/speckit.analyze`), Kiro and
OpenSpec (`openspec validate`) name the job, not a job title. The name also
suggested that every team needs a product owner, while the human approver
can be any teammate, or the author with `[reviewers] spec = "self"` (the
default; `docs/guide.md`).

## Decision
1. The agent `product-owner` is renamed `spec-reviewer`
   (`plugin/agents/spec-reviewer.md`, `specone:spec-reviewer`, and the
   portable `references/spec-reviewer.md`). "Product-owner review" in
   prompts, docs and AC text becomes "spec review".
2. Names in public contracts stay (D0011): the state `po_review`, the
   metrics option `--po-finding` and its `po_finding` kind. Renaming them
   would break committed `state.json` and `metrics.json` files.
3. History lines and released records keep the old name.
4. A human product owner is still a valid approver; only the agent's name
   changes.

## Consequences
- Ships in the next release. A user who called the agent by name
  (`specone:product-owner`) uses `specone:spec-reviewer`.
