---
id: INIT-NUDGE
title: specone init adds a rule that points feature work to specone
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/init.py, plugin/cli/src/specone/templates/AGENTS.md, docs/cli-json.md, docs/schemas/init-1.schema.json, docs/guide.md, specs/features/cli-init/spec.md]
test: make -C ../.. test
tests: [plugin/cli/tests/]
depends_on: [CLI-INIT, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# specone init adds a rule that points feature work to specone

## Purpose

After specone is installed, a user who types "add password reset" may get code
with no spec: Claude Code starts `/specone:spec` only when it chooses to, and
by default it reads `AGENTS.md` only when the project has no `CLAUDE.md`,
`.claude/CLAUDE.md` or `CLAUDE.local.md`
(https://code.claude.com/docs/en/memory, "When Claude Code reads AGENTS.md").
In the pilots a one-line rule was added to `CLAUDE.md` by hand ("for feature
work, suggest `/specone:spec`"). This change makes `specone init` add that
rule.

## Requirements

- When `specone init` sets a project up for Claude Code, the system shall write
  a marked specone rule block into the project's `CLAUDE.md`, in the command
  form that fits the setup.
- When the project has no `CLAUDE.md`, the system shall create it with an
  import of `AGENTS.md` and the rule block.
- When the `CLAUDE.md` cannot be changed safely, the system shall leave it as
  it is and warn.
- When `specone init` writes or shows the specone section of `AGENTS.md`, the
  system shall include the note that small edits need no spec.
- When the project turned the rule off, the system shall write no rule block
  and say so in its report.

## Acceptance criteria

### INIT-NUDGE-AC01: CLAUDE.md gets the rule

- **Given** a project set up for Claude Code: the same test that plans
  `.claude/settings.json` for INIT-SUGGEST-AC01 (`--tools claude`, `claude`
  recorded in the config's `tools` line, or an existing `.claude/` folder), or
  an init run whose launcher mode is `plugin` (CLI-INIT-AC05)
- **When** `specone init` runs
- **Then** the target file holds one block from a line `<!-- specone:rule -->`
  to a line `<!-- /specone:rule -->` whose text is: "For a new feature or a
  behaviour change, start with `/specone:spec <idea>`; for a bug,
  `/specone:fix <bug>`. Small edits (typos, renames, docs) need no spec."
- **And** the commands are `/specone-spec <idea>` and `/specone-fix <bug>`
  instead when the specone plugin is not enabled in `.claude/settings.json`
  (FIX-BATCH-AC02) and either `claude` is in the config's `tools` line after
  this run or a `.claude/skills/specone-spec` entry exists; otherwise the
  plugin form is written, also when only a `.claude/` folder is there (a
  plugin installed in user scope cannot be seen from the project); the form
  does not depend on this run's `--tools`, so a re-run with other `--tools`
  values gives the same block (skipped)
- **And** the target file is the root `CLAUDE.md`; when it is missing and
  `.claude/CLAUDE.md` exists, it is `.claude/CLAUDE.md`; when neither exists,
  `CLAUDE.md` is created with the line `@AGENTS.md`, a blank line, then the
  block
- **And** an existing file without the markers gets the block appended at its
  end after a blank line (an empty file gets the block with no blank line
  before it), with the rest of the file unchanged, also when it already
  imports `@AGENTS.md`; a file with one pair of markers gets only the text
  between them replaced; when that gives the same text, the file is listed as
  skipped
- **And** the file is listed in `created`, `updated` or `skipped` of
  `specone.init/1`; with `--dry-run` nothing is written and the report lists
  it as would create or would update
- **And** when init created or updated the file, the `git add` line of the
  next steps names it

### INIT-NUDGE-AC02: AGENTS.md says small edits need no spec

- **Given** the `AGENTS.md` template
  (`plugin/cli/src/specone/templates/AGENTS.md`)
- **When** `specone init` creates `AGENTS.md`, or adds or shows the specone
  section for an existing one (CLI-INIT-AC03, INIT-AGENTS-AC03)
- **Then** it holds the exact sentence
  `Small edits (typos, renames, docs) need no spec.` right after the sentence
  that names `specone-spec <idea>` and `specone-fix <bug>`; no
  `specone:rule` markers are added to `AGENTS.md` and the existing
  `<!-- specone -->` marker line stays; the section shown for an existing
  `AGENTS.md` has the same sentence; an existing `AGENTS.md` changes only by
  the appended block (INIT-AGENTS-AC03)

### INIT-NUDGE-AC03: The rule can be turned off

- **Given** `[init] rule = false` in `.specone/config.toml`
- **When** `specone init` runs
- **Then** no rule block is written, an existing `CLAUDE.md` (with or without
  a block) is left as it is, no `CLAUDE.md` is created, the `CLAUDE.md` path
  is in none of `created`, `updated` or `skipped`, and there is no
  `claude_md_skipped` warning
- **And** `specone.init/1` has `"rule": "off"` (`"on"` otherwise); for a
  project set up for Claude Code (the AC01 Given) the text report has the
  line `rule: off ([init] rule = false)`, also with `--dry-run`
- **And** the `AGENTS.md` template is not affected; any value other than the
  TOML boolean `false`, or no value, counts as on

### INIT-NUDGE-AC04: An unsafe CLAUDE.md is left as it is

- **Given** a target file that is a symlink (also a dangling one), is not a
  regular file, cannot be read, is not UTF-8, is larger than the bounded read
  limit (`read_text_bounded`), resolves outside the project root (for example
  `.claude` symlinked outside), or has an unpaired, repeated or out-of-order
  marker line; or, when init writes it (it is checked again then), a file
  that appeared during the run, is read-only, or cannot be written
- **When** `specone init` runs
- **Then** the file is not changed, it is listed as skipped, and the result
  has one warning `claude_md_skipped` (files: the file) saying why

## Constraints and non-goals

- Amends CLI-INIT-AC03 ("Never overwrite"): the marked rule block in
  `CLAUDE.md` or `.claude/CLAUDE.md` is one more thing init may write in an
  existing file; CLI-INIT gets a History line for this when it is built.
- The block is three lines: the open marker, the rule text on one line, the
  close marker. A written file ends with exactly one newline. Markers match
  after trailing whitespace is stripped, so CRLF files work; existing line
  ends are kept and added lines use `\n`.
- A target path counts as missing only when nothing is there (`lexists`); a
  dangling symlink is AC04, not missing.
- `@AGENTS.md` follows the official docs: `@path` imports in a `CLAUDE.md`
  are expanded and load with it, and an import inside the project needs no
  approval dialog (https://code.claude.com/docs/en/memory, "Import additional
  files"); `.claude/CLAUDE.md` is a supported project file (same page,
  "Choose where to put CLAUDE.md files").
- `CLAUDE.md` stays a feature file: it is not added to `INIT_ROOT_FILES` in
  `tools.py`. Accepted: a `CLAUDE.md` that init changed counts in the current
  spec's review scope.
- The `claude` note in `tools.py` is unchanged.
- The rule only suggests; it never blocks a prompt or a small edit.
- `claude_md_skipped`, the `CLAUDE.md` entry and the `rule` field are
  documented in docs/cli-json.md and the `rule` field is added to
  docs/schemas/init-1.schema.json. `[init] rule` goes in the settings table of
  docs/guide.md.
- Non-goal: adding `@AGENTS.md` to an existing `CLAUDE.md` (the `claude` note
  in `tools.py` keeps suggesting it), `CLAUDE.local.md`, and `CLAUDE.md` files
  in subfolders.
- No new dependency.

## History

- 2026-12-12: Created (owner: "when anyone writes a prompt after install, does
  specone suggest using it?").
- 2026-12-14: Amended after the consistency review against v0.24.0 (owner:
  "amend, re-approve, build"); needs re-approval.
- 2026-12-15: Spec sync: AC04 also covers the write-time re-check (a file
  that appeared during the run, is read-only, or cannot be written; security
  review) (owner: "change the spec"). Needs re-approval.
- 2026-12-15: Done (full lane); change note changes/2026-12-15-init-nudge.md.
- 2026-12-23: INIT-NUDGE-AC02 amended: FINISH-TOUCHES-AC02: the plugin copy `plugin/templates/AGENTS.md` is removed (D0060), so the CLI copy is the one template.
- 2026-12-23: INIT-NUDGE-AC02 amended: FINISH-TOUCHES (2026-12-23): ACs updated to today's behavior; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-init-nudge.md.
- 2026-12-24: INIT-NUDGE-AC02 amended by INIT-AGENTS-AC03 (owner decision 2026-12-24): the section is appended to an existing `AGENTS.md`, not only shown.
- 2026-12-24: INIT-NUDGE-AC02 amended: INIT-AGENTS-AC03: an existing AGENTS.md gets the specone section appended, not only shown (owner decision 2026-12-24)
- 2026-12-24: Done again after the INIT-AGENTS-AC03 amend; change note changes/2026-12-24-init-nudge.md.
