# Design: Docs site on GitHub Pages (DOCS-SITE)

## Host plan

None.

## Approach

- New `mkdocs.yml` at the repo root: `docs_dir: docs`, Material theme with
  `font: false`, two palette entries (default/slate) with toggles, features
  `content.code.copy` and `navigation.sections`, `plugins: [search]`,
  `validation: anchors: warn`, the fixed `nav` of AC02 and anchored
  `exclude_docs`. `markdown_extensions` adds `toc` (permalinks),
  `pymdownx.highlight` and `pymdownx.superfences` (part of
  pymdown-extensions, already a pinned dependency) so code blocks get the
  copy button; they are not plugins.
- New short `docs/index.md` (home): links to every menu page and to the
  README on GitHub; no `##` heading shared with the README.
- Menu pages: every link that leaves `docs/` (`../README.md#...`,
  `../review/README.md`, `../CHANGELOG.md`, `../SECURITY.md`,
  `../plugin/...`, `../evals/...`) and the folder link `schemas/` become
  absolute `https://github.com/visieai/specone/blob|tree/main/<path>` URLs
  with the same anchor. Page text is otherwise unchanged.
- New `docs/requirements.txt`: `mkdocs-material==9.8.2` and its 28
  transitive packages, each pinned `==` with the sha256 of every file PyPI
  publishes for that version (taken read-only from the PyPI JSON API;
  resolved for CPython 3.11 on Linux, newest release older than 14 days,
  D0013). Header names DOCS-SITE, 2026-12-24 and the docs workflow.
- New `.github/workflows/docs.yml`: `build` (checkout, setup-python 3.11
  with the `ci.yml` SHAs, `pip install --require-hashes`, `mkdocs build
  --strict`, `actions/upload-pages-artifact`) and `deploy` (not on pull
  requests, only `refs/heads/main`, `pages: write` + `id-token: write`,
  `environment: github-pages`, `actions/deploy-pages`). `upload-pages-artifact`
  is pinned to v5.0.0 (v5.0.1 of 2026-12-16 is under 14 days old);
  `deploy-pages` to v5.0.1 (2026-09-01). Tag SHAs read with `git ls-remote`.
- `.github/dependabot.yml`: a second `pip` entry for `/docs`. The
  DEPENDABOT-PIP test keyed entries by ecosystem, so two `pip` entries
  collapsed; it now groups them and still requires the `/` entry
  (meaning unchanged).
- README "Learn more", `docs/README.md` and a CONTRIBUTING "Docs site"
  maintainer note link to / explain the site.
- New `plugin/cli/tests/test_docs_site.py`: stdlib text tests. The AC03
  anchor check slugifies headings like Python-Markdown's `toc` (NFKD, ASCII,
  drop `[^\w\s-]`, lowercase, spaces/dashes to `-`, `_1` for duplicates).

Rejected: `mkdocs gh-deploy` (needs `contents: write`); including
README.md as home (its links are repo-root relative, strict build fails).
Risk: the strict build cannot run locally (no installs); CI runs it on
the pull request (Measure 1).

## Files to change

