# What semver covers (the public contract)

specone follows [Semantic Versioning](https://semver.org/) (D0011). This
page lists what counts as the public contract, and how stable each part
is. A **stable** part does not change in a breaking way without a
deprecation note in one minor release first; a **beta** part may change in
any minor release. Every breaking change is listed in the
[changelog](../CHANGELOG.md) with what to do (D0048: no compatibility
layers in 0.x).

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

## Maturity: stable and beta (D0053)

Each part has a maturity level. A **stable** part keeps the semver
promise: it does not change in a breaking way without a
deprecation note in one minor release first, and the change is listed under
**Changed** with the step to take. A **beta** part works and is supported,
but may still change in any minor release.

| Part | Level | Since |
|---|---|---|
| The spec format (front matter, sections, AC IDs) | stable | v0.10.0 |
| The state file `state.json` (states, lanes, runs, history) | stable | v0.10.0 |
| The metrics file `metrics.json` | stable | v0.10.0 |
| The review finding format and `review.sarif` | stable | v0.10.0 |
| CLI `--json` outputs listed in [cli-json.md](cli-json.md) | stable | v0.10.0 |
| `.specone/config.toml` keys (`[[apps]]` `test`, `lint`, `typecheck`, `check`, `[quick]`, `[size]`) | stable | v0.10.0 |
| Commands `/specone:spec`, `/specone:fix`, `/specone:status`, `/specone:help`, `/specone:init`, `/specone:security` and their portable skills | stable | v0.10.0 |
| The done guard's refusal codes (`done_*`) | stable | v0.10.0 |
| The review Action (inputs, outputs, publishing) | beta | |
| AI tools other than Claude Code (OpenAI Codex and GitHub Copilot verified, the others compatible; D0052) | beta | |
| Spec Kit and Superpowers integration (`specone adopt`, host plans) | beta | |
| Lean-flow behaviour (D0050: lanes, review rules, `specone pr` when built) | beta | |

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
