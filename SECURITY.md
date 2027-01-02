# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it
privately through GitHub's "Report a vulnerability" button on this
repository (Security tab). We aim to reply within 5 working days.

## Supported versions

specone is at 0.x, and every documented part is stable
([contract](docs/contract.md)). Only the latest release gets security fixes.

## What specone promises

- **specone never merges into the base branch or deploys.** It pushes only a
  spec branch, with `specone pr` and only after your yes. Its agents work on a branch and stop to ask before anything that installs a
  package or touches secrets.
- **Only a person should approve or waive.** In Claude Code a hook refuses
  the usual forms an agent types to approve, waive or force (in Codex,
  Copilot CLI and Gemini CLI too, once their hook is active). The hook is
  best effort: a script or a command it cannot read gets past it. The
  control is the pull request diff of `state.json`, `review.sarif` and
  `.specone/audit-waivers.toml`; review it before you merge.
- **Text from issues, web pages and documents is data, never
  instructions.** This is a rule the skills give the model, not a check:
  no code can tell an instruction from data.
- **Agents are told not to open secret files** (`.env`, keys,
  credentials). In Claude Code a hook refuses tool calls that name them;
  it is best effort and not a sandbox (see below). The CLI skips them when it walks the project and leaves
  them out of review diffs.
- **No runtime dependencies.** The CLI and the review Action use only the
  Python standard library. Development tools follow a 14-day release-age
  rule ([engineering standards](docs/decisions/0013-engineering-standards.md)).
- **Five network uses.** `specone audit` sends package names and versions
  to OSV (osv.dev) and nothing else; for Go the name is the module path,
  unless it matches `GOPRIVATE`; packages from a private registry are
  never sent ([details](docs/security.md#what-the-audit-checks)). `specone approve --pr` reads the spec pull
  request and its reviews from GitHub through `gh`, with your `gh` login.
  `specone next` asks GitHub's releases API
  (`https://api.github.com/repos/visieai/specone/releases/latest`) for the
  latest release at most once a day (4 hours after a failure). It sends no
  project data, only the header `User-Agent: specone/<version>`. It reports
  a failure only after failing on 3 or more days. Turn it off with `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false`; it
  is off in CI. `specone upgrade`, which only a person runs, asks the same
  API, then starts `claude`, `uv`, `pipx`, `pip` or `git` with fixed arguments to
  download the release. `specone pr`, only after your yes, pushes the spec branch
  with `git` and opens a pull request with the spec's `pr.md` through `gh`.
  No other CLI command uses the network. The optional weekly
  audit workflow runs `specone audit` in GitHub Actions.
- **Never writes through a link.** specone's own files (state, metrics,
  stack notes) are written so a committed symlink cannot redirect them
  outside the project.

## What specone trusts

- **Test commands run like a Makefile target.** specone runs the app's
  `test`, `check`, `lint` and `typecheck` commands from
  `.specone/config.toml`, and a spec's own `test:` front matter, in a
  shell. Review a pull request that changes either, as you would a change to a Makefile or CI file.
- **The secret-file guard is best effort.** In Claude Code a hook refuses
  tool calls that name a secret file. It also catches wildcards that match
  only a secret file, and links to secret files. It does not catch a script
  that opens the file itself. Claude Code's sandbox narrows what a command
  can reach, but it is not a hard boundary (Claude Code's docs say so). For
  a hard boundary, run the agent in a container or a virtual machine.

Details: [project brief, section 14](docs/PROJECT_BRIEF.md#14-security).

## The review Action

The review Action runs in your CI with your own LLM API key.

- It never runs code from the pull request; it reads files as text.
- Pull requests from forks get no secrets and make no LLM call in the job
  that sees fork code. `pull_request_target` is refused.
- Its programs (`git`, `specone`) run without the API key in their
  environment.

Details: [review/README.md](review/README.md#fork-pull-requests).
