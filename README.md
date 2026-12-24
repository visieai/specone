# specone

[![CI](https://github.com/visieai/specone/actions/workflows/ci.yml/badge.svg?event=merge_group)](https://github.com/visieai/specone/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/visieai/specone)](https://github.com/visieai/specone/releases)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](#requirements)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Spec-driven development for AI coding agents, with tests proven red then green by a CLI.

specone turns a plain idea into tested, reviewed code with your AI coding
agent. You approve a short spec; the CLI, not the AI, checks that every
acceptance criterion has a test that failed first and passes now.

**Why:** AI agents write code fast, but nothing checks that the code does
what you asked. specone checks it by code, and asks you only when a
decision is needed. More: [why spec-driven](#why-spec-driven).

**Agents:** Claude Code (native plugin, the verified path); the same
skills install for OpenAI Codex, GitHub Copilot, Cursor, Antigravity CLI,
Gemini CLI, OpenCode, Windsurf, Cline and Zed
([what works where](#supported-ai-tools)).

**Status:** version 0.32.0, see [Versions](#versions).

**Contents:** [Quick start](#quick-start) ·
[Example](#example-one-feature-from-idea-to-pull-request) ·
[How it works](#how-it-works) · [Requirements](#requirements) ·
[What's new](#whats-new-in-v032) · [Settings](#optional-settings) ·
[Commands](#commands) · [Security check](#security-check) ·
[Supported AI tools](#supported-ai-tools) · [In a team](#in-a-team) ·
[CI and the review Action](#check-every-pull-request) ·
[Security and performance](#security-and-performance) · [Privacy](#privacy) ·
[Versions](#versions) · [Learn more](#learn-more) · [Support](#support) ·
[Contributing](#contributing) · [License](#license)

## Quick start

You need Python 3.11 or newer and git ([all requirements](#requirements)).
specone detects Python, Node (JavaScript and TypeScript) and Go projects
(`specone audit` covers the same three ecosystems). Python, Node and Go
projects are each tested end to end in CI on fixture projects.

### Claude Code

Install the plugin once (Claude Code 2.1.275 or later), from specone's own
GitHub marketplace:

```text
/plugin install specone --marketplace visieai/specone#dist-v0.32.0
```

Then, in your project:

```text
/specone:spec Users can reset their password by email
```

That is all. The first run sets up the project, with at most one setup
question. You can also describe the feature in plain words; specone usually
picks it up (use `/specone:spec` to be sure).

### Any other agent

Codex, Copilot, Cursor, Antigravity CLI, Gemini CLI, OpenCode, Windsurf,
Cline and Zed use the same skills, copied into the project.

1. Install the CLI once, with [uv](https://docs.astral.sh/uv/getting-started/installation/)
   (or [pipx](docs/install.md#one-person-uv-or-pipx)):

   ```sh
   uv tool install "git+https://github.com/visieai/specone.git@v0.32.0#subdirectory=plugin/cli"
   ```

2. Set up the project once. Name your agent: `codex`, `copilot`, `cursor`,
   `antigravity`, `gemini`, `opencode`, `windsurf`, `cline` or `zed`
   (several: `--tools codex,cursor`):

   ```sh
   cd your-project
   specone init --tools codex
   ```

   A plain `specone init` finds the agents the project already uses (for
   example a `.cursor/` folder or `.github/copilot-instructions.md`), sets up
   their skills and prints `detected: ...`; pass `--tools` to choose
   yourself. Then follow the setup steps init prints:
   check the detected app stacks and test commands, resolve any warnings,
   confirm the stack with `specone stack detect --write --confirmed`, fill
   the TODO notes in `.specone/knowledge/`, and commit the files init
   created, including the skills folder. If the project already has an
   `AGENTS.md`, init adds the specone section at its end between
   `<!-- specone -->` lines and leaves your own lines as they are (the
   section is the [project template](plugin/cli/src/specone/templates/AGENTS.md)).

3. Start a new agent session and ask for the skill:

   | Agent | Type |
   |---|---|
   | OpenAI Codex | `$specone-spec Add CSV export for the current report` (or choose it from `/skills`) |
   | Every other agent | "use the skill specone-spec: users can reset their password by email" |

   Review the summary and approve the criteria before the build starts:
   run the `specone approve <ID>` command the agent shows, in a terminal.

Per-agent notes (Copilot in VS Code, older Gemini CLI, Aider) are in the
[compatibility table](#supported-ai-tools). In Codex, `$specone-help` is
the short command guide and `$specone-help all` lists every CLI command;
you can also describe a feature or an advanced Specone operation in plain
words.

### Other ways to install

- **A team?** A git submodule pins one specone version for everyone:
  [docs/install.md](docs/install.md#team-git-submodule).
- **Always the newest release:** use `#dist` (or `@dist`) instead of the
  tag, and turn on plugin auto-update.
- **No AI tool?** Run `specone init` once in the project; then
  `specone new <ID> --title "<title>"` writes the spec template and
  `specone validate <ID>` checks it.
- **Upgrading?** Install the new tag
  ([how](docs/install.md#claude-code-plugin)), restart Claude Code, then
  update with `/specone:init`, or `specone init` in a terminal, once in each
  project; `specone next` tells you when. If you edited a skill copy,
  `specone init --replace-skills` backs it up and places the new one.

Older Claude Code, pipx, Windows, upgrade and uninstall:
[docs/install.md](docs/install.md). New to spec-driven development? Read
the one-page [guide](docs/guide.md).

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

In Claude Code the same questions come as a picker with the recommended
option first.

**2. It writes the spec, a spec reviewer checks it, and you approve.** Each
acceptance criterion (AC) in `specs/features/pwreset/spec.md` is a result a
test can check:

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

Only you can approve (in other agents: `specone approve PWRESET` in a
terminal). From here the ACs are frozen.

**3. It builds without stopping.** Tests first, seen failing; then code,
seen passing; then a review for spec compliance and security; then your
own checks:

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

**5. Later pull requests are held to the same ACs.** Someone changes the
reset code and drops a test. The free
[review Action](#check-every-pull-request) reports it on the pull request
(this check needs no LLM key):

```text
PWRESET-AC03 is touched by this pull request and no test mentions it.
```

Your part was one line, one `yes` and one approval. Each reply ends with
one `Next:` line; setup turns on prompt suggestions in Claude Code, so that
step often shows as grey text you accept with Tab
([details](docs/guide.md#what-you-do)).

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
  shows the command; in Claude Code it is `/specone:approve`, which only a
  person can start). In Claude
  Code a hook stops agents from approving, waiving or forcing
  on their own ([details](docs/troubleshooting.md#is-a-human-only-command-or-written-only-by-the-specone-cli)).
- **Secrets stay out:** agents never open keys, credentials and token files
  (such as `.env`), or files you list in `[secrets] files`; in Claude Code a
  hook refuses every tool call that names one
  ([details](docs/install.md#secret-files), [what specone trusts](SECURITY.md)).

## Requirements

- Python 3.11 or newer, and git. No other Python packages. The launchers
  look for `python3.14` down to `python3.11`, then `python3`, `python` and
  `py -3`; with none at 3.11 or newer they run a `specone` on PATH (a uv or
  pipx install brings its own Python), else stop and name what they found
  ([fix](docs/troubleshooting.md#specone-needs-python-311-or-newer)).
- Claude Code 2.1.275 or later for the plugin; uv or pipx for the CLI
  ([docs/install.md](docs/install.md)).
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

Full list, with the behavior changes: [CHANGELOG.md](CHANGELOG.md).

## Optional settings

- **One check command:** set `check = "make check"` (the command your CI
  runs) for an app in `.specone/config.toml`, and verify runs that.
- **Ticket link:** add `ticket: PROJ-123` to a spec's front matter, and the
  done step copies it into the change note and the PR text.

Details: [docs/guide.md](docs/guide.md#optional-settings).

## Commands

### Where you type what

Use the syntax for your tool.

| Where | How you call it | Example |
|---|---|---|
| Claude Code chat (plugin) | `/specone:<name>` | `/specone:fix the total is wrong` |
| OpenAI Codex | `$specone-<name>` | `$specone-fix the total is wrong` |
| Other AI tools (Cursor, Copilot, ...) | ask for the skill `specone-<name>` | "use the skill specone-fix: the total is wrong" |
| A terminal or CI | `specone <command>` | `specone validate --require-tests` |

Day to day you only use the chat commands. The agent runs the `specone`
terminal commands for you.

### In your AI tool

| Codex | Claude Code | What it does |
|---|---|---|
| `$specone-spec <idea or ID>` | `/specone:spec <idea or ID>` | Build a feature from an idea, all the way to done. With an ID, it resumes or changes that spec |
| `$specone-fix <bug>` | `/specone:fix <bug>` | Fix a bug with a test that failed first and keeps it fixed |
| `$specone-status` | `/specone:status` | Show your specs: what state each is in, what waits for you, how to fix each problem |
| `$specone-help` | `/specone:help` | List the commands (`/specone:status` shows the next step) |
| `$specone-security [folder]` | `/specone:security [folder]` | Review the code and audit the dependencies for security problems |
| `$specone-init` | `/specone:init` | Set up again, or change settings |
| `specone approve <ID>` (terminal) | `/specone:approve [<ID>...] [--pr <N>]` | Approve a spec's ACs (only you can start it) |
| `specone findings waive <ID> <F>... --type <type> --reason "<text>"` or `specone audit waive <advisory ID> --reason "<text>"` (terminal) | `/specone:waive <ID> <finding>... <false-positive\|accepted-risk\|wont-fix> <reason>` or `/specone:waive <advisory ID> <reason>` | Waive review findings with a reason type (`false-positive`: the finding is wrong; `accepted-risk`: it is real, and you accept the risk; `wont-fix`: it is real, and you will not fix it) and a reason, or a dependency advisory for 30 days (only you) |

A stopped run (a question, your approval) goes on with the same command.

### In a terminal and CI

Use `specone` if it is on your PATH. Otherwise, from the project root,
use `.specone/bin/specone` (Windows `.specone/bin/specone.cmd`).
For example, `specone status` and `.specone/bin/specone status` both show project status.

| Command | What it does |
|---|---|
| `specone status` | Show every spec and its next step |
| `specone validate --require-tests --from-state implementing` | Check every spec, and fail when a spec in progress has an acceptance criterion without a test (use in CI) |
| `specone audit` | Check dependency versions for known vulnerabilities (OSV; uses the network) |
| `specone pr <ID>` | Push a done spec's branch and open its PR with `gh`, titled from `pr.md` (the skills run it only after your yes) |
| `specone approve [<ID>]` | Approve a spec's ACs yourself (name from git `user.name`, or `--by "<name>"` for another name); `--pr <n>` records an approving GitHub review of the spec's pull request ([details](docs/guide.md#in-a-team-someone-else-approves-the-spec-engineers-build)) |

`specone --help` lists every command in three groups: **you use** (`init`,
`status`, `validate`, `audit`), **you decide** (`approve`) and
**used by the skills** (the rest, `next` too).

## Security check

`/specone:security [folder]` in Claude Code, `$specone-security` in Codex,
or ask for the skill `specone-security` in Copilot and other tools. It checks
the whole project or one folder; the dependency check is always project-wide.

- **Code:** an AI security review (a separate read-only reviewer where the tool has subagents), then a second pass keeps only findings it can reproduce.
- **Dependencies:** the versions in your Python, Node and Go manifests are checked against OSV (osv.dev); with a supported lockfile, the packages it pulls in too (list in [docs/security.md](docs/security.md)). For Go, the standard library is checked at the `toolchain` or `go` version in `go.mod`. A package a lockfile resolves from a private registry is not sent and is listed by name only; when the project sets a private registry or index, packages whose lockfile does not record their source are not sent either. It needs the network: offline it shows the code findings, writes no report and fixes nothing.
- **Fixes:** you pick what to fix, and each item not picked needs your reason. A code finding a local test can reproduce is fixed through `/specone:fix` with a test that fails first; other picked items and upgrades (each after your yes) are changed on a `fix/secure-<date>` branch and not committed, so you review them first. Each open item gets one `/specone:fix` command; an advisory with no fixed version can be replaced (or removed), mitigated in code, or waived with a reason. A SARIF report is written to `.specone/reports/`.
- **Weekly:** `specone init --audit-schedule` adds an optional weekly dependency check in GitHub Actions ([details](#check-every-pull-request)).
- **Limits:** an AI review can miss problems, and a package whose lockfile does not record its registry is sent to OSV unless a private setting or `[audit] private_packages` covers it ([docs/security.md](docs/security.md)).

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

Every tool gets the same skills and rules. What differs is how they
install and what the tool enforces:

| Agent | Install | Start with | Skills | `AGENTS.md` rules | Checked |
|---|---|---|---|---|---|
| Claude Code | plugin ([Quick start](#claude-code)) | `/specone:spec` | yes | yes, enforced by hooks | Verified |
| OpenAI Codex | `specone init --tools codex` | `$specone-spec` | yes | yes | Integration files verified |
| GitHub Copilot | `--tools copilot` | skill `specone-spec` | yes | yes; in VS Code, enable `chat.useAgentsMdFile` | Integration files verified |
| Cursor | `--tools cursor` | skill `specone-spec` | yes | yes | Compatible |
| Antigravity CLI (`agy`) | `--tools antigravity` | skill `specone-spec` | yes | yes | Compatible |
| Gemini CLI | `--tools gemini` | skill `specone-spec` | yes | yes; older versions need `context.fileName` | Compatible |
| Windsurf | `--tools windsurf` | skill `specone-spec` | yes | yes | Compatible |
| OpenCode | `--tools opencode` | skill `specone-spec` | yes | not checked | Compatible |
| Cline | `--tools cline` | skill `specone-spec` | yes, in `.cline/skills/` | not checked | Compatible |
| Zed | `--tools zed` | skill `specone-spec` | yes, in a trusted worktree | yes | Compatible |
| Aider | none: `aider --read AGENTS.md` | `specone next` | no | yes | Compatible |

Skills go to `.agents/skills/` unless the table says otherwise.

- **Verified**: the whole flow, from idea to done, was run in that tool and
  recorded (Claude Code, also in automated evals).
- **Integration files verified**: the skills and `AGENTS.md` were checked
  against the tool's own docs. A full run there is not recorded yet.
- **Compatible**: the skills install there, but neither check was done.

**Only in Claude Code:** the native plugin, the hooks that enforce the
secret-file and human-only rules, and the slash commands `/specone:approve`
and `/specone:waive`. Every other tool gets the skills and `AGENTS.md`
only, so there those rules are instructions, not enforced, and you approve
or waive with the CLI command the agent shows, in a terminal.
**Helper agents:** the steps use fresh subagents where the tool has them;
without subagents the session does the step itself. Native plugins for
other tools are a proposal
([docs/proposals/2026-12-08-native-plugins.md](docs/proposals/2026-12-08-native-plugins.md)).

**Live checks:** the owner runs one headless scenario in Gemini CLI,
OpenCode, Codex and Antigravity once per release; the results, once run,
are in [docs/install.md](docs/install.md#live-checks). The skills folder
of each tool: [docs/install.md](docs/install.md#supported-ai-tools).

**Other agents that read `.agents/skills/`** (their own docs say Kiro CLI
3.7.1 or later, goose and Junie do): `specone init --tools codex` places
the skills there. Not tested with specone.

Several at once: `specone init --tools codex,cursor`. With the plugin, leave
`claude` out, or each skill shows twice.

## Why spec-driven

- Spec-driven development puts the "what" before the "how": you agree on what to build before the agent writes code.
- Without a written target, an AI agent guesses what you meant and drifts on long tasks.
- The work moves in steps (spec, plan, tests, code) instead of one prompt and one large answer.
- The spec you approve is the contract: "done" means its acceptance criteria are met, and each one is testable.
- The spec stays in the repo and explains later why the code is the way it is.
- What specone adds: the CLI, not the AI, checks that each criterion has a test seen failing, then passing, and reviews compare the code with the approved criteria.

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

**Weekly dependency check:** `specone init --audit-schedule` (or yes when
setup asks) adds a GitHub Actions workflow that runs `specone audit` every
week and keeps one issue listing new advisories. GitHub pauses scheduled
workflows in a public repository after 60 days without activity.
[Details](docs/install.md#weekly-dependency-check).

**Pull request check:** `specone init --pr-check` (or yes when setup asks)
adds a GitHub Actions workflow that runs `specone validate --require-tests`
on each pull request. [Details](docs/install.md#pull-request-check).

## Security and performance

**Security model** (policy: [SECURITY.md](SECURITY.md)):

- **Secret files are never opened.** The CLI skips them when it walks the
  project and leaves them out of review diffs
  ([the list](docs/install.md#secret-files)).
- **Human-only steps.** Agents cannot approve, waive, use `--force`, or
  edit a spec's `state.json` or `review.sarif` by hand.
- **Hooks.** In Claude Code one `PreToolUse` hook (`specone guard`)
  enforces both rules before each file, search and shell tool call. It is
  a safety net, not a sandbox: a script that opens a file or calls the CLI
  itself is not caught. In other tools the rules are instructions only.
- **No runtime dependencies.** The CLI and the review Action use only the
  Python standard library. specone pushes only after your yes and never
  merges or deploys.

**Performance** (one maintainer laptop, v0.32; yours will differ):

- `specone --version` starts in about 0.13 s (0.24 s in v0.31).
- The guard hook adds about 80 ms to each guarded tool call.
- Cache: compiled Python code is kept in your user cache folder
  (`~/Library/Caches/specone` on macOS, `$XDG_CACHE_HOME/specone` or
  `~/.cache/specone` on Linux, `%LOCALAPPDATA%\specone\Cache` on Windows),
  never in the project or the plugin folder. You can delete it; the next
  call fills it again.
- The review Action reuses an earlier review when nothing it reads changed.

## Privacy

specone sends no telemetry. `specone next` asks GitHub for the latest
release at most once a day; it sends no project data, is off in CI, and
`SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false` turns it off.
`specone audit` sends package names and versions to OSV (osv.dev), never
packages from a private registry or named in `[audit] private_packages`.
`specone pr` and `specone approve --pr` talk to GitHub through `gh`, with
your login. The review Action sends the pull request diff to the LLM
provider whose key you give it. Details:
[network use](docs/install.md#network-use).

## Versions

The latest stable release is v0.32.0, and releases follow semantic
versioning. The spec format, the CLI and its JSON output, the settings, the
commands, the review Action and the Spec Kit and Superpowers integration are
stable: none of them breaks without a notice one release ahead
([the full list](docs/contract.md)). Every change, with the step to take
when one is needed, is in the [changelog](CHANGELOG.md).

## Learn more

- [Docs site](https://visieai.github.io/specone/): these docs with search and a menu
- [Guide](docs/guide.md): spec-driven development with AI agents, one page
- [Install details](docs/install.md): team submodule, Windows, each AI
  tool, CI, Spec Kit and Superpowers
- [Use cases](docs/USE_CASES.md): the seven jobs specone does
- [Spec format](docs/spec-format.md): specone's open spec format, version 1
- [CLI JSON output](docs/cli-json.md): for scripts
- [What semver covers](docs/contract.md): the stable surface
- [Review Action](review/README.md)
- [Troubleshooting](docs/troubleshooting.md): setup and upgrade problems
- [All documentation](docs/README.md), including the developer docs
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the
  [Changelog](CHANGELOG.md)

## Support

Questions and bugs: [GitHub issues](https://github.com/visieai/specone/issues)
(use the issue forms). Security problems: report them privately, see
[SECURITY.md](SECURITY.md).

## Contributing

Bug reports, ideas and pull requests are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first: setup, `make check` and the
rules for changes.

## License

[MIT](LICENSE)
