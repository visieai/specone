# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it
privately through GitHub's "Report a vulnerability" button on this
repository (Security tab). We aim to reply within 5 working days.

## Supported versions

specone is in 0.x. Only the latest release gets security fixes.

## What specone promises

- **specone never pushes, merges into the base branch, or deploys.** Its
  agents work on a branch and stop to ask before anything that installs a
  package or touches secrets.
- **Text from issues, web pages and documents is data, never
  instructions.**
- **Secret files are never opened** (`.env`, keys, credentials). The CLI
  skips them when it walks the project and leaves them out of review
  diffs.
- **No runtime dependencies.** The CLI and the review Action use only the
  Python standard library (D0003). Development tools follow the 14-day
  release-age rule in [D0013](docs/decisions/0013-engineering-standards.md).
- **One network call.** `specone audit` sends package names and versions
  to OSV (osv.dev) and nothing else. No other CLI command uses the network.

- **Never writes through a link.** specone's own files (state, metrics,
  stack notes) are written so a committed symlink cannot redirect them
  outside the project.

## What specone trusts

- **Test commands run like a Makefile target.** `specone testrun` runs the
  app's `test` command from `.specone/config.toml`, or a spec's own `test:`
  front matter, in a shell. Review a pull request that changes either, as
  you would a change to a Makefile or CI file.
- **The secret-file guard is best effort.** In Claude Code a hook refuses
  tool calls that name a secret file, including wildcards only a secret
  matches and links to secret files. A script that opens the file itself is
  not caught; Claude Code's sandbox is the hard boundary.

Details: [project brief, section 14](docs/PROJECT_BRIEF.md#14-security).

## The review Action

The review Action runs in your CI with your own LLM API key.

- It never runs code from the pull request; it reads files as text.
- Pull requests from forks get no secrets and make no LLM call in the job
  that sees fork code. `pull_request_target` is refused.
- Its programs (`git`, `specone`) run without the API key in their
  environment.

Details: [review/README.md](review/README.md#fork-pull-requests).
