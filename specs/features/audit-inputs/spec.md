---
id: AUDIT-INPUTS
title: Audit reads every input it is given and reports it safely
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/audit.py, plugin/cli/src/specone/stack/python.py, plugin/cli/src/specone/stack/locks.py]
test: make -C ../.. test-spec SPEC=AUDIT-INPUTS
tests: [plugin/cli/tests/]
depends_on: [CLI-AUDIT, FIX-DEPS-INIT, GO-AUDIT, CLI-HARDENING, SCHEDULED-AUDIT, SECURITY-NEXT]
last_reviewed: 2026-12-24
---

# Audit reads every input it is given and reports it safely

## Purpose

A command check of `specone audit` found seven gaps. An npm alias is sent to OSV under its local alias name, so its advisories are missed. Included `requirements.txt` files and URL lines are dropped without a word. A `--sarif` path that is a folder crashes after the OSV calls, and any project file, such as `package.json`, can be replaced by the report. The `--issue` text can pass its 60,000-character cap. An `[[apps]]` path that does not exist gives a clean-looking result. Text output prints line breaks from OSV data as new lines. A Go fix version lacks its `v`, so `go get` refuses it. This spec fixes each gap. Nothing else in audit changes.

## Users and scenarios

- A Node project installs `minimist` under the alias `aliased`; audit checks `minimist` and finds its advisories.
- A Python project splits pins into `requirements/base.txt`, included with `-r`; audit checks those pins.
- A developer types `--sarif reports` where `reports` is a folder; audit refuses at once, before any network call.
- A developer types `--sarif package.json` by mistake; audit refuses and the manifest is unchanged.
- The weekly audit issue of a large project always fits GitHub's issue body limit.
- A config names an app folder that was renamed; audit says the folder is missing.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Advisories of an npm alias found (fixture `aliased` = `minimist@0.0.8`) | 0 | 2 (both minimist advisories) |
| Alias names sent to OSV | 1 | 0 |
| Pins in a `-r` included file checked (fixture `req2`) | 0 of 1 | 1 of 1 |
| URL or VCS requirement lines with no row or warning | 1 | 0 |
| `--sarif` path cases that end in an internal error | 2 (folder, under a file) | 0 |
| OSV calls made before a refused `--sarif` path | all | 0 |
| Non-specone files `--sarif` overwrites | any | 0 |
| Longest `--issue` text (3,000 advisories) | 60,275 | at most 60,000 |
| Missing `[[apps]]` folders with no warning | 1 | 0 |
| Text output lines started by OSV data | 1 per line break | 0 |
| Go module fix commands `go get` refuses | all | 0 |

## Requirements

- When a `package-lock.json` entry records a real package `name`, the system shall query OSV with that name and never send the alias.
- When a requirements file includes another with `-r`, the system shall read the included file, or warn naming the file it could not read.
- When a requirements line is a URL or VCS reference, the system shall list it as not checkable, or warn when it has no name.
- When `--sarif` names a path that cannot be written as a new specone report, the system shall refuse before any OSV call.
- When `--issue` builds its text, the system shall keep the whole text at or under 60,000 characters.
- When an `[[apps]]` path is not a folder, the system shall warn naming the app and the path.
- When audit prints text, the system shall keep each item on one line.
- When a Go module advisory has a fixed version, the system shall write the upgrade version with a leading `v`.

## Acceptance criteria

### AUDIT-INPUTS-AC01: An npm alias is checked under its real name

- **Given** a `package.json` with `"aliased": "npm:minimist@0.0.8"` and a v3 `package-lock.json` entry `"node_modules/aliased": {"name": "minimist", "version": "0.0.8", "resolved": "https://registry.npmjs.org/minimist/-/minimist-0.0.8.tgz"}` (or the same entry in `npm-shrinkwrap.json`, or a `bun.lock` key `"aliased": ["minimist@0.0.8", "", {...}, "<integrity>"]`: MORE-LOCKFILES)
- **When** `specone audit --json` runs with a fake OSV that records every query
- **Then** OSV gets the query `("minimist", "0.0.8")` and never a query or text with `aliased`
- **And** each advisory and `packages` row names `minimist` and `version` `0.0.8`, with `alias` `aliased`; the text output and the `--issue` row read `minimist (installed as aliased)`, and the fix text reads `upgrade minimist (installed as aliased) to <version> (<advisory ID>)`
- **And** an alias whose lock entry is not a registry one, or is private, is still handled as today (not checkable or withheld); an entry without `name`, or with `name` equal to its folder, is queried by its folder as today

### AUDIT-INPUTS-AC02: Included requirements files are read or named

