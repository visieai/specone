# What semver covers (the public contract)

specone follows [Semantic Versioning](https://semver.org/) (D0011). This
page lists what counts as the public contract. Every part listed here is
stable: it does not change in a breaking way without a deprecation note in
one minor release first. Every breaking change is listed in the
[changelog](../CHANGELOG.md) with what to do.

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

## Stable parts (D0053, D0054)

All of these are stable. A breaking change needs a deprecation note in one
minor release first, and is listed under **Changed** with the step to take.

| Part | Stable since |
|---|---|
| The spec format (front matter, sections, AC IDs) | v0.10.0 |
| The state file `state.json` (states, lanes, runs, history) | v0.10.0 |
| The metrics file `metrics.json` | v0.10.0 |
| The review finding format and `review.sarif` | v0.10.0 |
| CLI `--json` outputs listed in [cli-json.md](cli-json.md) | v0.10.0 |
| `.specone/config.toml` keys (`[[apps]]` `test`, `lint`, `typecheck`, `check`, `[quick]`, `[size]`) | v0.10.0 |
| Commands `/specone:spec`, `/specone:fix`, `/specone:status`, `/specone:help`, `/specone:init`, `/specone:security` and their portable skills | v0.10.0 |
| The done guard's refusal codes (`done_*`) | v0.10.0 |
| The review Action (inputs, outputs, publishing) | v0.10.0 |
| Spec Kit and Superpowers integration (`specone adopt`, host plans) | v0.10.0 |
| The build lanes and review rules (D0050) | v0.10.0 |

The proof itself is still being completed (D0051): the guards
may get stricter in a minor release. Stricter guards are not a break of a
stable part; they are listed under **Changed** with the step to take.

## Which version to install (D0053)

- **A tag** such as `#v0.10.0` / `@v0.10.0`: exactly that release. Use the
  **latest stable release, now v0.10.0**.
- **`#dist` / `@dist`:** always the newest release, as soon as it is
  published (never unreleased work).

A release is called stable when CI is green on it, `make check` passed on a
clean tree, and no blocker or major finding is open. The latest stable
release is named here, in the README and in the CHANGELOG.

## Not covered

- How an AI tool marked **compatible** in the README behaves: the skills
  install there, but the full flow is verified only in Claude Code, OpenAI
  Codex and GitHub Copilot (D0052).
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
