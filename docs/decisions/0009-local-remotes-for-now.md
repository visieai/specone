# 0009: Local repositories until GitHub URLs are provided

- Status: accepted; the `fspec-knowledge-common` repository and submodule part
  superseded by 0035 (common knowledge ships inside fspec)
- Date: 2026-11-30
- Decided by: product owner

## Decision
`fspec-knowledge-common` lives at `/Users/mamun/fspec-knowledge-common` and
is added as a submodule from that local path. No remotes are configured and
nothing is pushed.

## To switch to GitHub later
```sh
# in fspec-knowledge-common
git remote add origin <common-url> && git push -u origin main
# in fspec
git remote add origin <fspec-url>
git submodule set-url .fspec/knowledge/common <common-url>
git submodule sync
```
