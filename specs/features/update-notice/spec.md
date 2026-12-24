---
id: UPDATE-NOTICE
title: specone tells the user when a newer release is out
status: active
owner: akmamun
app: cli
code: []
tests: []
depends_on: [CLI-CONTEXT, COMMAND-CONSISTENCY]
last_reviewed: 2026-12-24
---

# specone tells the user when a newer release is out

## Purpose

Users stay on an old specone because nothing tells them a new release exists. `specone next` (and so help, status and the end of every spec run) should say so in one short line, with the update command that fits how specone was installed, without slowing down or breaking anything when offline.

## Requirements

- When a newer specone release is published, the system shall show one notice line with the new version and the update command for this install.
- When the network is slow or down, the system shall show no notice and behave as before.
- When the user or CI turns the check off, the system shall not contact the network.

## Glossary

- **Install type**: how the running specone was installed: the Claude Code plugin, a project copy run through `.specone/bin/specone`, or a uv/pipx tool.
- **Notice**: the one line that names the newer release and how to update.

## Acceptance criteria

### UPDATE-NOTICE-AC01: Check GitHub at most once a day

- **Given** the check is on (AC02) and `specone next` runs (text or `--json`)
- **When** the cache has an answer younger than 24 hours
- **Then** that answer is used and no request is made
- **And** with no such answer, specone makes one request with a 2-second timeout that carries no project, user or path data, and stores the result and the time in the cache; a failed request (no network, timeout, HTTP error, bad JSON) also stores the time with no version, so the next request comes no sooner than 24 hours later
- **And** any failure, also an unwritable or unreadable cache, shows no notice, prints nothing extra and changes no exit code and no other field

### UPDATE-NOTICE-AC02: The user or CI can turn it off

- **Given** `SPECONE_NO_UPDATE_CHECK` set to a non-empty value other than `0`, or `CI` set to a non-empty value other than `false`, or `[updates] check = false` in `.specone/config.toml` (any one turns it off)
- **When** `specone next` runs
- **Then** no request is made, no cache is read or written, and `update` is null
- **And** only `specone next` checks: the guard hook, `specone context` and every other command never make a request

### UPDATE-NOTICE-AC03: One notice line; the next step is unchanged

- **Given** the latest release tag `vX.Y.Z` is a higher version than the running specone, both compared as three numbers
- **When** `specone next` runs
- **Then** its JSON has `update` = `{"current", "latest", "text"}`, and its text output shows `text` as one line directly above the next step; `action`, `command`, `cli_command`, `owner_command` and `reason` are unchanged
- **And** `update` is null when the latest tag is equal or lower, when either version is not three numbers (a `-rc` tag or a dev build), or when the cache is unreadable or dated in the future (such a cache counts as missing)
- **And** status and the spec skill's Finish show `update.text` as the line directly before the `Next:` line when it is set, and the `Next:` line stays the real next step; help lists commands only and does not run `specone next` (WAIVE-ONE-AC06)

### UPDATE-NOTICE-AC04: The update command fits the install

- **Given** a newer release `<new>`
- **When** the notice is built
- **Then** `text` is `specone <new> is out (you have <current>). Update: <how>`, with `<how>` as docs/install.md gives it for the install type:
  - plugin (the running CLI is a Claude Code plugin install, found the way `specone init` finds it): `` `claude plugin marketplace remove specone`, then `/plugin install specone --marketplace visieai/specone#dist-v<new>`, restart, then `/specone:init` (added from `#dist`: `claude plugin update specone@specone` instead) ``;
  - project copy (run through `.specone/bin/specone`): `` `git submodule update --remote <submodule path from .gitmodules>`, then `.specone/bin/specone init` (docs/install.md) ``;
  - else (uv or pipx): `` `uv tool install --force "git+https://github.com/visieai/specone.git@v<new>#subdirectory=plugin/cli"`, then `specone init` (pipx and `@dist`: docs/install.md) ``

## Constraints and non-goals

- The request is `GET https://api.github.com/repos/visieai/specone/releases/latest` with only the header `User-Agent: specone/<version>`.
- The cache is `specone/latest-release.json` in the user cache folder (`$XDG_CACHE_HOME`, else `~/.cache`; `%LOCALAPPDATA%` on Windows), written atomically (temp file, then rename); a partial file counts as missing.
- `update` is always present in `specone.next/1` (an object or null) and is added to docs/schemas/next-1.schema.json; docs/cli-json.md, docs/install.md and README name the notice and how to turn it off.
- Standard library only (`urllib.request`, `json`); no new dependency.
- Non-goal: updating anything automatically.
- Non-goal: other skills (implement, fix, review, done) do not show the notice.
- Non-goal: checking in hooks or on every command.

## History

- 2026-12-22: Created (owner: check GitHub once a day, show in next and help, per-install command; in v0.31).
- 2026-12-22: AC04 amended (final check): plugin found as init finds it, `#dist` installs update with `claude plugin update`, the submodule path comes from .gitmodules and init runs through the launcher.
- 2026-12-22: Done (full lane); change note changes/2026-12-22-update-notice.md.
- 2026-12-23: UPDATE-NOTICE-AC03 amended: help no longer shows the notice, since it lists commands only (WAIVE-ONE-AC06).
- 2026-12-23: UPDATE-NOTICE-AC03 amended: v0.32 next-step check (2026-12-23): AC follows WAIVE-ONE; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-update-notice.md.
