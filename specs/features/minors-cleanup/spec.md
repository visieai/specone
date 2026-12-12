---
id: MINORS-CLEANUP
title: Minor follow-ups: one git helper, one head-file helper, a missing test
status: draft
owner: akmamun
app: cli
code: []
tests: []
depends_on: [FAST-STATUS]
last_reviewed: 2026-12-12
---

# Minor follow-ups: one git helper, one head-file helper, a missing test

## Purpose

This spec makes three small follow-ups from review; none changes behaviour.
The CLI has two helpers that run git for text and differ only on empty
output (one returns an empty string, the other None), so new code can pick
either. The review Action checks "a file inside the head tree" by hand in
four places, so a fix to one place can miss the others. One CLI shortcut,
`spec_folder(spec=)`, has no direct test. This spec keeps one way for each,
so agents reuse one pattern instead of copying a second way.

## Users and scenarios

- An agent finds `secrets.git_text` in
  `.specone/knowledge/apps/cli/patterns.md` and the head-file helper in
  `.specone/knowledge/apps/action/patterns.md`, and reuses them.
- A maintainer changing the head-file check changes it in one place.

## Requirements

- When CLI code runs git for text, the system shall use one helper.
- When review Action code checks a file from the head tree, the system shall
  use one helper.
- When `spec_folder` gets a loaded spec, the system shall choose the same
  folder as without it.

## Acceptance criteria

### MINORS-CLEANUP-AC01: A loaded spec never changes the chosen folder

- **Given** a project with (a) a lower-cased spec folder, (b) a folder whose
  name differs from the spec ID, (c) a spec folder that is a symlink to a
  folder inside the project, (d) a spec folder that is a symlink leading
  outside the project, and (e) an ID with no spec yet
- **When** `spec_folder(project, id, spec=s)` runs, for a matching `s` and
  for an `s` whose ID or path does not match
- **Then** for (a), (b), (c) and (e) it returns the same folder as
  `spec_folder(project, id)`, and for (d) both calls raise `SpeconeError`

### MINORS-CLEANUP-AC02: The CLI has one text git helper

- **Given** the CLI package
- **When** a caller looks up `specone.workflow.git`
- **Then** the name does not exist, and `secrets.git_text` is the only
  function in the CLI source that returns decoded git output (a source test
  checks both)
- **And** empty git output (for example `branch --show-current` on a
  detached HEAD) counts as no value, and the output of `context`, `testrun`,
  `done` and the approver name stay the same on a detached HEAD and outside
  git

### MINORS-CLEANUP-AC03: One helper checks a file inside the head tree

- **Given** a relative path to a regular file inside the head (also through
  a symlink that stays inside the head, and when the head folder itself is
  reached through a symlink)
- **When** the review Action's head-file helper checks it
- **Then** it returns the resolved path, and for a path that is absolute, is
  empty, escapes with `..`, is a symlink leading out of the head, is missing
  or is a folder, it returns None; it never raises and never reads the file
- **And** the four checks in `fork.py`, `run.py` (two) and `store.py` use it
  and keep their own way of reading (`fork.py` still reports non-UTF-8 files)
- **And** given a real git commit whose `specs-path` entry is a symlink to a
  folder outside the repository, when the review Action builds its map, the
  map has no spec from that folder (a regression test; behaviour unchanged,
  because the head tree is written without symlinks)

## Constraints and non-goals

- No new dependency; output, exit codes and golden files stay the same; the
  existing workflow, branch and review tests pass unchanged.
- This spec spans two apps (`cli` and `action`); verify runs both apps'
  check commands.
- `review/src/specone_review/specone_cli.py` keeps its own check: it is
  different on purpose (it refuses an executable inside the working
  directory). `mapping.py` keeps its own reads: its paths come from the diff
  and from walking the head tree, which is written without symlinks.
- Plain edits in this spec's branch, no AC: seed
  `.specone/knowledge/apps/action/patterns.md` (git wrapper, `log_line`,
  `GitHubClient`, `_invalid`, the head-file helper); add `git_text` to the
  cli `patterns.md`; fix the staging-folder wording in
  `specs/features/skill-upgrade/design.md`. `cli-context/design.md`, which
  names `workflow.git`, is left as history.
- Dropped after checking: GUARD-COVERAGE F2 (the finding text is lost and it
  was a docstring only); removing `MultiEdit` from the hook matcher (the name
  is harmless, still covers older Claude Code versions, and approved
  SECRET-GUARD and HUMAN-ONLY ACs name it).
- Changes no approved AC.

## Glossary

- **Head tree:** the pull request's head commit, written out as plain files
  (no symlinks) by the review Action.
- **Loaded spec:** a spec already parsed from `spec.md`, passed in to save a
  second read.
- **Text git helper:** a function that runs git and returns its output as
  stripped text, or None; `secrets.git` returns raw bytes.
- **`specs-path`:** the review Action input that names the specs folder.

## Open questions

## History

- 2026-12-12: Created from the v0.21.0 plan (owner: "all fixes go into 21").
