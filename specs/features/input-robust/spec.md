---
id: INPUT-ROBUST
title: Robust input and clear errors
status: active
owner: akmamun
app: [cli, action]
code: [plugin/cli/src/specone/project.py, plugin/cli/src/specone/spec.py, plugin/cli/src/specone/status.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/map.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/cli.py, plugin/cli/src/specone/init.py, review/src/specone_review/inputs.py, review/src/specone_review/event.py, review/src/specone_review/cli.py, docs/cli-json.md, docs/schemas/]
test: make -C ../.. test-spec SPEC=INPUT-ROBUST
tests: [plugin/cli/tests/test_input_robust.py, review/tests/test_input_robust.py]
depends_on: [CLI-CORE, CLI-PROJECT, CLI-HARDENING, CLI-WORKFLOW, CLI-INIT, CLI-STATE, CLI-MAP, CLI-FINDINGS, CLI-CONTEXT, ACTION-IO]
last_reviewed: 2026-12-24
---

# Robust input and clear errors

## Purpose

A command check of specone 0.31.0 found small input and message bugs. A spec or config saved with a UTF-8 BOM (byte order mark, common from Windows editors) is not read. One spec with a bad `id` stops `status` and `next` for the whole project, and specs that cannot be read vanish from `status` with no word. A copied spec folder with the same `id` is refused by some commands and silently picked by others. A few commands accept input they cannot handle or print a message that names the wrong cause. The review Action prints a Python traceback for two bad inputs. This spec fixes each one so the user gets a clean result or one clear error that names the file or input and the fix.

## Users and scenarios

- A Windows user saves `spec.md` or `.specone/config.toml` in an editor that adds a BOM; specone reads it as if the BOM were not there.
- A user copies `specs/features/login/` to `specs/features/login-v2/` to start a new spec; `specone status` and `next` keep working and say which file to fix.
- An agent runs `specone --version --json` or `specone --json` and gets one JSON document.
- A maintainer sets a bad `max-files` in the review workflow and sees which input is wrong instead of a traceback.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Findings of the command check this spec covers that still reproduce | 18 | 0 |
| Inputs of this spec that end in "internal error" or a Python traceback (5,000-digit `max-files`, three bad event payload shapes) | 4 | 0 |
| Specs `status` leaves out without a warning | any | 0 |
| Per-spec commands that silently pick one of two specs with the same `id` | 5 or more | 0 |

## Requirements

- When `spec.md` or `.specone/config.toml` starts with a UTF-8 BOM, the system shall read it as if the BOM were absent.
- If `specone status` or `specone next` cannot show a spec file, then the system shall warn about it, naming the file, and go on with the other specs.
- If two spec files have the same `id`, then the system shall make every command that takes that spec ID exit 1 naming both folders.
- If an input is one the command cannot handle, then the system shall refuse it with a message that names the input and the real cause.

## Acceptance criteria

### INPUT-ROBUST-AC01: A leading BOM is ignored

- **Given** a project whose `.specone/config.toml` and one `spec.md` start with the bytes `EF BB BF` (a UTF-8 BOM), with CRLF or LF line ends
- **When** `specone validate`, `status`, `next`, `context <ID>` and `map --fill <ID>` run
- **Then** each command reads both files as if the BOM were absent: the config's settings apply and the spec's front matter, `id` and ACs are found, with no `frontmatter_missing` or "invalid TOML" error
- **And** the spec's approval hash is the hash of the text without the BOM, so adding or removing a BOM alone never makes an approval stale
- **And** a command that rewrites the spec (such as `map --fill`) changes nothing in it but its own edit; it may drop the BOM
- **But** a BOM in the middle of a file, or a UTF-16 file, is not changed by this AC: a UTF-16 `spec.md` stays the `not_utf8` failure it is today

### INPUT-ROBUST-AC02: One broken spec does not stop status and next

- **Given** a project with good specs plus one spec each with `id: lower`, with no `id`, with an unreadable or non-UTF-8 `spec.md`, and with a `spec.md` over 1 MB
- **When** `specone status` and project-wide `specone next` run, with and without `--json`
- **Then** both exit 0 and show the good specs as before
- **And** `specone.status/1` gets a `warnings` list and `specone.next/1` uses its existing `warnings` list: one `spec_unreadable` warning per broken spec, with `file` (the `spec.md` path) and a message naming the cause (`invalid spec id 'lower'`, `no id`, `larger than 1 MB`, `not valid UTF-8`, `cannot read the file`) and the fix "run specone validate"
- **And** the text output prints one `warning: <file>: <cause>; run specone validate` line per broken spec
- **And** when two specs have the same `id`, `status` still lists both rows and adds one `spec_id_duplicate` warning naming both folders
- **And** with no broken spec, `specone.status/1` has no `warnings` key and the output is unchanged
- **And** a per-spec command given the folder of a spec with an invalid `id` (such as `specone next lower`) exits 1 with a message that names its `spec.md` path, not only "invalid spec id 'lower'"

### INPUT-ROBUST-AC03: A duplicate spec ID is refused by every per-spec command

