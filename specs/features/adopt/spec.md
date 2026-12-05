---
id: ADOPT
title: Adopt specs from Spec Kit and Superpowers plans
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/adopt.py, docs/schemas/adopt-1.schema.json]
tests: [plugin/cli/tests/test_adopt.py]
depends_on: [CLI-PROJECT, CLI-VALIDATE, CLI-TRACE]
last_reviewed: 2026-12-01
---

# Adopt specs from Spec Kit and Superpowers plans

## Purpose

Teams that already use Spec Kit or Superpowers keep their tool (D0031 item
2, use case 3). `specone adopt` reads their spec and plan files and gives
every testable item a stable specone AC ID, recorded in one mapping file, so
that tests can name those IDs and `specone validate --require-tests` and
`specone trace` can prove them. The other tool's files are never rewritten.
Code computes the mapping, so the same input always gives the same IDs.

## Users and scenarios

- A team on Spec Kit runs `specone adopt` once; each acceptance scenario in `specs/NNN-*/spec.md` gets an AC ID that the tests then cite.
- A developer on Superpowers runs `specone adopt docs/superpowers/plans/2026-12-01-login.md`; each task of the plan gets an AC ID.
- The host integrations (HOST-SPECKIT, HOST-SUPERPOWERS) run `specone adopt <path> --json` to refresh one source and learn its spec ID.

## Requirements

- When a Spec Kit feature spec is read, the system shall give each numbered Given/When/Then acceptance scenario one AC ID.
- When a Superpowers plan is read, the system shall give each `### Task N:` heading one AC ID.
- When adopt runs again, the system shall keep every AC ID it gave before.
- When adopt runs, the system shall not write, create or delete any file of the source tool.
- When adopt writes, the system shall write only the mapping file and the generated specone specs it owns.
- When a project has two or more apps, the system shall record the app the user names for each adopted spec.
- When run as a check, the system shall fail if adopt would change anything.

## Acceptance criteria

### ADOPT-AC01: Spec Kit acceptance scenarios mapped to AC IDs

- **Given** a project with Spec Kit feature folders `specs/<name>/spec.md` (sequential `003-user-auth` and timestamp `20260319-143022-export` names) whose user stories list numbered `**Given** ..., **When** ..., **Then** ...` acceptance scenarios
- **When** the user runs `specone adopt --json` with no path (all sources found) or with one feature folder or `spec.md`
- **Then** each feature folder becomes one adopted spec with an ID derived from its folder name by the documented rule (matching the AC ID rule, such as `SK003-USER-AUTH`); each acceptance scenario becomes one AC (`<ID>-AC01`, `-AC02`, ... in file order) recording its user story, scenario number and text; Edge Cases, `FR-` and `SC-` lines get no AC; the mapping is written to `.specone/adopted.json`; and the output satisfies `docs/schemas/adopt-1.schema.json` with schema `specone.adopt/1` and lists each adopted spec with its source file and AC IDs

### ADOPT-AC02: Superpowers plan tasks mapped to AC IDs

- **Given** a Superpowers plan at `docs/superpowers/plans/YYYY-MM-DD-<feature>.md` with a `**Goal:**` line and `### Task N: <name>` headings
- **When** the user runs `specone adopt` with no path or with that plan's path
- **Then** the plan becomes one adopted spec with an ID derived from its file name by the documented rule (such as `SP-LOGIN`); each task becomes one AC (in task order) recording the task number, its name and its `Files:` and test steps as written (a step is a test step when its checkbox title names a test or it has a `Run:` line); the plan's `**Spec:**` path, when present, is recorded as the plan's source spec; and a plan with no `### Task` heading is reported as a warning with no AC

### ADOPT-AC03: Stable IDs on re-run

- **Given** a mapping file from an earlier run, after the source files changed: a scenario or task was edited, one was removed, one was added, and one source file was deleted
- **When** `specone adopt` runs again
- **Then** every AC keeps its ID; an edited item keeps its ID and is reported `changed`; a removed item or deleted source is marked `gone` and its ID is never reused; a new item gets the next unused number; an ID edited by hand in the mapping file is kept; and running adopt twice with no source change leaves every file byte for byte the same

### ADOPT-AC04: Adopted ACs are checked by validate and trace

- **Given** an adopted spec, and tests that mention some of its AC IDs
- **When** the user runs `specone validate --require-tests <ID>` and `specone trace <ID>`
- **Then** they report the adopted spec like any other: tested ACs with file and line, untested ACs as errors under `--require-tests`, and a test naming an unknown adopted AC as an error; this works because adopt writes one generated specone spec per adopted spec in `specs_dir`, marked as generated with its source path, and rewrites only generated specs it owns

