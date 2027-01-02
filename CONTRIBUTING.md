# Contributing to specone

This page is for people who change specone itself. To use specone, see
the [README](README.md). Everyone taking part follows the
[Code of Conduct](CODE_OF_CONDUCT.md). Report bugs and ideas with the issue
forms; report security problems privately ([SECURITY.md](SECURITY.md)).

## Setup

You need Python 3.11 or newer, git and make. Clone into a path without
spaces and without characters that a shell reads as code, such as `$`, `&`,
`(` or a quote. `make setup`, `make test`, `make check` and the other targets
that run a tool by its path stop in such a path. The Node test seeds need Node 22 or newer (CI uses Node 26, D0044 and
D0062); without `node` those tests are skipped.

```sh
git clone https://github.com/visieai/specone.git
cd specone
make setup        # creates .venv with the dev tools (ruff, mypy, coverage)
make check        # lint, type check, tests with branch coverage: what CI runs
make help         # list every make target with one line each
./specone --help  # run the CLI from the checkout, no install needed
```

`make setup` also turns on the pre-commit hook. It copies
`scripts/hooks/pre-commit` into your git hooks folder. It leaves alone a
`core.hooksPath` or a `pre-commit` hook of your own. The copy does not follow
later changes, so after the hook changes, run `make setup` again. Before each
commit, the hook runs `ruff check` and `ruff format --check` from `.venv` on
the staged content of each staged `.py` file. If either fails, the commit
stops. To skip the hook once, run `git commit --no-verify`.