- **Given** `specs/features/login/` and a copy `specs/features/login-copy/` whose `spec.md` both say `id: LOGIN`
- **When** any command that takes one spec ID or folder name runs for `LOGIN` or `login-copy`, read-only or not: among others `state get`, `next <ID>`, `context <ID>`, `findings list`, `findings scope`, `handoff`, `branch` (with and without `--dry-run`), `knowledge record` and `map --fill`
- **Then** it exits 1 with today's message "spec ID LOGIN is in more than one spec: <both folders>; give each a unique id" and writes nothing, as `state set`, `lane`, `metrics add` and `testrun` already do (CLI-HARDENING-AC06)
- **And** commands that take a list of IDs or none (`validate`, `trace`, `status`, project-wide `next`) do not refuse; `specone validate` keeps reporting `folder_name` and `ac_duplicate` as today

### INPUT-ROBUST-AC04: map --fill refuses front matter it cannot parse

- **Given** a spec whose front matter does not parse, for example `code: [src/calc.py` with no closing `]`
- **When** `specone map --fill <ID>` runs with new changed files on the spec branch
- **Then** it exits 1 with "<spec path>: front matter does not parse (<parse error>); fix it, then run specone map --fill <ID>" and leaves `spec.md` byte for byte unchanged

### INPUT-ROBUST-AC05: Two findings with the same key in one input are refused

- **Given** one `specone findings add <ID> --lens <lens>` input with two items that have the same lens, `slug`, `file` and `ac`
- **When** the command runs
- **Then** it exits 1 with one entry in `errors`, as for any other invalid item, naming both item numbers and the shared `slug` and `file` ("items 1 and 2 have the same slug `dup` and file `src/a.py`; give each a unique slug or report it once"), and writes nothing to `review.sarif` or `state.json`
- **And** two items that differ only in `ac`, `file` or `slug` are still both added

### INPUT-ROBUST-AC06: Usage messages name the real cause

- **Given** a project set up with specone
- **When** `specone testrun <ID> --phase red --cmd "<value>"` runs with an empty or blank value (`""` or `"   "`)
- **Then** it exits 2 with "--cmd is empty: give a test command, or leave out --cmd to use the spec's or app's test command" and runs nothing; an unset `--cmd` keeps today's behaviour
- **And** `specone state set <ID> blocked --question -` on a spec already in `blocked` exits 2 with "<ID> is already blocked; answer its question with `specone state set <ID> <state> --note -`", not "leaving blocked needs --note"
- **And** `specone --root <folder> next` (and any other command) where `<folder>` has no `.specone/config.toml` names only `<folder>`, never "or any parent folder", because `--root` does not search parent folders; without `--root` the message is unchanged

### INPUT-ROBUST-AC07: `--json` without a command and `--version --json` print one JSON document

- **Given** the specone CLI
- **When** `specone --version --json` runs, and when `specone --json` runs with no command
- **Then** each exits 0 and prints one `specone.version/1` document: `{"schema": "specone.version/1", "ok": true, "version": "<version>", "commands": [<command names in help order>]}`, with a schema file in `docs/schemas/` and a row in `docs/cli-json.md`
- **And** `specone --version` without `--json` still prints `specone <version>`, and `specone` alone still prints the help and exits 0

### INPUT-ROBUST-AC08: init and context say what they did

