---
id: SECRET-GUARD
title: The AI cannot read or change secret files
status: active
owner: akmamun
app: 
code: [plugin/cli/src/specone/guard.py, plugin/cli/src/specone/init.py, plugin/hooks/hooks.json]
test: make check
tests: [plugin/cli/tests/]
depends_on: []
last_reviewed: 2026-12-24
---

# The AI cannot read or change secret files

## Purpose

specone's skills tell every agent never to open secret files (`.env`,
`*.pem`, `id_rsa*`, `credentials*` and the rest of the CLI's secret list).
An instruction is not a guarantee. This spec makes it enforced in Claude
Code: a plugin hook refuses tool calls on secret files, and `specone init`
adds the same deny rules to the project's Claude Code settings.

## Users and scenarios

- A developer runs `/specone:spec` in a project with a `.env`: no agent,
  subagent or shell command started in that session can read or change it.
- A team using Claude Code without the plugin (`specone init --tools
  claude`) gets the same files denied through project settings.

## Requirements

- When an agent calls a file tool on a secret file, the system shall refuse
  the call and say why.
- When `specone init` sets up a project for Claude Code, the system shall add
  deny rules for the secret files to `.claude/settings.json`.

## Acceptance criteria

### SECRET-GUARD-AC01: File tools refused on secret files

- **Given** a Claude Code session with the specone plugin
- **When** an agent (or a subagent) calls Read, Edit, Write, MultiEdit or NotebookEdit on a file the CLI's secret list matches (its name, path and folder patterns and the project's `[secrets] files`, SECRET-LIST; for example `.env`, `.env.local`, `deploy/key.pem`)
- **Then** the plugin's PreToolUse hook (`specone guard`) refuses the call with `permissionDecision: "deny"` and a reason naming the file and saying the user must handle it, and the file is never opened

### SECRET-GUARD-AC02: Searches and shell commands that name a secret file are refused

- **Given** the same session
- **When** a Grep or Glob call names a secret file in its `path`, `glob` or `pattern`, or a Bash command names a secret file as an argument or redirect target (for example `cat .env`, `cp .env /tmp/x`, `echo x > .env`)
- **Then** the hook refuses it the same way; a Bash command that names no secret file (for example `ls`, `cat README.md`, `grep -r TODO src`) is allowed

### SECRET-GUARD-AC03: Everything else is allowed and the hook never breaks a session

- **Given** a tool call on a non-secret file, or hook input that is not valid JSON or lacks the expected fields
- **When** `specone guard` runs
- **Then** it prints nothing and exits 0, so the call goes on; it never raises, and it does not wait: it reads only the hook input, the project's `.specone/config.toml` (SECRET-LIST-AC06) and, for an Edit or Write of another project's `.specone/config.toml`, that file, to allow an edit that leaves its `[secrets]` unchanged; it starts no network call or other process

### SECRET-GUARD-AC04: init adds the deny rules for Claude Code

- **Given** a project set up with `specone init --tools claude`, or one that already has a `.claude/` folder
- **When** `specone init` runs
- **Then** `.claude/settings.json` gets `permissions.deny` entries `Read(<pattern>)` and `Edit(<pattern>)` for each pattern of the CLI's secret list and each adding `[secrets] files` entry (bare names for name patterns, so they match at any depth; the forms of SECRET-LIST-AC08 for path, folder and anchored patterns); missing entries are added, the user's other settings and rules are kept, a second run changes nothing, and a file that is not valid JSON is left as it is with the warning `claude_settings_invalid`

### SECRET-GUARD-AC05: The plugin ships the hook

- **Given** the plugin folder
- **When** Claude Code loads it
- **Then** `hooks/hooks.json` has a PreToolUse entry for Read, Grep, Glob, Edit, Write, MultiEdit, NotebookEdit and Bash that runs `"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" guard`, next to the existing Superpowers hook

## Constraints and non-goals

