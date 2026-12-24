feat(DOCS-SITE): Docs site on GitHub Pages

## What changed

specone's user docs get a website at `https://visieai.github.io/specone/`, built from `docs/` with MkDocs Material: a fixed menu (Home, Install, Guide, Reference, Security, Troubleshooting, Changelog), search, a dark/light switch and code copy buttons, no Google Fonts; internal docs are left out. A new docs workflow builds the site in strict mode on pull requests that change the docs and deploys it to GitHub Pages from `main` (or by hand). MkDocs Material and its dependencies are pinned with hashes in `docs/requirements.txt`, watched by Dependabot. Menu-page links out of `docs/` are now absolute GitHub URLs. README, docs index and CONTRIBUTING link to the site and say how to turn Pages on. The strict build could not run locally; it first runs in the docs workflow on this pull request.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DOCS-SITE-AC01 | mkdocs.yml builds docs/ with the Material theme | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC02 | The menu shows the user pages; internal docs are left out | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC03 | Site pages have no link the strict build rejects | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC04 | The docs workflow builds on pull requests and deploys from main | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC05 | One pinned, hashed requirements file, watched by Dependabot | `plugin/cli/tests/test_docs_site.py`, `plugin/cli/tests/test_dist.py` |
| DOCS-SITE-AC06 | README and docs link to the site; CONTRIBUTING says how to turn Pages on | `plugin/cli/tests/test_docs_site.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=DOCS-SITE` | 2 | 2026-12-24T12:10:23Z |
| green | `make -C ../.. test-spec SPEC=DOCS-SITE` | 0 | 2026-12-24T12:12:29Z |

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-docs-site.md](changes/2026-12-24-docs-site.md)
