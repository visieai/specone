feat(DOCS-SITE): Docs site on GitHub Pages

## What changed

DOCS-SITE-AC05 no longer names `mkdocs-material` 9.8.2. It asks for one exact version, so a Dependabot update passes without a new approval. Every package still needs `==` and a sha256 hash.

The same branch takes in the open Dependabot updates (pull requests 175 to 185): `mkdocs-material` 9.8.3, `platformdirs` 4.16.0, `backrefs` 8.3.2, `pyyaml` 6.0.5, `urllib3` 2.8.1, `pymdown-extensions` 14.0, `ruff` 0.17.8, `mypy` 2.5.0 and `actions/upload-pages-artifact` v5.0.1. Two test helpers return a plain dict, as `mypy` 2.5.0 asks. Every changed hash was compared with PyPI, and the action's commit with its v5.0.1 tag.

Review fix: the header of `docs/requirements.txt` named 9.8.2; it now names no version (F6).

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| DOCS-SITE-AC01 | mkdocs.yml builds docs/ with the Material theme | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC02 | The menu shows the user pages; internal docs are left out | `plugin/cli/tests/test_docs_site.py`, `plugin/cli/tests/test_docs_site_more.py` |
| DOCS-SITE-AC03 | Site pages have no link the strict build rejects | `plugin/cli/tests/test_docs_site.py`, `plugin/cli/tests/test_docs_site_more.py` |
| DOCS-SITE-AC04 | The docs workflow builds on pull requests and deploys from main | `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC05 | One pinned, hashed requirements file, watched by Dependabot | `plugin/cli/tests/test_dist.py`, `plugin/cli/tests/test_docs_site.py` |
| DOCS-SITE-AC06 | README and docs link to the site; CONTRIBUTING says how to turn Pages on | `plugin/cli/tests/test_docs_site.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=DOCS-SITE` | 2 | 2027-01-02T11:19:16Z |
| green | `make -C ../.. test-spec SPEC=DOCS-SITE` | 0 | 2027-01-02T11:24:13Z |
| verify | `make -C ../.. check` | 0 | 2027-01-02T11:25:39Z |

## Review

Review: 6 findings; by severity: blocker 0, major 0, minor 3, nit 3; by lens: security 1, spec-compliance 5; open 0, fixed 5, waived 1. Waived: false-positive 1, accepted-risk 0, wont-fix 0.

## Waivers

| ID | Slug | Type | Reason | By |
|---|---|---|---|---|
| F4 | readme-wording-out-of-scope | false-positive | README wording edits belong to DOCS-PLAIN; recorded in DOCS-SITE Constraints and History | akmamun |

## Change note

[changes/2027-01-02-one-exact-version.md](changes/2027-01-02-one-exact-version.md)
