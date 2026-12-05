# specone

specone turns a plain idea into tested, reviewed code with your AI coding
agent: you approve a short spec, and the CLI (not the AI) proves that every
acceptance criterion has a test that failed first and passes now.

**Why:** AI agents write code fast, but nothing checks that the code does
what you asked. specone checks it by code and asks you only when a
decision is needed.

specone adopts established standards where they exist and publishes its own
open, versioned spec format. That format is specone-defined, not an
industry-wide standard.

**Status:** version 0.2.0, an early preview. See [Stability](#stability).

## Quick start

You need Python 3.11 or newer and git. In Claude Code, install once:

```text
/plugin install specone --marketplace visieai/specone#v0.2.0
```

(Claude Code 2.1.275 or later; older: `/plugin marketplace add
visieai/specone#v0.2.0`, then `/plugin install specone@specone`.) To always
get the newest release, use `#dist` and turn on auto-update
([install](docs/install.md#claude-code-plugin)). Then, in your project:

```text
/specone:spec Users can reset their password by email
```

That is all. The first run sets up the project (it shows what it found and
asks at most one question). Then specone asks only what the code cannot
answer, writes the spec and waits for you to approve its acceptance
criteria. After that it plans, writes tests that fail first, writes the
code, reviews, verifies, updates the project's knowledge notes and
finishes, without asking "continue?".

- **A terminal, or another AI tool?** Install the CLI with
  [uv](https://docs.astral.sh/uv/getting-started/installation/):
  `uv tool install "git+https://github.com/visieai/specone.git@v0.2.0#subdirectory=plugin/cli"`.
  For another AI tool, run `specone init --tools codex` once in the
  project (other names [below](#supported-ai-tools)), then ask for the
  skill `specone-spec`.
- **No AI tool?** Run `specone new <ID> --title "<title>"` to write the spec
  template, then `specone validate <ID>` to check it.
- The plugin carries its own copy of the CLI. It uses the newest
  `python3.11` or later on PATH (stock macOS `python3` is 3.9), else a
  `specone` from the uv install.
- On Windows, use `.specone/bin/specone.cmd` for project CLI commands; it
  tries `py -3` and then `python`.
- Check the CLI install with `specone --version`.

New to spec-driven development? Read the one-page
[guide](docs/guide.md).

### Other ways to install

- **pipx:** `pipx install "git+https://github.com/visieai/specone.git@v0.2.0#subdirectory=plugin/cli"`
- **Team, version pinned in the project:** a git submodule on the `dist`
  branch; see [Install for a team](docs/install.md#team-git-submodule).

**Upgrade:** run the install line again with the new tag and `--force`
(pipx: `pipx install --force ...`). Plugin: run
`claude plugin marketplace remove specone`, then the plugin install line
with the new tag.
**Uninstall:** `uv tool uninstall specone` (pipx: `pipx uninstall specone`).
Plugin: `claude plugin marketplace remove specone` (it also removes the
plugin).

## Commands

In your AI tool (plugin names shown; other tools use `specone-<name>`, for
example the skill `specone-spec`):

| Command | What it does |
|---|---|
| `/specone:spec <idea or ID>` | Build a feature from an idea, all the way to done. With an ID, it resumes or changes that spec |
| `/specone:fix <bug>` | Fix a bug with a test that failed first and keeps it fixed |
| `/specone:status` | Show every spec, what waits for you, and how to fix each problem |
| `/specone:help` | Say what to do next |
| `/specone:security [folder]` | Check code and dependencies for security problems |
| `/specone:init` | Set up again, or change settings |

A stopped run (a question, your approval) goes on with the same command.

In a terminal:

| Command | What it does |
|---|---|
| `specone status` | Show every spec and its next step |
| `specone next` | Show the one next step |
| `specone validate` | Check every spec |
| `specone validate --require-tests` | Also fail when an acceptance criterion has no test (use in CI) |
| `specone audit` | Check dependency versions for known vulnerabilities (OSV; uses the network) |
| `specone init` | Set up specone in a project without the plugin |

`specone --help` lists these first; the other commands are used by the
skills.

## Supported AI tools

| Tool | Setup | How to start |
|---|---|---|
| Claude Code | the plugin (above), or `specone init --tools claude` | `/specone:spec` (plugin) or `/specone-spec` |
| OpenAI Codex | `specone init --tools codex` | ask for the skill `specone-spec` |
| Cursor | `specone init --tools cursor` | skill `specone-spec` |
| Gemini CLI, Antigravity | `--tools gemini` or `--tools antigravity` | skill `specone-spec` |
| GitHub Copilot | `--tools copilot` | skill `specone-spec` |
| Windsurf | `--tools windsurf` | skill `specone-spec` |
| Cline | `--tools cline` | skill `specone-spec` |
| OpenCode | `--tools opencode` | skill `specone-spec` |
| Zed | `--tools zed` | skill `specone-spec` |
| Aider | none | `aider --read AGENTS.md`, then `specone next` |

Several at once: `specone init --tools codex,cursor`. With the plugin,
leave `claude` out, or each skill shows twice. Per-tool details, Spec Kit
and Superpowers: [docs/install.md](docs/install.md).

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

## Stability

0.x versions may still change. Version 1.0.0 comes when all of these hold:

- CI is green on Linux, macOS and Windows;
- the paid agent evaluations meet their pass rates;
- the mass feature test passes the A/B gate (specone against plain
  prompting);
- the review Action has run on a real pull request;
- one real feature is built with specone on a real project;
- no high finding is open.

## Learn more

- [Guide](docs/guide.md): spec-driven development with AI agents, one page
- [Install details](docs/install.md): team submodule, Windows, each AI
  tool, CI, Spec Kit and Superpowers
- [Use cases](docs/USE_CASES.md): the six jobs specone does
- [Spec format](docs/spec-format.md): specone's open spec format, version 1
- [Review Action](review/README.md)
- [All documentation](docs/README.md), including the developer docs
- [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the
  [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
