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

Details: [project brief, section 14](docs/PROJECT_BRIEF.md#14-security).

## The review Action

The review Action runs in your CI with your own LLM API key.

- It never runs code from the pull request; it reads files as text.
- Pull requests from forks get no secrets and make no LLM call in the job
  that sees fork code. `pull_request_target` is refused.
- Its programs (`git`, `specone`) run without the API key in their
  environment.

Details: [review/README.md](review/README.md#fork-pull-requests).
