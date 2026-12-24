---
id: CLI-HARDENING
title: CLI hardening from the v0.21.0 audit
status: active
owner: akmamun
app: cli
code: [.github/workflows/ci.yml, docs/cli-json.md, docs/schemas/init-1.schema.json, plugin/cli/src/specone/audit.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/init.py, plugin/cli/src/specone/map.py, plugin/cli/src/specone/metrics.py, plugin/cli/src/specone/secrets.py, plugin/cli/src/specone/stack/cmd.py, plugin/cli/src/specone/stack/go.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/upgrade.py, plugin/cli/src/specone/workflow.py]
tests: []
depends_on: [CLI-AUDIT, CLI-METRICS, CLI-STATE, CLI-FINDINGS, CI-HYGIENE, GO-STACK]
last_reviewed: 2026-12-24
---

# CLI hardening from the v0.21.0 audit

## Purpose

The final audit before v0.21.0 found one way to hide open review blockers,
several crashes on hand-edited specone files, reads that skip the bounded
reader, values that can break a spec's front matter, CI that can pass when
its change check fails, a flaky test fixture, and local home paths stored in
committed run output. This spec fixes them. Only the stored run output
(AC08) changes in a normal run.

## Users and scenarios

- An agent or user runs `specone audit --sarif <path>`, `specone new`,
  `specone metrics`, `specone findings` or `specone stack detect`.
- A file specone owns was edited by hand, or is damaged.
- A pull request runs CI.

## Requirements

- When `specone audit --sarif` names a file specone owns, the system shall
  refuse it.
- When a specone-owned JSON file has a wrong shape, the system shall report
  it with a message naming the file, not crash.
- When specone reads a file it owns or a file the user names, it shall use
  the bounded reader.
- When `specone new` gets a value with a line break, it shall refuse it.
- When two specs share an ID, a state change for that ID shall be refused.
- When `stack detect` writes the config test line, the file shall stay valid
  TOML in the app's table.
- When a test run is recorded, its stored output shall not hold the project
  root or the home folder path.
- When the CI change check fails, the OS test steps shall still run.
- When tests copy specone's files, a concurrent write shall not fail them.
- When a go.mod `go` line is not a version, it shall be dropped with a
  warning.

## Acceptance criteria

### CLI-HARDENING-AC01: audit --sarif never overwrites a specone file

- **Given** a project with a spec
- **When** `specone audit --sarif <path>` names a spec's `review.sarif`,
  `state.json`, `metrics.json` or `spec.md`, any path under the specs folder
  or `.git/`, or any path under `.specone/` except `.specone/reports/`
- **Then** it exits 2 with a message naming the path, and the file is
  unchanged
- **And** a path under `.specone/reports/` (SKILL-SECURE) and any other path
  inside the project are written as before, new, or a specone SARIF report
- **And** when the specs folder is the project root, only the four spec file
  names above and `.git/` and `.specone/` (outside `reports/`) are refused
- **And** an existing file is overwritten only when it is a specone SARIF
  report, and a folder, a path under a file and `-` are refused, before any
  OSV call (AUDIT-INPUTS-AC04, AC05)

### CLI-HARDENING-AC02: Damaged specone files give a clean error

- **Given** a spec whose `metrics.json` has an entry that is not an object, a
  tokens entry without a whole-number `value` of 0 or more, or a `step` that
  is not text; a `state.json` whose history or runs hold a non-object item;
  or a `review.sarif` finding without a text `summary` or with a `waiver` or
  `accepted` that is not an object
- **When** `specone metrics record`, `specone metrics add`, `specone next`,
  `specone findings waive` runs on it
- **Then** it exits 1 with a message naming the file, and never prints
  `internal error`
- **And** `specone init` and `specone next` on a `metrics.json` or
  `state.json` nested deeper than Python can parse give the same clean error

### CLI-HARDENING-AC03: Numbers stay finite and capped