### ADOPT-AC05: Source files never written; paths outside the root refused

- **Given** a project with Spec Kit and Superpowers files, and path arguments including one outside the project root and one that is a symlink leaving the root
- **When** `specone adopt` runs, with and without `--dry-run`
- **Then** no file of the source tools (`specs/<name>/` of Spec Kit, `.specify/`, `docs/superpowers/`) is written, created or deleted; `--dry-run` writes nothing at all and prints what would change; a path outside the root exits 1 with an `specone.error/1` payload naming it; and a source with no recognised format exits 1 naming the file and the formats supported

### ADOPT-AC06: App of an adopted spec

- **Given** a project with one app in `.specone/config.toml`, and a project with two or more apps
- **When** `specone adopt` writes a generated spec, with and without `--app <name>`
- **Then** with one app the generated spec's front matter has `app: <that app>` without asking; with two or more apps, `--app` names the app and an unknown name exits 1 listing the known apps; without `--app`, an adopted spec whose mapping entry already records an app keeps it, and a new adopted spec makes adopt exit 1 with an `specone.error/1` payload that names the known apps and the `--app` option, writing nothing; and the app is recorded in the mapping entry, so later runs keep it

### ADOPT-AC07: Stale adoption fails a check

- **Given** a committed mapping file and generated specs, after a Spec Kit scenario or Superpowers task was added, edited or removed without running adopt
- **When** `specone adopt --check` runs (for CI)
- **Then** it writes nothing, lists each change adopt would make, and exits 1; with nothing to change it exits 0; and `--dry-run` still exits 0 and only prints what would change (AC05)

## Constraints and non-goals

- Formats are taken from the official sources read on 2026-12-01: Spec Kit `templates/spec-template.md` (github/spec-kit 1.4.x: `specs/<name>/spec.md`, "User Story N - Title (Priority: Pn)", numbered "Acceptance Scenarios") and Superpowers `skills/writing-plans/SKILL.md` (obra/superpowers 7.0.2: `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md`, `### Task N:` headings). A changed upstream format is a new spec change, not a guess.
- Spec Kit's default folder `specs/` differs from specone's default `specs_dir` (`specs/features`). If a project sets `specs_dir = "specs"`, adopt refuses with a message, because generated specs would mix with Spec Kit folders.
- Parsing is line based with the stdlib only; no Markdown library.
- The mapping file `.specone/adopted.json` is meant to be committed (tests cite its IDs); `.specone/.gitignore` must not ignore it.
- Non-goal: OpenSpec, BMAD and Spec Kitty (D0031 lists them; later specs).
- Non-goal: Superpowers design docs (`docs/superpowers/specs/*-design.md`); only plans for now.
- Non-goal: approving adopted ACs. Approval and the approval hash stay with CLI-APPROVE.
- Non-goal: changing CLI-VALIDATE or CLI-TRACE; adopted ACs reach them through generated spec files only.

## Glossary

- **Adopted spec:** one Spec Kit feature folder or one Superpowers plan, as recorded in the mapping file.
- **Mapping file:** `.specone/adopted.json`, the record of every adopted spec, its source, and the AC ID of each source item.
- **Generated spec:** an specone `spec.md` that adopt writes in `specs_dir` from an adopted spec; it says so in its History and is never edited by hand.

## Open questions

- [x] ID rule: `SK` + folder name upper-cased with `-` between words and a leading number joined to the prefix (`003-user-auth` to `SK003-USER-AUTH`); `SP-` + plan name without the date (`SP-LOGIN`), with a letter suffix on a clash (`SP-LOGIN-B`, since every ID segment must start with a letter). Recommended: yes. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Generated specs in `specs_dir` (AC04) versus teaching validate and trace to read the mapping file (needs changes to approved CLI-VALIDATE and CLI-TRACE ACs). Recommended: generated specs. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Mapping file format: JSON (`.specone/adopted.json`, stdlib writes it) or TOML (readable, but the stdlib cannot write TOML). Recommended: JSON. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.
- [x] Superpowers: one AC per task (tasks are what the plan tests) or one per plan step. Recommended: per task. **Decided 2026-12-01:** the recommended answer, accepted by the product owner.

## History

- 2026-12-01: Created as a draft for Step 1.4 (D0031 item 2; host tools Spec Kit and Superpowers chosen by the owner). ACs not approved.
- 2026-12-01: ACs approved by the product owner (akmamun), owner-accepted recommendation. Open questions decided with their recommended answers.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-6-followups.md item 22; Phase 1 checkpoint Q2): AC02 counts a step with a `Run:` line as a test step; new AC06 app of an adopted spec (`--app`, front matter `app:`); new AC07 `specone adopt --check` fails CI on a stale adoption; two Requirements lines.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
