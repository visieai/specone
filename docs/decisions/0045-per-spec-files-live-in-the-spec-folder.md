# 0045: Per-spec files live in the spec folder

- Status: accepted; AC changes approved by the owner on 2026-12-05
  (`docs/proposals/2026-12-05-state-in-spec-folder.md`)
- Date: 2026-12-05
- Decided by: product owner ("just follow standard what other popular spec
  does for this part"; then, for each detail, "what does standard others
  do, do that"; order: "Do it first, as v0.2.0"; then "dont need old path
  v1 path check")
- Changes: D0011 item 2 (the state file path), and the ACs listed in the
  proposal

## Problem
Each spec's committed state lives at `.specone/state/<ID>.json` and its
metrics at `.specone/metrics/<ID>.json`, away from the spec. No decision
chose this layout; it came from the brief (section 8). The owner asked to
follow what the popular spec-driven tools do.

## What the popular tools do (checked 2026-12-05)
- **GitHub Spec Kit:** all of a feature's files sit in `specs/<feature>/`
  (`spec.md`, `plan.md`, `tasks.md`, ...); the tool folder `.specify/`
  holds only memory, templates and scripts. Progress is the git branch.
- **Kiro:** each feature is `.kiro/specs/<feature>/` with
  `requirements.md`, `design.md` and `tasks.md`; progress is the task list.
- **OpenSpec:** each change is `openspec/changes/<change>/` with its own
  metadata file (`.openspec.yaml`) inside; the folder moves to
  `changes/archive/` when done. Upgrades run `openspec init`, which keeps
  active and archived changes and cleans obsolete files after confirmation.
- Common rule: **everything about one feature lives in that feature's
  folder**, with plain visible names (Spec Kit, Kiro); the tool folder holds
  only project-wide config, knowledge and templates. None of them records
  metrics.

## Decision
1. A spec's committed per-spec files live in its folder:
   `specs/features/<ID>/state.json` (was `.specone/state/<ID>.json`) and
   `specs/features/<ID>/metrics.json` (was `.specone/metrics/<ID>.json`).
   Plain visible names, like `spec.md`, `design.md`, `pr.md` and
   `review.sarif` already next to them. JSON stays (YAML would need a
   dependency, D0003).
2. The formats do not change (`schema_version` 1, `specone.state/1`,
   `specone.metrics/1`); only the path changes. This is a breaking change
   to the D0011 contract path, so it ships as v0.2.0 and is listed in the
   changelog.
3. `.specone/state/` stays as a local, git-ignored folder for working files
   that are never committed: locks, review diffs and handoff notes.
   `.specone/metrics/` is no longer created. `.specone/reports/` (project
   wide SARIF from `/specone:security`) does not change.
4. No support for the old path, as with `.fspec/` in D0037: the CLI and
   the review Action read only the new place, and `specone init` does not
   move old files. A 0.1.x project moves its files by hand (`git mv
   .specone/state/<ID>.json specs/features/<id>/state.json`, the same for
   metrics); the changelog says so. specone's own repository is moved in
   this change.
5. Order: done first, before PROGRESS Section I, as v0.2.0.

## Consequences
- Moving, renaming or deleting a spec folder carries its state and metrics.
- A pull request shows a spec's state change next to its spec change.
- About 80 files change: the CLI, skills, agents, the review Action, docs,
  evals and tests. Nine approved AC lines name the old paths and change
  with owner approval (the proposal lists them).
- A pull request whose base branch still has the 0.1.x layout shows its
  approved ACs as not approved on base, until the files are moved.
