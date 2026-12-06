# specone CLI

`specone` is the command-line half of [specone](https://github.com/visieai/specone):
feature-spec driven development for AI coding agents. It creates and checks
specs, tracks each spec's state, and places the specone skills where your AI
tool reads them. It needs Python 3.11 or newer and nothing else (no runtime
dependencies).

## Install

With [uv](https://docs.astral.sh/uv/) (recommended):

```sh
uv tool install "git+https://github.com/visieai/specone.git@v0.10.0#subdirectory=plugin/cli"
```

With [pipx](https://pipx.pypa.io/):

```sh
pipx install "git+https://github.com/visieai/specone.git@v0.10.0#subdirectory=plugin/cli"
```

`@v0.10.0` pins the release. For a channel instead, install `@stable` (the
last release promoted as stable) or `@dist` (the newest release); see
[release channels](../../docs/contract.md#release-channels-d0053). To upgrade a
pinned install, run the install line again with the new tag and `--force`. To uninstall:
`uv tool uninstall specone` (or `pipx uninstall specone`).

## Use

In Claude Code with the plugin, run `/specone:spec <idea>`; the skills
call this CLI. For another AI tool, set the project up once:

```sh
specone --version
cd your-project
specone init --tools codex       # or cursor, gemini, copilot, claude, ...
```

The commands you use yourself:

```sh
specone status                   # every spec and its next step
specone next                     # the one next step
specone validate --require-tests # every spec, and every AC has a test
specone audit                    # dependency vulnerabilities (OSV, network)
```

`specone --help` lists these first; the other commands are used by the
skills. Every command takes `--json`.

You can also skip the install and run the CLI from a checkout or a git
submodule: `plugin/cli/bin/specone`, or the `specone` launcher at the repo root.

See the [main README](https://github.com/visieai/specone#readme) for the
workflow, the Claude Code plugin and the skills.