- One secret list: the CLI's denylist (`secrets.DENYLIST`) plus the project's
  `[secrets] files` entries (SECRET-LIST), the same list the skills name; the
  hook adds no list of its own.
- "Names a secret file" includes a wildcard that only a secret name
  matches (`.e?v`), a `NAME=.env` word, and a file tool's path that is a
  link to a secret file. Best effort: a wildcard that also matches ordinary
  files (`*`, `.*`) is allowed.
- Not airtight against every shell trick (a script that opens the file
  itself, `grep -r` across a folder): Claude Code's sandbox is the hard
  boundary for that. The docs say so.
- Other tools: Copilot (content exclusion) and Codex (sandbox) are set up in
  their own settings; `docs/install.md` says how. No code for them.
- No opt-out flag in this version.

## Glossary

- **PreToolUse hook:** a command Claude Code runs before each matching tool
  call; it can refuse the call.

## Open questions

- [x] `.env.example` and `.env.sample` are on the secret list today (templates can hold real values). Keep them blocked? Recommended: yes, one list everywhere. **Decided 2026-12-05 by the owner:** keep them blocked. Superseded 2026-12-23 by SECRET-LIST (owner scope): `.env.example`, `.env.sample` and `.env.template` are allowed.

## History

- 2026-12-05: Created.
- 2026-12-06: Changed after the v0.7 security review (no high finding stays open): Constraints: "names a secret file" covers wildcards only a secret name matches, `NAME=value` words and links to secret files (no AC text change).
- 2026-12-07: Owner: the front matter names the test command (`make check`) and the tests folder, so the build can reach done (no AC change).
- 2026-12-23: Amended (owner decision 2026-12-23): AC03's one-second limit is replaced by a check that the hook does no waiting work, so a busy machine cannot fail it.
- 2026-12-23: SECRET-GUARD-AC03 amended: owner decision 2026-12-23: timing and upgrade checks must not fail on a busy machine or on the new .specone/.gitignore line
- 2026-12-23: SECRET-LIST (draft) extends the secret list (token files, `.ssh/`, `.aws/` and `secrets/` folders, path rules), allows `.env.example`, `.env.sample` and `.env.template`, and adds `[secrets] files` in `.specone/config.toml`; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST is approved.
- 2026-12-23: SECRET-GUARD-AC01, SECRET-GUARD-AC03, SECRET-GUARD-AC04 amended: SECRET-LIST (owner scope 2026-12-23): AC01, AC03, AC04 cover path and folder patterns, [secrets] files and the hook reading .specone/config.toml
- 2026-12-23: Constraints and the open-question note brought in line with SECRET-LIST (end review): one list is the built-in list plus `[secrets] files`; the example env files are allowed. No AC text change.
- 2026-12-23: AC03 names the hook's read of another project's `.specone/config.toml`, added by the owner's SECRET-LIST F15 decision (end review F8).
- 2026-12-23: SECRET-GUARD-AC03 amended: Owner's SECRET-LIST F15 decision: the hook also reads another project's .specone/config.toml to allow an edit that leaves [secrets] unchanged (end review F8)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-secret-guard.md.
- 2026-12-25: Amended by SECURITY-HARDEN-AC01: SECRET-GUARD-AC05: the hooks.json matcher adds Monitor and PowerShell, so the guard checks those commands too. AC text unchanged.
- 2026-12-29: Amended by GUARD-PROSE-AC01/AC02/AC03/AC04: SECRET-GUARD-AC02: in a clear Bash call, the pattern of a search, the filter of `jq` or `yq`, a test name selector and the message, title or body text of `git commit`, `git tag -m` and `gh pr|issue|release` are text, not a file argument. AC text unchanged.
- 2027-01-02: Amended by GUARD-PROSE: GUARD-PROSE-AC08 amends SECRET-GUARD-AC02: a star before a name in Python heredoc code or arithmetic is not a wildcard (no AC text change).