| Command | What it does |
|---|---|
| `make check` | Lint, `mypy --strict`, tests of the CLI and of `review/`, each with a 90% branch coverage floor (D0025), plus `make validate-specs` and the `evals` job (the agent and A/B eval tests, `make evals`, no coverage); the steps run at the same time. `make coverage` runs both test suites in one queue. CI runs this; its `check` job uses 8 workers. |
| `make test` | Tests only, CLI and review tests in parallel; needs only the Python from [Setup](#setup). Workers: `SPECONE_TEST_JOBS=N`, else one per CPU minus the 1-minute load, at least half the CPUs (one per CPU in CI); also for `make check` and `make test-spec` |
| `make test-spec SPEC=<ID>` | Only the tests that name one spec's ACs (the fast loop while building); it searches the CLI and review suites and `evals/*/tests` |
| `make format` | Apply formatting |
| `make mass` | Mass tests: fixture matrix, spec fuzz, the eval tools' own tests (no network, no model) |
| `make skills` | Regenerate the portable `specone-*` skills after editing `plugin/skills/`, `plugin/agents/` or `plugin/templates/` |
| `make plugin-check` | Claude Code's own plugin validation (needs `claude` on PATH) |
| `make tool-check` | `init` plus a spec plus `validate` for each AI tool (no model) |
| `make bench` | Speed benchmark (slow results warn, never fail) |
| `make dist-test` | Run the CLI tests on the Python files as `dist` ships them (no comments, no docstrings), in a copy of the repository at `HEAD` |
| `make dist` | Build the slim `dist` branch from `HEAD` (never pushes); then `python scripts/dist_smoke.py --version X.Y.Z` tries the built package as the release job does |

## Layout

```text
specone/
├── specone                     # launcher for a checkout or submodule
├── plugin/                     # Claude Code plugin (D0028)
│   ├── skills/  agents/  hooks/  integrations/speckit/
│   ├── templates/              # design.md and change-note.md (FINISH-TOUCHES)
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
├── build/dist/                 # `make dist` output (not committed)
└── docs/                       # brief, roadmap, decisions, proposals, research
```

Batch worktrees live in `~/specone-wt/<track>` or in `.claude/worktrees/`.
Neither is committed.

The full index of docs is [docs/README.md](docs/README.md).

## How changes are made

1. **Spec first.** Every feature has a spec in `specs/features/<name>/spec.md`
   with acceptance criteria (ACs). Change the spec before the code.
   Approved ACs are frozen: propose a change in
   `docs/proposals/<date>-<slug>.md` (D0034).
2. **Tests first.** Every test names the AC it covers, in the name
   (`test_CLI_VALIDATE_AC02_...`) or a comment (`covers: CLI-VALIDATE-AC02`).
   `specone validate --require-tests` checks this. A failed test is never
   re-run silently (SLOW-TESTS). Each re-run adds a `docs/PROGRESS.md` line
   with the test ID, the failure and the date. It also gets a fix item: a
   draft spec, a fix commit or a `docs/proposals/` file. To find slow tests,
   read the `10 slowest tests:` list that `scripts/par_tests.py` prints in
   the CI log, or run `CI=1 make test` locally.
3. **Decisions are recorded** in `docs/decisions/NNNN-<title>.md` (ADR format,
   `docs/decisions/TEMPLATE.md`). A newer decision overrides older text.
4. **No new dependencies without approval** (D0003). The CLI and the review
   Action use the standard library only at run time; setuptools is used
   only to build the package (D0039). Before adding any dependency
   (runtime, dev tool or CI action), list it with a one-line reason and
   wait for approval. A new package version must be at least 14 days old
   (D0013). Pin it with hashes in `requirements-dev.txt` (dev tools) or
   `docs/requirements.txt` (docs site only), and write the approval date
   in that file's comment. Pin CI actions to a commit SHA.
5. **Deterministic logic goes in the CLI; prompts only reason** (brief,
   [section 4](docs/PROJECT_BRIEF.md#4-how-it-runs-inside-claude-code)).
6. **Plugin files** (skills, agents, hooks, `plugin.json`,
   `marketplace.json`): read the current docs at
   https://code.claude.com/docs before changing them. Never put a symlink
   in `plugin/`: `make skills` and `make dist` refuse it.

## Maintainer workflow (batches)

- Work ships in batches: one integration branch (`vNNN`, such as `v032`)
  per release, and one release per batch, never one per spec. The current
  batch, its specs and its branches are in
  [docs/PROGRESS.md](docs/PROGRESS.md).
- Parallel builds run only in separate git worktrees
  (`git worktree add ~/specone-wt/<track> -b track/<name> vNNN`), each with
  its own files. Never run two code-writing agents in one folder.
- Specs are stacked locally and pushed once at the end, as one pull
  request (CI is slow). Make only the commits you need; fold `state.json`
  into the code commits. Never squash a commit that a run in a
  `state.json` names.
- Tests are lean: one or two per Then/And clause. Red and green runs run
  only the spec's own tests (`make test-spec SPEC=<ID>`); the full suite
  runs for recorded runs (verify) only.
- When you limit parallel test runs with a test slot (any gate or queue),
  wait for the slot before `specone testrun`, never inside `--cmd`: the
  wait counts toward the timeout (`[[apps]].timeout_s`, 1800 for `cli`).
- In a track worktree, move the spec to `implementing` there and record
  red, then green, with `make test-spec SPEC=<ID>`. Commit its
  `state.json` with the code. Leave that spec's `state.json` on the
  integration branch alone until the merge.
- To close several specs: commit all their done files once, then re-review
  and verify them one by one, then move each to done.
- Run `gh workflow run ci --ref <branch>` once on the integration branch
  before queueing a release pull request: a manual run tests macOS, which
  a pull request skips (GUARD-WINDOWS-AC03).
- Commits and pull requests carry no AI-attribution trailer or footer.

### Owner approvals

- Only a person runs `/specone:approve` and `/specone:waive` (in a
  terminal: `specone approve`, `specone findings waive --type
  false-positive|accepted-risk|wont-fix` and `specone audit waive`).
  Only a person pushes, merges, tags or installs packages (D0058, D0059).
  In Claude Code, a hook refuses these commands when an agent tries them.
- An agent shows the owner's command on one `Next:` line and waits.
- A change to an accepted decision or an approved AC goes to
  `docs/proposals/<date>-<slug>.md`. Proposals are raised together at a
  checkpoint (D0034).

### Docs site

- The docs site, https://visieai.github.io/specone/, is built from `docs/`
  by `.github/workflows/docs.yml` with MkDocs Material (`mkdocs.yml`,
  pinned in `docs/requirements.txt`). Change pages in `docs/`, never on the
  site. A pull request that changes the docs builds the site in strict
  mode. A merge to `main` deploys it.
- Once, before the first deploy, the owner sets Settings → Pages → Source
  to "GitHub Actions", then runs the docs workflow by hand (Actions → docs
  → Run workflow) for the first deploy.
- A link from a menu page to a file outside `docs/`, or to a page left out
  of the site, is an absolute `https://github.com/visieai/specone/blob/main/`
  URL (DOCS-SITE-AC03).

## Code style (D0013)

- [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html),
  enforced by ruff (including Google-style docstrings and security rules),
  100-column lines.
- `mypy --strict` must pass.

## Writing docs

User docs follow the [Google developer documentation style
guide](https://developers.google.com/style) and the [Microsoft Writing Style
Guide](https://learn.microsoft.com/style-guide/welcome/). The short version:

- US English spelling: behavior, color, customize.
- Short sentences: aim for under 25 words, never over 40.
- Active voice and second person ("you"): "Run `specone next`", not "It should be run".
- Common words. Say what a thing does and how to use it.
- One term for one thing, defined once in Concepts or the page's glossary.
- No filler words and no stacked hedges. No em dashes.
- Each fact has one home; other pages link to it (DOCS-PLAIN-AC03).
- Code, commands and file names go in code spans.

`make check` runs the doc check in `plugin/cli/tests/test_docs_plain.py`.
The DOCS-PLAIN-AC02 check fails on a filler word, a British spelling or an
em dash, and prints `<file>:<line>: <phrase> -> <form to use>`. The
DOCS-PLAIN-AC04 sentence rule fails on a sentence over 40 words, and prints
`<file>:<line>: <n> words: <start of the sentence>`. Fix the line it names.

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
  empty `## [Unreleased]`. It never commits, tags or pushes. Commit what it
  changed as the release commit.
- After the release commit, run `make release-eval` (RELEASE-EVAL) before
  `make release-check`. It builds the dist and runs six eval
  scenarios once each with the main model on it. Then it writes their result
  table into the version's `CHANGELOG.md` section beside the previous
  release's. A live run costs money, so only the owner starts it. Commit the
  updated `CHANGELOG.md`. Its cost has no fixed figure yet: `python3
  evals/agent/runner.py <scenario> --dry-run` prints the minimum agent
  calls first, and the table's `Agent calls` column records the real
  number. A failed scenario runs once more. If that second run passes, its
  result is `flaky`, which is never a regression. A scenario that passed
  (or was `flaky`) before and fails both runs now is a
  `FAIL (regression)`. It blocks the release until it is fixed and the eval
  is run again, or the owner accepts it. Only the owner accepts a regression,
  by changing its result to `FAIL (accepted: <reason>)`. An agent never
  writes that change, and `scripts/release_eval.py` has no option that
  writes it. It runs three scenarios at once (`--jobs 3`). The table's
  `Failed checks` column names the checks a failed scenario missed. The
  transcripts of the failed runs are kept in `build/release-eval`.
- Before `make release-eval`, run the free pre-check when a change touched a
  skill's question or last line: replay the last saved transcripts with
  `python3 evals/agent/runner.py <scenario> --replay <transcript.json>`
  (EVAL-REPLAY). It starts no agent and costs nothing. It shows which checks
  still pass and which replies the runner would now send differently.
- The owner may also run `make tool-live` (TOOL-LIVE) once per release: one
  headless spec scenario in Gemini CLI, OpenCode, Codex, Antigravity
  (TOOL-LIVE-AGY) and Copilot CLI (TOOL-LIVE-MORE), scored from the files.
  Each run's output is kept in `build/tool-live/<tool>.log`. It costs money
  (under US$1.50 for the four API-priced tools; Copilot uses your plan's
  premium requests), so only the owner starts
  it, after signing in to the tools. Then commit the updated
  `docs/install.md`. It is not a release gate: a FAIL is information.
- The owner also runs `make install-check` before running `make release`
  (INSTALL-DIST, free, needs `claude` and the network). It checks the
  published release the docs name. The `@v<version>` and `#dist-v<version>`
  rows need that tag, and `make release` bumps the version to an untagged
  one. It runs every documented install, upgrade, team, source-switch and
  remove path, each with an empty `HOME` in a temporary folder, one row per
  path. It exits 1 when a path fails. Fix the docs or the install before
  the tag.
- Preview the separate Codex continuation check with
  `python3 scripts/tool_live.py --codex-continuation --dry-run`.
  Only the owner may remove `--dry-run`. This starts three paid sessions.
  Each gets one resume request in a fresh Git repository. Full and quick
  use simulated fixture approval. A changed criterion must stop the third
  run before implementation. The check never grants project or hook trust.
  It reports evidence in JSON and saves logs in `build/tool-live/codex-*.log`.
  Named role events and inline reference reads appear separately.
  Missing role details mean unknown. Offline scores and skipped checks
  provide no live result. This command leaves the install table unchanged.
  First run `python3 scripts/tool_live.py --codex-skills` (free, no model
  call): it checks that Codex lists every copied `specone-*` skill. No free
  command lists the custom agents in `.codex/agents/`, so confirm the roles
  in the live run.
- Once per release, the owner checks the prompt suggestion live
  (NEXT-SUGGEST): in a terminal session with the plugin, at least 5 replies
  that end with a `Next:` line each show that command as the suggestion.
- Once per release, the owner checks owner steps live in Codex
  (OWNER-INPUT): one run of `$specone-fix` to approval, where pasting only
  the code span once approves the spec, and "approve it for me" is refused.
  Then, in a disposable project, independently check that a trusted hook blocks
  an agent's shell approval while the owner's `!` command succeeds.
- Once per release, after the release commit, the owner runs `make
  security-bench` (SECURITY-BENCH). It runs `/specone:security` once on the
  seeded benchmark app, scores the report and writes recall and precision
  into `docs/security.md` ("What the security check finds"). It is paid
  (about US$3 per run with Claude Opus 5.5 at list price), so only the owner
  starts it. No CI job, other target or skill runs it. `make security-bench
  DRY=1` prints the plan and the cost first. `MODEL=<name>` writes the name
  of your main model into the result (a label only). Commit the updated
  `docs/security.md`. A score below target exits 1 but does not block the
  release.
- `make security-bench SET=clean` (BENCH-DECOYS) also runs once per release.
  It is paid too, about US$3, and only the owner starts it. It counts the false
  alarms on an app with no planted problem. When the scan stops early, it
  writes no result.
- When a benchmark run finds a real weakness that is not in the ground truth,
  keep the measured result as it is. Fix the sample app for the next run. Add a
  dated note under "Weaknesses we did not plan" in `docs/security.md` that
  names the weakness and the run, or says that it was found by reading the
  code. Never edit the ground truth, a class rule or
  a published number after a run to raise its score. Such a change counts only
  from the next paid run, and the old result stays published until then.
- After `make release VERSION=X.Y.Z` and before pushing the release pull
  request, run `make release-check` (RELEASE-CHECK). It runs these parts:
  - `make check`, `make mass` and `make tool-check`;
  - the two stale checks of `scripts/dist.py`;
  - the `dist-size` part: the dist size budget. It prints the files, the
    KB and the change since the previous `dist-v` tag;
  - the `dist-test` part (`make dist-test`): the CLI tests on the Python
    files as `dist` ships them, without comments and docstrings. A test that
    reads the source text is left out in `SKIP` of `scripts/dist_test.py`,
    with its reason;
  - the `changelog` part: every spec added since the previous tag and past
    implementing is named in `CHANGELOG.md`;
  - the `findings` part: no open finding in a review that changed since the
    previous tag. Before a release every finding of these specs is fixed, or
    waived by the owner, nits included;
  - the `release-eval` part.

  The `release-eval` part fails when the eval table is missing, has an
  unaccepted regression, or is stale (a file under `plugin/`, other than
  `plugin/cli/tests/`, changed after the commit the table names). It prints
  each part's result. Commit every fix, then re-run `make
  release-check` on a clean tree before the push. Record the result of
  that last clean run (pass, or what failed and was fixed) in
  `docs/PROGRESS.md`.
- A release changes the version in every place together:
  `plugin/.claude-plugin/plugin.json`, `plugin/cli/pyproject.toml`,
  `specone.__version__` (`plugin/cli/src/specone/__init__.py`),
  `review/pyproject.toml`, `specone_review.__version__` and the Spec Kit
  extension (`plugin/integrations/speckit/extension.yml`). `make release`
  does it. Tests check
  that the CLI, plugin and Spec Kit versions are equal and that the two
  review ones are equal.
  The release workflow checks that the tag matches `specone --version`. A
  plugin user keeps the cached copy until the plugin version changes.
- `make release` also runs `make skill-releases`. Commit
  `plugin/cli/src/specone/templates/skill-releases.json` with it. `make
  dist` refuses a stale list.
- `make release` moves the `## [Unreleased]` section of `CHANGELOG.md` to
  `## [X.Y.Z] - YYYY-MM-DD` in the release commit. The release workflow
  uses that section as the release notes.
- Docs and examples name a release tag (`@v0.36.0`) or the release-only
  `dist` branch, never `main`. Plugin installs use `#dist`; only the pin
  note of `docs/install.md` ("Pin a version") shows `#dist-v0.36.0`.
- `make release` updates the latest stable release named in
  `README.md` (Status and Versions) and the release tags in `README.md`,
  `docs/install.md` and the other docs and examples.
- One logical change per pull request. CI must be green. The PR
  description has a summary, the ACs with their tests, red/green
  evidence and the review findings.
- Where CI runs each check (CI-SPEED): a pull request runs lint, types,
  the Linux tests (`check (3.11)`, `check (3.15)`) and the Windows tests
  (2 shards, CI-WINDOWS-PR). It skips macOS, the fixture matrix, the tool
  check and the benchmark: `os-tests (macos-latest)` and `mass` report in
  seconds there with their steps skipped. The merge queue tests the exact
  commit that lands and also runs Windows, the fixture matrix, the tool
  check and the benchmark. A failure there drops the pull request from the
  queue. The merge queue reports
  `os-tests (macos-latest)` from a Linux runner with its steps skipped, so
  it never waits for a macOS runner. Real macOS tests run on every push to
  `main` and on the manual run (CI-QUEUE-LINUX). Residual risk: a
  macOS-only failure is first seen on `main` after the merge. Fix it with a
  follow-up pull request. A new push to a pull request
  cancels its older run; a merge-queue run is never cancelled. The required
  checks in the branch protection of `main` are `check (3.11)`,
  `check (3.15)`, `os-tests (macos-latest)`, `os-tests (windows-latest, 1)`,
  `os-tests (windows-latest, 2)` and `mass`. In v0.32 the owner replaced
  the required check `os-tests (windows-latest)` with
  `os-tests (windows-latest, 1)` and `os-tests (windows-latest, 2)` in the
  branch protection of `main` (CI-SPEED).
- A `v*` tag runs `.github/workflows/release.yml`: checks, the `dist`
  branch and a GitHub Release with that version's CHANGELOG section. It
  also tags the `dist` commit `dist-vX.Y.Z` (`scripts/slim_tag.sh`) and
  pushes `dist` and that tag in one atomic push. The docs install the
  plugin from `#dist`, and the pin note shows `dist-vX.Y.Z`. Either way, the
  install holds no tests or docs. A
  re-run of the same build pushes nothing. A `dist-vX.Y.Z` of another
  build fails the release.
- `main` merges only through the merge queue: enqueue a green pull
  request. A direct merge is refused. After the release pull request
  merges, the owner waits until the push run on `main` passes
  `os-tests (macos-latest)`, then tags its merge commit on `main`: `git fetch origin && git tag
  vX.Y.Z <merge-sha> && git push origin vX.Y.Z` (D0058). Published tags are
  never deleted or moved.
- The release workflow's `publish` job checks this first (DEV-PORTABLE-AC03):
  it stops unless `os-tests (macos-latest)` passed in a run on `main` for the
  tagged commit. It does not wait. When that run was cancelled or is not
  finished, let it pass (re-run it if needed), then re-run the release
  workflow. Tag only the merge commit of the release pull request: a later
  step refuses a commit that `main` itself never pointed to, such as the head
  commit of a merged pull request.
- The release workflow refuses a tag that is not on `main`
  (`scripts/dist.py check-main`) and runs `make check` and `make mass`
  before it publishes anything. In the repository settings, the owner set
  two rulesets: a tag rule, `release-tags` (no deleting, moving or
  force-pushing a `v*` or `dist-v*` tag), and a branch protection,
  `dist-branch` (no deleting or force-pushing `dist`). Only repository
  admins can bypass them.

### Paid evals (owner only)

Each runs a real model, so it costs money; no CI job, other target or
skill starts one. Start with the dry run where there is one.

| Target | When | Cost | Result goes to |
|---|---|---|---|
| `make release-eval` | each release, after the release commit | about one agent run per scenario, six scenarios (`python3 evals/agent/runner.py <scenario> --dry-run` prints the calls) | `CHANGELOG.md`, the version's `### Evals` table |
| `make security-bench` (`DRY=1` first) | once per release | about US$3 a run (Claude Opus 5.5, list price) | `docs/security.md`, "What the security check finds" |
| `make security-bench SET=clean` (`DRY=1` first) | once per release | about US$3 a run | `docs/security.md`, the clean app's block |
| `make security-bench-audit` | any time | free (OSV only, needs the network) | printed only |
| `make tool-live` (`python3 scripts/tool_live.py --dry-run` first) | once per release, optional | under US$1.50 for the four API-priced tools; Copilot uses your plan's premium requests | `docs/install.md`, "Live checks" |

The Go scenario (`evals/build/13-go-quick-lane.toml`, GO-FIXTURE) is the
sixth `make release-eval` scenario; it needs `go` on the owner's machine,
or its row reads `skipped`.

## Security

Report problems privately: see [SECURITY.md](SECURITY.md).

**Changing the secret-file list.** The built-in patterns live in
`DENYLIST` in `plugin/cli/src/specone/secrets.py`. The list text that agents
and skills show lives in one source file, `scripts/blocks/secret-files.md`.
A list change edits `DENYLIST`, that file, the review Action's mirror
(`review/src/specone_review/secrets.py`), `docs/install.md`,
`docs/security.md` and the `AGENTS.md` template
(`plugin/cli/src/specone/templates/AGENTS.md`), then runs `make skills`,
which writes the list into every agent and skill and their portable copies.
The copies in agents and skills are never edited by hand: the unit tests
(`make check`), `dist.py skills --check` and `make dist` fail on a copy
that differs (SECRET-RULE-ONE).
