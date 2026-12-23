---
id: CLI-MAP
title: Map changed files to specs and ACs
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/map.py]
tests: [plugin/cli/tests/test_map.py]
depends_on: [CLI-VALIDATE, CLI-PROJECT]
last_reviewed: 2026-12-01
---

# Map changed files to specs and ACs

## Purpose

The spec-aware review Action (D0033) must know which specs and ACs a pull
request touches. `specone map <files>` answers that from the specs' own
front matter: for each changed file it lists the specs whose `code` or
`tests` globs match it, and the ACs those specs define. Files that no spec
covers are listed as unmapped. Code computes this, so the answer is the
same every time (D0011) and no model has to guess it.

## Users and scenarios

- The review Action runs `specone map --json` with the files changed in a pull request, then reviews them against the listed ACs.
- A developer runs `specone map src/login.py` to see which specs a file belongs to before changing it.

## Requirements

- When files are given, the system shall list for each file the specs whose `code` or `tests` globs match it, using the same glob matcher as trace.
- When a file matches a spec, the system shall list that spec's ACs.
- When a file matches no spec, the system shall list it as unmapped.
- When mapping runs, the system shall not write, create or delete any file.
- When a given path is outside the project root, the system shall refuse it.

## Acceptance criteria

### CLI-MAP-AC01: Files mapped to specs by their globs

- **Given** specs whose `code` and `tests` fields hold exact paths, globs with `*` and `**`, and folder entries ending in `/`
- **When** the user runs `specone map --json <file>...`
- **Then** each file is listed with the IDs of every spec whose `code` or `tests` entry matches it, sorted; globs are matched with trace's glob matcher (the one behind CLI-TRACE-AC01), so `*` never crosses a `/`; a folder entry ending in `/` matches every file below that folder; and a file matched by several specs lists all of them

### CLI-MAP-AC02: ACs of the matched specs

- **Given** files that match one or more specs
- **When** `specone map --json` runs
- **Then** the output lists each matched spec once, with its spec file and every AC it defines (ID and title, in spec order), so the caller can review the change against those ACs

### CLI-MAP-AC03: Unmapped files and JSON contract

- **Given** some files that no spec's `code` or `tests` entry matches, including a file that does not exist on disk
- **When** `specone map --json` runs
- **Then** those files are listed under `unmapped`, in the order given with duplicates removed; a file that does not exist is still mapped by its path (a pull request may delete it); the command exits 0; and the output satisfies `docs/schemas/map-1.schema.json` with schema `specone.map/1`

### CLI-MAP-AC04: Read-only and paths outside the root refused

- **Given** a project, and a path argument that resolves outside the project root (such as `../other/x.py` or an absolute path elsewhere)
- **When** `specone map` runs without `--fill`, with or without such a path
- **Then** no file or folder in the project is written, created or deleted, and the given files are never opened; a path outside the root makes the command exit 1 with an `specone.error/1` payload naming that path, and nothing else is reported

### CLI-MAP-AC05: Fill a spec's files from its branch

- **Given** a spec on its branch (`feat/`, `fix/` or the older `specone/<id-lower>`, CLI-WORKFLOW-AC09) with files changed since the merge base with the main branch
- **When** `specone map --fill <id> --json` runs
- **Then** each changed file that no `code` or `tests` entry of that spec matches yet is added to the spec's front matter: to `tests` when trace counts it as a test file (CLI-TRACE-AC01), else to `code`; `.specone/**`, the spec's own folder and secret files (CLI-PROJECT-AC03) are left out; existing entries and the rest of `spec.md` never change; the output lists the added paths (empty when none); outside git or with no merge base it exits 1 and writes nothing; and a spec branch that holds neither the local nor the `origin/` base tip is not used: when no branch is usable it exits 1 and changes only the spec's `metrics.json` (MAP-FILL-BRANCH-AC01)

## Constraints and non-goals

- Paths are taken relative to the current directory, like other file arguments, then made relative to the project root in POSIX form. `..` is resolved by text only; symlinks are not followed, because the files are never opened.
- Only specs that load are used; a spec whose `spec.md` fails to load is left out (`specone validate` reports it).
- The glob matcher is CLI-TRACE's (`compile_glob`); map.py imports it and does not define its own, so `map` and `trace` never disagree on what a glob means.
- Non-goal: reading `git diff` itself. The caller passes the file list. Only `--fill` (AC05) reads the branch diff.
- Non-goal: mapping by file content or AC mentions; only front-matter globs count.
- `--fill` (AC05) adds a path with a character a front matter list cannot hold (`[`, `]`, `,`, quotes, `#`; for example a Next.js `pages/posts/[slug].js` route) as its nearest safe parent folder `dir/`, a folder entry that covers it.

## Glossary

- **Unmapped file:** a given file that no spec's `code` or `tests` entry matches.
- **Folder entry:** a `code` or `tests` entry ending in `/`, meaning every file below that folder.

## Open questions

## History

- 2026-12-01: Created from proposal docs/proposals/2026-12-01-fspec-map.md.
- 2026-12-01: Approved by the product owner (proposal 2026-12-01-fspec-map).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 9): new AC05 `specone map --fill <id>`; AC04 read-only applies without `--fill`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Constraint added, no AC text changed (recheck round 1, bug 4; owner plan 2026-12-02 (PROGRESS section H)): `--fill` adds a file whose path a front matter list cannot hold as its safe parent folder instead of dropping it.
- 2026-12-06: Changed by owner approval (v0.8.0 plan: "yes add them, do v0.8"): the spec's build branch is `feat/<id-lower>` or `fix/<id-lower>`, chosen by `specone branch` (CLI-WORKFLOW-AC09).
- 2026-12-22: Amended by MAP-FILL-BRANCH (approved): AC05 gains one exit-1 case, a spec branch that holds neither the local nor the `origin/` base tip is not used and nothing is written; every other part of AC05 stays.
- 2026-12-23: CLI-MAP-AC05 updated to today's behavior before baseline approval: a spec branch without the base tip is not used; with no usable branch it exits 1 and only `metrics.json` changes (MAP-FILL-BRANCH-AC01).
