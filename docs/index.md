# specone documentation

specone is spec-driven development for AI coding agents: you approve a
short spec, and the CLI, not the AI, checks that every acceptance criterion
has a test that failed first and passes now.

The overview, quick start and commands are in the
[README on GitHub](https://github.com/visieai/specone#readme).

## On this site

- [Install](install.md): quick install, the Claude Code plugin, uv, pipx,
  a team submodule, Windows, each AI tool and CI
- [Guide](guide.md): spec-driven development with AI agents, one page
- [Use cases](USE_CASES.md): the jobs specone does
- [Spec format](spec-format.md): the open spec format and its JSON Schema
- [CLI JSON output](cli-json.md): for scripts and CI that read
  `specone --json`
- [What semver covers](contract.md): the public contract
- [Security](security.md): what `specone audit` checks
- [Troubleshooting](troubleshooting.md): common setup problems and fixes
- [Changelog](https://github.com/visieai/specone/blob/main/CHANGELOG.md)

These pages are built from the `docs/` folder of the repository. To change
a page, edit it there in a pull request.
