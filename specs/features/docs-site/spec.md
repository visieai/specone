---
id: DOCS-SITE
title: Docs site on GitHub Pages
status: active
owner: akmamun
app: cli
code: [.github/workflows/docs.yml, docs/requirements.txt]
tests: []
depends_on: []
last_reviewed: 2027-01-02
---

# Docs site on GitHub Pages

## Purpose

Today specone's user docs are Markdown files in `docs/`, read on GitHub.
There is no website to search them, link to them or browse them in order.
Similar tools have one: Spec Kit (DocFX) and BMAD (Astro Starlight) both
build their `docs/` folder into a GitHub Pages site with a GitHub Actions
workflow. This spec adds the same for specone: a site at
`https://visieai.github.io/specone/`, built with MkDocs Material from
`docs/`. The owner approved MkDocs Material on 2026-12-24 as a new
dependency for one docs CI workflow only. It is never shipped and never used
by the CLI. The Markdown files in `docs/` stay the one source of truth: the
site is built from them and never edited by hand.

**Expected outcome:** a user opens `https://visieai.github.io/specone/` and
finds Install, Guide, Reference, Security, Troubleshooting and the Changelog
in a menu, with search, a dark/light switch and a copy button on code
blocks. Internal pages (progress, proposals, decisions) are not on the site.
A pull request that breaks a docs link fails before it merges.

**Measure:** (1) `mkdocs build --strict` passes in the docs workflow on the
pull request that adds this spec's files; (2) after the first deploy, the
docs workflow's deploy job reports the URL `https://visieai.github.io/specone/`;
(3) the stdlib tests of AC01 to AC06 pass in `make check`, and no file under
`plugin/` or the dist changes.

## Users and scenarios

- **New user** finds specone on GitHub, clicks the docs site link in the
  README, and reads Install and the Guide with search and a clear menu.
- **Existing user** searches the site for a CLI JSON field or a
  troubleshooting error and copies a command with the copy button.
- **Contributor** changes a page in `docs/` in a pull request. The docs
  workflow builds the site in strict mode; a broken link fails the check
  before merge. Nothing is deployed from a pull request.
- **Owner** merges to `main`. The docs workflow builds and deploys the site.
  The owner sets Settings → Pages → Source to "GitHub Actions" once, as
  CONTRIBUTING says.

## Requirements

- When the docs site is built, the system shall read a `mkdocs.yml` at the
  repo root that builds the site from `docs/` with the Material theme, `site_url`
  `https://visieai.github.io/specone/`, search, a dark/light toggle and a
  code copy button (DOCS-SITE-AC01).
- When the site is built, the system shall show a fixed menu of the user
  pages only, and shall leave internal docs out of the built site (DOCS-SITE-AC02).
- When a page on the site links to a file outside `docs/` or to a page left
  out of the site, the system shall use an absolute GitHub URL, so the strict
  build finds no broken link (DOCS-SITE-AC03).
- When a pull request changes `docs/`, `mkdocs.yml`, `.github/workflows/docs.yml`
  or the docs requirements file, the system shall build the site with
  `mkdocs build --strict` and shall not deploy (DOCS-SITE-AC04).
- When a commit that changes those files reaches `main`, or the owner starts
  the workflow by hand, the system shall build the site in strict mode and
  deploy it to GitHub Pages (DOCS-SITE-AC04).
- When the docs workflow installs its tools, the system shall install MkDocs
  Material from one pinned, hashed requirements file that Dependabot watches (DOCS-SITE-AC05).
- Where a reader starts from the README or the docs index, the system shall
  link them to the site, and CONTRIBUTING shall tell the owner to set the Pages source once
  (DOCS-SITE-AC06).

## Acceptance criteria

### DOCS-SITE-AC01: mkdocs.yml builds docs/ with the Material theme

- **Given** the repo root
- **When** a test reads `mkdocs.yml` as text (no YAML library)
- **Then** it sets `site_name: specone`, `site_url: https://visieai.github.io/specone/`,
  `repo_url: https://github.com/visieai/specone` and `docs_dir: docs`
