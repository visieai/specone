# specone

[![CI](https://github.com/visieai/specone/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/visieai/specone/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/visieai/specone)](https://github.com/visieai/specone/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

specone turns a plain idea into tested, reviewed code with your AI coding
agent. You approve a short spec; the CLI, not the AI, proves that every
acceptance criterion has a test that failed first and passes now.

**Why:** AI agents write code fast, but nothing checks that the code does
what you asked. specone checks it by code, and asks you only when a
decision is needed.

**Status:** version 0.10.0, an early preview. See [Versions](#versions).

## How it works

```text
idea → spec → you approve the ACs → plan → failing tests → code → review → verify → done
```

The spec says **what** (the ACs you approve); the plan says **how** (the
files and tasks that cover every AC). Small changes skip the plan.

- **You decide what:** the acceptance criteria (ACs). Once approved, they
  are frozen; a change needs a new approval.
- **The agents build how:** each step runs in a fresh agent, and the run
  goes on by itself until it needs your decision.
- **The CLI proves it:** every AC has a test, each test was seen failing
  before the code and passing after, and nothing reaches done with an open
  blocker.
- **Secrets stay out:** agents never open `.env`, keys or credentials
  files; in Claude Code a hook refuses every tool call that names one
  ([details](docs/install.md#secret-files), [what specone trusts](SECURITY.md)).

## Quick start

You need Python 3.11 or newer and git. In Claude Code, install once:

```text
/plugin install specone --marketplace visieai/specone#v0.10.0
```

Then, in your project:

```text
/specone:spec Users can reset their password by email
```

Or just describe what you want in your own words; specone starts by
itself (use `/specone:spec` to be sure). The first run sets up the project
and asks at most one question. Then specone asks only what the code cannot answer, writes the
spec and waits for you to approve its ACs. After that it plans, writes
tests that fail first, writes the code, reviews, verifies, updates the
project's knowledge notes and finishes.

- **Another AI tool or a terminal?** Install the CLI with
  [uv](https://docs.astral.sh/uv/getting-started/installation/):
  `uv tool install "git+https://github.com/visieai/specone.git@v0.10.0#subdirectory=plugin/cli"`,
  then run `specone init --tools codex` once in the project (other tools
  [below](#supported-ai-tools)) and ask for the skill `specone-spec`.
- **Always the newest release:** use `#dist` (or `@dist`) instead of the
  tag, and turn on plugin auto-update. **Stable channel:** use `#stable`
  (or `@stable`), which moves only when a release is promoted as stable
  (now v0.10.0; [channels and what is stable](docs/contract.md)).
- **No AI tool?** `specone new <ID> --title "<title>"` writes the spec
  template; `specone validate <ID>` checks it.
- **Upgrading?** Update the plugin (or reinstall the CLI with the new tag),
  restart Claude Code, then run `/specone:init` (or `specone init`) once in
  each project; `specone next` tells you when it is needed.

Older Claude Code, pipx, a team submodule, Windows, upgrade and uninstall:
[docs/install.md](docs/install.md). New to spec-driven development? Read
the one-page [guide](docs/guide.md).

## Optional settings

- **One check command:** set `check` for an app in `.specone/config.toml`
  to the command your CI runs, for example `check = "make check"` under
  `[[apps]]`. Verify then runs that command, and a spec reaches done only
  when it passed at the current commit with every feature file committed.
  Commands run from the app's folder.
- **Ticket link:** add `ticket: PROJ-123` (an ID or a URL) to a spec's front
  matter; the done step puts it in the change note and the PR text.

Details: [docs/guide.md](docs/guide.md) and [docs/cli-json.md](docs/cli-json.md).

## Commands

### Where you type what

The same specone, three doors. Each tool names commands its own way, so the
format differs but the word stays the same:

| Where | How you call it | Example |
|---|---|---|
| Claude Code chat (plugin) | `/specone:<name>` | `/specone:fix the total is wrong` |
| Other AI tools (Codex, Cursor, Copilot, ...) | ask for the skill `specone-<name>` | "use the skill specone-fix: the total is wrong" |
| A terminal or CI | `specone <command>` | `specone validate --require-tests` |

Day to day you only use the chat commands. The agent runs the `specone`
terminal commands for you.

### In your AI tool

| Command | What it does |
|---|---|
| `/specone:spec <idea or ID>` | Build a feature from an idea, all the way to done. With an ID, it resumes or changes that spec |
| `/specone:fix <bug>` | Fix a bug with a test that failed first and keeps it fixed |
| `/specone:status` | Show your specs: what state each is in, what waits for you, how to fix each problem |
| `/specone:help` | List the commands and say the one next step |
| `/specone:security [folder]` | Review the code and audit the dependencies for security problems |
| `/specone:init` | Set up again, or change settings |

A stopped run (a question, your approval) goes on with the same command.

### In a terminal and CI

You rarely type these yourself: the skills run them. They are for CI,
scripts, and using specone without an AI tool.

| Command | What it does |
|---|---|
| `specone status` | Show every spec and its next step |
| `specone next` | Show the one next step |
| `specone validate` | Check every spec |
| `specone validate --require-tests` | Also fail when an acceptance criterion has no test (use in CI) |
| `specone audit` | Check dependency versions for known vulnerabilities (OSV; uses the network) |
| `specone init` | Set up specone in a project without the plugin |
| `specone approve <ID> --by <name>` | Approve a spec's ACs yourself, for example as the teammate on the [team route](docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build) |

`specone --help` lists the user commands first; the others are used by the
skills.

## Supported AI tools

Claude Code is tested end to end. The other tools get the same skills and
rules and are compatible, but their agent flow is not yet verified end to
end (D0052).

| Tool | Setup | How to start | Status |
|---|---|---|---|
| Claude Code | the plugin (above), or `specone init --tools claude` | `/specone:spec` (plugin) or `/specone-spec` | tested |
| OpenAI Codex | `specone init --tools codex` | ask for the skill `specone-spec` | compatible, unverified |
| Cursor | `specone init --tools cursor` | skill `specone-spec` | compatible, unverified |
| Gemini CLI, Antigravity | `--tools gemini` or `--tools antigravity` | skill `specone-spec` | compatible, unverified |
| GitHub Copilot | `--tools copilot` | skill `specone-spec` | compatible, unverified |
| Windsurf | `--tools windsurf` | skill `specone-spec` | compatible, unverified |
| Cline | `--tools cline` | skill `specone-spec` | compatible, unverified |
| OpenCode | `--tools opencode` | skill `specone-spec` | compatible, unverified |
| Zed | `--tools zed` | skill `specone-spec` | compatible, unverified |
| Aider | none | `aider --read AGENTS.md`, then `specone next` | compatible, unverified |

Several at once: `specone init --tools codex,cursor`. With the plugin,
leave `claude` out, or each skill shows twice. Every tool gets the same
skills and rules. Per-tool details: [docs/install.md](docs/install.md).

## How specone fits with other spec tools

GitHub Spec Kit, Kiro and OpenSpec help you write specs and plans. specone
does that too, and adds the proof: approved ACs frozen by hash, a test per
AC seen red then green, and a done guard the agent cannot skip. Already on
Spec Kit or Superpowers? specone works alongside them and checks their
plans by code: [docs/install.md](docs/install.md).

Its project layout follows theirs: specs live in `specs/features/<id>/`
(each spec's `state.json` sits next to its `spec.md`), and project
settings and knowledge live in `.specone/`. Its spec format is open and
versioned, but specone-defined, not an industry standard:
[docs/spec-format.md](docs/spec-format.md).

## In a team

By default, the person who runs `/specone:spec` approves the ACs, after
specone's spec-reviewer agent has checked the draft. A team can have
another person approve each spec in a normal pull request instead, then
build it in a second pull request:
[team workflow](docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build).

## Check every pull request

**In CI**, this step fails the build when a spec is broken or an approved
acceptance criterion has no test:

```yaml
- run: specone validate --require-tests --from-state implementing
```

Full example: [docs/install.md](docs/install.md#ci).

**Free spec-aware review:** the specone review Action reviews each pull
request against your specs' acceptance criteria, with your own LLM API key.
It is free, with no paid tier. Setup: [review/README.md](review/README.md).

## Versions

specone is at 0.x: each improvement ships as soon as it is ready (D0048).
A breaking change is listed in the [changelog](CHANGELOG.md) with the step
to take, usually `specone init`. [What semver covers](docs/contract.md).

1.0.0 comes when every 1.0 gate holds (D0052), including: the proof cannot be
bypassed, CI is green on Linux, macOS and Windows, a release set of agent
evaluations passes, one real feature is built with specone on a separate
project, the review Action has run on a real pull request, and no high
security finding is open. There is no date. The gates and their status:
[docs/proposals/2026-12-06-release-1.0-plan.md](docs/proposals/2026-12-06-release-1.0-plan.md).

## Learn more

- [Guide](docs/guide.md): spec-driven development with AI agents, one page
- [Install details](docs/install.md): team submodule, Windows, each AI
  tool, CI, Spec Kit and Superpowers
- [Use cases](docs/USE_CASES.md): the six jobs specone does
- [Spec format](docs/spec-format.md): specone's open spec format, version 1
- [Review Action](review/README.md)
- [Troubleshooting](docs/troubleshooting.md): setup and upgrade problems
- [All documentation](docs/README.md), including the developer docs
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the
  [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
