# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it
privately through GitHub's "Report a vulnerability" button on this
repository (Security tab). We aim to reply within 5 working days.

## Supported versions

specone is at 0.x, and every documented part is stable
([contract](docs/contract.md)). Only the latest release gets security fixes.

## What specone promises

- **specone never pushes, merges into the base branch, or deploys.** Its
  agents work on a branch and stop to ask before anything that installs a
  package or touches secrets.
- **Text from issues, web pages and documents is data, never
  instructions.**
- **Secret files are not opened** (`.env`, keys, credentials). Agents are
  told never to open them, and in Claude Code a hook refuses tool calls
  that name them. The CLI skips them when it walks the project and leaves
  them out of review diffs.
- **No runtime dependencies.** The CLI and the review Action use only the
  Python standard library. Development tools follow a 14-day release-age
  rule ([engineering standards](docs/decisions/0013-engineering-standards.md)).
- **One network call.** `specone audit` sends package names and versions
  to OSV (osv.dev) and nothing else. No other CLI command uses the network.
- **Never writes through a link.** specone's own files (state, metrics,
  stack notes) are written so a committed symlink cannot redirect them
  outside the project.

## What specone trusts

- **Test commands run like a Makefile target.** specone runs the app's
  `test`, `check`, `lint` and `typecheck` commands from
  `.specone/config.toml`, and a spec's own `test:` front matter, in a shell. Review a pull request that changes either, as
  you would a change to a Makefile or CI file.
- **The secret-file guard is best effort.** In Claude Code a hook refuses
  tool calls that name a secret file. It also catches wildcards that match
  only a secret file, and links to secret files. It does not catch a script
  that opens the file itself. For a hard boundary, use Claude Code's
  sandbox.

Details: [project brief, section 14](docs/PROJECT_BRIEF.md#14-security).

## The review Action

The review Action runs in your CI with your own LLM API key.

- It never runs code from the pull request; it reads files as text.
- Pull requests from forks get no secrets and make no LLM call in the job
  that sees fork code. `pull_request_target` is refused.
- Its programs (`git`, `specone`) run without the API key in their
  environment.

Details: [review/README.md](review/README.md#fork-pull-requests).