- **And** `theme:` has `name: material`, two `palette` entries whose `toggle`
  switches between `scheme: default` and `scheme: slate`, and the features
  `content.code.copy` and `navigation.sections`, and `font: false`, so the
  site loads no Google Fonts and makes no third-party request
- **And** `validation:` sets `anchors: warn`, so the strict build also fails
  on a link to a heading that does not exist
- **And** `plugins:` lists `search` and no other plugin, and the file names
  no custom domain: there is no `docs/CNAME` and no other host than
  `visieai.github.io` and `github.com` in `mkdocs.yml`

### DOCS-SITE-AC02: The menu shows the user pages; internal docs are left out

- **Given** `mkdocs.yml`
- **When** a test reads its `nav:`
- **Then** the menu is, in this order: Home (`index.md`), Install
  (`install.md`), Get started (`quickstart.md`, `concepts.md`,
  `USE_CASES.md`), Guide (`guide.md`, `spec-format.md`), Reference
  (`commands.md`, `cli-json.md`, `contract.md`), Security (`security.md`),
  Troubleshooting (`troubleshooting.md`), FAQ (`faq.md`), Comparison
  (`comparison.md`) and Changelog (the absolute URL
  `https://github.com/visieai/specone/blob/main/CHANGELOG.md`)
- **And** every relative `nav` path names a file that exists under `docs/`
- **And** `exclude_docs:` names, each anchored with a leading `/` so only the
  top-level entry matches, `/README.md`, `/PROGRESS.md`, `/PROJECT_BRIEF.md`,
  `/ROADMAP.md`, `/pilot-notes.md`, `/requirements.txt`, and the folders
  `/archive/`, `/decisions/`, `/history/`, `/proposals/`, `/research/` and
  `/review/`, so none of them is built into the site
- **And** `docs/index.md` exists, is at most 40 non-empty lines, links to
  every other menu page and to the README on GitHub
  (`https://github.com/visieai/specone#readme`), and repeats no `##` heading
  of the README, so README.md stays the one source for the overview

### DOCS-SITE-AC03: Site pages have no link the strict build rejects

- **Given** the pages in the `nav` (AC02)
- **When** a stdlib test reads every Markdown link in them
- **Then** each relative link points to a file under `docs/` that is not
  excluded (AC02), such as another menu page or a file in `docs/schemas/`
- **And** each link to a repo file outside `docs/` (for example
  `../README.md#quick-start` or `../review/README.md`) has become
  `https://github.com/visieai/specone/blob/main/<path>` with the same anchor
- **And** each `#anchor` in a relative link names a heading of its target
  page as MkDocs builds it (AC01 makes a wrong one fail the strict build)
- **And** the existing relative-link test (`test_smoke_docs.py`) still passes
  for every tracked Markdown file

### DOCS-SITE-AC04: The docs workflow builds on pull requests and deploys from main

- **Given** `.github/workflows/docs.yml`
- **When** a test reads it as text
- **Then** it runs on `pull_request` to `main` and on `push` to `main`, both
  with `paths:` `docs/**`, `mkdocs.yml` and `.github/workflows/docs.yml`, and
  on `workflow_dispatch` (for the first deploy and a manual rebuild)
- **And** the top-level `permissions:` is `contents: read` only; a `build`
  job installs with `pip install --require-hashes -r docs/requirements.txt`,
  runs `mkdocs build --strict` and uploads `site/` with
  `actions/upload-pages-artifact`
- **And** a `deploy` job `needs: build`, runs only when the event is not
  `pull_request` and the ref is `refs/heads/main`, sets `permissions:`
  `pages: write` and `id-token: write`, uses `environment: github-pages`
  with `url: ${{ steps.deployment.outputs.page_url }}`, and runs
  `actions/deploy-pages` with `id: deployment`
- **And** the workflow has `concurrency: group: pages` with
  `cancel-in-progress: false`, so a deploy is never cut off halfway
- **And** every `uses:` is pinned to a 40-character commit SHA with a
  `# vX.Y.Z` comment, as in `ci.yml`, and the checkout and setup-python SHAs
  are the same as in `ci.yml`

