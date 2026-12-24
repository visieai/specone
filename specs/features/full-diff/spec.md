---
id: FULL-DIFF
title: Verify checks the whole branch through a secret-safe diff
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/skills/verify/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, SKILL-VERIFY, SECRET-GUARD, PROOF-INPUTS]
last_reviewed: 2026-12-07
---

# Verify checks the whole branch through a secret-safe diff

## Purpose

Before a spec is done, the verify step compares the whole branch's change
with the spec (the spec sync). Today the skill tells the agent to write that
diff itself with `git diff`. A raw diff can include secret files, such as a
committed `.env`, which the review step never shows an agent. This spec adds
`specone findings scope <ID> --full`: the CLI writes the whole-branch diff
without secret files, and the verify skill uses it instead of `git diff`
(project review item B1, docs/proposals/2026-12-06-project-review.md).

## Users and scenarios

- Verify runs the spec sync on a branch that also committed `.env.local`.
  The diff the reviewer reads leaves the file out, and the output names it
  under `secret_files`.

## Requirements

- When `specone findings scope <ID> --full` runs, the system shall write
  the diff of the whole branch without secret files and list what it left
  out.
- The verify skill shall use it for the spec sync and never build a diff
  with `git diff` itself.

## Acceptance criteria

### FULL-DIFF-AC01: The whole-branch base

- **Given** a spec on its branch (`feat/` or `fix/<id-lower>`) with commits
  since the branch left `main` (or `master`), and a recorded review
- **When** `specone findings scope <ID> --full --json` runs
- **Then**
  - `base` is the merge base with that branch and `base_from` is
    `merge_base:<branch>`, even though a last review exists;
  - off the spec's branch, or with no merge base, `base` is the first
    matched red run's commit and `base_from` is `first_red_run`;
  - `reuse` is false;
  - `last_review` and the review's own diff file are unchanged

### FULL-DIFF-AC02: The diff leaves out secret files

- **Given** the same spec, whose branch also changed a secret file, files in
  the spec's own folder, and `.specone/config.toml`
- **When** `specone findings scope <ID> --full --json` runs
- **Then**
  - `changed_files` are the branch's committed, uncommitted and untracked
    (not ignored) changes since `base`, without the spec's own folder and
    without `.specone/` files other than `.specone/config.toml`;
  - `secret_files` lists the secret files among them;
  - the diff of `changed_files` minus `secret_files` is written to
    `.specone/state/<ID>.full.review.diff` and holds no line of a secret
    file; `.specone/config.toml` is in it with its secret values masked, as
    in PROOF-INPUTS;
  - when no file is left to show, `diff_file` is null and that file is
    removed

### FULL-DIFF-AC03: No base, or a wrong option

- **Given** a spec with no merge base and no matched red run, or a
  `--full` given with `--base` or `--task`
- **When** `specone findings scope <ID> --full --json` runs
- **Then** with no base it exits 1 with the error "no base for a full diff:
  no merge base with main or master and no matched red run"; with `--base`
  or `--task` it exits 2 with a usage error naming both options; neither
  writes a diff file

### FULL-DIFF-AC04: Verify uses it

- **Given** the verify skill and its portable copy
- **When** the spec sync step is read
- **Then** it runs `specone findings scope <ID> --full --json` and gives the
  reviewer the `diff_file` it names; when `diff_file` is null it reports
  "no code change found for the ACs" as a mismatch and asks the owner; no
  step tells the agent to run `git diff` to build the sync diff

## Constraints and non-goals

- Outside git it exits 1 with the same error as `findings scope`.
- The spec's own folder and `.specone/` are left out the same way the task
  scope leaves them out (`not_proof_file`), so `specs_dir = "."` does not
  empty the diff.
- This spec amends the SKILL-VERIFY spec sync step (it keeps its rules:
  whole final diff, not only since the last review); SKILL-VERIFY gets a
  History line.
- The `specone.findings-scope/1` output keeps its fields and their meaning;
  `base_from` and `diff_file` carry the new values.
- No new dependency.

## Glossary

- **Spec sync:** the verify check that the whole change and the spec's ACs
  still agree.
- **Secret file:** a file whose name is on the CLI's secret list
  (SECRET-GUARD).
- **Base:** the commit the diff starts from.
- **Merge base:** the commit where the spec's branch left the main branch.
- **Red run:** a test run recorded with `specone testrun --phase red`; it is
  matched when it fails for the expected AC tests.
- **Working tree:** the files on disk, including changes not yet committed.
- **Portable copy:** the copy of a skill for AI tools other than Claude
  Code, in `plugin/cli/src/specone/templates/skills/`.

## Open questions

## History

- 2026-12-07: Created (owner: "do", project review item B1).
- 2026-12-07: Spec review findings applied: AC01 split (base; diff), last
  review ignored, red-run fallback named, no-base error as its own case,
  `changed_files` keeps its meaning, `.specone/config.toml` kept masked,
  own-folder exclusion as in the task scope, working tree stated, empty
  diff handled in verify, glossary.
- 2026-12-22: Amended by EARLY-SYNC-AC01/AC04: FULL-DIFF-AC01, FULL-DIFF-AC04: the full scope also gives `diff_sha256` and `sync_reuse`, and verify reads `sync_reuse`. AC text unchanged.
- 2026-12-22: Changed by EARLY-SYNC (owner decision 2026-12-22): FULL-DIFF-AC01, FULL-DIFF-AC04: the full scope gives `sync_reuse` only; `diff_sha256` and `--synced` are dropped. AC text unchanged.