- **Given** a project whose config has `[[apps]] name = "web-app"` with `path = "web"`
- **When** `specone init --app web-app=api` runs
- **Then** it exits 0, leaves the existing app unchanged, and adds the warning `app_name_taken` (listed in the `init-1` schema's warning codes): "app web-app is already in [[apps]] with path web; --app web-app=api was not added; pick another name or change the path in .specone/config.toml"
- **And** `--app web-app=web` (same name, same path) adds no warning, as today
- **And** when `specone init` rewrites old record names (the files listed in `migrated`), its text output prints one `migrated <path>` line per file, as `--json` lists them (CLI-INIT-AC07)
- **And** when a spec's `app` is not in `[[apps]]`, `specone context` keeps listing the files under `.specone/knowledge/apps/<app>/` and its `app_unknown` warning says "app <name> is not in [[apps]] of .specone/config.toml (known apps: <list>), so its commands are not loaded; fix `app:` in the spec or add the app", without claiming its knowledge is not loaded

### INPUT-ROBUST-AC09: The review Action refuses bad input without a traceback

- **Given** the review Action CLI (`review/src/specone_review`)
- **When** `SPECONE_REVIEW_MAX_FILES` (or another whole-number input) holds more than 9 digits, such as 5,000 digits (no real limit needs more)
- **Then** it exits 2 with the invalid-input error that names the input and "a whole number of at least <n>", as for `-1` today (ACTION-IO-AC03)
- **And** an event payload file that is valid JSON but not an object, has a `pull_request` without `head`, `base` or their `sha`, or has a `number` that is not a whole number gives one line "specone-review: error: cannot read the event payload: <what is missing or wrong>" and exits 1, as an unreadable payload does today, with no traceback
- **And** `python3 -m specone_review.cli --version` prints the version, as the `specone-review` command does: the module has an `if __name__ == "__main__":` guard that calls `main()` and exits with its code

## Constraints and non-goals

- AC05: two findings with the same key in one input: refuse the input (exit 1 with `errors`) or keep the last one with a warning? Recommended: refuse, as every other invalid item is refused and nothing is lost silently. Decided: the recommended answer (owner, 2026-12-23).
- AC07: what should `specone --json` with no command print? Recommended: the same `specone.version/1` document as `--version --json` (version and command names), exit 0, matching `specone` alone. Decided: the recommended answer (owner, 2026-12-23).
- AC08: context with an unknown app: fix the warning text (knowledge files still load) or stop loading that folder's knowledge? Recommended: fix the text; loading the folder is harmless and useful. Decided: the recommended answer (owner, 2026-12-23).
- AC09: a malformed event payload: exit 1 like an unreadable payload, or exit 2 like an invalid input? Recommended: exit 1; the payload is the runner's file, not an input the user sets. Decided: the recommended answer (owner, 2026-12-23).

- Source: the verified command check of 0.31.0 (setup and flow groups, minor findings, and the review CLI minor of the audit group). Each finding was reproduced again in the code on 2026-12-23: BOM (`spec.py:327` decodes plain `utf-8`; `project.py:77` passes raw bytes to `tomllib`, which does not skip a BOM); bad id (`state.py:301` `check_id` raises inside `status_rows` and `next_for_project`); dropped specs (`status.py:96-97` ignores `_failures` and specs with no id); duplicates (`state.py:262`: only `writes=True` callers refuse); `map --fill` (`map.py:354-405` never checks `frontmatter_error`); findings (`findings.py:665-688` lets the second item overwrite the first); `--cmd` (`workflow.py:2186` treats `""` as unset); blocked (`state.py:1027-1029`); `--root` (`context.py:1748`); `--json` and `--version` (`cli.py:195`, `cli.py:311-313`); init (`init.py` text report has no `migrated` lines; `--app` with a taken name is skipped silently); context (`context.py:1643` message versus `knowledge_files` at `context.py:359`); review (`inputs.py:127` `int()` over 4,300 digits raises `ValueError`; `event.py:89-98` indexes the payload without checks; `cli.py` has no `__main__` guard).
- Defaults chosen (standard practice, see Open questions): duplicate findings are refused, not merged, as for any other invalid field; the new `specone.version/1` document serves both `--version --json` and `--json` with no command; the app_unknown fix changes the message, not what context loads; a malformed event payload keeps exit 1, the code of an unreadable payload, because it is the runner's file, not an Action input.
- BOM: only a leading UTF-8 BOM is stripped, the way Python's `utf-8-sig` codec does. Other encodings stay errors.
- Only the files named here change. No other config or spec reader is reworked. The audit `--input` BOM and the other findings of the check are in other v0.32 specs. A non-UTF-8 config, and limits, non-UTF-8 bytes and control characters in titles and free text, are STATE-SIZE's (AC03, AC07); this spec does not restate them.
- New JSON fields are additive: `warnings` in `specone.status/1` and the new `specone.version/1` schema. No existing field changes.
- No new dependency.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-CORE-AC01 (`--version --json` prints JSON) and CLI-CORE-AC02 (`--json` with no command exits 0), CLI-HARDENING-AC06 (every per-spec command refuses a duplicate ID, not only writes), CLI-WORKFLOW-AC06 (`status` gets `warnings`), CLI-INIT-AC03 (`--app` with a taken name warns). Each has a History line now.
- Tests name their AC IDs (`test_INPUT_ROBUST_AC01_...`).
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.

## Glossary

- **BOM**: the byte order mark `EF BB BF` some editors put at the start of a UTF-8 file.
- **Per-spec command**: a command that takes one spec ID or folder name as its argument.
- **Broken spec**: a `spec.md` that `status` cannot show: no `id`, an invalid `id`, unreadable, not UTF-8 or over 1 MB.

## Open questions


## History

- 2026-12-23: Created (owner 2026-12-23: every fix from the command check goes into v0.32).
- 2026-12-23: Spec review applied: findings exit code, duplicate-ID command list, per-spec bad-id message, same-name init case, schema enum, requirement form, digit cap.
- 2026-12-23: Redundancy pass: the non-UTF-8 config rule (Purpose, Requirement, AC01 And-line, outcome counts) moved to STATE-SIZE-AC07 only.
- 2026-12-23: Open questions closed: the owner accepted every recommended answer (4); moved to Constraints.
- 2026-12-23: INPUT-ROBUST-AC02 amended: INPUT-ROBUST-AC02 amended (owner 2026-12-23, review finding F1): with no warnings, status --json has no warnings key; the code already does this and FAST-STATUS-AC02 outputs stay.
- 2026-12-23: Front matter `test` changed from `make check` (no Makefile in the app folder) to `make -C ../.. test-spec SPEC=INPUT-ROBUST` (v0.32 final audit); needs the owner's re-approval. AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-input-robust.md.
