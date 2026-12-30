<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/visieai/specone/main/docs/assets/logo-dark.png">
    <img src="https://raw.githubusercontent.com/visieai/specone/main/docs/assets/logo.png" alt="specone" width="500">
  </picture>
</h1>

<p align="center">
  <a href="https://github.com/visieai/specone/actions/workflows/ci.yml"><img src="https://github.com/visieai/specone/actions/workflows/ci.yml/badge.svg?event=merge_group" alt="CI"></a>
  <a href="https://github.com/visieai/specone/releases"><img src="https://img.shields.io/github/v/release/visieai/specone" alt="Release"></a>
  <a href="#requirements"><img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License-MIT"></a>
</p>

Spec-driven development with built-in verification for AI coding agents.

You approve a short spec. Your AI agent builds it. The CLI checks that every
acceptance criterion has a test that failed first and passes now.

**Why:** AI agents write code fast, but nothing checks that it does what
you asked. specone checks it by code and asks only for decisions ([why spec-driven](#why-spec-driven)).

**Agents:** Claude Code (plugin), plus Codex, Copilot, Cursor and seven more ([what works where](#supported-ai-tools)).

**Status:** version 0.34.0, see [Versions](#versions).

**Contents:** [Quick start](#quick-start) · [Example](#example-one-feature-from-idea-to-pull-request) · [Commands](#commands) ·
[Security](#security-check) · [CI](#check-every-pull-request) · [Learn more](#learn-more)

## What you can do

| Task | Command |
|---|---|
| [Build a feature](https://github.com/visieai/specone/blob/main/docs/build-a-feature.md) | `/specone:spec <idea>` |
| [Fix a bug](https://github.com/visieai/specone/blob/main/docs/fix-a-bug.md) | `/specone:fix <problem>` |
| [Check security](https://github.com/visieai/specone/blob/main/docs/security.md#run-the-security-check) | `/specone:security` |
| [Check pull requests](https://github.com/visieai/specone/blob/main/docs/review-pull-requests.md) | `specone init --pr-check` |
| [See status](https://github.com/visieai/specone/blob/main/docs/build-a-feature.md#see-where-you-are) | `/specone:status` |
| [Upgrade](https://github.com/visieai/specone/blob/main/docs/install.md#upgrade) | `specone upgrade` |

## Quick start

Python, Node and Go projects are each tested end to end in CI on fixture
projects.

### Claude Code

Install the plugin once, then start a feature in your project:

```text
/plugin install specone --marketplace visieai/specone#dist
/specone:spec Users can reset their password by email
```

The first run sets up the project, with at most one question.

### Any other agent

1. Install the CLI once, with [uv](https://docs.astral.sh/uv/getting-started/installation/)
   (or [pipx](https://github.com/visieai/specone/blob/main/docs/install.md#one-person-uv-or-pipx)):

   ```sh
   uv tool install "git+https://github.com/visieai/specone.git@v0.34.0#subdirectory=plugin/cli"
   ```

2. Set up the project once, naming your agents:

   ```sh
   cd your-project
   specone init --tools codex
   ```

   A plain `specone init` finds them. Follow the steps it prints, then
   commit what it created.

3. In a new session, type `$specone-spec Add CSV export for the current report`
   in Codex, or ask other agents to "use the skill specone-spec: ...".

Per-agent notes: [tools table](https://github.com/visieai/specone/blob/main/docs/install.md#supported-ai-tools).
`$specone-help all` lists every CLI command.

- **Upgrading?** Update the plugin ([how](https://github.com/visieai/specone/blob/main/docs/install.md#upgrade)) and
  restart Claude Code. Then update with `/specone:init`, or `specone init`
  in a terminal, once per project; `specone next` tells you when.
- **No AI tool?** Run `specone init` once, then
  `specone new <ID> --title "<title>"` and `specone validate <ID>`.

More ways: [team](https://github.com/visieai/specone/blob/main/docs/install.md#team-git-submodule),
[pinned version](https://github.com/visieai/specone/blob/main/docs/install.md#pin-a-version),
[Windows](https://github.com/visieai/specone/blob/main/docs/install.md#windows), [uninstall](https://github.com/visieai/specone/blob/main/docs/install.md#remove).

## Example: one feature, from idea to pull request

```text
> /specone:spec Users can reset their password by email
A. Should a reset link expire? Replies: `no`, or a time. Recommended: after 30 minutes
> yes
specone: PWRESET has 3 ACs, full lane. Next: `/specone:approve PWRESET`
> /specone:approve PWRESET
implement done: red run (3 tests failed), green run (3 passed)
review done: no blocker or major
verify done: make check passed at commit 4f2a9c1
specone: A. Push `feat/pwreset` and open a PR? Recommended: yes
> yes
```

Only you should approve. A hook refuses the usual approval forms an agent
types in Claude Code (and Codex, Copilot CLI and Gemini CLI once their hook
is active). The pull request diff of `state.json`, `review.sarif` and
`.specone/audit-waivers.toml` is the control.

Each reply ends with a `Next:` line; setup turns on prompt suggestions in
Claude Code. Step by step: [quick start](https://github.com/visieai/specone/blob/main/docs/quickstart.md).

## How it works

Approved ACs are frozen. Agents plan and build; the CLI checks that every AC
has a test seen failing, then passing ([stages](https://github.com/visieai/specone/blob/main/docs/guide.md#the-idea),
[concepts](https://github.com/visieai/specone/blob/main/docs/concepts.md)).

**Secrets stay out:** in the tools that have it, a hook refuses agent calls
that name keys, credentials and token files (such as `.env`), or files you
list in `[secrets] files`. It is not a sandbox
([details](https://github.com/visieai/specone/blob/main/docs/install.md#secret-files), [what specone trusts](https://github.com/visieai/specone/blob/main/SECURITY.md)).

## Requirements

- Python 3.11 or newer, and git. No other Python packages
  ([fix an old Python](https://github.com/visieai/specone/blob/main/docs/troubleshooting.md#specone-needs-python-311-or-newer)).
- Claude Code 2.1.275 or later for the plugin (2.1.287 or later for the
  `Next:` prompt suggestion).
- macOS, Linux or Windows ([install](https://github.com/visieai/specone/blob/main/docs/install.md)).

## Commands

### Where you type what

| Where | How you call it | Example |
|---|---|---|
| Claude Code chat (plugin) | `/specone:<name>` | `/specone:fix the total is wrong` |
| OpenAI Codex | `$specone-<name>` | `$specone-fix the total is wrong` |
| Other AI tools (Cursor, Copilot, ...) | ask for the skill `specone-<name>` | "use the skill specone-fix: the total is wrong" |
| A terminal or CI | `specone <command>` | `specone validate --require-tests` |

In Codex: `$specone-spec`, `$specone-fix`,
`$specone-status`, `$specone-help`, `$specone-security` and `$specone-init`.
`specone --help` lists every command in three groups: **you use** (`init`,
`status`, `validate`, `audit`), **you decide** (`approve`) and
**used by the skills** (the rest, `next` too). `specone approve <ID>` takes
your git name; use `--by "<name>"` to approve under another name
([all commands](https://github.com/visieai/specone/blob/main/docs/commands.md)).

## Security check

`/specone:security [folder]` in Claude Code, `$specone-security` in Codex, or ask for the skill `specone-security` in other tools.
It checks the whole project or one folder; the dependency check is always project-wide.
An AI review (read-only by tool limits in Claude Code and by instruction in Codex) finds code issues, and your packages are checked against OSV ([details](https://github.com/visieai/specone/blob/main/docs/security.md#run-the-security-check)).
- **What it does not check:** secrets in git history (use GitHub secret scanning or gitleaks), IaC and container misconfiguration, DAST, SBOM and license checks, and a security review in the review Action. See [what specone checks and what it does not](https://github.com/visieai/specone/blob/main/docs/security.md#what-specone-checks-and-what-it-does-not).

## Supported AI tools

Claude Code is the verified path: its plugin adds the guard hook and the
owner's slash commands. Other tools get the same skills and `AGENTS.md`
rules with `specone init --tools <names>`. [Every tool](https://github.com/visieai/specone/blob/main/docs/install.md#supported-ai-tools).

## Why spec-driven

- Without a written target, an agent guesses your intent.
- The approved spec is the contract.
- Each AC has a test [seen failing, then passing](https://github.com/visieai/specone/blob/main/docs/concepts.md#red-and-green-runs), checked by the CLI, not the AI.
- Reviews compare the code with the ACs.
- The spec stays in the repo to explain the code later.

## How specone fits with other spec tools

GitHub Spec Kit, Kiro and OpenSpec help you write specs and plans. specone
adds checks: the CLI refuses to mark a spec done without its proof, and the
pull request diff shows a changed proof file. It works alongside Spec Kit and Superpowers ([setup](https://github.com/visieai/specone/blob/main/docs/install.md#spec-kit-and-superpowers)).
[Comparison](https://github.com/visieai/specone/blob/main/docs/comparison.md).

## Check every pull request

- **In CI:** `specone init --pr-check` adds a check ([CI](https://github.com/visieai/specone/blob/main/docs/install.md#ci), [details](https://github.com/visieai/specone/blob/main/docs/install.md#pull-request-check)).
- **Free review:** the review Action checks the change against your ACs,
  with your LLM API key ([setup](https://github.com/visieai/specone/blob/main/review/README.md)).
- **Weekly:** `specone init --audit-schedule` adds a dependency check. GitHub
  pauses it in public repositories after 60 days without activity
  ([details](https://github.com/visieai/specone/blob/main/docs/install.md#weekly-dependency-check)).

## Security and privacy

The hook guarding [secret files](https://github.com/visieai/specone/blob/main/docs/install.md#secret-files) and
human-only steps is a safety net, not a sandbox. specone has no runtime
dependencies, pushes only after your yes, never merges or deploys and sends
no telemetry. It asks GitHub for releases at most once a day (4 hours after a
failure; [turn it off](https://github.com/visieai/specone/blob/main/docs/install.md#one-person-uv-or-pipx)), `specone audit`
asks OSV and the review Action sends the diff to your LLM provider.
[docs/security.md](https://github.com/visieai/specone/blob/main/docs/security.md), [SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md),
[performance](https://github.com/visieai/specone/blob/main/docs/security.md#performance), [network use](https://github.com/visieai/specone/blob/main/docs/install.md#network-use), [settings](https://github.com/visieai/specone/blob/main/docs/guide.md#optional-settings).

## Versions

v0.34.0 is the latest stable. Nothing stable breaks without notice one
release ahead
([what is stable](https://github.com/visieai/specone/blob/main/docs/contract.md)).

## Learn more

- [Docs site](https://visieai.github.io/specone/) · [Guide](https://github.com/visieai/specone/blob/main/docs/guide.md) ·
  [Team workflow](https://github.com/visieai/specone/blob/main/docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build) ·
  [Troubleshooting](https://github.com/visieai/specone/blob/main/docs/troubleshooting.md) · [All docs](https://github.com/visieai/specone/blob/main/docs/README.md) · [Changelog](https://github.com/visieai/specone/blob/main/CHANGELOG.md)
- Questions: [GitHub issues](https://github.com/visieai/specone/issues) · Private security
  reports: [SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md) · [Contributing](https://github.com/visieai/specone/blob/main/CONTRIBUTING.md) · License: [MIT](LICENSE)
