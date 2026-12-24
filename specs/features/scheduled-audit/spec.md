---
id: SCHEDULED-AUDIT
title: A weekly dependency check in GitHub Actions
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-AUDIT, CLI-INIT]
last_reviewed: 2026-12-24
---

# A weekly dependency check in GitHub Actions

## Purpose

`specone audit` finds known vulnerabilities in a project's dependencies, but only when someone runs it. A user who wants it to run on a schedule should be able to turn that on once and then hear about new advisories, in any AI tool; it is free for public repositories and uses Actions minutes in private ones. Scheduled AI code scans are not part of this (owner decision, 2026-12-22: they belong to the separate security product).

## Requirements

- When the user asks for it, the system shall add a GitHub Actions workflow that runs `specone audit` every week and on demand.
- When the scheduled check finds advisories, the system shall keep one open issue that lists them; when it finds none, the system shall close that issue.
- When setup runs in a GitHub project, the system shall offer the schedule once.

## Glossary

- **Audit workflow**: `.github/workflows/specone-audit.yml`, written by `specone init --audit-schedule`; its first line is `# written by specone <version>`.
- **Audit issue**: the one open issue with the label `specone-audit` opened by `github-actions[bot]`.
- **Advisory**: a known vulnerability that OSV (the open source vulnerability database `specone audit` asks) lists for a dependency version.
- **`workflow_dispatch`**: GitHub's "Run workflow" button; **cron**: the weekly schedule.

## Acceptance criteria

### SCHEDULED-AUDIT-AC01: init adds the workflow only when asked

- **Given** a project
- **When** `specone init --audit-schedule` runs
- **Then** it writes the audit workflow (making `.github/workflows/` when missing), listed in its planned files; with `--dry-run` it writes nothing
- **And** an existing file without specone's first line is left as it is, with the warning `audit_workflow_exists`; one written by an older specone version is left too, with the warning `audit_workflow_outdated` that says to delete it and run the command again; one written by the same or a newer version is kept as it is, with no warning
- **And** `specone init` without `--audit-schedule` never writes or changes that file

### SCHEDULED-AUDIT-AC02: The workflow is safe by default

- **Given** the audit workflow
- **When** it is read
- **Then** it runs on `schedule` (cron `17 6 * * 1`) and `workflow_dispatch` only, with `concurrency` group `specone-audit` and `cancel-in-progress: false`
- **And** its `permissions` are `contents: read` and `issues: write` only; every `uses:` is pinned to a full commit SHA; `actions/checkout` has `persist-credentials: false`; it installs specone with `pip install "git+https://github.com/visieai/specone.git@v<version>#subdirectory=plugin/cli"` for the version that wrote it; no `${{ }}` expression is inside a `run:` script; no secret other than the job's `GITHUB_TOKEN` is used
- **And** a step runs `specone audit --issue --json`; the job fails, and changes no issue, when that command fails; it finds the audit issue only by the label `specone-audit` and the author `github-actions[bot]`; with advisories it creates that issue (label created when missing) or edits its body, always with `--body-file`; with none, and at least one package checked, it closes the open audit issue with a comment that holds the counts line; with nothing checked it changes no issue

### SCHEDULED-AUDIT-AC03: `specone audit --issue` writes the issue text

- **Given** `specone audit --issue` (new option)
- **When** it runs
- **Then** it prints Markdown: a line with the number of packages checked and the number that could not be checked, then one table row per advisory with package, version, advisory ID and fixed version (`none` when OSV gives none); with no advisories, the line `No known advisories.`; advisories with a stored waiver (WAIVER-STORE-AC02) are left out of the table and counted in the line `<N> waived in .specone/audit-waivers.toml until their dates.` when N > 0, and with every advisory waived the table gives way to `No known advisories.` plus that line; with `--json` the payload also has `issue` (that Markdown)
- **And** every cell has `|` escaped and line breaks replaced by spaces, and package names and IDs are in backticks; when the whole text (the "How to fix" section included) would pass 60,000 characters the table is cut with the line `... and <N> more; run specone audit locally`; the exit code is the same as without `--issue`

### SCHEDULED-AUDIT-AC04: Setup offers it once

- **Given** the init skill in a project with a `.github` folder or a GitHub `origin` remote, no audit workflow and no `[audit] schedule` key in `.specone/config.toml`
- **When** it sets the project up when the user runs it directly (not the automatic setup on a first `/specone:spec` or `/specone:fix`, which asks nothing about CI and ends with one line naming the init skill for the CI checks)
- **Then** it asks once "Add a weekly dependency check in GitHub Actions?" with `yes` as the recommended answer (CLEAR-QUESTIONS); on yes it runs `specone init --audit-schedule`; on no it runs `specone init --no-audit-schedule`, which writes `[audit] schedule = false`; later runs do not ask while that key or the workflow exists; other projects are not asked
- **And** docs/install.md and README say how to turn it on and that GitHub pauses scheduled workflows in a public repository after 60 days without activity

## Constraints and non-goals

- No new dependency; the workflow uses `actions/checkout`, `actions/setup-python` and the runner's `gh`.
- Release tags `v*` cannot be moved or deleted (the repository's `release-tags` ruleset), so the pinned install stays the same code.
- The runner-only install is not the user-facing package install that INSTALL-ANY-TOOL's non-goal names; docs/install.md already documents uv and pipx installs.
- With Issues turned off in the repository, the job fails with `gh`'s message.
- Non-goal: scheduled AI code scans (`/specone:security`); they belong to the separate security product.
- Non-goal: Dependabot or other tools' settings.

## History

- 2026-12-22: Created (owner: dependency check only, optional CI workflow offered by init, in v0.31).
- 2026-12-22: Spec review applied: label and bot author, concurrency, no persisted token, escaped cells, failure cases, saved no answer, outdated warning.
- 2026-12-22: AC02 amended (final check): the issue is closed only when something was checked, and the close comment holds the counts.
- 2026-12-22: AC04 amended (final check): the automatic first-run setup asks no CI question and names the init skill for it, so a first feature has fewer questions.
- 2026-12-22: SCHEDULED-AUDIT-AC01 amended: verify spec sync: the AC now names behavior the code already has (owner, v0.31)
- 2026-12-22: Done (full lane); change note changes/2026-12-22-scheduled-audit.md.
- 2026-12-22: Changed by CLEAR-QUESTIONS (owner decision 2026-12-22): AC04's question ends with the recommended answer `yes` in the CLEAR-QUESTIONS form, not `Suggested: yes`.
- 2026-12-22: SCHEDULED-AUDIT-AC04 amended: Owner decision 2026-12-22: CLEAR-QUESTIONS: question ends with recommended yes, not Suggested: yes
- 2026-12-23: To be amended by AUDIT-INPUTS (fix, v0.32): AC03 (the 60,000-character cap counts the whole text, the "How to fix" section included). AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: SCHEDULED-AUDIT-AC03 amended: amended by AUDIT-INPUTS (v0.32 audit input fixes)
- 2026-12-23: SCHEDULED-AUDIT-AC03 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; the issue table leaves waived advisories out and counts them in one line.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-scheduled-audit.md.