### DOCS-SITE-AC05: One pinned, hashed requirements file, watched by Dependabot

- **Given** `docs/requirements.txt`
- **When** a test reads it
- **Then** it pins `mkdocs-material` to one exact version and every package
  that it pulls in, all with `==`, each with at least one `--hash=sha256:` line, and a header
  comment names DOCS-SITE, the approval date 2026-12-24 and that it is used
  only by the docs workflow
- **And** no other file installs MkDocs: `requirements-dev.txt`, the
  `Makefile`, `pyproject.toml` files and `ci.yml` do not name `mkdocs`
- **And** `.github/dependabot.yml` has a `pip` entry for directory `/docs`
  with the same weekly schedule and 14-day cooldown as the existing `pip`
  entry

### DOCS-SITE-AC06: README and docs link to the site; CONTRIBUTING says how to turn Pages on

- **Given** `README.md`, `docs/README.md` and `CONTRIBUTING.md`
- **When** a test reads them
- **Then** `README.md` and `docs/README.md` each link to
  `https://visieai.github.io/specone/`
- **And** CONTRIBUTING's maintainer notes say the owner sets Settings →
  Pages → Source to "GitHub Actions" once, then runs the docs workflow by
  hand for the first deploy, and that the site is built from `docs/` by
  `.github/workflows/docs.yml`, so pages are changed in `docs/`, never on the
  site

## Constraints and non-goals

- MkDocs Material is the only new dependency (owner approval 2026-12-24).
  The packages it pulls in (such as `mkdocs`, `pymdown-extensions`,
  `pygments`) are pinned with it, as `requirements-dev.txt` does for mypy.
  It is used only in `.github/workflows/docs.yml`: never in the CLI, the
  plugin, the review Action, the dist, `make setup` or `make check`.
- The first pinned version was `9.8.2`: the newest release more than 14 days
  old on 2026-12-24, per the release-age rule (D0013). Dependabot proposes
  later updates under the same rule; the file holds the current version.
- The site shows the specone logo in the header, the browser tab and on the
  home page (since 2026-12-30), from image files in `docs/assets/`.
- `actions/upload-pages-artifact` and `actions/deploy-pages` are GitHub's
  own Pages actions, needed for the deploy (see Open questions). No other new
  action is added; `actions/configure-pages` is not needed because
  `site_url` is fixed.
- No change under `plugin/`, `review/` or to the dist. `make check` keeps
  passing; the new tests are stdlib text tests and never run `mkdocs`.
- Only links in the menu pages change (AC03). Page text otherwise stays as
  it is. README.md keeps its relative links, which work on GitHub.
- Other specs own later edits to the same files, and this spec's review
  does not cover them: the README wording is DOCS-PLAIN's (DOCS-SITE only
  needs the site link of AC06), and the `markdown_extensions` and the
  self-hosted mermaid `extra_javascript` in `mkdocs.yml` are ARCH-DOCS-AC06's.
  AC01 still holds with them: `plugins:` lists only `search`, and the
  mermaid file is served from `visieai.github.io`, so no third-party host.
- The `concurrency: group: pages` of AC04 sits on the `deploy` job only, not
  on the whole workflow: a pull-request build then never takes the place of a
  deploy that waits for its turn. The `build` job has no concurrency group.
- The docs workflow is not a required branch-protection check: it runs only
  when docs change, so a required check would block other pull requests.
- If the owner has not set the Pages source yet, the deploy job fails with a
  Pages error; the build job and the site files are unaffected. Turning Pages
  on and rerunning the workflow fixes it (AC06).
