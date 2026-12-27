# specone

[![CI](https://github.com/visieai/specone/actions/workflows/ci.yml/badge.svg?event=merge_group)](https://github.com/visieai/specone/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/visieai/specone)](https://github.com/visieai/specone/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#requirements)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Spec-driven development for AI coding agents, with tests proven red then green by a CLI.

You approve a short spec. Your AI coding agent builds it, and the CLI
checks that every acceptance criterion has a test that failed first and
passes now.

**Why:** AI agents write code fast, but nothing checks that it does what
you asked. specone checks it by code and asks you only for decisions ([why spec-driven](#why-spec-driven)).

**Agents:** Claude Code (native plugin, the verified path), plus Codex,
Copilot, Cursor and seven more ([what works where](#supported-ai-tools)).

**Status:** version 0.33.0, see [Versions](#versions).

**Contents:**

- [Quick start](#quick-start) ·
  [Example](#example-one-feature-from-idea-to-pull-request) ·
  [How it works](#how-it-works) · [Requirements](#requirements) ·
  [What's new](#whats-new-in-v032) · [Settings](#optional-settings)
- [Commands](#commands) · [Security check](#security-check) ·
  [Supported AI tools](#supported-ai-tools) · [In a team](#in-a-team) ·
  [CI checks](#check-every-pull-request)
- [Security and speed](#security-and-performance) · [Privacy](#privacy) ·
  [Versions](#versions) · [Learn more](#learn-more) · [Support](#support) ·
  [Contributing](#contributing) · [License](#license)

## Quick start

Python, Node and Go projects are each tested end to end in CI on fixture
projects. Node covers JavaScript and TypeScript.

### Claude Code

Install the plugin once from specone's GitHub marketplace.
[Requirements](#requirements) lists the Claude Code version.

```text
/plugin install specone --marketplace visieai/specone#dist
```

Then, in your project:

```text
/specone:spec Users can reset their password by email
```

The first run sets up the project, with at most one question. You can
also describe the feature in plain words; specone usually picks it up (use
`/specone:spec` to be sure).

### Any other agent

Other agents use the same skills, copied into the project.

1. Install the CLI once, with [uv](https://docs.astral.sh/uv/getting-started/installation/)
   (or [pipx](https://github.com/visieai/specone/blob/main/docs/install.md#one-person-uv-or-pipx)):

   ```sh
   uv tool install "git+https://github.com/visieai/specone.git@v0.33.0#subdirectory=plugin/cli"
   ```

2. Set up the project once. Name your agent, such as `codex` or `cursor`
   (several: comma-separated):

   ```sh
   cd your-project
   specone init --tools codex
   ```

   A plain `specone init` finds the agents the project uses. Then
   follow its steps: check the detected stacks and test commands, fix
   warnings, run `specone stack detect --write --confirmed`, fill the TODO
   notes in `.specone/knowledge/`, and commit what init created, skills
   folder included. An existing `AGENTS.md` keeps your lines; init adds its
   [section](plugin/cli/src/specone/templates/AGENTS.md) at the end.

3. Start a new agent session and ask for the skill:

   | Agent | Type |
   |---|---|
   | OpenAI Codex | `$specone-spec Add CSV export for the current report` (or choose it from `/skills`) |
   | Every other agent | "use the skill specone-spec: users can reset their password by email" |

   To approve, run the `specone approve <ID>` command the agent shows in a
   terminal.

Per-agent notes: [tools table](https://github.com/visieai/specone/blob/main/docs/install.md#supported-ai-tools).
In Codex, `$specone-help all` lists every CLI command, and plain words work,
even for advanced steps.

### Other ways to install

- **A team?** Use a [git submodule](https://github.com/visieai/specone/blob/main/docs/install.md#team-git-submodule).
- **Stay on one release?** [Pin a tag](https://github.com/visieai/specone/blob/main/docs/install.md#pin-a-version).
- **No AI tool?** Run `specone init` once, then
  `specone new <ID> --title "<title>"` and `specone validate <ID>`.
- **Upgrading?** Update the plugin
  ([how](https://github.com/visieai/specone/blob/main/docs/install.md#upgrade)) and restart Claude Code. Then
  update with `/specone:init`, or `specone init` in a terminal, once in each
  project; `specone next` tells you when.

[Windows, uninstall and more](https://github.com/visieai/specone/blob/main/docs/install.md). New to
spec-driven development? Read the [guide](https://github.com/visieai/specone/blob/main/docs/guide.md).

## Example: one feature, from idea to pull request

**1. You give one line. specone asks only what the code cannot answer.**

```text
> /specone:spec Users can reset their password by email

specone:
A. Should a reset link expire? Replies: `no`, or a time. Recommended: after 30 minutes
B. Same answer for an unknown email? Replies: `yes`, `no`. Recommended: yes

Reply `yes` to accept every recommendation, or answer each by letter (`A: F1`, `B: no`).
> yes
```

**2. It writes the spec, a reviewer checks it, and you approve.** Each
acceptance criterion (AC) is testable:

```markdown
### PWRESET-AC02: A link works once, within 30 minutes

- **Given** a reset link that was sent less than 30 minutes ago
- **When** the user opens it and sets a new password
- **Then** the password is changed and the same link is refused afterwards
```

```text
specone: PWRESET has 3 ACs, full lane:
  PWRESET-AC01  Request a reset link by email
  PWRESET-AC02  A link works once, within 30 minutes
  PWRESET-AC03  An unknown email gets the same answer
Next: `/specone:approve PWRESET`
> /specone:approve PWRESET
```

Only you can approve.

**3. It builds without stopping:**

```text
plan done: state planned, next: implement
implement done: red run (3 tests failed), green run (3 passed)
review done: no blocker or major
verify done: make check passed at commit 4f2a9c1
done: PWRESET done; change note and PR text written
specone: A. Push `feat/pwreset` and open a PR? Replies: `yes`, `no`. Recommended: yes
> yes
```

**4. The evidence stays in the repository**, next to the spec:

```text
specs/features/pwreset/
  spec.md        the ACs you approved
  design.md      the plan: the files and tasks that cover every AC
  state.json     written by the CLI: approval, red run, green run, review, verify
  review.sarif   the review findings
  changes/       the change note
  pr.md          the PR title and description
```

**5. Later pull requests are held to the same ACs.** If someone drops
a test, the free [review Action](#check-every-pull-request) reports it, with
no LLM key needed:

```text
PWRESET-AC03 is touched by this pull request and no test mentions it.
```

Your part: one line, one `yes`, one approval. Each reply ends with a
`Next:` line, and setup turns on prompt suggestions in Claude Code, so you
can often accept it with Tab ([details](https://github.com/visieai/specone/blob/main/docs/guide.md#what-you-do)).

## How it works

Four stages, with CLI-enforced checkpoints:

```text
Spec  →  Approve  →  Build  →  Ship
```

| Stage | Checkpoints |
|---|---|
| **Spec** | spec review |
| **Approve** | your approval |
| **Build** | plan (skipped for small changes), red, green |
| **Ship** | review and fixes, verify (your checks), done (project notes and PR text) |

- **You decide what:** the spec's ACs. Once approved, they are frozen; a
  change needs a new approval.
- **The agents build how:** the plan names the files and tasks that cover
  every AC. Each step runs in a fresh agent until it needs your decision.
- **The CLI checks it:** every AC has a test seen failing, then passing,
  and nothing reaches done with an open blocker. The review and you judge
  whether a test really checks its AC.
- **Your decisions stay yours:** in Claude Code, only a person can start
  `/specone:approve`, and a hook stops agents from approving, waiving or
  forcing on their own
  ([details](https://github.com/visieai/specone/blob/main/docs/troubleshooting.md#is-a-human-only-command-or-written-only-by-the-specone-cli)).
- **Secrets stay out:** agents never open keys, credentials and token files
  (such as `.env`), or files you list in `[secrets] files`. In Claude Code a
  hook refuses every tool call that names one
  ([details](https://github.com/visieai/specone/blob/main/docs/install.md#secret-files), [what specone trusts](https://github.com/visieai/specone/blob/main/SECURITY.md)).

## Requirements

- Python 3.11 or newer, and git. No other Python packages
  ([fix an old Python](https://github.com/visieai/specone/blob/main/docs/troubleshooting.md#specone-needs-python-311-or-newer)).
- Claude Code 2.1.275 or later for the plugin (2.1.287 or later for the
  `Next:` prompt suggestion); uv or pipx for the CLI
  ([docs/install.md](https://github.com/visieai/specone/blob/main/docs/install.md)).
- `gh` (GitHub CLI) only for `specone pr` and `specone approve --pr`.
- The network only for `specone audit` and the daily update check
  ([Privacy](#privacy)).
- macOS, Linux or Windows; CI tests all three.

## What's new in v0.32

- `specone init --replace-skills` places the new skill when you edited a
  copy (yours goes to `.specone/backup/`); untouched skills a release no
  longer ships are removed.
- `specone audit`: `[audit] private_packages` and `GOPRIVATE` keep names
  off OSV, and the Go standard library is checked. An advisory with no fix
  can be replaced, mitigated or waived; only you store a waiver
  (`/specone:waive <advisory ID> <reason>`, for 30 days).
- The security report uses four severities: critical, high, medium, low.
- Questions come as a picker, or as lettered text with a recommended
  answer; `yes` accepts every recommendation.
- Red and green runs run only the spec's own tests; the full suite runs in
  verify.

Full list, with the behavior changes: [CHANGELOG.md](https://github.com/visieai/specone/blob/main/CHANGELOG.md).

## Optional settings

Set the check command verify runs, or add a ticket link to a spec:
[docs/guide.md](https://github.com/visieai/specone/blob/main/docs/guide.md#optional-settings).

## Commands

### Where you type what

| Where | How you call it | Example |
|---|---|---|
| Claude Code chat (plugin) | `/specone:<name>` | `/specone:fix the total is wrong` |
| OpenAI Codex | `$specone-<name>` | `$specone-fix the total is wrong` |
| Other AI tools (Cursor, Copilot, ...) | ask for the skill `specone-<name>` | "use the skill specone-fix: the total is wrong" |
| A terminal or CI | `specone <command>` | `specone validate --require-tests` |

Day to day you use only the chat commands.

### In your AI tool

The main skills, in their Codex form: `$specone-spec`, `$specone-fix`,
`$specone-status`, `$specone-help`, `$specone-security` and `$specone-init`.
Every skill, with what it does: [docs/commands.md](https://github.com/visieai/specone/blob/main/docs/commands.md#skills).
A stopped run (a question, your approval) goes on with the same command.

| Codex | Claude Code | What it does |
|---|---|---|
| `$specone-security [folder]` | `/specone:security [folder]` | Check code and dependencies |

### In a terminal and CI

Without `specone` on your PATH, use `.specone/bin/specone` from the
project root (Windows `.specone/bin/specone.cmd`).
`specone approve <ID>` takes your name from git `user.name`; use
`--by "<name>"` to approve under another name
([details](https://github.com/visieai/specone/blob/main/docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build)).

`specone --help` lists every command in three groups: **you use** (`init`,
`status`, `validate`, `audit`), **you decide** (`approve`) and
**used by the skills** (the rest, `next` too).

## Security check

`/specone:security [folder]` in Claude Code, `$specone-security` in Codex,
or ask for the skill `specone-security` in other tools. It checks
the whole project or one folder; the dependency check is always project-wide.

- **Code:** an AI security review (a separate read-only reviewer where the tool has subagents), then a second pass keeps only findings it can reproduce.
- **Dependencies:** your Python, Node and Go packages are checked against OSV (osv.dev), with lockfiles where supported ([docs/security.md](https://github.com/visieai/specone/blob/main/docs/security.md)). For Go, the standard library is checked at the `toolchain` or `go` version in `go.mod`. A package from a private registry is not sent and is listed by name only. It needs the network: offline it shows the code findings, writes no report and fixes nothing.
- **Fixes:** you pick what to fix; each item not picked needs your reason. A reproducible code finding goes through `/specone:fix` with a test that fails first. Other picked items and upgrades (each after your yes) go on a `fix/secure-<date>` branch, not committed, for your review. Each open item gets one `/specone:fix` command. An advisory with no fixed version can be replaced (or removed), mitigated in code, or waived with a reason. A SARIF report goes to `.specone/reports/`.
- **Weekly:** `specone init --audit-schedule` adds a weekly dependency check ([details](#check-every-pull-request)).
- **Limits:** an AI review can miss problems. A package whose lockfile does not record its registry is sent to OSV, unless the project sets a private registry or index, or `[audit] private_packages` covers it.
- **What it does not check:** secrets in git history (use GitHub secret scanning or gitleaks), IaC and container misconfiguration, DAST, SBOM and license checks, and a security review in the review Action. See [what specone checks and what it does not](https://github.com/visieai/specone/blob/main/docs/security.md#what-specone-checks-and-what-it-does-not).

```text
1 code issue (1 critical) and 1 vulnerable package (1 high).
F1 critical src/pay.py:12 Stripe key sk_live_**** committed in code
Why it matters: anyone with the code can charge cards with this key
Fix: read the key from the environment and rotate it
GHSA-0000-0000-0000 high requirements.txt:3 example-lib 1.2.0 allows path traversal
Why it matters: a crafted file name can read files outside the upload folder
Fix: Upgrade example-lib to 1.2.5
...
Open items: F1 critical /specone:fix Stripe key committed in code (src/pay.py:12)
Next: /specone:fix Stripe key committed in code (src/pay.py:12)
```

## Supported AI tools

Claude Code is the verified path: the plugin adds hooks that enforce the
rules and the owner's slash commands, such as `/specone:approve`. Other
tools (Codex, Copilot, Cursor and more) get the same skills and
`AGENTS.md` rules with `specone init --tools <names>`. [Every tool, its
skills folder and status](docs/install.md#supported-ai-tools).

## Why spec-driven

- "What" comes before "how": you agree on what to build before the agent writes code.
- The work moves in steps (spec, plan, tests, code), not one prompt and one large answer.
- Without a written target, an AI agent guesses what you meant and drifts on long tasks.
- The spec is the contract: "done" means its testable criteria are met.
- The spec stays in the repo and explains the code later.
- specone adds checks by code: each criterion has a test seen failing, then passing. Reviews compare the code with the approved criteria.

## How specone fits with other spec tools

GitHub Spec Kit, Kiro and OpenSpec help you write specs and plans. specone
does that too, and adds checks by code: approved ACs frozen by hash, a test per AC seen red then green,
and a done guard the agent cannot skip. It also works alongside Spec Kit
and Superpowers and checks their plans by code: [docs/install.md](https://github.com/visieai/specone/blob/main/docs/install.md).

Its layout follows theirs: specs live in `specs/features/<id-lower>/`, each
spec's `state.json` next to its `spec.md`. Settings and knowledge live in `.specone/`.
The spec format is open and versioned, but specone-defined, not an industry standard:
[docs/spec-format.md](https://github.com/visieai/specone/blob/main/docs/spec-format.md).
[A detailed comparison](https://github.com/visieai/specone/blob/main/docs/comparison.md).

## In a team

By default, the person who runs `/specone:spec` approves the ACs, after
the spec-reviewer agent checks the draft. A team can instead have another
person approve each spec in one pull request and build it in a second:
[team workflow](https://github.com/visieai/specone/blob/main/docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build).

## Check every pull request

- **In CI:** `specone validate --require-tests --from-state implementing`
  fails on a broken spec, or on a spec in progress with an untested AC
  ([example](https://github.com/visieai/specone/blob/main/docs/install.md#ci)). `specone init --pr-check` adds a pull
  request check ([details](https://github.com/visieai/specone/blob/main/docs/install.md#pull-request-check)).
- **Free review:** the review Action checks each pull request against your
  ACs, with your own LLM API key ([setup](https://github.com/visieai/specone/blob/main/review/README.md)).
- **Weekly:** `specone init --audit-schedule` adds a weekly `specone audit`
  workflow. GitHub pauses it after 60 days without activity in a public
  repository ([details](https://github.com/visieai/specone/blob/main/docs/install.md#weekly-dependency-check)).

## Security and performance

In Claude Code a hook keeps agents out of
[secret files](https://github.com/visieai/specone/blob/main/docs/install.md#secret-files) and human-only steps; it is a
safety net, not a sandbox. specone has no runtime dependencies, pushes only
after your yes, and never merges or deploys. Details: [docs/security.md](https://github.com/visieai/specone/blob/main/docs/security.md),
[SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md) and [performance](https://github.com/visieai/specone/blob/main/docs/security.md#performance).

## Privacy

specone sends no telemetry. It checks GitHub for a new release at most once a
day, `specone audit` asks OSV, and the review Action sends the diff to
your LLM provider. Details, and turning the update check off:
[docs/security.md](https://github.com/visieai/specone/blob/main/docs/security.md) and
[network use](https://github.com/visieai/specone/blob/main/docs/install.md#network-use).

## Versions

Releases follow semantic versioning; v0.33.0 is the latest stable.
Nothing stable breaks without a notice one release ahead
([what is stable](https://github.com/visieai/specone/blob/main/docs/contract.md)).

## Learn more

- [Docs site](https://visieai.github.io/specone/), with search
- [Guide](https://github.com/visieai/specone/blob/main/docs/guide.md) · [Install](https://github.com/visieai/specone/blob/main/docs/install.md) ·
  [Use cases](https://github.com/visieai/specone/blob/main/docs/USE_CASES.md) · [Spec format](https://github.com/visieai/specone/blob/main/docs/spec-format.md) ·
  [JSON output](https://github.com/visieai/specone/blob/main/docs/cli-json.md) · [Stability](https://github.com/visieai/specone/blob/main/docs/contract.md)
- [Review Action](https://github.com/visieai/specone/blob/main/review/README.md) ·
  [Troubleshooting](https://github.com/visieai/specone/blob/main/docs/troubleshooting.md) ·
  [All docs](https://github.com/visieai/specone/blob/main/docs/README.md)
- [Contributing](https://github.com/visieai/specone/blob/main/CONTRIBUTING.md) · [Security](https://github.com/visieai/specone/blob/main/SECURITY.md) ·
  [Changelog](https://github.com/visieai/specone/blob/main/CHANGELOG.md)

## Support

Questions and bugs: [GitHub issues](https://github.com/visieai/specone/issues)
(use the issue forms). Report security problems privately:
[SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md).

## Contributing

Bug reports, ideas and pull requests are welcome. Read
[CONTRIBUTING.md](https://github.com/visieai/specone/blob/main/CONTRIBUTING.md) first.

## License

[MIT](LICENSE)
