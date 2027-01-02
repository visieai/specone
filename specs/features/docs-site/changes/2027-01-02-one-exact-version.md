# Change note: Docs site on GitHub Pages (DOCS-SITE)

- Type: feature
- Date: 2027-01-02
- Spec: `specs/features/docs-site/spec.md`
- Commit range: 677dd13e3..HEAD
- Review: 6 findings; by severity: blocker 0, major 0, minor 3, nit 3; by lens: security 1, spec-compliance 5; open 0, fixed 5, waived 1. Waived: false-positive 1, accepted-risk 0, wont-fix 0.

## What changed

DOCS-SITE-AC05 no longer names `mkdocs-material` 9.8.2. It asks for one exact version, so a Dependabot update passes without a new approval. Every package still needs `==` and a sha256 hash.

The same branch takes in the open Dependabot updates (pull requests 175 to 185): `mkdocs-material` 9.8.3, `platformdirs` 4.16.0, `backrefs` 8.3.2, `pyyaml` 6.0.5, `urllib3` 2.8.1, `pymdown-extensions` 14.0, `ruff` 0.17.8, `mypy` 2.5.0 and `actions/upload-pages-artifact` v5.0.1. Two test helpers return a plain dict, as `mypy` 2.5.0 asks. Every changed hash was compared with PyPI, and the action's commit with its v5.0.1 tag.

Review fix: the header of `docs/requirements.txt` named 9.8.2; it now names no version (F6).

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| DOCS-SITE-AC01 | unchanged | plugin/cli/tests/test_docs_site.py |
| DOCS-SITE-AC02 | unchanged | plugin/cli/tests/test_docs_site.py, plugin/cli/tests/test_docs_site_more.py |
| DOCS-SITE-AC03 | unchanged | plugin/cli/tests/test_docs_site.py, plugin/cli/tests/test_docs_site_more.py |
| DOCS-SITE-AC04 | unchanged | plugin/cli/tests/test_docs_site.py |
| DOCS-SITE-AC05 | changed | plugin/cli/tests/test_dist.py, plugin/cli/tests/test_docs_site.py |
| DOCS-SITE-AC06 | unchanged | plugin/cli/tests/test_docs_site.py |

## Decisions made during the work

- The owner (akmamun) approved the new text of DOCS-SITE-AC05 on 2027-01-02, and asked for all Dependabot updates in v0.37.0.
- F6 was a comment only, closed with no behavior change. No forced moves.

## Follow-ups

- None.