- Non-goals: a custom domain or `CNAME`; versioned docs (one site for
  `main`); a hosted search service (only the theme's built-in search);
  analytics, cookies or tracking; a blog; translations; Material's
  `git`, `imaging` or other optional extras; moving docs out of `docs/`;
  publishing internal docs; deploying a preview of a pull request.

## Glossary

- **GitHub Pages:** GitHub's free static website hosting; this repo's site is
  served at `https://visieai.github.io/specone/`.
- **MkDocs:** a tool that turns a folder of Markdown files into a static
  website, set up by `mkdocs.yml`.
- **MkDocs Material:** a theme for MkDocs with search, a dark/light switch
  and code copy buttons.
- **Strict build:** `mkdocs build --strict`, which fails on any warning, such
  as a broken link or a menu entry with no file.
- **Pages artifact:** the built site, uploaded by one workflow job so that a
  second job can deploy it.
- **`exclude_docs`:** a `mkdocs.yml` setting that lists files in `docs/` that
  are not built into the site.

## Open questions

- [x] Home page: include the README, or write `docs/index.md`? Decided:
  a short `docs/index.md` that links to the pages and to the README on
  GitHub. Including `README.md` would break the strict build, since its links
  (`docs/install.md`) are relative to the repo root, and a copy would drift.
- [x] Changelog: include it, or link to it? Decided: an absolute link to
  `CHANGELOG.md` on GitHub in the menu. The file lives outside `docs/`, and
  MkDocs builds only `docs/`.
- [x] Pin with hashes? Decided: yes. The repo installs dev tools with
  `--require-hashes` (`requirements-dev.txt`), and the deploy job has
  `id-token: write`, so the same supply-chain rule applies.
- [x] Are the two Pages actions new dependencies that need approval?
  Recommended: yes, and covered by this spec's AC approval. They are GitHub's
  own actions (like checkout and setup-python), the standard way to deploy
  Pages (Spec Kit and BMAD use them), and need no `contents: write`. The
  alternative `mkdocs gh-deploy` pushes a `gh-pages` branch and needs write
  access to the repo.
- [x] Requirements file location? Decided: `docs/requirements.txt`, left out
  of the site by `exclude_docs` (AC02), so the docs build reads one folder.

## History

- 2026-12-24: Created.
- 2026-12-24: Self-review: no Google Fonts, strict anchors, anchored
  `exclude_docs` patterns.
- 2026-12-24: Written from the owner's decisions of 2026-12-24 (github.io
  site, no custom domain, MkDocs Material approved for docs CI only).
- 2026-12-24: Done (full lane); change note changes/2026-12-24-docs-site.md.
- 2026-12-25: Amended by DOCS-SITE-MORE: DOCS-SITE-AC02 amended: DOCS-SITE-AC02 menu list gains Quick start, Concepts, Commands, FAQ and Comparison (DOCS-SITE-MORE-AC01).
- 2026-12-26: Review fix F3: Constraints say the Pages concurrency group is on
  the deploy job only (AC text unchanged).
- 2026-12-26: Sync note for F4 (later waived as a false positive, not
  fixed): Constraints say the README wording
  (DOCS-PLAIN) and the mkdocs.yml markdown extensions and mermaid script
  (ARCH-DOCS-AC06) belong to other specs (AC text unchanged).
- 2026-12-26: Done (full lane), amended AC02 (DOCS-SITE-MORE); change note changes/2026-12-26-docs-site.md.
- 2026-12-27: Amended by DOCS-SITE-TIDY: DOCS-SITE-AC02: the menu is DOCS-SITE-TIDY-AC07's (Home; Get started: Quick start, Install, Concepts, Use cases; Guide; Reference with Changelog; More: Security, Troubleshooting, FAQ, Comparison; short labels), and `docs/index.md` links Quick start, Install, Commands and the README instead of every other menu page; the sidebar lists the rest (DOCS-SITE-TIDY-AC06, AC07). AC text unchanged.
- 2026-12-29: Amended by DOCS-SITE-TIDY: DOCS-SITE-AC02: `docs/index.md` also links the pages of its "Choose a task" table (DOCS-SITE-TIDY-AC06). AC text unchanged.
- 2027-01-02: DOCS-SITE-AC05 amended: AC05 pins mkdocs-material to one exact version and no longer names 9.8.2, so a Dependabot update needs no new approval
- 2027-01-02: Done (full lane); change note changes/2027-01-02-one-exact-version.md.
- 2027-01-02: Constraints name the logo (header, browser tab, home page), which the site has shown since 2026-12-30; found by the spec sync. AC text unchanged.