- **Given** stored metrics or summary values that are floats above 10^15, a
  tokens value like `1e999`, or the literals `NaN`, `Infinity` or
  `-Infinity` in a hand-edited file
- **When** `specone metrics record` or `specone metrics summary --json` runs
- **Then** no output and no written file holds `Infinity` or `NaN`; such a
  value is a bad value as METRICS-BASELINE's Constraints define it (the spec
  is listed in `unreadable` by `metrics summary`; `metrics record` exits 1
  naming the file)

### CLI-HARDENING-AC04: Bounded reads

- **Given** `specone findings add --input <file>`, `specone audit --input
  <file>`, the one-time upgrade of state and metrics files, `specone map
  --fill` and the `.gitmodules` read in `specone init`
- **When** the file is a symlink, not a regular file, or over 1,000,000 bytes
  (`secrets.MAX_TEXT_BYTES`)
- **Then** `findings add`, `audit` and `map --fill` exit 1 with a message
  naming the file; `specone init` treats a refused `.gitmodules` as missing;
  the upgrade skips a refused file with a warning naming it
- **And** `--input -` (stdin) is read as before, up to the same limit
- **And** `specone map --fill` keeps a CRLF `spec.md` CRLF

### CLI-HARDENING-AC05: One-line values in new specs

- **Given** `specone new <ID> --title <t> [--owner <o>] [--app <a>]`
- **When** the title (after trimming), owner or app holds any line break that
  Python's `str.splitlines` splits on (`\n`, `\r`, `\x0b`, `\x0c`, `\x85`,
  `\u2028`, `\u2029`)
- **Then** it exits 2 and writes no file
- **And** an ID that ends with a line break is refused like any other invalid
  ID (exit 1, no file)

### CLI-HARDENING-AC06: Duplicate spec IDs are refused

- **Given** two spec folders whose `spec.md` have the same `id`
- **When** any command that takes one spec ID or folder name runs for that
  ID, read-only or not (among others `specone state get|set`, `next <ID>`,
  `context`, `testrun`, `findings add|waive|list|scope`, `metrics
  record|add`, `lane`, `handoff`, `branch`, `knowledge record` and `map
  --fill`)
- **Then** it exits 1 naming both folders and changes nothing; commands that
  take a list of IDs or none (`validate`, `trace`, `status`, project-wide
  `next`) do not refuse (INPUT-ROBUST-AC03)

### CLI-HARDENING-AC07: The config test line lands in its table

- **Given** a `.specone/config.toml` where a comment line comes before the
  next `[[apps]]` table, a multi-line array whose lines start with `[`, or
  CRLF line ends
- **When** `specone stack detect --app <app> --test-command <cmd>` writes the
  `test` line
- **Then** the line is written after the last key of the app's table (not
  after a comment), the file still parses as TOML (else nothing is written
  and it exits 1), and CRLF line ends are kept

### CLI-HARDENING-AC08: Stored run output holds no local paths

- **Given** a test run whose command or output names files under the project
  root or the user's home folder
- **When** `specone testrun` stores the run
- **Then** in the stored `command` and `output_tail` the project root is
  written as `<project>` first, then the home folder as `~`; masking runs on
  the full output before the tail is cut, and only a whole path prefix
  matches (followed by a path separator or the end), so `<root>2` is not
  changed
- **And** the exit code and the collection-error check use the raw output

### CLI-HARDENING-AC09: CI runs the OS tests unless the event is a pull request

- **Given** `.github/workflows/ci.yml`
- **When** its `os-tests` job is read
- **Then** every step after checkout has
  `if: github.event_name != 'pull_request'`, and the job has no `needs`
  and no job-level `if:`, so any event other than `pull_request` runs the
  tests (fail closed, CI-SPEED-AC01)

### CLI-HARDENING-AC10: Tests copy the tracked files

- **Given** the test helper `copy_specone`
- **When** it runs with an untracked file under `plugin/` and a tracked file
  deleted from the working tree
