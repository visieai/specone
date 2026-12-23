# Contributing to specone

This page is for people who change specone itself. To use specone, see
the [README](README.md). Everyone taking part follows the
[Code of Conduct](CODE_OF_CONDUCT.md). Report bugs and ideas with the issue
forms; report security problems privately ([SECURITY.md](SECURITY.md)).

## Setup

You need Python 3.11 or newer, git and make. The Node test seeds need
Node 26 (CI sets it up, D0044); without `node` those tests are skipped.

```sh
git clone https://github.com/visieai/specone.git
cd specone
make setup        # creates .venv with the dev tools (ruff, mypy, coverage)
make check        # lint, type check, tests with branch coverage: what CI runs
./specone --help  # run the CLI from the checkout, no install needed
```

| Command | What it does |
|---|---|
| `make check` | Lint, `mypy --strict`, tests of the CLI and of `review/`, each with a 90% branch coverage floor (D0025), plus `make validate-specs`; the steps run at the same time. CI runs this. |
| `make test` | Tests only, CLI and review tests in parallel; needs nothing but Python 3.11+. Workers: `SPECONE_TEST_JOBS=N`, else one per CPU minus the 1-minute load (one per CPU in CI); also for `make check` and `make test-spec` |
| `make test-spec SPEC=<ID>` | Only the tests that name one spec's ACs (the fast loop while building) |
| `make format` | Apply formatting |
| `make mass` | Mass tests: fixture matrix, spec fuzz, the eval tools' own tests (no network, no model) |
| `make skills` | Regenerate the portable `specone-*` skills after editing `plugin/skills/`, `plugin/agents/` or `plugin/templates/` |
| `make plugin-check` | Claude Code's own plugin validation (needs `claude` on PATH) |
| `make tool-check` | `init` plus a spec plus `validate` for each AI tool (no model) |
| `make bench` | Speed benchmark (slow results warn, never fail) |
| `make dist` | Build the slim `dist` branch from `HEAD` (never pushes); then `python scripts/dist_smoke.py --version X.Y.Z` tries the built package as the release job does |

## Layout

```text
specone/
├── specone                     # launcher for a checkout or submodule
├── plugin/                     # Claude Code plugin (D0028)
│   ├── skills/  agents/  hooks/  integrations/speckit/
│   ├── templates/              # spec, design, decision, knowledge starter files
│   └── cli/                    # the Python CLI, stdlib only (D0001, D0003)
│       ├── src/specone/        # code; design in plugin/cli/ARCHITECTURE.md
│       ├── tests/
│       └── pyproject.toml      # setuptools build (D0039), coverage floor
├── review/                     # the free review GitHub Action (D0038)
│   ├── action.yml  src/specone_review/  tests/  evals/  examples/
│   └── ARCHITECTURE.md
├── .claude-plugin/marketplace.json
├── specs/features/             # specone's own specs (CLI, plugin, review)
├── evals/                      # agent scenarios, mass tests, A/B benchmark
├── scripts/                    # dev tools (dist, tool check); not shipped
└── docs/                       # brief, roadmap, decisions, proposals, research
```

The full index of docs is [docs/README.md](docs/README.md).

## How changes are made

1. **Spec first.** Every feature has a spec in `specs/features/<name>/spec.md`
   with acceptance criteria (ACs). Change the spec before the code.
   Approved ACs are frozen: propose a change in
   `docs/proposals/<date>-<slug>.md` (D0034).
2. **Tests first.** Every test names the AC it covers, in the name
   (`test_CLI_VALIDATE_AC02_...`) or a comment (`covers: CLI-VALIDATE-AC02`).
   `specone validate --require-tests` checks this. A failed test is never
   re-run silently (SLOW-TESTS): each re-run adds a `docs/PROGRESS.md` line
   with the test ID, the failure and the date, and gets a fix item: a draft
   spec, a fix commit or a `docs/proposals/` file. To find slow tests, read
   the `10 slowest tests:` list that `scripts/par_tests.py` prints in the CI
   log (or locally with `CI=1 make test`).
3. **Decisions are recorded** in `docs/decisions/NNNN-<title>.md` (ADR format,
   `plugin/templates/decision.md`). A newer decision overrides older text.
4. **No new dependencies without approval** (D0003). The CLI and the review
   Action use the standard library only at run time; setuptools is used
   only to build the package (D0039). Before adding any dependency
   (runtime, dev tool or CI action), list it with a one-line reason and
   wait for approval.