| File | Change | ACs |
|---|---|---|
| mkdocs.yml | new site config | DOCS-SITE-AC01, DOCS-SITE-AC02 |
| docs/index.md | new home page | DOCS-SITE-AC02 |
| docs/install.md | absolute links outside docs/ | DOCS-SITE-AC03 |
| docs/guide.md | absolute links outside docs/ | DOCS-SITE-AC03 |
| docs/USE_CASES.md | absolute links outside docs/ | DOCS-SITE-AC03 |
| docs/cli-json.md | absolute links outside docs/ | DOCS-SITE-AC03 |
| docs/contract.md | absolute links outside docs/ and folder link | DOCS-SITE-AC03 |
| docs/troubleshooting.md | absolute links outside docs/ | DOCS-SITE-AC03 |
| .github/workflows/docs.yml | new build/deploy workflow | DOCS-SITE-AC04 |
| docs/requirements.txt | new pinned, hashed requirements | DOCS-SITE-AC05 |
| .github/dependabot.yml | pip entry for /docs | DOCS-SITE-AC05 |
| plugin/cli/tests/test_dist.py | DEPENDABOT-PIP test groups two pip entries | DOCS-SITE-AC05 |
| specs/features/dependabot-pip/spec.md | History line | DOCS-SITE-AC05 |
| README.md | link to the site | DOCS-SITE-AC06 |
| docs/README.md | link to the site | DOCS-SITE-AC06 |
| CONTRIBUTING.md | Docs site maintainer note | DOCS-SITE-AC06 |
| .specone/config.toml | `docs` in `ignore_apps` (docs/requirements.txt is no app) | DOCS-SITE-AC05 |
| plugin/cli/tests/test_docs_site.py | new tests | DOCS-SITE-AC01, DOCS-SITE-AC02, DOCS-SITE-AC03, DOCS-SITE-AC04, DOCS-SITE-AC05, DOCS-SITE-AC06 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| mkdocs-material (theme, palette toggle, `font: false`, `content.code.copy`) | 9.8.2 | PyPI JSON requires_dist; Material docs |
| mkdocs (`validation`, `exclude_docs`, `nav`) | 1.6.1 | resolved from PyPI JSON (`mkdocs<2,>=1.6`) |
| actions/upload-pages-artifact | v5.0.0 fc324d35 | `git ls-remote --tags`, releases feed |
| actions/deploy-pages | v5.0.1 368f8252 | `git ls-remote --tags`, releases feed |

## New dependencies

| ecosystem | package@version | reason | specone deps check result | approved by |
|---|---|---|---|---|
| pip | mkdocs-material@9.8.2 (and its pinned dependencies) | docs site build, docs workflow only | not checked (Phase 2) | approved by akmamun, 2026-12-24 |
| github-actions | actions/upload-pages-artifact@v5.0.0, actions/deploy-pages@v5.0.1 | Pages deploy | not checked (Phase 2) | approved by akmamun, 2026-12-24 (spec AC approval) |

## Tasks

- [x] 1.1 Write failing tests in `plugin/cli/tests/test_docs_site.py` (covers: DOCS-SITE-AC01, DOCS-SITE-AC02, DOCS-SITE-AC03, DOCS-SITE-AC04, DOCS-SITE-AC05, DOCS-SITE-AC06; reuse: `link_targets` (plugin/cli/tests/test_smoke_docs.py:158), `job_block` (plugin/cli/tests/test_ci_tool_check.py:17))
- [x] 2.1 Write `mkdocs.yml` and `docs/index.md` (covers: DOCS-SITE-AC01, DOCS-SITE-AC02; new pattern: first MkDocs config in the repo)
- [x] 2.2 Make menu-page links outside `docs/` absolute (covers: DOCS-SITE-AC03; reuse: absolute GitHub links in README.md badges (README.md:1))
- [x] 2.3 Write `.github/workflows/docs.yml` (covers: DOCS-SITE-AC04; reuse: checkout/setup-python pins and layout of .github/workflows/cache-warm.yml:34)
- [x] 2.4 Write `docs/requirements.txt`, Dependabot `/docs` entry, adjust DEPENDABOT-PIP test and History (covers: DOCS-SITE-AC05; reuse: hashed pins of requirements-dev.txt:10, pip entry of .github/dependabot.yml:12)
- [x] 2.5 Link the site from README and docs/README, add the CONTRIBUTING note (covers: DOCS-SITE-AC06; reuse: "Maintainer workflow (batches)" section of CONTRIBUTING.md:91)
- [ ] 2.6 Accept any one exact `mkdocs-material` version in the AC05 test, so a Dependabot update passes (covers: DOCS-SITE-AC05; reuse: the pin check of plugin/cli/tests/test_docs_site.py:398)

## Auto-replans

- .specone/config.toml