- **Then** the copy holds exactly the paths `git ls-files plugin/` lists that
  exist, with their working-tree content; the untracked file is absent, and
  the missing file raises no error

### CLI-HARDENING-AC11: The Go version is checked

- **Given** a `go.mod` whose `go` value does not match `[A-Za-z0-9.+-]+`, is
  empty, or is over 64 characters
- **When** stack detection reads it
- **Then** the value is dropped with a `manifest_invalid` warning that names
  the line and not the value

## Constraints and non-goals

- No new dependency. Normal runs, outputs, exit codes and golden files stay
  the same, except the stored `command` and `output_tail` (AC08).
- Since the INPUT-ROBUST amendment, AC06 covers every command that takes
  one spec ID, read-only ones such as `context` included. A damaged `state.json` or `metrics.json` (AC02) also gives the
  clean error in other commands that load it, such as `specone status`.
- AC09 changes CI-HYGIENE-AC02 in effect; CI-HYGIENE gets a History line and
  its test is updated (owner, 2026-12-13).
- AC08: a one-time scrub of the existing committed `state.json` files is
  done by the owner (state.json is written only by the CLI).
- Not changed: `approve.py`'s raw `--is-inside-work-tree` compare (correct);
  the owner-run `findings waive` command keeps its quoted `--reason`.

## Glossary

- **Bounded reader:** the CLI helper that refuses symlinks and non-regular
  files and reads at most a fixed number of bytes (`secrets.read_bounded`).
- **SARIF:** the JSON report format specone uses for findings
  (`review.sarif`) and audits.
- **`output_tail`:** the last part of a test run's output stored in
  `state.json`.
- **`manifest_invalid`:** the stack detection warning for a file that cannot
  be read as expected.
- **Collection error:** a test run that did not load its tests, so it is not
  a valid red run.

## Open questions

## History

- 2026-12-13: Created from the v0.21.0 final audit (owner: two fix specs in
  v0.21, CI fails closed, mask and scrub home paths).
- 2026-12-13: Spec review applied (`.specone/reports/` stays writable; command masked too; exact limits and commands).
- 2026-12-13: Task review: Constraints say the clean error reaches every command that loads a damaged record.
- 2026-12-13: Done (full lane); change note changes/2026-12-13-cli-hardening.md.
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC01 (a folder, a path under a file and `-` are refused; an existing file is overwritten only when it is a specone SARIF report). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: To be amended by INPUT-ROBUST (owner 2026-12-23, every fix in v0.32): AC06 every command that takes one spec ID refuses a duplicate ID, read-only commands included.
- 2026-12-23: CLI-HARDENING-AC06 amended: INPUT-ROBUST: robust input and clear errors
- 2026-12-23: CLI-HARDENING-AC01 amended: amended by AUDIT-INPUTS (v0.32 audit input fixes)
- 2026-12-23: Constraints line on AC06 brought in line with the amended AC06 (review F1).
- 2026-12-23: Amended by CI-SPEED-AC01: CLI-HARDENING-AC09: the `os-tests` steps run unless the event is `pull_request`; there is no `changes` job. Applies only through `specone amend` after the owner approves CI-SPEED. AC text unchanged.
- 2026-12-23: CLI-HARDENING-AC09 amended by CI-SPEED-AC01: the `os-tests` steps run unless the event is `pull_request`; there is no `changes` job.
- 2026-12-23: CLI-HARDENING-AC09 amended: CI-SPEED-AC01: the os-tests steps run unless the event is pull_request; no changes job
- 2026-12-23: CLI-HARDENING-AC02 amended: WAIVE-ONE: findings accept removed; an old `accepted` record is still checked when read
- 2026-12-23: CLI-HARDENING-AC06 amended: WAIVE-ONE: findings accept removed
- 2026-12-23: CLI-HARDENING-AC02, CLI-HARDENING-AC06 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-24: Done (full lane); change note changes/2026-12-24-cli-hardening.md.
