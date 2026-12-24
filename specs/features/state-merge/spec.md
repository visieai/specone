---
id: STATE-MERGE
title: A git merge driver for state.json
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/state.py, plugin/cli/src/specone/state_merge.py, plugin/cli/src/specone/init.py, plugin/cli/src/specone/workflow.py, .gitattributes, docs/cli-json.md, docs/schemas/state-merge-1.schema.json, docs/schemas/init-1.schema.json, docs/guide.md, plugin/cli/ARCHITECTURE.md]
test: make -C ../.. test-spec SPEC=STATE-MERGE
tests: [plugin/cli/tests/]
depends_on: [CLI-STATE, CLI-INIT, STATE-SIZE, VERIFY-ONCE, CLI-WORKFLOW]
last_reviewed: 2026-12-24
---

# A git merge driver for state.json

## Purpose

Each spec keeps its build record in a committed `specs/features/<id>/state.json`: the state, the approval, the test runs and the move history. When two branches or worktrees touch the same spec, both append to the same JSON lists, and git's line merge reports a conflict even when the two sides only added different test runs. Someone must then edit JSON by hand, and a wrong edit can lose a run or an approval. Git has a standard answer for files like this: a custom merge driver, named in `.gitattributes`. This spec adds `specone state merge`, a driver that joins the two sides' runs, takes a change made on one side only, and keeps the state and the approval only when both sides agree. Anything it cannot join safely stays a normal git conflict. `specone init` sets the driver up.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| `state.json` conflicts that need a hand edit when the two sides only added runs, or only one side moved the spec | every one | 0 |
| Merges that silently pick one side's state or approval when the sides disagree | 0 | 0 (still a conflict) |
| Runs or history entries lost by a merge the driver resolves | possible with a hand edit | 0 |

How measured: CLI tests for AC01 to AC04 with three-way fixtures and a real `git merge` in a temporary repository; in the next batch, count the `state.json` files in merge conflicts (target: only real disagreements).

## Users and scenarios

- Two worktrees record runs for one spec, then merge. Git calls the driver; the merged `state.json` has both sides' runs, and the merge goes on with no conflict.
- One branch moved the spec to `verifying`; the other only added a run. The result has the move and both runs.
- Both branches moved the spec, to different states. The file stays in conflict, as today.

## Requirements

- When git merges a `state.json` named in `.gitattributes`, the system shall join both sides' runs and keep each change made on one side only.
- If both sides changed the same field, the history, or the approval in different ways, then the system shall leave the file in conflict as git's line merge does.
- When `specone init` runs in a git project, the system shall add the driver's `.gitattributes` line and set the driver in the local git config.

## Acceptance criteria

### STATE-MERGE-AC01: Runs from both sides are joined

