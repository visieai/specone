# What semver covers (the public contract)

specone follows [Semantic Versioning](https://semver.org/). This
page lists what counts as the public contract. Every part listed here is
stable: it does not change in a breaking way without a deprecation note in
one minor release first. Every breaking change is listed in the
[changelog](https://github.com/visieai/specone/blob/main/CHANGELOG.md) with what to do.

## What is stable

Every part below is stable since v0.10.0.

| Part | Where it is defined |
|---|---|
| The spec format (front matter, sections, AC IDs) | [spec-format.md](spec-format.md), [spec-format-1 schema](schemas/spec-format-1.schema.json) |
| The state file `<spec folder>/state.json` (states, lanes, runs, history) | [state-1 schema](schemas/state-1.schema.json) |
| The metrics file `<spec folder>/metrics.json` (entry kinds) | [metrics-1 schema](schemas/metrics-1.schema.json) |
| The review finding format and `review.sarif` | [findings-1 schema](schemas/findings-1.schema.json), [cli-json.md](cli-json.md#specone-findings-add-input) |
| Every CLI `--json` output (`"schema": "specone.<command>/<n>"`) | [cli-json.md](cli-json.md), [schemas/](https://github.com/visieai/specone/tree/main/docs/schemas) |
| The done guard's refusal codes (`done_*`) | [cli-json.md](cli-json.md#refusals-speconemove1-speconeapprove1-speconelane1) |
| `.specone/config.toml` keys (`[[apps]]` with `test`, `test_spec`, `clean_run`, `lint`, `typecheck` and `check`, `[quick]`, `[size]`, `[reviewers]`, `[models]`, `[knowledge]`, `[agents]`, `[init]` `rule`, `[secrets]` `files`, `[audit]` `public_registries`, `private_packages`, `go_version` and `schedule`, `[ci]` `pr_check`, `[updates]` `check`, `tools`, `specs_dir`, `ignore_apps`) | [guide: all settings](guide.md#optional-settings) |
| Command names: the `specone` CLI commands, the Claude Code commands (`/specone:<name>`) and the portable skills (`specone-<name>`) | [README](https://github.com/visieai/specone/blob/main/README.md#commands), [install.md](install.md) |
| The review Action (inputs, outputs, publishing) | [review/README.md](https://github.com/visieai/specone/blob/main/review/README.md) |
| The Spec Kit and Superpowers integration (`specone adopt`, host plans) | [install.md](install.md#spec-kit-and-superpowers) |
| The build lanes and review rules | [guide](guide.md#what-the-agent-does) |

specone's guards (the checks that refuse a move, such as the done guard)
may get stricter in a minor release. That is not a breaking change; it is
listed under **Changed** with the step to take.

## Which version to install

- **A tag:** exactly that release. Plugin installs use `#dist`; to stay
  on one release, use the `dist-v` tag in the
  [pin note](install.md#pin-a-version). That tag holds the same files as
  the `dist` branch at that release (the launcher, the plugin and the CLI;
  no tests, docs or dev files). CLI
  installs with `uv` or `pipx` and the review Action pin `@v0.37.0`. Use
  the latest stable release named in the [README](https://github.com/visieai/specone/blob/main/README.md#versions).
- **`#dist` / `@dist`:** always the newest release, as soon as it is
  published (never unreleased work).

A release is called stable when CI is green on it, `make check` passed on a
clean tree, and no blocker or major finding is open. The latest stable
release is named in the README and the CHANGELOG.

## Not covered

- How an AI tool marked **compatible** behaves (tool status: see the
  [install.md](https://github.com/visieai/specone/blob/main/docs/install.md#supported-ai-tools)).
- The text of prompts, skills and agent files: they change in any release
  to make the agents work better.
- The text output without `--json`, and the wording of messages.
- Internal Python modules of the CLI: use the CLI and its JSON output, not
  `import specone`.
- The eval suites under `evals/` and their reports, and the JSON of the
  eval tools (`specone.mass-run`, `specone.corpus-run`, `specone.fuzz-run`,
  `specone.bench-run`, `specone.ab-run`, `specone.tool-check`).

## How a change is announced

- A new field or command: a minor release (it is additive).
- A changed or removed field, name or command: first a deprecation note in
  one minor release. Then the change is listed under **Changed** or
  **Removed** in the changelog, with the step to take (for example "run
  `specone init`", which updates old state names).
- One stated exception: v0.32 removed `/specone:accept`, `specone findings
  accept` and `specone owner accept` (added in v0.31) without a deprecation
  release, approved by the owner before 1.0 (WAIVE-ONE, 2026-12-23). The
  removed commands exit 2 and name the waive command. The rule above still
  holds for every other change.
