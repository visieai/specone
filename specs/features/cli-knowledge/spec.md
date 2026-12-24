---
id: CLI-KNOWLEDGE
title: Knowledge: real sources, the knowledge step and patterns
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/knowledge.py]
tests: [plugin/cli/tests/test_knowledge.py]
depends_on: [CLI-STATE, CLI-VALIDATE, CLI-CONTEXT, CLI-INIT]
last_reviewed: 2026-12-24
---

# Knowledge: real sources, the knowledge step and patterns

## Purpose

Agents must not invent facts, and the same problem must get the same solution (owner plan 2026-12-02, sections C3, C4 and C5). This spec gives the CLI three small tools for that. `specone validate` reports a knowledge line that cites a file or `file:line` that does not exist. `specone knowledge record` stores that the knowledge step ran (with a summary, or "nothing new" and a reason), and `done` is refused until it did. A `patterns.md` file holds "how we do X here" entries, and `specone context` sends an agent only the entries that match its files.

## Users and scenarios

- The knowledge step of `/specone:spec` adds a lesson citing `src/billing.py:42`, runs `specone validate`, and records `specone knowledge record PAY --summary "billing rounding rule"`.
- A quick fix that taught nothing records `specone knowledge record FIX-1 --nothing-new --reason "one-line typo"`.
- A fresh implementer for task 1.2 runs `specone context PAY --task 1.2` and gets the pattern for API errors, because the task changes `src/api/orders.py`.

## Requirements

- When a knowledge file cites a path that does not exist, the system shall report it.
- When a spec moves to `done` without a knowledge record since it last entered `verifying`, the system shall refuse the move.
- When context is built, the system shall include only the pattern entries that match the work's files.

## Acceptance criteria

### CLI-KNOWLEDGE-AC01: Knowledge sources exist

- **Given** Markdown files under `.specone/knowledge/` whose lines have `<!-- source: <value>, updated: <date> -->` comments or backticked `` `path:line` `` citations
- **When** `specone validate --json` runs with no spec IDs
- **Then** each source value that is a path (it has a `/` or a file extension; AC IDs, spec IDs, `starter`, `specone init` and URLs are not paths) or a `path:line`, and each backticked `path:line`, is checked from the project root and, for a file under `.specone/knowledge/apps/<app>/`, also from that app's `path`; a path that does not exist, or a line past the end of the file, is an error `knowledge_source_missing` with the knowledge file and line; a secret file is never opened (its line is not checked); with spec IDs given, these files are not checked

### CLI-KNOWLEDGE-AC02: Record the knowledge step

- **Given** an existing spec
- **When** `specone knowledge record <ID> --summary <text>` or `specone knowledge record <ID> --nothing-new --reason <text>` runs, with optional `--by <name>` (default `specone`)
- **Then** the state file gets `knowledge`: `{at, by, summary, nothing_new, reason, move_index}` and the output is `specone.knowledge/1` with `id` and `knowledge`; giving both or neither of `--summary` and `--nothing-new`, `--nothing-new` without `--reason`, an empty text, or a text over 10,000 characters (STATE-SIZE-AC01), is a usage error (exit 2); `-` reads the text from stdin; secret values in the texts are masked as `***`; and while `knowledge_source_missing` errors exist (AC01) the record is refused with exit 1 naming them

### CLI-KNOWLEDGE-AC03: Done needs the knowledge step

- **Given** a spec moving to `done`
- **When** the move is requested
- **Then** it is refused with the forceable refusal `knowledge_missing` unless a `knowledge` record was written since the spec last entered `verifying` (its `move_index` is at or after that move), so the knowledge step comes after the final code, and no knowledge line cites a missing source (AC01); the refusal names the `specone knowledge record` command or the missing sources

### CLI-KNOWLEDGE-AC04: Patterns in the context

- **Given** `patterns.md` files in the common knowledge folder and the spec's app folder, each entry a `## <title>` heading with a `- Use:` line citing `` `<file>:<line>` `` and an optional `- Paths:` line of backticked globs
- **When** `specone context <ID> [--task N] --json` runs
- **Then** `patterns` lists `{title, file, line, text}` for each entry whose `Paths` globs (else the folder of its `Use` file) match the task's files with `--task`, else the spec's `code` and `tests`; every entry when there is nothing to match; `patterns.md` is not in `knowledge` or `files`, and the entries' tokens count in `estimated_tokens`; `specone init` ships `patterns.md` as a common starter file (CLI-INIT-AC04)

### CLI-KNOWLEDGE-AC05: The plan cites real code

- **Given** a spec's `design.md` whose task lines may say `reuse: <helper> (<file>:<line>)` or `new pattern: <why>`, and whose Stack check lists versions
- **When** `specone validate [<ID>] --json` runs
- **Then** each `reuse:` citation is checked like a knowledge source (from the project root and the spec's app `path`), and one that does not exist or whose line is past the end of the file is the error `plan_source_missing` with the design file and line; while the spec is in `approved`, `planned` or `implementing`, an unchecked task line with neither `reuse:` nor `new pattern:` (other than a failing-tests or host-tasks line) is the warning `plan_reuse_missing`, and a Stack check line that says `latest` is the warning `plan_latest_version`; a full-lane move to `planned` or `implementing` is refused with the forceable refusal `plan_unchecked` while the plan has a `plan_source_missing` or `plan_reuse_missing`

## Constraints and non-goals

- Standard library only. The checks read files with the bounded reader and never open a secret file (CLI-PROJECT-AC03).
- The knowledge step itself (what to write) is the skills' job. The CLI only checks sources and records that the step ran.
- Non-goal: checking that a cited line says what the knowledge line claims.

## Glossary

- **Knowledge file**: a Markdown file under `.specone/knowledge/`.
- **Pattern**: one "how we do X here" entry with one canonical `file:line` and the helper to reuse.

## Open questions

## History

- 2026-12-02: Created for the owner plan 2026-12-02 (PROGRESS sections C3, C4 and C5).
- 2026-12-02: Added for the owner plan 2026-12-02 (PROGRESS sections C.3 and C.5, recheck round 2): AC05, the plan's `reuse:` lines cite real code and every code task says `reuse:` or `new pattern:`.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS sections C.3, C.4 and C.5, recheck round 3): AC02 masks secret values and refuses a record while a source is missing; AC03 counts only a record since the last move into `verifying` and refuses done on a missing source; AC05 the plan guard refuses an unchecked plan (`plan_unchecked`).
- 2026-12-02: ACs approved by the product owner (akmamun): "approve CLI-KNOWLEDGE and accept follow-up recommendations".
- 2026-12-13: Amended by FIX-BATCH: for specs in `done` or `cancelled`, a
  missing `reuse:` citation is the warning `plan_source_stale`.
- 2026-12-18: Done (full lane). See changes/2026-12-18-cli-knowledge.md.
- 2026-12-23: STATE-SIZE (draft) adds a 10,000-character limit to AC02's texts; the AC text here changes only through `specone amend` and the owner's approval once STATE-SIZE is approved.
- 2026-12-23: CLI-KNOWLEDGE-AC02 amended: STATE-SIZE: text and title limits, run trimming, size refusal
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-knowledge.md.