- **Given** three `state.json` files of one spec: base, ours and theirs, all JSON objects with the same `id` and `schema_version`, where ours and theirs each added runs since base and the other fields equal base on at least one side
- **When** `specone state merge <base> <ours> <theirs> <path>` runs (git's `%O %A %B %P`)
- **Then** it writes the merged object to the ours file and exits 0; the merged `runs` hold every run of ours and theirs once (equal runs, compared as whole JSON objects, count once), in `started_at` order, ours first on equal times
- **And** a run that is in base but no longer in one side (trimmed there, STATE-SIZE-AC04) is left out, and the result is trimmed as `append_run` trims (STATE-SIZE-AC04)
- **And** the file is written as `specone` writes `state.json` (two-space indent, a final newline, ours' key order, then keys new in theirs) and validates against `docs/schemas/state-1.schema.json`
- **And** when both sides added runs and one added run has no `started_at`, the file is left in conflict (AC03)

### STATE-MERGE-AC02: A change on one side is kept; agreement is required for the rest

- **Given** base, ours and theirs as in AC01
- **When** the driver merges them
- **Then** `history` is taken from the side that extended it when the other side's equals base, or from either side when both extended it with the same entries; base must be a prefix of both sides' `history`
- **And** every other top-level field (`state`, `lane`, `approval`, `blocked_from`, `question` and any other key) is taken from the side that changed it, or kept when both sides changed it to the same value
- **And** `last_review` and `last_sync`, when both sides changed them, keep the value with the later `at` time; equal or missing times are a conflict
- **And** when the result's `state` is not the `to` of its last `history` entry, the file is left in conflict (AC03)

### STATE-MERGE-AC03: Anything else stays a git conflict

- **Given** base, ours and theirs
- **When** both sides extended `history` with different entries, both changed another field to different values, base is not a prefix of a side's `history`, `id` or `schema_version` differ, a file is empty, is not a JSON object or cannot be read, or `runs` or `history` is not a list
- **Then** the driver writes git's own line merge with conflict markers into the ours file (as `git merge-file` does with the three files) and exits 1, so git marks the file as conflicted, as without the driver
- **And** it prints one line to stderr naming the first reason, such as `state.json merge: both sides moved CLI-TRACE (history differs)`
- **And** `specone state merge --json` prints `specone.state-merge/1` with `merged` (true or false) and `reasons` (a list of strings)

### STATE-MERGE-AC04: init sets the driver up

- **Given** a git project, with or without a `.gitattributes` file
- **When** `specone init` runs
- **Then** `.gitattributes` has the line `<specs_dir>/*/state.json merge=specone-state` (`specs_dir` from `.specone/config.toml`), added at the end when missing; other lines never change, and the init result lists the file as created, updated or skipped; when init created or updated it, the `git add` commit step names `.gitattributes`, so the line can be committed and shared
- **And** the local git config (`git config --local`) has `merge.specone-state.name` and `merge.specone-state.driver` set to the project's launcher (`.specone/bin/specone`) with `state merge %O %A %B %P`; a driver value set to something else is kept, with the warning `merge_driver_kept`
- **And** a second `specone init` changes nothing; outside git, the `.gitattributes` line is still added and the git config is skipped with the warning `merge_driver_not_set`; `--dry-run` writes nothing and lists both

## Constraints and non-goals

- Proof strength: the driver never invents a run, never drops a run that both sides keep, and never picks between two different states or approvals. Each run keeps its fields, so `matched`, `dirty`, `commit` and `move_index` say what they said before. Runs are ordered by `started_at`; a `proven_by` run carries its source's earlier time, so ordering can only put a later own run after it, which keeps the last-run rules as strict as before (VERIFY-ONCE-AC03). Anything unclear stays a conflict. So no guard accepts less than today.
- A run's `move_index` points at the history of its own side. When one side moved the spec and the other added runs, the other side's runs keep their index, which points before that move. Accepted: those runs were indeed recorded before the move was known.
- The driver is set in the local git config, which git does not commit or share. A clone without it (a fresh clone, CI) falls back to git's line merge; `specone init` sets it. A missing or broken launcher makes git report the file as conflicted with ours' content.
- Only `state.json` gets a driver. `metrics.json`, `review.sarif` and `spec.md` keep git's line merge. Non-goal: merging spec text.
- Standard: git merge drivers (`gitattributes(5)`, "Defining a custom merge driver"), as used by tools that merge lock or changelog files. Spec Kit, Kiro and OpenSpec keep no build record to merge.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-INIT-AC02 (init also writes the `.gitattributes` line and the local git config) and CLI-INIT-AC03 (the `.gitattributes` line is added to an existing file). Each has a History line now. CLI-STATE's ACs keep their text; `state merge` is a new internal action of `specone state`.
- `specone state merge` is internal, like `specone state set`: git runs it, never the user.
- specone's own repository gets the `.gitattributes` line in the build.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency and no new top-level command.

## Glossary

- **Merge driver**: a program git runs to merge one file, named in `.gitattributes` and defined in the git config.
- **Base, ours, theirs**: the common ancestor's file, the current branch's file and the merged-in branch's file (git's `%O`, `%A`, `%B`).
- **Conflict**: a merge result git marks as unresolved, with `<<<<<<<` markers for a person to fix.
- **Run**: one recorded `specone testrun` result in `runs`.
- **History**: the list of recorded state moves in `history`.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner: all 8 improvements in v0.32).
- 2026-12-23: AC04: the `git add` commit step names `.gitattributes` when init created or updated it (review note: the code did this with no AC).
- 2026-12-23: STATE-MERGE-AC04 amended: AC text aligned with the code after the v0.32 integration (merge fixes, 2026-12-23)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-state-merge.md.
