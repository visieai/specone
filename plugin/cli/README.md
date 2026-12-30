# specone CLI

`specone` is the command-line half of [specone](https://github.com/visieai/specone),
which turns a plain idea into tested, reviewed code with your AI coding
agent. The CLI, not the AI, checks that every acceptance criterion has a
test that failed first and passes now. It creates and checks
specs, tracks each spec's state, and places the specone skills where your AI
tool reads them. It needs Python 3.11 or newer and git, and no other Python packages.

## Install

With [uv](https://docs.astral.sh/uv/) (recommended):

```sh
uv tool install "git+https://github.com/visieai/specone.git@v0.35.0#subdirectory=plugin/cli"
```

With [pipx](https://pipx.pypa.io/):

```sh
pipx install "git+https://github.com/visieai/specone.git@v0.35.0#subdirectory=plugin/cli"
```

`@v0.35.0` pins the release (the latest stable release); `@dist` always
gets the newest release ([which to use](https://github.com/visieai/specone/blob/main/docs/contract.md#which-version-to-install)).
To upgrade a pinned install, run the install line again with the new tag
and `--force`, then run `specone init` once in each project. To uninstall:
`uv tool uninstall specone` (or `pipx uninstall specone`).

## Use

In Claude Code with the plugin, run `/specone:spec <idea>`; the skills
call this CLI. For another AI tool, set the project up once:

```sh
specone --version
cd your-project
specone init --tools codex   # or cursor, copilot, gemini, ... (see the main README)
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
