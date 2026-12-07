---
id: FULL-DIFF
title: Verify checks the whole branch through a secret-safe diff
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/findings.py, plugin/skills/verify/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/schemas/findings-scope-1.schema.json, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [CLI-FINDINGS, SKILL-VERIFY, SECRET-GUARD]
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
(decision D0051, project review item B1).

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

### FULL-DIFF-AC01: The whole-branch diff without secrets

- **Given** a spec on its branch (`feat/` or `fix/<id-lower>`) in a git
  repository, with commits since the branch left `main` (or `master`)
- **When** `specone findings scope <ID> --full --json` runs
- **Then** `base` is the merge base with that branch (`base_from`
  `merge_base:<branch>`), or the first matched red run's commit when there
  is no merge base; `changed_files` are the branch's changed files without
  secret files, files under the specs folder and `.specone/`;
  `secret_files` names the secret files left out; the diff of
  `changed_files` from `base` to the working tree is written to
  `.specone/state/<ID>.full.review.diff`, which holds no line of a secret
  file; `reuse` is false; and `last_review` and the review's own diff file
  are unchanged

### FULL-DIFF-AC02: The option is checked

- **Given** any spec
- **When** `--full` is given with `--base` or `--task`
- **Then** the command exits 2 with a usage error naming both options, and
  writes nothing

### FULL-DIFF-AC03: Verify uses it

- **Given** the verify skill and its portable copy
- **When** the spec sync step is read
- **Then** it runs `specone findings scope <ID> --full --json` and gives the
  reviewer the `diff_file` it names; no step tells the agent to run `git
  diff` to build the sync diff

## Constraints and non-goals

- Outside git, or with no base found, it exits 1 with the same error as
  `findings scope` today.
- This spec amends the SKILL-VERIFY spec sync step (it keeps its rules:
  whole final diff, not only since the last review); SKILL-VERIFY gets a
  History line.
- The `specone.findings-scope/1` output keeps its fields; `base_from` and
  `diff_file` carry the new values.
- No new dependency.

## Glossary

- **Spec sync:** the verify check that the whole change and the spec's ACs
  still agree.
- **Secret file:** a file whose name is on the CLI's secret list
  (SECRET-GUARD).
- **Merge base:** the commit where the spec's branch left the main branch.
- **Portable copy:** the copy of a skill for AI tools other than Claude
  Code, in `plugin/cli/src/specone/templates/skills/`.

## Open questions

## History

- 2026-12-07: Created (owner: "do", gate G1, project review item B1).
