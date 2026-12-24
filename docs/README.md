# specone documentation

## For users

- [Docs site](https://visieai.github.io/specone/): the user pages below,
  built from this folder, with search
- [README](../README.md): what specone is, quick start, commands
- [Guide](guide.md): spec-driven development with AI agents, one page
- [Install](install.md): quick install, then Claude Code plugin, uv,
  pipx, team submodule, Windows, each AI tool, CI, Spec Kit and Superpowers
- [Use cases](USE_CASES.md): the seven jobs specone does
- [CLI package README](../plugin/cli/README.md): install and first commands
  of the `specone` command alone
- [Review Action](../review/README.md): free spec-aware review of pull
  requests
- [Spec format](spec-format.md): the open spec format, version 1, with its
  [JSON Schema](schemas/spec-format-1.schema.json) and the commit format
- [What semver covers](contract.md): the public contract
- [Security checks](security.md): what `specone audit` checks and how to
  run it on every pull request
- [Troubleshooting](troubleshooting.md): common setup problems and fixes
- [CLI JSON output](cli-json.md) and the [JSON schemas](schemas/): for
  scripts and CI that read `specone --json`
- [Security policy](../SECURITY.md), [Code of Conduct](../CODE_OF_CONDUCT.md)
  and [Changelog](../CHANGELOG.md)

## For developers

- [Contributing](../CONTRIBUTING.md): setup, `make check`, rules, layout
- [Project brief](PROJECT_BRIEF.md): what specone is and how it works
- [Roadmap](ROADMAP.md): the phases
- [Progress](PROGRESS.md): where we are now and what is next
  (older: [v0.24 to v0.32](archive/PROGRESS-v024-v032.md),
  [history up to 2026-12-11](archive/PROGRESS-history-2026-12.md))
- [Decisions](decisions/README.md) (index): accepted decisions; newer ones override older
  text. The review Action's own early decisions are in
  [decisions/review](decisions/review/). Number 0052 is unused (withdrawn).
- [Proposals](proposals/): changes waiting for the owner (D0034)
- [Research](research/): tools compared, plugin formats, review research
- CLI design: [plugin/cli/ARCHITECTURE.md](../plugin/cli/ARCHITECTURE.md);
  review Action design: [review/ARCHITECTURE.md](../review/ARCHITECTURE.md)
- Plugin layout: [plugin/README.md](../plugin/README.md)
- Review Action history: [brief](review/PROJECT_BRIEF.md),
  [roadmap](review/ROADMAP.md), [progress](review/PROGRESS.md) (records
  from before the move into this repo)
- [Pilot notes](pilot-notes.md): what we learned on real projects
- [Detailed development log before 0.1.0](history/changelog-before-0.1.0.md):
  the step-by-step change log kept while 0.1.0 was built
- Evaluations: [evals/README.md](../evals/README.md)

Some older documents (decisions, research, proposals, history) use the
old name fspec and commands that were later removed or renamed. specone
is the same product, renamed in [D0037](decisions/0037-rename-to-specone.md).