- **Given** a `requirements.txt` with `-r requirements/base.txt`, `--requirement more.txt`, `-r missing.txt`, `-r ../../outside.txt` and `jinja2==2.11.2`; `base.txt` holds `urllib3==1.26.4` and `-r ../requirements.txt` (a cycle)
- **When** `specone audit --json` and `specone stack detect --json` run
- **Then** `urllib3 1.26.4` is checked and listed by `stack detect` with source `requirements/base.txt`, its own line number and the group of the file that includes it; `jinja2` is checked as before
- **And** each file is read once, so the cycle ends and no dependency is listed twice
- **And** a warning `requirements_include_unread` names the including file and line and the include as written (a URL include as `<URL>`, never its text, as AC03 requires), for `missing.txt`, for the path outside the project root, and for a URL include; none of them is opened or fetched
- **And** an include whose name or path is on the secret list (specone's secret patterns plus `[secrets] files`) gets the same warning and is never opened: it counts as unreadable, so the app is private and its packages are not sent to OSV
- **And** an include path resolves from the folder of the file that names it

### AUDIT-INPUTS-AC03: URL and VCS requirement lines are listed, not dropped

- **Given** a requirements file with `url-pkg @ https://host.example.com/p.whl`, `-e git+https://host.example.com/r.git#egg=vcs-pkg`, `git+https://host.example.com/s.git` and `-e .`
- **When** `specone audit --json` runs
- **Then** `url-pkg` and `vcs-pkg` are `not_checkable` rows by name only, with reason `not a registry version` and `constraint` null, and are never sent to OSV
- **And** the unnamed `git+https://...` line gives the warning `requirement_unnamed` naming the file and line, with no URL text
- **And** `-e .`, other local editable paths and bare local archive paths (`./dist/p.whl`) are skipped as local code, with no row and no warning; `name @ file:...` is a `not_checkable` row by name like a URL line
- **And** no output holds the URL, its host or user info

### AUDIT-INPUTS-AC04: A bad `--sarif` path is refused before any network call

- **Given** a project and `--input` with valid findings
- **When** `specone audit --sarif <path> --input <file> --json` runs with `<path>` an existing folder, a path under an existing file (`index.js/x.sarif`), or `-`
- **Then** it exits 2 with a message that names the path and the reason (`is a folder`, `a parent is a file`, or `--sarif needs a file path; it does not write to stdout`)
- **And** no OSV call is made and nothing is written

### AUDIT-INPUTS-AC05: `--sarif` overwrites only a report specone wrote

- **Given** an existing file at `<path>` inside the project
- **When** `specone audit --sarif <path> --input <file> --json` runs
- **Then** the file is replaced only when it is a JSON SARIF log whose `runs[0].tool.driver.name` is `specone`
- **And** any other file (for example `package.json`, an empty file, a SARIF log of another tool, a file over 1 MB or one that cannot be read) is refused with exit 2, the message `<path> exists and is not a specone SARIF report; pick another path or delete it`, no OSV call, and the file unchanged

### AUDIT-INPUTS-AC06: The issue text never passes 60,000 characters

- **Given** a fake OSV that returns 3,000 advisories with fixed versions, and another run with 900 advisories with 200-character cells
- **When** `specone audit --issue --json` runs
- **Then** `len(issue)` is at most 60,000, counting the counts line, the table, the cut line, the "How to fix" section and every fix command
- **And** the table is cut with `... and <N> more; run specone audit locally`, where `<N>` is the number of rows left out, and the fix commands are those of the shown rows only

### AUDIT-INPUTS-AC07: A missing `[[apps]]` folder gives a warning

- **Given** `.specone/config.toml` with `[[apps]] name = "zz"` and `path = "nowhere"`, where `nowhere` does not exist, and a second app whose path is a file
- **When** `specone audit --json` runs
- **Then** each gives the warning `app_missing` with the app name and the message `<name>: [[apps]] path <path> is not a folder; fix the path in .specone/config.toml`
- **And** the text output prints it as `warning: app_missing: ...`, and the exit code is unchanged (0)

### AUDIT-INPUTS-AC08: Text output keeps each item on one line

- **Given** a fake OSV record whose `fixed` value is ``4.99.0|`x\n## injected``, and whose summary holds `\r`, an ESC sequence and a U+202E character
- **When** `specone audit` runs without `--json`
- **Then** every line break and every other control character (C0, DEL, C1, and the Unicode bidi controls) in a value from OSV, a manifest or a lockfile is printed as a space, so each advisory, row, upgrade and `next` line stays one line and no escape sequence reaches the terminal
- **And** `--json` output keeps the values as OSV gave them

### AUDIT-INPUTS-AC09: Go module upgrades keep the `v`

- **Given** a Go app requiring `golang.org/x/text v0.3.0`, and an OSV advisory fixed in `0.3.8`
- **When** `specone audit --json` runs
- **Then** the advisory's and package row's `upgrade_to` is `v0.3.8`, and the text, `next`, the `--issue` fix command and the SARIF fix read `upgrade golang.org/x/text to v0.3.8`
- **And** the advisory's `fixed` list keeps OSV's `0.3.8`; a fixed value that already starts with `v` gets no second one
- **And** Go standard library rows (AUDIT-GO-STDLIB) keep their versions without `v`

## Constraints and non-goals

- Refuse overwriting a file that is not a specone SARIF report, although Semgrep, Trivy and Bandit overwrite? Recommended: refuse (AC05); the path is inside the project, so a typo can replace a source file. Decided: the recommended answer (owner, 2026-12-23).
- Add the optional `alias` key so the fix command names how the package is installed? Recommended: yes (AC01); without it `/specone:fix upgrade minimist` would add a second package instead of upgrading the alias. Decided: the recommended answer (owner, 2026-12-23).

- Similar tools (Semgrep `--sarif-output`, Trivy `--output`, Bandit `-o`) overwrite the output file. specone refuses instead (AC05), because its path is inside the project, where a typo can replace a source file. A user who wants a new report deletes the old non-specone file first.
- `alias` (AC01) is a new optional key of advisory and `packages` rows in `audit-1.schema.json`, present only for an aliased npm package. The schema version stays 1; `docs/cli-json.md` describes it.
- Included requirements files follow pip's rule: a `-r` path is relative to the file that names it. `-c` constraints files are not read: they add no packages.
- Includes are read only from inside the project root, with the same secret-name and size limits as other manifests (CLI-HARDENING-AC04). URL includes are never fetched.
- pnpm, yarn 1, yarn berry and no-lockfile aliases are already listed as not checkable and do not change.
- Cleaning text (AC08) uses the same rule as the `--issue` cells: a line break or control character becomes a space. JSON and SARIF are escaped by their encoders and do not change.
- The new warnings use the existing `warnings` item shape (`code`, `app`, `files`, `message`); `files` holds the including requirements file (AC02, AC03) or is empty (AC07).
- Each test names its AC ID and uses a fake OSV; no test calls the network.
- Out of scope: the other minor findings of the same check (review CLI tracebacks, wording, BOM input), which other v0.32 specs own.
- A private index (`-i`, `--index-url`, `--extra-index-url`) in an included file is AUDIT-PRIVATE-AC02's rule, which covers every requirements file the stack reads; this spec only makes the stack read included files and does not restate that rule.
- Warning order: `requirements_include_unread`, `requirement_unnamed` and `app_missing` are detection warnings, so they come first in the one order AUDIT-PRIVATE and AUDIT-SAFE-INSTALL set; no new order is defined here.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
- No new dependency.
- Amends, through `specone amend` and the owner's approval once this spec is approved: CLI-AUDIT-AC01 (aliases by real name, included files, URL rows, `app_missing`, one-line text), CLI-AUDIT-AC02 and CLI-HARDENING-AC01 (folder, file-parent and `-` refusals; "any other path ... new or existing" becomes "new, or a specone SARIF report"), CLI-AUDIT-AC03 and GO-AUDIT-AC01 (Go `upgrade_to` with `v`), FIX-DEPS-INIT-AC01 (`-r` includes), SCHEDULED-AUDIT-AC03 and SECURITY-NEXT-AC03 (the 60,000 cap counts the "How to fix" section). Each has a History line now.

## Glossary

- **npm alias**: a dependency installed under another name, written `"<alias>": "npm:<real>@<version>"` in `package.json`.
- **Include**: a `-r <file>` or `--requirement <file>` line that pulls another requirements file in.
- **VCS line**: a requirement installed from a git (or other version control) URL, such as `git+https://...`.
- **specone SARIF report**: a SARIF log whose tool driver name is `specone`, as `specone audit --sarif` writes it.

## Open questions


## History

- 2026-12-23: Created (fix: audit input gaps from the v0.32 command check).
- 2026-12-23: Revised after spec review: exact alias fix text, `stack detect` and group for includes, local paths, `app_missing` scope.
- 2026-12-23: Redundancy pass: "as today" And-lines cut (AC04 new parents, AC05 CLI-HARDENING order, AC06 under-cap text, AC07 stack/init, AC09 `upgrade_major`) and AC01 workspace repeat cut; private index in included files and warning order referred to AUDIT-PRIVATE and AUDIT-SAFE-INSTALL.
- 2026-12-23: Open questions closed: the owner accepted every recommended answer (2); moved to Constraints.
- 2026-12-23: MORE-LOCKFILES (draft) changes AC01: npm aliases are also read from `npm-shrinkwrap.json` and `bun.lock`; the AC text here changes only through `specone amend` and the owner's approval once MORE-LOCKFILES is approved.
- 2026-12-23: AUDIT-INPUTS-AC01 amended by MORE-LOCKFILES (built): npm aliases are also read from `npm-shrinkwrap.json` and `bun.lock`.
- 2026-12-23: AUDIT-INPUTS-AC01 amended: amended by MORE-LOCKFILES (npm-shrinkwrap.json, bun.lock and pylock.toml are read)
- 2026-12-23: AUDIT-INPUTS-AC02 amended: AUDIT-INPUTS-AC02 amended (owner 2026-12-23): a URL include is shown as <URL> (AC03); an include on the secret list (secret patterns plus [secrets] files) is never read and counts as unreadable, so the app is private and its packages are not sent to OSV.
- 2026-12-23: Front matter `test` changed from `make check` (no Makefile in the app folder) to `make -C ../.. test-spec SPEC=AUDIT-INPUTS` (v0.32 final audit); needs the owner's re-approval. AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-audit-inputs.md.
