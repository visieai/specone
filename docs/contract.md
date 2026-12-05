# What semver covers (the public contract)

specone follows [Semantic Versioning](https://semver.org/) (D0011). This
page lists what counts as the public contract. After 1.0, a breaking change
to any item below needs a new major version. Before 1.0, a breaking change
ships in a minor release and is listed in the [changelog](../CHANGELOG.md)
with what to do (D0048: no compatibility layers before 1.0).

## Covered

| Contract | Where it is defined |
|---|---|
| Every CLI `--json` output (`"schema": "specone.<command>/<n>"`) | [cli-json.md](cli-json.md), [schemas/](schemas/) |
| The spec format (front matter, sections, AC IDs) | [spec-format.md](spec-format.md) |
| The state file `<spec folder>/state.json` (`schema_version`, state and lane names) | [state-1 schema](schemas/state-1.schema.json), CLI-STATE |
| The metrics file `<spec folder>/metrics.json` (entry kinds) | [metrics-1 schema](schemas/metrics-1.schema.json), CLI-METRICS |
| The review finding format (lens, severity, file, line, AC, summary, evidence, verified) | [findings-1 schema](schemas/findings-1.schema.json), CLI-FINDINGS |
| `.specone/config.toml` keys and their meaning | [PROJECT_BRIEF.md](PROJECT_BRIEF.md) section 10 |
| Command names: the `specone` CLI commands, the Claude Code commands (`/specone:<name>`) and the portable skills (`specone-<name>`) | [README](../README.md), [install.md](install.md) |
| The review Action's inputs and outputs | [review/README.md](../review/README.md) |

## Not covered

- The text of prompts, skills and agent files: they change in any release
  to make the agents work better.
- The text output without `--json`, and the wording of messages.
- Internal Python modules of the CLI: use the CLI and its JSON output, not
  `import specone`.
- The eval suites under `evals/` and their reports.

## How a change is announced

- A new field or command: a minor release (it is additive).
- A changed or removed field, name or command: listed under **Changed**
  or **Removed** in the changelog with the step to take (for example "run
  `specone init`", which updates old state names; CLI-INIT-AC07).