5. **Deterministic logic goes in the CLI; prompts only reason** (brief,
   [section 4](docs/PROJECT_BRIEF.md#4-how-it-runs-inside-claude-code)).
6. **Plugin files** (skills, agents, hooks, `plugin.json`,
   `marketplace.json`): read the current docs at
   https://code.claude.com/docs before changing them. Never put a symlink
   in `plugin/`: `make skills` and `make dist` refuse it.

## Code style (D0013)

- [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html),
  enforced by ruff (including Google-style docstrings and security rules),
  100-column lines.
- `mypy --strict` must pass.

## Commits, versions and pull requests (D0013)

- [Conventional Commits](https://www.conventionalcommits.org/): `feat:`,
  `fix:`, `docs:`, `test:`, `refactor:`, `chore:`. A commit for a spec
  uses the spec ID as the scope, the same format the flow writes in user
  projects: `test(<ID>): failing tests for <ID>-AC01`, `feat(<ID>): ...`
  ([spec format: commits](docs/spec-format.md#commits-and-pull-requests)).
- [Semantic Versioning](https://semver.org/) and
  [Keep a Changelog](https://keepachangelog.com/): add a line to
  `CHANGELOG.md` under Unreleased.
- Prepare a release with `make release VERSION=X.Y.Z` (`scripts/release.py`).
  It refuses a dirty tree, a version that is not a higher `X.Y.Z` and an
  empty `## [Unreleased]`; it never commits, tags or pushes. Then commit
  what it changed as the release commit.
- After the release commit, run `make release-eval` (RELEASE-EVAL) before
  `make release-check`: it builds the dist and runs six eval
  scenarios once each with the main model on it, then writes their result
  table into the version's `CHANGELOG.md` section beside the previous
  release's. A live run costs money, so only the owner starts it; commit the
  updated `CHANGELOG.md`. A scenario that passed before and fails now is a
  `FAIL (regression)` and blocks the release until it is fixed and the eval
  is run again, or the owner accepts it. Only the owner accepts a regression,
  by changing its result to `FAIL (accepted: <reason>)`; an agent never
  writes that change, and `scripts/release_eval.py` has no option that
  writes it.
- The owner may also run `make tool-live` (TOOL-LIVE) once per release: one
  headless spec scenario in Gemini CLI, OpenCode and Codex, scored from the
  files. It costs money (under $1.50 for all three), so only the owner starts
  it, after signing in to the tools; then commit the updated
  `docs/install.md`. It is not a release gate: a FAIL is information.
- Once per release, after the release commit, the owner runs `make
  security-bench` (SECURITY-BENCH): it runs `/specone:security` once on the
  seeded benchmark app, scores the report and writes recall and precision
  into `docs/security.md` ("What the security check finds"). It is paid
  (about US$3 per run with Claude Opus 5.5 at list price), so only the owner
  starts it; no CI job, other target or skill runs it. `make security-bench
  DRY=1` prints the plan and the cost first; `MODEL=<name>` writes the name
  of your main model into the result (a label only). Commit the updated
  `docs/security.md`. A score below target exits 1 but does not block the
  release.
- After `make release VERSION=X.Y.Z` and before pushing the release pull
  request, run `make release-check` (RELEASE-CHECK): `make check`, `make
  mass`, `make tool-check`, the two stale checks of `scripts/dist.py`, the
  `changelog` part (every spec added since the previous tag and past
  implementing is named in `CHANGELOG.md`) and the `release-eval` part, which fails without a fresh eval table or with an
  unaccepted regression, with every part's result. Commit every fix, then re-run `make
  release-check` on a clean tree before the push, and record the result of
  that last clean run (pass, or what failed and was fixed) in
  `docs/PROGRESS.md`.
- A release changes the version in every place together:
  `plugin/.claude-plugin/plugin.json`, `plugin/cli/pyproject.toml`,
  `specone.__version__` (`plugin/cli/src/specone/__init__.py`),
  `review/pyproject.toml`, `specone_review.__version__` and the Spec Kit
  extension (`plugin/integrations/speckit/extension.yml`); `make release`
  does it. Tests check
  that the CLI, plugin and Spec Kit versions are equal and that the two
  review ones are equal;
  the release workflow checks that the tag matches `specone --version`. A
  plugin user keeps the cached copy until the plugin version changes.
- `make release` also runs `make skill-releases`; commit
  `plugin/cli/src/specone/templates/skill-releases.json` with it; `make
  dist` refuses a stale list.
- `make release` moves the `## [Unreleased]` section of `CHANGELOG.md` to
  `## [X.Y.Z] - YYYY-MM-DD` in the release commit; the release workflow
  uses that section as the release notes.
- Docs and examples name a release tag (`@v0.31.0`; plugin installs
  `#dist-v0.31.0`) or the release-only `dist` branch, never `main`.
- `make release` updates the latest stable release named in
  `README.md` (Status and Versions) and the release tags in `README.md`,
  `docs/install.md` and the other docs and examples.
- One logical change per pull request. CI must be green. The PR
  description has a summary, the ACs with their tests, red/green
  evidence and the review findings.
- Where CI runs each check (CI-SPEED): a pull request runs lint, types
  and the Linux tests (`check (3.11)`, `check (3.15)`); `os-tests` and
  `mass` report in seconds there with their steps skipped. The merge queue
  tests the exact commit that lands and also runs macOS, Windows (2 shards),
  the fixture matrix, the tool check and the benchmark; a failure there
  drops the pull request from the queue. A new push to a pull request
  cancels its older run; a merge-queue run is never cancelled. The owner
  replaces the required check `os-tests (windows-latest)` with
  `os-tests (windows-latest, 1)` and `os-tests (windows-latest, 2)` in the
  branch protection of `main` before this change enters the merge queue.
- A `v*` tag runs `.github/workflows/release.yml`: checks, the `dist`
  branch and a GitHub Release with that version's CHANGELOG section. It
  also tags the `dist` commit `dist-vX.Y.Z` (`scripts/slim_tag.sh`) and
  pushes `dist` and that tag in one atomic push; plugin installs in the
  docs pin `#dist-vX.Y.Z`, so a pinned install holds no tests or docs. A
  re-run of the same build pushes nothing; a `dist-vX.Y.Z` of another
  build fails the release.
- Release only from `main`. Merge the release pull request first, then tag
  the merge commit on `main`. The release workflow refuses a tag that is
  not on `main` (`scripts/dist.py check-main`). It runs `make check` and
  `make mass` before it publishes anything. In the repository settings,
  the owner set a tag rule and branch protection as rulesets: `release-tags` (no deleting, moving or
  force-pushing a `v*` or `dist-v*` tag) and `dist-branch` (no deleting or
  force-pushing `dist`); only repository admins can bypass them.

## Security

Report problems privately: see [SECURITY.md](SECURITY.md).
