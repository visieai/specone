# What semver covers (the public contract)

specone follows [Semantic Versioning](https://semver.org/). This
page lists what counts as the public contract. Every part listed here is
stable: it does not change in a breaking way without a deprecation note in
one minor release first. Every breaking change is listed in the
[changelog](../CHANGELOG.md) with what to do.

## What is stable

Every part below is stable since v0.10.0.

| Part | Where it is defined |
|---|---|
| The spec format (front matter, sections, AC IDs) | [spec-format.md](spec-format.md), [spec-format-1 schema](schemas/spec-format-1.schema.json) |
| The state file `<spec folder>/state.json` (states, lanes, runs, history) | [state-1 schema](schemas/state-1.schema.json) |
| The metrics file `<spec folder>/metrics.json` (entry kinds) | [metrics-1 schema](schemas/metrics-1.schema.json) |
| The review finding format and `review.sarif` | [findings-1 schema](schemas/findings-1.schema.json), [cli-json.md](cli-json.md#specone-findings-add-input) |
| Every CLI `--json` output (`"schema": "specone.<command>/<n>"`) | [cli-json.md](cli-json.md), [schemas/](schemas/) |
| The done guard's refusal codes (`done_*`) | [cli-json.md](cli-json.md#refusals-speconemove1-speconeapprove1-speconelane1) |
| `.specone/config.toml` keys (`[[apps]]` with `test`, `lint`, `typecheck` and `check`, `[quick]`, `[size]`, `[reviewers]`, `[models]`) | [README](../README.md#optional-settings), [guide](guide.md), [`specone lane`](cli-json.md#schemas) for `[quick]` and `[size]` |
| Command names: the `specone` CLI commands, the Claude Code commands (`/specone:<name>`) and the portable skills (`specone-<name>`) | [README](../README.md#commands), [install.md](install.md) |
| The review Action (inputs, outputs, publishing) | [review/README.md](../review/README.md) |
| The Spec Kit and Superpowers integration (`specone adopt`, host plans) | [install.md](install.md#spec-kit-and-superpowers) |
| The build lanes and review rules | [guide](guide.md#what-the-agent-does) |

specone's guards (the checks that refuse a move, such as the done guard)
may get stricter in a minor release. That is not a breaking change; it is
listed under **Changed** with the step to take.

## Which version to install

- **A tag** such as `#v0.10.0` / `@v0.10.0`: exactly that release. Use the
  latest stable release named in the [README](../README.md#versions).
- **`#dist` / `@dist`:** always the newest release, as soon as it is
  published (never unreleased work).

A release is called stable when CI is green on it, `make check` passed on a
clean tree, and no blocker or major finding is open. The latest stable
release is named in the README and the CHANGELOG.

## Not covered

- How an AI tool marked **compatible** in the README behaves: the skills
  install there, but the full flow is verified only in Claude Code, OpenAI
  Codex and GitHub Copilot.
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
