# specone

[![CI](https://github.com/visieai/specone/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/visieai/specone/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/visieai/specone)](https://github.com/visieai/specone/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

specone turns a plain idea into tested, reviewed code with your AI coding
agent. You approve a short spec; the CLI, not the AI, checks that every
acceptance criterion has a test that failed first and passes now.

**Why:** AI agents write code fast, but nothing checks that the code does
what you asked. specone checks it by code, and asks you only when a
decision is needed.

**Status:** version 0.15.1, a stable release. See [Versions](#versions).

## How it works

Four stages. Each one has checkpoints the CLI enforces:

```text
Spec  →  Approve  →  Build  →  Ship
```

| Stage | What happens | Checkpoints |
|---|---|---|
| **Spec** | The agent asks only what the code cannot answer and writes a short spec with acceptance criteria (ACs) | spec review |
| **Approve** | You approve the ACs; from then on they are frozen | your approval |
| **Build** | A plan (skipped for small changes), failing tests first, then code until they pass | plan, red, green |
| **Ship** | A review of the change and its fixes, then verify runs your checks, the project notes are updated, and the PR text is written | review, verify, done |

The spec says **what** (the ACs you approve); the plan says **how** (the
files and tasks that cover every AC).

- **You decide what:** the acceptance criteria (ACs). Once approved, they
  are frozen; a change needs a new approval.
- **The agents build how:** each step runs in a fresh agent, and the run
  goes on by itself until it needs your decision.
- **The CLI checks it:** every AC is named by a test, the tests were seen
  failing before the code and passing after, and nothing reaches done with
  an open blocker. Whether a test really checks its AC is judged by the
  review step and by you, not by the CLI.
- **Your decisions stay yours:** you run the approval yourself (the agent
  shows the command; in Claude Code type it with `!` in front). In Claude
  Code a hook stops agents from approving, waiving, accepting or forcing
  on their own ([details](docs/troubleshooting.md#is-a-human-only-command-or-written-only-by-the-specone-cli)).
- **Secrets stay out:** agents never open `.env`, keys or credentials
  files; in Claude Code a hook refuses every tool call that names one
  ([details](docs/install.md#secret-files), [what specone trusts](SECURITY.md)).

## Quick start

You need Python 3.11 or newer and git. In Claude Code, install once:

```text
/plugin install specone --marketplace visieai/specone#v0.15.1
```

Then, in your project:

```text
/specone:spec Users can reset their password by email
```

Or just describe what you want in your own words; specone starts by itself
(use `/specone:spec` to be sure). The first run sets up the project, with at
most one setup question. Then specone asks only what the code cannot answer,
writes the spec and waits for you to approve its ACs. After that it plans,
writes tests that fail first, writes the code, reviews, verifies, updates
the project's knowledge notes and finishes.

<details>
<summary>What a run looks like (shortened)</summary>

```text
> /specone:spec Users can reset their password by email

specone: Should a reset link expire? Suggested: after 30 minutes
> yes, 30 minutes

specone: PWRESET has 3 ACs, full lane:
  PWRESET-AC01  Request a reset link by email
  PWRESET-AC02  A link works once, within 30 minutes
  PWRESET-AC03  An unknown email gets the same answer
Approve them? Suggested: yes
> yes

plan done: state planned, next: implement
implement done: red run (3 tests failed), green run (3 passed)
review done: no blocker or major
verify done: make check passed at commit 4f2a9c1
done: PWRESET done; change note and PR text written
```

Your part is the answer and the approval. The CLI records each run in the
spec's `state.json`, so the evidence stays in the repository.

</details>

- **Another AI tool or a terminal?** Install the CLI with
  [uv](https://docs.astral.sh/uv/getting-started/installation/):
  `uv tool install "git+https://github.com/visieai/specone.git@v0.15.1#subdirectory=plugin/cli"`,
  then run `specone init --tools codex` once in the project (other tools
  [below](#supported-ai-tools)) and ask for the skill `specone-spec`.
- **Always the newest release:** use `#dist` (or `@dist`) instead of the
  tag, and turn on plugin auto-update.
- **No AI tool?** `specone new <ID> --title "<title>"` writes the spec
  template; `specone validate <ID>` checks it.
- **Upgrading?** Install the new tag
  ([how](docs/install.md#claude-code-plugin)), restart Claude Code, then run
  `/specone:init` (or `specone init`) once in each project. `specone next`
  tells you when it is needed.

Older Claude Code, pipx, a team submodule, Windows, upgrade and uninstall:
[docs/install.md](docs/install.md). New to spec-driven development? Read
the one-page [guide](docs/guide.md).

## Optional settings

- **One check command:** set `check = "make check"` (the command your CI
  runs) for an app in `.specone/config.toml`, and verify runs that.
- **Ticket link:** add `ticket: PROJ-123` to a spec's front matter, and the
  done step copies it into the change note and the PR text.

Details: [docs/guide.md](docs/guide.md#optional-settings).

## Commands

### Where you type what

One specone, three ways to call it. Each tool names commands its own way, so the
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
| `specone validate --require-tests --from-state implementing` | Check every spec, and fail when a spec in progress has an acceptance criterion without a test (use in CI) |
| `specone audit` | Check dependency versions for known vulnerabilities (OSV; uses the network) |
| `specone approve <ID>` | Approve a spec's ACs yourself (the name comes from git `user.name`; `--by "<name>"` approves under another name), for example as the teammate on the [team route](docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build) |

`specone --help` lists every command. The ones you use most (`init`,
`status`, `next`, `validate`, `audit`) come first; the skills use the rest.

## Supported AI tools

Every tool gets the same skills and rules. The status says how far each
tool was checked:

- **Verified**: the whole flow, from idea to done, was run in that tool and
  recorded (Claude Code, also in automated evals).
- **Integration files verified**: the skills and `AGENTS.md` were checked
  against the tool's own docs. A full run there is not recorded yet.
- **Compatible**: the skills install there, but neither check was done.

Claude Code gets the native plugin: helper agents, and hooks that enforce
the secret-file and human-only rules. Every other tool gets the skills and
`AGENTS.md` only, so there those rules are instructions, not enforced.
Native plugins for other tools are a proposal
([docs/proposals/2026-12-08-native-plugins.md](docs/proposals/2026-12-08-native-plugins.md)).

| Tool | Setup | How to start | Status |
|---|---|---|---|
| Claude Code | the plugin (above), or `specone init --tools claude` | `/specone:spec` (plugin) or `/specone-spec` | verified |
| OpenAI Codex | `specone init --tools codex` | ask for the skill `specone-spec` | integration files verified |
| GitHub Copilot | `specone init --tools copilot` | skill `specone-spec` | integration files verified |
| Cursor | `specone init --tools cursor` | skill `specone-spec` | compatible |
| Gemini CLI, Antigravity | `specone init --tools gemini` (or `antigravity`) | skill `specone-spec` | compatible |
| Windsurf | `specone init --tools windsurf` | skill `specone-spec` | compatible |
| Cline | `specone init --tools cline` | skill `specone-spec` | compatible |
| OpenCode | `specone init --tools opencode` | skill `specone-spec` | compatible |
| Zed | `specone init --tools zed` | skill `specone-spec` | compatible |
| Aider | none | `aider --read AGENTS.md`, then `specone next` | compatible |

Several at once: `specone init --tools codex,cursor`. With the plugin, leave
`claude` out, or each skill shows twice. Per-tool details:
[docs/install.md](docs/install.md).

## How specone fits with other spec tools

GitHub Spec Kit, Kiro and OpenSpec help you write specs and plans. specone
does that too, and adds checks by code: approved ACs frozen by hash, a test
per AC seen red then green, and a done guard the agent cannot skip. Already on
Spec Kit or Superpowers? specone works alongside them and checks their
plans by code: [docs/install.md](docs/install.md).

Its project layout follows theirs: specs live in `specs/features/<id-lower>/`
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

**In CI**, this step fails the build when a spec is broken, or when a spec
in progress has an acceptance criterion without a test:

```yaml
- run: specone validate --require-tests --from-state implementing
```

Full example: [docs/install.md](docs/install.md#ci).

**Free spec-aware review:** the specone review Action reviews each pull
request against your specs' acceptance criteria, with your own LLM API key.
It is free, with no paid tier. Setup: [review/README.md](review/README.md).

## Versions

The latest stable release is v0.15.1, and releases follow semantic
versioning. The spec format, the CLI and its JSON output, the settings, the
commands, the review Action and the Spec Kit and Superpowers integration are
stable: none of them breaks without a notice one release ahead
([the full list](docs/contract.md)). Every change, with the step to take
when one is needed, is in the [changelog](CHANGELOG.md).

## Learn more

- [Guide](docs/guide.md): spec-driven development with AI agents, one page
- [Install details](docs/install.md): team submodule, Windows, each AI
  tool, CI, Spec Kit and Superpowers
- [Use cases](docs/USE_CASES.md): the seven jobs specone does
- [Spec format](docs/spec-format.md): specone's open spec format, version 1
- [Review Action](review/README.md)
- [Troubleshooting](docs/troubleshooting.md): setup and upgrade problems
- [All documentation](docs/README.md), including the developer docs
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the
  [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
