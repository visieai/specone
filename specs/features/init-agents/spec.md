---
id: INIT-AGENTS
title: Init sets up every agent it finds in the project
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-INIT, INSTALL-ANY-TOOL]
last_reviewed: 2026-12-24
---

# Init sets up every agent it finds in the project

## Purpose

Today a plain `specone init` sets up only the Claude Code plugin. A team that uses Codex, Cursor, Copilot or another agent gets no skills unless it knows to pass `--tools <name>`. If the project already has an `AGENTS.md`, init only prints the specone section and the user must paste it in by hand. This change makes init find the agents a project already uses and set up their skills. It also adds the specone section to an existing `AGENTS.md`, between comment markers, without changing anything else in the file. Setup then takes one command for every agent.

## Users and scenarios

- A developer runs `specone init` in a repo that has a `.cursor/` folder and a `.github/copilot-instructions.md`: the specone skills land in `.agents/skills/` and the output names cursor and copilot.
- A developer runs `specone init` in a repo that already has its own `AGENTS.md`: the specone section is added at the end, and every line the team wrote stays as it was.

## Requirements

- When `specone init` runs without `--tools` and the config has no `tools` line, and the project has an agent marker (see Glossary), the system shall place the portable skills for that agent as if `--tools <name>` were given.
- When `--tools` is given, or the config already has a `tools` line, the system shall use those tools and detect nothing.
- When `AGENTS.md` exists without the specone section, the system shall append the section between comment markers and change nothing else in the file.

## Acceptance criteria

### INIT-AGENTS-AC01: A plain init sets up the agents it finds

- **Given** a project with no `.specone/config.toml`, or one whose config has no `tools` line, that has one or more agent markers (see Glossary), for example `.cursor/` and `.github/copilot-instructions.md`
- **When** the developer runs `specone init --json` without `--tools`
- **Then** the portable skills are planned and written for each detected tool exactly as `specone init --tools <detected names> --json` would plan them, and tools that share a skills folder get one set of skills
- **And** the detected names are recorded in the config's `tools` line, as with `--tools` (INSTALL-ANY-TOOL-AC03)
- **And** the JSON output has `tools_detected`, a list of `{"tool": <name>, "marker": <path>}` objects in tool order, where `marker` is the first matching path in the Glossary order for that tool
- **And** the text output says `detected: <names> (from <marker paths>); pass --tools to choose`
- **And** a project with no marker gets the same output as today, with `tools_detected` an empty list
- **And** `claude` is never detected (the Claude Code plugin brings its own skills)
- **And** a marker matches only when its path exists as a file or a folder; a broken link does not match
- **And** `--dry-run` plans the same tools, records nothing and writes nothing

### INIT-AGENTS-AC02: An explicit or recorded tool list turns detection off

- **Given** a project with agent markers for cursor and copilot
- **When** the developer runs `specone init --tools codex --json`, or `specone init --json` on a project whose config has the line `tools = ["codex"]`
- **Then** only the codex skills are planned, as today
- **And** `tools_detected` is an empty list

### INIT-AGENTS-AC03: An existing AGENTS.md gets the specone section

- **Given** a project whose `AGENTS.md` exists and has no `## specone` heading line, no `<!-- specone -->` line and does not name `.specone/bin/specone`
- **When** the developer runs `specone init --json`
- **Then** `AGENTS.md` gets this block added at its end: one blank line, the line `<!-- specone -->`, the specone section init writes for a new `AGENTS.md`, and the line `<!-- /specone -->`
- **And** every byte of the file before the added block is unchanged; when the file does not end with a newline, one newline is added first; an empty file gets the block with no leading blank line; the block uses CRLF line endings when the file's first line ends in CRLF, else LF
- **And** the file entry for `AGENTS.md` has `action` `update`, and the text output names `AGENTS.md` as updated in place of the "add this section" text
- **And** a second `specone init` leaves `AGENTS.md` unchanged (`action` `skip`)
- **And** `--dry-run` writes nothing and shows the block it would add
- **And** an `AGENTS.md` that is a link, cannot be read as UTF-8 or cannot be written is not changed: the output shows the section to add, as today, and init still exits 0

## Constraints and non-goals

- Amends CLI-INIT-AC03 (existing files are unchanged): an existing `AGENTS.md` without the specone section is one more file init appends to (INIT-AGENTS-AC03).
- Markers are paths each tool's official docs name as its project folder or file, recorded with the docs URL and date in `tools.py`, as INSTALL-ANY-TOOL does. Paths that many people use without that tool's agent are not markers: `zed` and `antigravity` have none (antigravity shares gemini's folder) and are reached by `--tools` or `AGENTS.md` only.
- Detection only checks whether a marker path exists; it never opens a file inside an agent folder.
- With the Claude Code plugin (`/specone:init`), a detected agent still gets its portable skills; the `detected:` line names them.
- No new dependency. No change to the portable skills themselves.
- Not in scope: removing skills for an agent whose marker is gone, widening a recorded `tools` line, or detecting agents installed on the machine but not used in the project.

## Glossary

- **Agent marker**: a project path that shows the project uses an agent, checked in this order per tool: `.codex/` (codex); `.cursor/` (cursor); `.gemini/` (gemini); `.github/copilot-instructions.md` (copilot); `.windsurf/` (windsurf); `.clinerules`, then `.cline/` (cline); `opencode.json`, then `.opencode/` (opencode).
- **Comment markers**: the lines `<!-- specone -->` and `<!-- /specone -->` around the specone section in `AGENTS.md`.
- **Portable skills**: the `specone-*` skill copies placed for tools other than the Claude Code plugin (INSTALL-ANY-TOOL-AC02).
- **Tool order**: the order of `--tools` names in INSTALL-ANY-TOOL-AC02: claude, codex, cursor, gemini, antigravity, copilot, windsurf, cline, opencode, zed.
- **Specone section**: the `## specone` part of the `AGENTS.md` that `specone init` writes for a new file.

## Open questions

## History

- 2026-12-24: Created (owner decision 2026-12-24: fix the two init gaps for non-Claude agents in v0.32).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-init-agents.md.
- 2026-12-24: Reopened (fix): a write or flush that fails leaves the old bytes (AC03 unchanged).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-init-agents-2.md.
