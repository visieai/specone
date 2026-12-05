# 0002: GitHub Action first, as a composite action in Python

- Status: accepted ("Action first" by the owner in fspec D0033; action type and language accepted by the owner on 2026-12-01)
- Date: 2026-12-01
- Decided by: product owner, on the lead engineer's proposal

## Context
fspec D0033: v1 is a GitHub Action that runs in the customer's CI with their
own LLM API key, posts inline review comments and uploads SARIF. A hosted
App follows later. GitHub offers three action types (research, 1.1):
Docker (Linux only, slow image pull), JavaScript (Python would need a Node
shim) and composite (any runner, steps run shell commands).

## Decision
1. The action is a **composite action** with one `action.yml` at the repo
   root.
2. The tool is **Python**, like fspec. The steps are: `actions/setup-python`,
   `pip install` of fspec-review from the action's own checkout and of the
   fspec version pinned in the release (decision 0006), then one
   `fspec-review` command that reads the action inputs.
3. Third-party actions used inside it are pinned to a full commit SHA.
4. Releases use semver tags plus a moving major tag (`v1`); users are told
   to pin a full SHA.

## Options rejected
- Docker action: Linux only and slower to start.
- JavaScript action: the core logic would be in a second language.

## Consequences
- Runs on Linux, macOS and Windows runners.
- Install time depends on pip; kept small by minimal dependencies.
- A Marketplace listing needs a public action repository, so a thin public
  repo may be needed later; decided before the first public release
  (decision 0006).
