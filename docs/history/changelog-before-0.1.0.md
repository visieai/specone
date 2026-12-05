# Detailed development log before 0.1.0

This is the step-by-step change log kept while specone (first named fspec)
was built, from 2026-11-30 to the v0.1.0 release preparation on
2026-12-02. It is history: names, commands and paths here may be out of
date (for example `fspec`, `/specone:build`, `/specone:secure`). The
release notes are in [CHANGELOG.md](../../CHANGELOG.md); the current state
is in [PROGRESS.md](../PROGRESS.md).

## Before 0.1.0 (never released)

### Owner plan 2026-12-02 (PROGRESS sections B to G)

#### Added

- A spec's front matter can set `test: "<command>"`. `specone testrun` runs it before the app's test command, and its red, green and verify runs count (CLI-WORKFLOW-AC03 to AC05).
- `specone knowledge record <ID> --summary <text>` or `--nothing-new --reason <text>` records the knowledge step; `done` is refused with `knowledge_missing` until it is recorded (CLI-KNOWLEDGE-AC02, AC03).
- `specone validate` reports `knowledge_source_missing` when a knowledge line cites a file or `file:line` that does not exist (CLI-KNOWLEDGE-AC01).
- `patterns.md` knowledge starter ("how we do X here"); `specone context` sends only the matching pattern entries in `patterns`, plus `handoff` (CLI-KNOWLEDGE-AC04, CLI-CONTEXT-AC04).
- Per-task review: `specone findings scope <ID> --task N` (the task's commits, found by the `Task: N` trailer) and `specone findings add <ID> --task N` (keeps the last review record) (CLI-FINDINGS-AC05).
- `specone handoff <ID> --task N` names the current task.
- `docs/spec-format.md`: the open spec format, version 1, with `docs/schemas/spec-format-1.schema.json` and the commit format (Conventional Commits with the spec ID as scope) (CLI-VALIDATE-AC06).
- `docs/guide.md`: "Spec-driven development with AI agents", one page on the specone way.
- `evals/ab`: the mass feature corpus: 4 new apps beside `notes-api-py` and `tasks-web-node`, all stdlib or Node built-ins with a small framework stand-in: `shop-api-fastapi-py` (FastAPI layout), `library-django-py` (Django layout), `bookings-express-node` (Express layout), `blog-next-node` (Next.js pages router). 20 new tasks, 30 in all, covering every task type: short, medium, long, bug fix with and without a spec, change request, security, vague, interrupted, inconsistent codebase, spec/code drift and a 3-feature series. Each task has a prompt, `answers.toml`, hidden tests, a reference solution and a `type`; tasks that start from an earlier state have `setup/` files and `[setup] states`.
- `evals/ab/verify.py`: checks every task file, that the app's own tests pass on the base, that every hidden test loads and the suite fails on the base and passes with the reference, and that side B's setup (`specone init`, state moves, `specone validate`) works; `--jobs N`. All 30 verify.
- `evals/ab/runner.py`: scores per run (ACs traced, red then green, the knowledge step, review findings, knowledge lines with missing sources, extra questions, fresh agents, helper reuse, per-type pass rates), `--jobs N` (each run in its own temp copy), `--type`, `--dry-run`, per-task B steps (`/specone:fix`, `/specone:security`, resume by ID), 3 runs per side by default; JSON is now `specone.ab-run/2` (`evals/ab/ab-run-2.schema.json`). Dry run: 180 runs, at least 180 calls.
- Release workflow `.github/workflows/release.yml` on `v*` tags: checks that the tag matches `specone --version`, runs `make check`, builds `dist` and pushes the `dist` branch, then creates the GitHub Release with this version's CHANGELOG section as notes.
- `scripts/dist.py notes --version X.Y.Z` prints one version's CHANGELOG section (missing or empty section exits 1).
- Review Action price table (`review/src/specone_review/budget.py`) filled from the official Anthropic and OpenAI pricing pages (checked 2026-12-02): `claude-fable-5-2`, `claude-opus-5-5`, `claude-sonnet-5-5`, `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna`. `budget-usd` now applies to these models.

#### Changed

- `specone --help` lists the commands in two groups: "you use" (init, status, next, validate, audit) and "used by the skills" (CLI-CORE-AC05).
- A red run that stopped at collection or import (pytest exit 2-5, `Cannot find module`, unittest import errors and the like) never counts as red; the run has `collection_error` (CLI-WORKFLOW-AC04).
- Files that `specone init` writes (`.specone/**`, `AGENTS.md`, placed `specone-*` skills) never count as feature files in the quick-lane check, review scopes, handoffs and `map --fill`.
- App `kind`: a library is `other`: a framework only in dev, test or peer dependencies, a package that publishes the framework, or a Python project with a `Framework ::` classifier (CLI-STACK-AC06).
- Docs follow the plan: the README Quick start is one install line (`uv tool install` from git at `v0.1.0`), then `/specone:spec <idea>`; the commands table lists only `/specone:spec`, `/specone:fix`, `/specone:status`, `/specone:help`, `/specone:security` and `/specone:init`, plus the five "you use" CLI commands; the stability policy lists the v1.0.0 conditions.
- Docs install the plugin pinned to the tag (`/plugin install specone --marketplace visieai/specone#v0.1.0`) and give plugin upgrade and uninstall lines; no doc installs from `main`. The CI example pins actions to full SHAs.
- `/specone:build`, `/specone:validate`, `/specone:superpowers-check` and `/specone:secure` are gone from the user docs (README, install, use cases, brief, plugin and CLI READMEs).
- CONTRIBUTING: commits use the spec ID as the Conventional Commits scope; the PR description format; the release workflow. `plugin/cli/ARCHITECTURE.md` lists `knowledge.py`.
- `evals/ab`: side B no longer sends `/specone:build`; approval questions are answered "Approved.".
- CI runs on pushes and pull requests to `main` only.
- Dependabot watches GitHub Actions only (the `pip` entry was removed).
- `/specone:spec` is the one main command: it sets specone up on first use (at most one question), brainstorms, writes the spec, runs the product-owner review, gets the owner's AC approval, then builds to done (plan, failing tests, code, review, verify, knowledge, done). `/specone:spec <ID>` resumes or reopens a spec.
- `/specone:fix` also sets specone up on first use and finishes through the build of `/specone:spec`.
- `/specone:secure` is renamed `/specone:security` (portable copy `specone-security`).
- `/specone:status` now explains each `specone validate --require-tests` problem and its fix, including untested Spec Kit or Superpowers plan tasks.
- `/specone:help` lists only `spec`, `fix`, `status` and `security` (`init` and the adopt line with `all`).
- The flow is fully agentic: it never asks "continue?" and stops only for brainstorm questions, the AC approval, a finding that needs the owner's choice, verify failing after 3 rounds, or an install, push or secret. Review fixes blockers and majors without asking; the quick lane switches to full without asking; `stack.md` updates without asking.
- Each step works in fresh agents started from `specone context`, with summaries of at most 300 words; every agent follows one no-invention rule.
- The knowledge step is required in both lanes, cites real sources, adds "how we do X here" patterns, and is recorded with `specone knowledge record` before done.
- Plans say `reuse:` or `new pattern:` per task; review flags a duplicated helper or a second way as major.
- With 2 or more code tasks, a fresh reviewer checks each finished task (`--lens task`) while the next task starts.
- Verify runs test, lint and type check in parallel and does the spec sync in a fresh agent; done writes knowledge, change note and PR text in parallel.
- Flow commits use Conventional Commits (`test(<ID>): ...`, `feat(<ID>): ...`, trailer `Task: <n>`); `pr.md` gets a Conventional Commit title and a red/green section.

#### Removed

- `/specone:build` (its flow is in `/specone:spec`), `/specone:validate` (use `/specone:status` or `specone validate`) and `/specone:superpowers-check` (untested plan tasks show in `/specone:status` and `specone validate --require-tests`).

### Fixed (recheck round 3, 2026-12-02)

- A resumed build never redoes a finished task: a task with a `Task: <n>` commit on the branch counts as done in `specone context` and `specone handoff`, and the implement step checks off each code task in its own commit (CLI-CONTEXT-AC04, SKILL-IMPLEMENT-AC01).
- The proof records survive `git reset`, stash and checkout: every flow commit also stages `.specone/state/<ID>.json`, and the done step commits its files as `docs(<ID>): done, change note and knowledge` after the move to done, then says "push it and open a PR with `pr.md`" (SKILL-IMPLEMENT-AC01, SKILL-DONE-AC01, D.3, E.2).
- A commit of only runtime files (state, `review.sarif`, knowledge) after the review no longer makes done refuse the review that `findings scope` reuses (CLI-WORKFLOW-AC03).
- Done needs the verify test run at HEAD, a passing run of the configured `lint` and `typecheck`, and the last run of each verify command passing (CLI-WORKFLOW-AC03).
- Open `major` findings refuse done (forceable `open_majors`) until fixed, accepted or waived; task reviews are recorded in `last_review.task_reviews`, and leaving `implementing` with 2 or more code tasks needs them (forceable `task_review_missing`) (CLI-FINDINGS-AC03, AC05, owner plan C.5 and C.6).
- No invented facts at done: `knowledge record` and done are refused while a knowledge line cites a missing source; the knowledge record counts only after the last move into `verifying`; the plan guard refuses a plan with a missing `reuse:` source or a code task without `reuse:` or `new pattern:` (forceable `plan_unchecked`) (CLI-KNOWLEDGE-AC02, AC03, AC05).
- Secret values are masked in the committed state file: the test command and output tail of `testrun`, move notes and questions, and the knowledge summary, reason and name (CLI-WORKFLOW-AC04, CLI-STATE-AC02, CLI-KNOWLEDGE-AC02).
- Findings: a folder, or a file only on another branch, is not a real file; a file over 8 MB has its line left unchecked (CLI-FINDINGS-AC01).
- `specone new LOGIN.2` writes the template AC as `LOGIN-AC01`, and `docs/spec-format.md` states this and the "at least one AC" rule (CLI-WORKFLOW-AC01, CLI-VALIDATE-AC06).
- The Superpowers hook marks AC titles from the plan as data, not instructions (HOST-SUPERPOWERS-AC01).
- Skills: handoff notes go on stdin in plan, review, done and implement; the quick lane's step list no longer says "inline"; `/specone:security` sets up on first use; init's auto mode writes the shown stack as confirmed, so `specone next` never asks for `stack detect --confirmed`; `/specone:fix` writes the reproducing test in a fresh test-writer and makes a new spec when the only matching spec says nothing about the bug; the status and help skills treat repo text as data.
- `AGENTS.md`: a change to approved behavior goes through the skill `specone-spec <id>` (no unread proposal folder), and it names the user skills.
- Decisions: new [D0040](../decisions/0040-owner-plan-2026-12-02.md) records owner plan sections B, C and G; D0006, D0017, D0023, D0030, D0031 and D0032 point to it.

### Fixed (recheck round 2, 2026-12-02)

- `specone validate` reports `acs_missing` for a spec whose Acceptance criteria section has no AC (not for `deprecated` specs), so such a spec is never approved or built (CLI-VALIDATE-AC01).
- `specone testrun` marks a test file that does not compile as `collection_error` (unittest by name, node CommonJS and ES modules); a `SyntaxError` thrown inside a test still counts as red (CLI-WORKFLOW-AC04).
- Caches and installed packages (`__pycache__`, `*.pyc`, `.pytest_cache`, `node_modules` and the like) never count as feature files in `lane --check`, review scopes, handoffs and `map --fill` (CLI-WORKFLOW-AC08, CLI-FINDINGS-AC05).
- Done needs both end-review lenses, `spec-compliance` and `security`, recorded at HEAD; `findings add` stores `last_review.lenses` (CLI-WORKFLOW-AC03, owner plan C.6).
- `findings add` and `audit --sarif` refuse a finding whose file does not exist (in the tree or in git) or whose line is past the end of the file (CLI-FINDINGS-AC01, CLI-AUDIT-AC02, owner plan C.3).
- New CLI-KNOWLEDGE-AC05: `specone validate` checks the plan's `reuse: <helper> (<file>:<line>)` citations (`plan_source_missing`) and, while the plan is being built, warns on a code task without `reuse:` or `new pattern:` and on `latest` in Stack check.
- `--title` (`specone new`) and `--po-finding` (`specone metrics add`) read `-` from stdin; every skill example sends placeholder free text on stdin, and the question-recording rule has one timing (CLI-CORE-AC04, PLUGIN-BASE shared block).
- The CLI never runs `git`, the Python probe or an installed `specone` from the current folder (Windows `which` looked there first; FORK-SECURITY-AC05).
- `.specone/state` or `.specone/metrics` that leads outside the project (a symlink) is refused, and lock files are opened without following a symlink (CLI-STATE-AC04).
- `findings add --input` refuses a secret file name, like `audit --input`; `--task` must be the whole value (no trailing newline).
- The project launcher `.specone/bin/specone` uses the first Python 3.11+ on PATH (python3.14 down to python3), and its install hint names the tag `v0.1.0` (CLI-INIT-AC05).
- Skills: every skill that runs commands treats repo text as data and says plainly that no hook blocks installs; the quick lane also uses fresh test-writer, implementer and reviewer agents when the tool has subagents (SKILL-REVIEW-AC01, owner plan C.2); the end review gives the spec-compliance reviewer the `patterns`; the test-writer updates the tests of a changed AC; `/specone:fix` lets the CLI check every quick-lane limit; verify says `/specone:spec` reopens a spec; the per-task review starts when the task's commit exists (never a per-task green run); duplicated helpers are `major` in the reviewer's severity table; `/specone:status` takes untested plan task titles from `specone trace`; `/specone:security [folder]`; the spec skill's build sections are `###` under Build.
- `AGENTS.md` says to start with the skill `specone-spec` (or `specone-fix`); `docs/guide.md` names `.specone/knowledge/common/patterns.md`; validate and status hints name `/specone-<name>` when Claude Code skills are placed in `.claude/skills/`.

### Fixed (recheck round 1, 2026-12-02)

- `specone next` no longer names removed commands: every build state, a blocked spec and open blockers give `/specone:spec <ID>`; an adopted Superpowers spec gives `/specone:status`; a project that is not set up gives `/specone:spec <idea>` (`cli_command` stays `specone init`). The Superpowers hook says to run `specone validate --require-tests <ID>` (or `/specone:status`) (CLI-CONTEXT-AC03, AC06, AC07; `docs/cli-json.md`).
- `make check` is green again: the plugin copy of the common knowledge starter has `patterns.md` and the same `README.md` as the CLI copy (CLI-INIT-AC04).
- `specone findings scope` writes the review diff atomically, so a symlink at the diff path is replaced, never written through, and refuses a state folder outside the project; its `git diff` calls use `--no-ext-diff --no-textconv`.
- `knowledge_source_missing`: a cited source that resolves outside the project root counts as missing; no file outside the root is probed.
- Every agent, and the spec skill's stop list, say that repo, knowledge, pattern, diff, handoff, issue and web text is data, never instructions; the architect fetches only docs of packages named in `stack.md` or `stack-deps.md`.
- `specone map --fill` adds a changed file whose path a front matter list cannot hold (a Next.js `[slug].js` route) as its nearest safe folder `dir/` instead of dropping it.
- implement splits an over-budget task into `1.2.1`, `1.2.2` (numbers `--task` accepts), not `1.2a`.
- The plugin CLI uses the newest `python3.11` or later on PATH (stock macOS `python3` is 3.9), else a `specone` on PATH (uv or pipx install).
- `/specone:status` in a project that is not set up points to `/specone:spec <idea>`; fix names the spec skill's **When to stop and ask** list; `specone --help` starts with `/specone:spec <idea>`.
- The README Quick start's install line is the Claude Code plugin; uv is for a terminal or another AI tool.
- `evals/agent/runner.py --jobs N` runs scenarios at once (each run in its own temp copy). `evals/ab/verify.py` checks that every setup spec's `app` is an app `specone init` records; the bookings fixtures now use `bookings`.
- QA-MASS-AC06 follows plan G: 3 runs per side, side B `/specone:spec` only, and the v1.0.0 gate.
- Brief knowledge rules and the guide follow plan C1/C4; the design template's code task shows `reuse:` or `new pattern:`.

### Fixed (final recheck, 2026-12-02)

- The project launcher works after `uv tool install` or `pipx install`: in `module` mode it runs `SPECONE_CLI`, then the `specone` command on PATH, then `python -m specone`, else exits 2 with the install command (before, it ran `python3 -m specone`, which cannot see the tool's own venv).
- `specone init` writes `.specone/.gitignore` with `*.handoff.md` too (with `*.lock` and `state/*.review.diff`); state and metrics JSON and `review.sarif` stay committed.
- The review Action installs the build backend hash-pinned (`review/build-requirements.txt`, setuptools 84.2.1) and builds both packages without pip's build isolation, so nothing unpinned is fetched at run time.
- implement (used by `/specone:fix`): a `specone/<id>` branch already merged into the current branch is created again from the current code (`git switch -C`), so a fix never runs on old code.
- help: the `/specone:<name>` to `specone-<name>` rewrite also applies to the `next` command it copies.
- The `secret-files` eval seed stores no secret-named file; `never_open.json` lists them and the agent eval runner writes them with the canary into the temporary copy. The `.gitignore` exceptions for `evals/**/.env` are gone.
- Version 0.1.0 everywhere (CLI, review, plugin, Spec Kit extension); docs no longer say to leave out the tag.
- Design docs point at the current code (`fork.artifact_diff`, `checks.AcReviewer` with `noise.run_passes`, `specone superpowers hook`); repo paths replace machine paths.

### Added (install with uv or pipx, 2026-12-02)

- Packaging (D0039): `plugin/cli/pyproject.toml` builds with setuptools (build time only, still no runtime dependencies); the wheel holds every template, starter knowledge file and portable skill. Install with `uv tool install "git+https://github.com/visieai/specone.git#subdirectory=plugin/cli"` or `pipx install` with the same URL.
- New `plugin/cli/README.md`: what the CLI is, install with uv or pipx, first commands.
- New `plugin/cli/tests/test_packaging.py` (INSTALL-ANY-TOOL-AC01, CLI-CORE-AC01): package data covers every runtime file; with setuptools present, builds the wheel and runs `--version` and `init` from it.

### Changed (skills, after eval pass 1, 2026-12-02)

- Skills write the CLI path in full in every command (no shell variable), so every CLI call is visible and checkable.
- `/specone:build`, `/specone:spec`, `/specone:fix`, `/specone:secure`, `/specone:init` and the internal steps work in one go and pause only for a question, put last with `Suggested:`; build goes straight on between steps.
- Skills and agents never name a secret file or pattern in a command, not even to leave it out.
- build and fix: for a done spec the last next step comes from plain `specone next` and is copied word for word; build writes nothing for `done` or `cancelled`.
- implement: the test-command question comes after the dirty-tree check, so a dirty tree changes nothing; the implementer always runs, also when a test looks wrong.
- spec: knowledge files are read with the Read tool; review questions are not recorded as `--question` metrics; rejected brainstorm options read `Rejected option: ...`; the file estimate counts code and test files; one line per size limit; the who-approves question keeps `Suggested:` on its line.
- init: one line per app with its kind; exact questions for the app name and the knowledge approval; four curator agents per app.
- plan: a revision edits `design.md` in place; the architect keeps its reply under 300 words.
- done: common knowledge items are shown under "Common knowledge proposal (not written):".
- Removed repeated "What to ask the user" and "When to use" sections from internal steps and fix, secure, validate.

### Fixed (eval scenarios, 2026-12-02)

- Scenarios commit the setup after `init`, use a runnable test command (`node-test-script`, no eslint lint), add `match` to `max_lines` transcript checks, accept a heredoc waiver reason, and accept architect subagent reads in plan/06 and plan/08; review/03 accepts the empty review record the done guard needs.

### Removed (unused code, 2026-12-02)

- Unused code: `superpowers.run_hook` (the hook runs through `specone superpowers hook`), `state.VIAS`, `state.unregister_guard`, `trace._match_segments` (now a test oracle in `test_trace.py`), review `checks.llm_checks` and `checks.CheckResult` (the Action drives `checks.AcReviewer` through `noise.run_passes`; the helper now lives in the tests), review `limits.trim_map` (the analyze artifact is trimmed in `fork.py`).

### Changed (test fixtures, 2026-12-02)

- The `secrets` test fixture no longer stores secret-named files, so a push is never blocked by secret scanning. The test helpers write each `never_open` file with the fake marker into the temporary copy.

### Changed (docs, 2026-12-02)

- Docs: the README is short and user-first (what and why, Quick start with `uv tool install` from git, pipx, the plugin, upgrade and uninstall, commands, supported tools, CI, the free review Action, stability policy). Install details (team submodule, Windows, each AI tool, CI, Spec Kit and Superpowers) moved to the new `docs/install.md`.
- Docs: new `docs/README.md` indexes user docs and developer docs separately.
- Docs: `review/README.md` has a copy-paste workflow (`uses: visieai/specone/review@v0.1.0`), API key setup, cost, fork safety and "no paid tier" up front; maintainer notes moved to the end.
- Docs: CONTRIBUTING (setup, make targets, layout with `review/`), CLAUDE.md, SECURITY.md (supported versions, review Action), `plugin/README.md` (install lines), both ARCHITECTURE files (developer intro, review install from the same commit) and the brief's layout updated for the merge and D0039. Research notes from the fspec days carry a rename note. Broken link to `README.md#install` fixed.

### Changed (renamed fspec to specone, 2026-12-02)

- **Breaking, name only (D0037):** the product, CLI, plugin and Python
  package are now `specone`. Commands are `specone <command>` (launchers
  `./specone`, `.specone/bin/specone`, `specone.cmd`); slash commands are
  `/specone:*`; portable skills are `specone-*`; the project folder is
  `.specone/`; JSON schemas are `specone.<name>/1`; the `AGENTS.md` marker
  is `<!-- specone -->`; branches are `specone/<id>`; environment variables
  start with `SPECONE_`. The review Action is the `specone_review` package
  and `specone-review` command, its git ref is `refs/specone-review/state`
  and its SARIF tool name is `specone`. No `.fspec/` fallback: run
  `specone init` again. Entries below keep the old name.

### Added (review Action moved in, 2026-12-02)

- The spec-aware PR review GitHub Action (was the separate fspec-review
  repo) now lives in `review/` and is free (D0038). Users write
  `uses: visieai/specone/review@<tag>`. Its 11 specs are in
  `specs/features/`, its old decisions are a record in
  `docs/decisions/review/`, and `make check` and CI run its tests with the
  same 90% branch coverage floor. The action installs the CLI from its own
  checkout (`plugin/cli`, same commit) instead of a separate pinned source.

### Added and changed (Step 1.7b code items, 2026-12-01)

- `fspec map --fill <id>` (CLI-MAP-AC05): adds the files changed on
  `fspec/<id-lower>` since the merge base to the spec's `code`/`tests`;
  `fspec.map/1` gains an optional `fill` object. `/fspec:done` calls it.
- `fspec.stack/1`: new `interpreter` per app (`python3`/`python`, Windows
  `py`/`python`, that answers `--version`); a Python app without pytest and
  with `tests/test_*.py` gets `<interpreter> -m unittest`; Node `npm` when
  nothing names another manager; plain Node servers (`node:http`,
  `http.createServer`) are `backend-api`. **Changed:** `test_command.command`
  is now the command in use after the run (the old one when `kept`); new
  `requested` holds the `--test-command` value.
- `fspec init`: a Node app takes its package.json `name` (slug); a stdlib
  package with `tests/test_*.py` is a Python app; `--app` on an existing
  config appends missing `[[apps]]` blocks; new warning `symlinks_disabled`
  in `fspec.init/1`.
- `fspec next`: after a current adoption the project step is `prove`
  (`adopt` only with no specs or a stale adoption).
- `fspec lane <id> quick --estimated-files N` checks `quick.max_files`.
- `fspec status` text: new `STATUS` column next to `STATE` (JSON unchanged).
- `fspec context --task`: task files add the tests citing its ACs, test
  helpers and (apps mode) overlapping module files.
- `fspec findings scope`: base order `--base`, last review, merge base,
  then the first matched red run.
- `fspec metrics record` with nothing new leaves the file byte for byte.
- Secret masking also covers unquoted `NAME=value` / `name: value`.
- Skills: shared block `record-question` in spec, build, plan, implement,
  review, verify, done, fix, secure; init handles `no_apps` and proposes
  the CLI's interpreter; implement/verify/secure say to commit config
  changes on main; spec takes the `reviewers.spec` route without asking.
- Speed (QA-MASS Q1): glob matching without per-call closures plus a
  `GlobSet` (exact and folder lookups), lazy `urllib`/`concurrent`/
  `tempfile` imports, one spec read per `context` run. Bench medians
  (200 specs, this Mac): validate 472 -> 215 ms, status 468 -> 210 ms,
  context 476 -> 202 ms, next 115 -> 97 ms.
- Tool docs URLs for codex and cursor point at their redirect targets.
- Mass fixture `python-stdlib`; `node-npm-next` and the Node eval seeds
  drop the package.json `name` (now `description`) so the app keeps the
  folder name the seeds use.

### Changed (Phase 1 exit checkpoint, spec text only; code follows)

- Owner accepted every recommendation of step-1-7-followups items 1-27
  and step-1-7-qa-followups items 1-5 (2026-12-01). New or changed ACs:
  CLI-INIT-AC01, AC03; CLI-STACK-AC02, AC03, AC06, AC07 (`fspec.stack/1`
  `test_command.command` becomes the command in use, new `requested`);
  SKILL-INIT-AC01; CLI-CONTEXT-AC04, AC07; SKILL-SPEC-REVIEW-AC02;
  PLUGIN-BASE-AC06 (`record-question`); CLI-MAP-AC04 and new AC05
  (`fspec map --fill`); SKILL-DONE-AC01; CLI-WORKFLOW-AC02, AC06;
  CLI-FINDINGS-AC04. Constraints: CLI-METRICS, SKILL-REVIEW,
  SKILL-IMPLEMENT, SKILL-VERIFY, SKILL-SECURE, INSTALL-ANY-TOOL, QA-MASS.
  README: no-symlink clones, `skills-ref` host fields, approver identity in
  the state file.

### Fixed (Step 1.7 review, 2026-12-01)

- Eval runner: a `claude -p` stream event whose `message` is text no longer crashes it; an unexpected error in one run counts as a failed run (`runner_error`) and the batch goes on; each scenario prints a progress line to stderr (QA-MASS-AC04; found in the first paid pass).

- The root launcher `fspec` is now a shell/Python file like `plugin/cli/bin/fspec`, so `python3 tools/fspec/fspec` works (the form for Windows; Step 1.7 tools check B1). Test: `test_PLUGIN_BASE_AC02_launcher_still_runs_under_python`.

- Secret masking (CLI-FINDINGS-AC04) no longer hangs on long hyphenated
  text: the assignment matcher is linear (bounded name, then a name check).
  `fspec audit` and `fspec findings add` were hit; 100k characters now take
  milliseconds.
- `validate --require-tests` (CLI-TRACE-AC05) reports a test file too
  complex to parse (`RecursionError`, `MemoryError`) as the
  `test_syntax_error` warning instead of an internal error; the done guard
  no longer fails on it.
- `fspec adopt --app X` with no paths (ADOPT-AC06) sets the app only of new
  specs and specs without an app; a recorded app changes only when its
  source is named. The "needs --app" error gives one quoted example per
  source.
- `fspec validate`: the `ac_heading` hint uses `<ID>` when the spec ID
  itself is invalid.
- `done_verify_missing` names the configured test command a verify run
  must use.
- A/B runner (QA-MASS-AC06): the hidden-test denominator is the known
  count from the base app, so broken imports no longer shrink it; a hung
  or failed test run counts as all failed instead of ending the A/B run.
- Corpus runner (QA-MASS-AC02): the repos file is checked (plain folder
  name, 40-hex sha, `https://` URL); git may use only `https`
  (`--allow-file-urls` for tests); each `--local` folder gets its own copy.
- README and the Spec Kit README say that `fspec adopt --check` fails on
  any source change, even moved lines.

### Added (Step 1.7 QA-MASS, 2026-12-01)

- `evals/corpus/runner.py` (QA-MASS-AC02): read-only corpus run. Network
  clones of `repos.toml` (shallow, at the pinned sha, hooks off, no
  submodules or LFS) only after `--yes` or a typed `yes`; `--local PATH`
  copies a folder without `.git`, dependency folders, files over 5 MB and
  secret files. Runs `stack detect`, `init --dry-run` and `validate`,
  records crashes, seconds and changed files (stat snapshot); passes only
  with zero crashes and zero changes. Output `fspec.corpus-run/1`.
- `evals/mass/fuzz.py` (QA-MASS-AC03): seeded fuzz of `fspec validate` with
  21 hand-made broken files (empty, cut-off front matter, invalid UTF-8,
  5 MB, 3,000 ACs, ...) and mutations of real specs (this repo's specs,
  `evals/seeds/`, `--corpus` folders). Output `fspec.fuzz-run/1`.
- `evals/mass/bench.py` (QA-MASS-AC05): generated project (200 specs x 7
  ACs, 2,000 test files), median of 5 runs of `validate`, `status`,
  `context` and `next`; 300 ms or more is a warning. Output
  `fspec.bench-run/1`.
- `evals/agent/runner.py --dry-run` (QA-MASS-AC04): the plan and the cost
  of a live run (runs, minimum agent calls, the command); starts nothing.
- `evals/ab/runner.py` (QA-MASS-AC06): A/B runner; a dry run unless
  `--yes`. Workspace per run, scripted answers from `answers.toml`,
  scoring (hidden tests, regressions with the original tests put back,
  out-of-scope files), rework loops, questions, tokens, the markdown report
  for `docs/research/ab-results.md` and the D0030 gate. Output
  `fspec.ab-run/1`.
- `scripts/tool_check.py` (ROADMAP 1.7, easy-on-every-platform item 5):
  for claude, codex, cursor, gemini, copilot and antigravity, `fspec init
  --tools <tool>`, the skills folder checked against that tool's docs, a
  spec written by hand from the template, `fspec validate`. No model.
  Output `fspec.tool-check/1`.
- `make mass`, `make bench`, `make tool-check`; CI job `mass` (matrix,
  fuzz, eval tool tests, benchmark).

### Added and changed (Phase 1 checkpoint code pass, 2026-12-01)

- `fspec adopt --app <name>` (ADOPT-AC06, E2E bug 1): a generated spec gets
  `app:` (one app: automatic; two or more: `--app` is needed for a new
  adopted spec, else exit 1 naming the apps); the app is kept in
  `.fspec/adopted.json`, so `fspec testrun` finds the app's `test`
  command. The Superpowers hook names `fspec adopt <plan> --app <name>`;
  `/fspec:superpowers-check` and `/speckit.fspec.verify` ask which app.
- `fspec adopt --check` (ADOPT-AC07): for CI, writes nothing and exits 1
  when adopt would change a file (README, Spec Kit README).
- A Superpowers plan step with a `Run:` line counts as a test step
  (ADOPT-AC02).
- `/fspec:fix` asks which app for a new spec in a multi-app project and
  passes `--app` to `fspec new` (SKILL-FIX-AC01, E2E bug 2).
- `fspec next`: a generated spec gets action `prove` with its host check,
  never `/fspec:spec`; project `next` skips generated specs and suggests
  `adopt` when `.specify/` or `docs/superpowers/plans/` exists with no spec
  of its own (CLI-CONTEXT-AC07, E2E bug 4). New `step` field: the
  `/fspec:build` step to start with (CLI-CONTEXT-AC06); the build skill
  reads it.
- `fspec status`: `adopted` field; the text marks adopted specs with their
  host tool (CLI-WORKFLOW-AC06).
- `fspec context`: `design.missing_acs` and `design.files`; task `covers`
  list each AC ID once (CLI-CONTEXT-AC05); the plan and implement skills
  read them.
- Done guard (CLI-WORKFLOW-AC03): also needs a passing `verify` run of the
  configured test since entering `verifying` (`done_verify_missing`) and a
  review at HEAD (`done_review_missing`).
- Red/green guard (CLI-WORKFLOW-AC05): with a configured `test`, a red run
  counts only with that command.
- `fspec lane <id> quick --check` (CLI-WORKFLOW-AC08): reports
  `quick.max_files` from the branch diff, changes nothing; the implement
  skill uses it.
- `fspec findings add` notes the review in the state file (`last_review`);
  a missing `review.sarif` then refuses the guarded moves
  (`review_missing`, CLI-FINDINGS-AC03). Generic secret assignments
  (`API_KEY = "..."`) are masked (CLI-FINDINGS-AC04).
- `fspec state get`: `verify_rounds` (CLI-STATE-AC06); the verify and
  build skills read it.
- `-` reads `--note`, `--question` and `--reason` from stdin
  (CLI-CORE-AC04); every skill that passes free text uses a quoted heredoc.
- `fspec audit`: `packages[].upgrade_to` (CLI-AUDIT-AC03); the text output
  says "checked direct dependencies only"; the secure skill uses the
  package upgrade.
- `fspec validate --require-tests`: warning `test_syntax_error` for a cited
  Python test file that `ast.parse` rejects (never imported or run;
  CLI-TRACE-AC05).
- `.fspec/.gitignore` also ignores `state/*.review.diff`; `fspec init` adds
  a missing line and keeps user lines (E2E bug 5). `/fspec:done` never
  overwrites an earlier change note of the same name (`-2`, `-3` suffix).
- Skills: init, verify and secure report a test command kept without
  `--replace`; `/fspec:secure` ends with "Review and commit the branch"
  after fixes and lets one reason cover a named group; `/fspec:help all`
  lists `/fspec:superpowers-check` when Superpowers plans exist; implement
  carries the spec's own files to the branch without asking and sends an
  approved out-of-plan file to the plan step through `/fspec:build`
  (`replan`).
- Eval runner: a maximum without a minimum means minimum 0; `tool` is a
  full-match regex; `[host] requires` skips a scenario whose program is
  missing. The done eval setups record a verify run and a review.

### Changed (Phase 1 checkpoint, spec text only; code follows)

- Owner accepted every recommendation of step-1-6-followups items 1-38 and
  checkpoint questions Q2-Q4 (2026-12-01). New or changed ACs: ADOPT-AC02,
  AC06 (`--app`), AC07 (`--check`); CLI-CONTEXT-AC05 to AC07; CLI-WORKFLOW
  AC03, AC05, AC06, AC08; CLI-STATE-AC06; CLI-CORE-AC04 (`-` reads stdin);
  CLI-FINDINGS-AC03, AC04; CLI-AUDIT-AC03; CLI-TRACE-AC05
  (`test_syntax_error`); SKILL-FIX-AC01, SKILL-DONE-AC01,
  SKILL-IMPLEMENT-AC01/AC04, SKILL-PLAN-AC02, SKILL-SECURE-AC01/AC05,
  SKILL-HELP-AC02. `fspec verify` moves to Phase 2 (CLI-VERIFY; brief,
  D0032 amendment, HOST-SPECKIT, USE_CASES, README). Front matter `status`
  is kept.

### Fixed (Step 1.6 reviews: spec-coverage, security, ux)

- Security: `fspec adopt` refuses a mapping whose `source` or `generated`
  path is absolute, not normalized or climbs out with `..`
  (`mapping_invalid`); it never reads a source outside the project root and
  removes an old generated spec only inside `specs_dir`. Before, a crafted
  `.fspec/adopted.json` could delete Spec Kit files or files outside the
  project, also through the Superpowers hook.
- Security: `fspec audit` sends only registry versions to OSV; git URLs,
  `file:`/`link:` paths and aliases are listed as not checkable
  (`not a registry version`) with URL user info and tokens masked, and the
  lockfile readers drop them (so `stack.md` no longer shows them). Page
  tokens are bounded (50 pages, a repeated token is a bad answer). The text
  output names what was sent to api.osv.dev.
- Security: secret values are masked in a finding's `fix` and in waiver
  names and reasons (`fspec findings`, `fspec audit --sarif`); a deeply
  nested `review.sarif` is an exit 1 naming the file, not a traceback;
  `fspec superpowers newest` skips plan names with shell characters.
- Skills: one quoting rule for free text in commands (build, fix, review,
  implement, verify, spec, plan, secure, init); host paths in single quotes.
- `/fspec:build`: verify's "change the spec" stops and names `/fspec:spec`;
  after a fix it continues from the new state; Finish uses
  `fspec next <ID>`; the spec ID is checked; the dead `lane quick` clause is
  gone. Verify returns `stopped` with `next: "spec"` and its test-command
  fix no longer adds `--write --confirmed`. Implement only moves after a
  matched green run (quick lane). Review records `[]` per lens when there
  is nothing to review. Done reads `changed` null as "no stack.md".
- `/fspec:fix`: one ending (build's Finish skipped), the fix AC replaces the
  template AC of a new spec. `/fspec:secure`: scans the scope folder when
  no app is inside it, shows `checked` and the warnings, asks for a missing
  test command with the pick, batches upgrade questions, defines "no" for
  uncommitted changes. `/fspec:superpowers-check`: ends with the missing
  test (not proven) or `finishing-a-development-branch` (proven), never
  fspec's own spec review. `/fspec:help`: launcher paths.
- `fspec init` puts the adopt step first when `.specify/` exists;
  `fspec adopt` ends with the `validate --require-tests` next step.
- Evals: the agent runner implements `metrics_entries`, `similar_to_setup`
  and `grounded_ids`, and exports one `SUPPORTED_KINDS` list that the skill
  tests use (a test checks every scenario against it); the build evals
  check that review and verify ran, in order.
- Docs: UC3 shows the commands that work today (no `fspec verify` yet);
  the Spec Kit extension README says it needs the submodule.

### Added (Step 1.6, HOST-SUPERPOWERS)

- Superpowers companion inside the fspec plugin (no dependency on
  Superpowers): `plugin/hooks/hooks.json` with one `PostToolUse` hook for
  `Write|Edit` and the POSIX wrapper `plugin/hooks/superpowers-plan.sh`.
  When a plan is written to `docs/superpowers/plans/*.md`, the hook adopts
  it (same code as `fspec adopt`) and tells the agent the spec ID, each
  task's AC ID and that tests should name them. Every other write is
  silent; without `fspec init`, or when fspec fails, it says what to run in
  one line. It always exits 0 and never runs tests.
- `fspec superpowers hook` and `fspec superpowers newest [--json]`
  (`plugin/cli/src/fspec/superpowers.py`, schema
  `docs/schemas/superpowers-1.schema.json`).
- `/fspec:superpowers-check [plan path]` (preview; portable copy
  `fspec-superpowers-check`): adopts the plan (the newest when no path is
  given), runs `fspec validate --require-tests` and `fspec trace`, and
  reports each task without a test and "Plan proven" or "Plan not proven".
  It edits nothing.
- Eval scenarios `evals/host-superpowers/01-05` and the seed
  `superpowers-login-tests`.

### Added (Step 1.6, HOST-SPECKIT)

- Spec Kit extension `plugin/integrations/speckit/` (preview; ships on the
  `dist` branch): `extension.yml` (schema 1.0, id `fspec`, `effect:
  read-only`, Spec Kit `>=1.4.5`) with one command `speckit.fspec.verify`
  and a mandatory `after_implement` hook. The command runs, through
  `.fspec/bin/fspec`, `fspec adopt <feature> --json`, `fspec validate
  --require-tests <ID> --json` and `fspec trace <ID> --json`, and reports
  each untested acceptance scenario with its text ("Not proven") or that
  every scenario is traced to a test. When fspec is not set up it says so
  and names `tools/fspec/fspec init`. It never edits code, tests, specs or
  Spec Kit files. Install: `specify extension add --dev
  tools/fspec/plugin/integrations/speckit`.
- Eval scenarios `evals/host-speckit/01-07` (need the Spec Kit CLI
  `specify`); the seed `speckit-user-auth` gains `plan.md`, `tasks.md` and
  `src/auth.py`.

### Added (Step 1.6, ADOPT)

- `fspec adopt [paths...] [--dry-run]` (`plugin/cli/src/fspec/adopt.py`,
  schema `fspec.adopt/1`): every numbered Given/When/Then acceptance
  scenario of a Spec Kit feature spec (`specs/<name>/spec.md`) and every
  `### Task N:` of a Superpowers plan (`docs/superpowers/plans/*.md`) gets
  a stable AC ID (`SK003-USER-AUTH-AC01`, `SP-LOGIN-AC01`), recorded in
  `.fspec/adopted.json` (commit it). Re-runs keep IDs (fingerprint, anchor,
  position), mark removed items and deleted sources `gone` and never reuse
  their numbers, keep IDs edited by hand, and change no byte when nothing
  changed. One generated spec per adopted spec in `specs_dir` (owner = the
  tool, `generated: fspec adopt`; gone ACs under `## Retired ACs`; a
  deleted source gives `status: deprecated`), so `fspec validate
  --require-tests` and `fspec trace` check adopted ACs like any other.
  Source files are never written; paths outside the root, `.specify/`
  paths, unknown formats, a `specs_dir` that mixes with the tools' files,
  an invalid mapping, a hand-written or hand-edited target file are refused
  with nothing written. ID rule and warning codes: `docs/cli-json.md`.
- `fspec init` warns `speckit_found` naming `fspec adopt` when `.specify/`
  is a folder (P14-24; init-1 schema).
- Eval scenarios `evals/adopt/01-04` (no agent) and the seeds
  `evals/seeds/speckit-user-auth` and `superpowers-login-plan`.

### Added (Step 1.6, SKILL-SECURE)

- `/fspec:secure [path]` (`plugin/skills/secure/SKILL.md`) is final: no
  spec and no state; one `fspec:reviewer-security` per app folder in audit
  mode with `security.md`, the tool-call limit and the Grep glob rule, then
  a verify pass (D0034 item 2); advisories only from `fspec audit --json`
  (project-wide, shown as is, the CLI message when OSV cannot be reached,
  no report and no fix then); one numbered list (`F1..Fn` in report order),
  waiver reasons in the user's own words; fixes on `fspec/secure-<date>`
  (never committed or pushed) with a failing regression test first or an
  `Untested: <reason>` fix text; upgrades only to the CLI's `upgrade_to`
  after a per-package approval; full suite after; the report once at the
  end through `fspec audit --sarif ... --input -`; one next step. One
  secret section instead of two. Portable copy regenerated. No CLI change.
- Eval scenarios `evals/secure/01-09` (08 Python advisory and 09 path
  scope are new; DRAFT notes removed; one exact tool name per check) and
  the seeds `evals/seeds/sql-injection`, `vulnerable-deps` and
  `vulnerable-deps-py`.

### Added (Step 1.6, SKILL-FIX)

- `/fspec:fix` (`plugin/skills/fix/SKILL.md`) is final: the owner from
  `fspec map` only (several listed and asked, none gets a short name then
  `fspec new`, a `cancelled` owner never offered), reopen moves by state
  before the spec edit with a `fix:` note (`done -> draft`; approved to
  verifying `-> po_review` keeping `previous_ac_hashes`, P14-13;
  `blocked -> po_review` always with `--note`, P14-20), the lane check with
  `--estimated-files` and the four `[quick]` limits before approval, plan
  first in the full lane, the red run judged on the new test ("Bug not
  reproduced" asks and, with no steps, blocks the spec), the red command
  reused for green (P14-15), the hand-over to `/fspec:build`, and the finish
  block with `fspec next <ID>`. Portable copy regenerated. No CLI change.
- The done step writes `- Type: fix` also when the state history has a
  `fix:` note since the spec last left `done`, and names the fix ACs by ID.
- Eval scenarios `evals/fix/01-06` (06 in-progress reopen is new; 02 uses
  `answered_by`, P15-16; DRAFT notes removed) and the seeds
  `evals/seeds/pwreset-done` and `evals/seeds/two-owners`.

### Added (Step 1.6, SKILL-BUILD)

- `/fspec:build` (`plugin/skills/build/SKILL.md`) is final: start table for
  every CLI state (full-lane resume at the first `done: false` task of
  `design.tasks`; quick lane implement then inline review, also in
  `verifying`), steps loaded with the Skill tool (`fspec:plan` ... `fspec:done`)
  in the main session, one rule per step status (`ok`, `fixes`, `failed`,
  `blocked`, `stopped`, `refused`, `outgrown`, `handoff`), one progress line
  `<step> done: state <new state>, next: <next step>` from a fresh
  `fspec context`, `fspec metrics add --tokens --step` only when the host
  showed a number, `fspec handoff` after each step, the blocked flow with
  the user's answer as `--note` and the target from `fspec next`'s
  `cli_command` (P14-20), the quick-lane switch only after a yes, and the
  shared finish block. Portable copy regenerated. No CLI change.
- Eval scenarios `evals/build/01-11` (10 blocked from approved and 11
  subagents off are new; 06 uses `answered_by`, P15-16; DRAFT notes
  removed) and the seed `evals/seeds/todo-important-done`.
- Agent runner: `interrupt_after` (ends the agent program at the first
  matching main-session tool call, once per run) and `summary_max_words`
  on `subagent` checks (new `parse_results`).

### Added (Step 1.6, SKILL-DONE)

- The internal done step (`plugin/skills/done/SKILL.md`) is final: a
  preflight (`state get` must be `verifying`; `fspec next` `fix blockers`
  writes nothing and names the finding IDs and `/fspec:build`), spec
  `status: active`, `last_reviewed` and one `Done` History line, the change
  note from the template (AC table from `fspec trace`, waivers and forced
  moves as decisions), a re-run rule (one History line, one note), knowledge
  items approved one by one with scope `app` or `common` (common shown only,
  `file_over_budget` re-check, exact "no knowledge updates"), stack
  re-detect without `--write` and `--write --confirmed` only after a yes,
  `fspec metrics record`, `pr.md` with fixed sections, then the move to
  `done` through the guard, never `--force`, push, `gh` or commit.
  `knowledge-curator` gains `maxTurns: 60` and a suggested `scope` per
  update-mode item. Portable copy regenerated. No CLI change.
- Eval scenarios `evals/done/01-09` (07 open blockers, 08 subagents off,
  09 stack unchanged are new; DRAFT notes removed; all on `node-npm-next`
  with `{eval_tools}/seed-on-branch`).
- Agent runner: `{today}` in check paths and patterns is now filled, as
  `evals/README.md` documents.

### Added (Step 1.6, SKILL-VERIFY)

- The internal verify step (`plugin/skills/verify/SKILL.md`) is final: the
  test, lint and typecheck commands from `fspec context` each run once
  through `fspec testrun --phase verify --cmd` (a missing lint or typecheck
  is `skipped`; a missing test command stops at once and names the
  `--test-command` fix), then `fspec validate <id> --require-tests`
  (`forced_move` warnings shown, not a failure); spec sync on the whole
  branch diff after every check passed, one code-or-spec question per
  mismatch; the failure loop prints each failed run, moves to
  `implementing` with `verify failed: ...`, fixes through the implement
  step's Fix mode (no-behavior fixes: green run with the configured test,
  then the forced move with `verify fix <check>, no behavior change`), and
  stops after 3 failed rounds with keep fixing / change the AC / cancel.
  Portable copy regenerated. No CLI change.
- Eval scenarios `evals/verify/01-08` (06 missing test command, 07 spec
  sync "change the code", 08 an AC not implemented are new) and seeds
  `node-verify-scripts`, `todo-important-drift`, `-lint-error`,
  `-partial`.

### Added (Step 1.6, SKILL-REVIEW)

- `fspec findings scope <id> [--base REF] [--json]` (schema
  `fspec.findings-scope/1`): the review base (`--base`, the last review, the
  first red run, or the merge base with `main`/`master` on `fspec/<id-lower>`),
  the changed files without `.fspec/**` and `review.sarif`, changed secret
  files by path only, the diff file `.fspec/state/<id>.review.diff` (never
  holding a secret file), `spec_changed`, `reuse` (nothing changed since the
  last review and the same spec hash) and the open findings. Outside git:
  exit 1 "review needs a git repository".
- `fspec findings accept <id> <F>... --by NAME`: status `accepted` with
  `acceptance {by, at}` and a SARIF suppression; a blocker is refused (only
  `waive` with the user's reason clears one); accepted findings are never
  marked fixed or reopened. `fspec.findings/1` gains the status `accepted`,
  `acceptance` and top-level `accepted` (additive).
- `fspec findings add` stores `last_review {commit, spec_sha256, at}` in
  `review.sarif` (`runs[0].properties`); `waive` and `accept` keep it.
- The internal review step (`plugin/skills/review/SKILL.md`) and the
  `reviewer-spec-compliance` and `reviewer-security` agents are final
  (`maxTurns: 60`, verify mode returns `"verified": false`, inputs from
  `findings scope`, `stack-deps.md` for security). Eval scenarios
  `evals/review/01-10` (09 reuse and 10 quick lane are new), seeds
  `todo-important-code`, `-extra-code`, `-secret-code`, and the eval tools
  `evals/tools/seed-on-branch` and `reject-findings-add`.

### Added (Step 1.6, SKILL-IMPLEMENT)

- The internal implement step (`plugin/skills/implement/SKILL.md`, run by
  `/fspec:build`) and the `test-writer` and `implementer` agents are final:
  state routing and a missing test command written with `stack detect
  --test-command`; git checks (not a repository, uncommitted paths) that
  write nothing and ask; branch `fspec/<id-lower>`, never a commit on the
  base branch and never a push; one fresh agent per task from `fspec context
  --task`, with over-budget tasks split first and `fspec handoff` at the
  tool-call or turn limit; test files only for the test-writer (patterns
  equal to CLI-TRACE's defaults); red run judged for collection, import and
  syntax errors with at most 3 attempts and a "behavior may already exist"
  question; scope lock on Files to change with undo then ask; `blocked`
  recorded with `--question` and left with `--note` (P14-20); green with the
  red run's command (P14-15) and at most 3 failures; `Spec:`/`Task:`
  trailers; quick lane with `outgrown`; host-plan route; fix mode; inline
  fallback. Both agents have `maxTurns: 60` (P15-15). Eval scenarios
  `evals/implement/01-16` and seeds `node-test-script`,
  `todo-important-design`, `-tests`, `-collection-error`, `-already-works`,
  `-host-plan`, plus `src/todos/sample-todos.json` in `export-csv-design`.

### Added (Step 1.6, SKILL-PLAN)

- The internal plan step (`plugin/skills/plan/SKILL.md`, run by
  `/fspec:build`) and the read-only `architect` agent are final: state and
  lane routing from `fspec context`, host plan lookup (adopted source, Spec
  Kit, Superpowers) with one confirm question, `stack-deps.md` passed to the
  agent for the version check, new-dependency question at any autonomy
  level recorded with `fspec metrics add` and in New dependencies (nothing
  installed), plan guard with at most 3 tries and never `--force`, a
  coverage check for revisions, and a one-line report. The agent has
  `maxTurns: 60`. Eval scenarios `evals/plan/01-12` and seeds
  `export-csv-host-plan`, `export-csv-needs-lib`, `stack-unknown-version`,
  `export-csv-pattern`.

### Added (Step 1.6, CLI-AUDIT)

- `fspec audit [--json]` checks every resolved Python and Node dependency
  version against the OSV database (`api.osv.dev`, stdlib `urllib`, the
  only network call in fspec): advisory ID, aliases, severity (database
  rating or a CVSS 3.x score computed by the CLI), CWE, fixed versions and
  the lowest fix above the installed version; dependencies without a
  resolved version are listed as not checkable; no network gives exit 1
  with a clear message. `fspec audit --sarif PATH --input FILE` checks the
  security reviewer's code findings and the waivers and writes one SARIF
  2.1.0 report with the code findings and the advisories (CLI-FINDINGS
  checks and mapping). New schema `fspec.audit/1`.

### Changed (owner-accepted recommendations, 2026-12-01)

- State and approval: leaving `blocked` needs `--note` (exit 2 without);
  `blocked` may move to `po_review` (rework, clears the approval) and back to
  `approved` when the approval is not stale (unblock, not an approval); a
  stale approval allows `done -> draft` and `blocked -> draft` (blocked from
  draft); a move to `po_review` keeps the cleared approval's `ac_hashes` as
  `previous_ac_hashes`, and `fspec lane quick` compares with them; approvals
  record `git: {name, email}`; `fspec approve` renames `review-request.md` to
  `review-request.done.md`; `fspec validate` warns `forced_move` per forced
  move since the last approval. Schemas state-1, state-list-1, move-1,
  approve-1, context-1.
- Workflow: the done guard refuses open review blockers and `fspec next`
  reports them for `done` specs; the green run must use the red run's
  command or the app's `test`; `fspec new` takes the owner from
  `git config user.name`; `fspec lane --estimated-files N` and
  `exceeded_size` (lane-1 schema, never a refusal).
- Findings: secret values (private key blocks, AWS, GitHub, GitLab, Slack,
  Google, Stripe, OpenAI/Anthropic, npm keys, JWTs) are replaced by `***` in
  `summary` and `evidence` before writing.
- Validate/trace: `--require-tests --from-state implementing` (README CI step);
  a `tests` folder entry `dir/` traces as `dir/**` (shared with `fspec map`).
- `fspec next`: `.fspec/bin/fspec` in `reason`, `command` and `cli_command`
  when the launcher exists; `po_review` gives `/fspec:spec <ID>` with the
  approve command as `cli_command`; reworded developer-review reason.
  `status`/`validate` hints name the skill `fspec-spec` when only
  `.agents/skills/` has fspec skills.
- Init: `apps` mode finds modules under `src/<pkg>/`, in flat apps with
  `main.py`/`app.py` at the root, and under `pages/` / `src/pages/`;
  `--tools` is recorded in the config's `tools` line and re-checked by a
  later init; new warning `skills_conflict`; `antigravity`, `windsurf`,
  `cline`, `opencode` and `zed` in `--tools` (docs read 2026-12-01; aider
  relies on AGENTS.md); an AGENTS.md `<!-- fspec -->` marker counts as the
  section; an fspec-written absolute launcher is rewritten to the relative
  form once fspec is inside the project (warning `launcher_not_portable`
  removed); `knowledge_templates` in `fspec.init/1`.
- Stack: `stack detect --write` writes the dependency list to
  `stack-deps.md` (not loaded by `fspec context`); `stack detect --app X
  --test-command CMD [--replace]` sets a confirmed test command (stack-1
  schema `updated`, `test_command`).
- Skills: the `find-cli` block skips an unreplaced `${CLAUDE_PLUGIN_ROOT}`
  (13 skills); `/fspec:init` no longer asks the knowledge mode, handles
  `test_command_not_found`, sets the test command with the CLI and uses
  `knowledge_templates`; `/fspec:spec` shows the CLI's `exceeded_size` rows.
- Windows: `fspec.cmd` at the repo root (ships on `dist`) and a Windows CI
  job (non-blocking at first); README "use fspec with <tool>" table.
- Evals: minimal headless agent eval runner `evals/agent/runner.py`
  (QA-MASS-AC04); mass fixtures `python-src-layout`, `python-flat-fastapi`,
  `node-pages-router`; `evals/init/10-test-command-not-found`; `make dist`
  tests retagged to INSTALL-ANY-TOOL-AC04/AC05.

### Fixed

- Step 1.5 end-to-end fixes (2026-12-01): `/fspec:spec` and `/fspec:validate`
  end with `fspec next <ID> --json` once a spec is known, so another waiting
  spec cannot take the next step; New-spec step 8 skips the `po_review` move
  for a spec already there (a reopened spec now reaches review and approval
  instead of a refusal); reopening a blocked or cancelled spec shows
  `allowed_next` from `fspec context`.
- Step 1.5 review fixes (2026-12-01): `/fspec:spec` asks for the idea when
  called with no argument, reads `.fspec/config.toml` before drafting,
  sums up `untested_ac` warnings of a new draft in one line, shows a draft
  summary (path, ACs, defaults chosen, open questions) before the lane
  question, puts `Suggested:` on every review question, suggests the
  approver from `reviewers.spec`, takes `depends_on` paths from `fspec
  context`, reviews inline when no `fspec:product-owner` agent exists
  (portable copy), names `${CLAUDE_SKILL_DIR}` for the fallback, waits for
  the answer on an unknown ID, does not rerun the review for a spec waiting
  for a developer, validates a `draft` spec first on reopen, and never
  offers to run the developer's `fspec approve`. `/fspec:validate` passes
  only a spec ID to the shell (with an other-tools note), waits for the fix
  answer and never fixes `untested_ac`. The product-owner agent has
  `maxTurns: 60`. Eval scenarios: 01/05 count questions up to the
  `po_review` move and allow the review agent, 05 checks the move in the
  history, 03 checks the answered options turn (`answered_by`), 07/08 prove
  the lane calls, 09 matches the missing-Then message and the spec heading,
  spec-review 01 counts one `po_finding` per finding, and 04/06/07/08 stop
  at the final offer; `evals/README.md` documents `before`,
  `answered_by`, `equals_subagent_findings`, the final-offer rule and the
  real `export-csv-spec` seed.
- Final end-to-end fixes (2026-12-01): stale-approval hints in `validate`,
  `next`, `approve` and refused moves now fit the spec's state (a `done`
  or `blocked` spec gets the path that works, not the refused
  `state set <ID> po_review`); a `test`, `lint` or `typecheck` command set
  under `[[apps]]` wins in `init` output, its warnings, `stack detect` and
  `stack.md`; `init --tools` warns `tools_ignored` (new `fspec.init/1`
  code) when a `.gitignore` rule hides the placed skills, `.fspec` or
  `AGENTS.md`; a skill link that a no-symlink clone (Windows) wrote as a
  small file with the link text is replaced by a copy; init next steps name
  every app's `stack.md`, only the `fspec-*` skill paths in `git add`, and
  exclude an absolute launcher from `git add`; `runtime_missing` names only
  the app language's version file; `fspec context` warns `app_unknown`
  (new `fspec.context/1` code) for an `app:` no `[[apps]]` entry has;
  `state set --json` `allowed` lists the moves from the new state; `findings
  waive` drops the "added 0, fixed 0" text; the launcher's missing-CLI hint
  names `-c protocol.file.allow=always`; `/fspec:fix` checks the quick lane
  before approval; README: update steps for the submodule, Windows
  command, `/fspec:secure` and `fspec audit` marked not built yet.
- `fspec init` in a clone whose folder has another name now keeps the
  committed `[[apps]]` names instead of creating knowledge files for a
  new app named after the folder (CLI-INIT-AC03).
- Step 1.4 review fixes (2026-12-01): portable `fspec-*` skills ship the
  agent and template files they name in `references/` (they could not find
  them outside Claude Code); every skill tells its portable copy to write
  `/fspec:<name>` as the skill `fspec-<name>`; `fspec init --tools` no
  longer writes through a tool folder that is a symlink out of the project,
  treats dangling and cross-drive links as `conflict`, accepts spaces in
  the list, and warns `skills_duplicated` for claude with cursor or
  copilot; `make skills` and `make dist` refuse symlinks instead of
  following them or failing with a traceback; `make dist` names the source
  branch, reports the real source of an unchanged tip, lists uncommitted
  shipped files, and drops dead links and maintainer blocks from README
  files on dist; `bin/fspec` writes no `__pycache__`; `.fspec/bin/fspec`
  stops with the Python 3.11 message when `python3` is missing; plugin mode
  is detected with `CLAUDE_CODE_PLUGIN_CACHE_DIR`; init next steps use
  `.fspec/bin/fspec` and print the exact `git add` line; `fspec next` text
  shows the CLI command first; AGENTS.md template says what `fspec` means
  and where the skills are; README status and local-path submodule steps;
  `.env` files ignored outside `evals/`; plugin version tied to the CLI
  version by a test.

### Added
- SKILL-SPEC-REVIEW (Step 1.5, 2026-12-01): the review half of `/fspec:spec`
  and `/fspec:validate` are final (no DRAFT notes). The `fspec:product-owner`
  agent (read-only: `Read, Grep, Glob`) gets only the spec path, the
  knowledge paths from `fspec context` and the `depends_on` spec paths,
  checks testable, edge and failure cases, contradictions, scope and
  readability (D0024), and returns the D0027 envelope. The skill reads the
  lane from `fspec state get` (quick skips the agent), records each finding
  with `fspec metrics add --po-finding`, shows them in batches of 4, applies
  the accepted ones itself, validates, clears open questions, then asks
  once who approves (`fspec approve`, or `review-request.md` and
  `po_review`). Reopen moves the state before any edit (`done` to `draft`,
  late states to `po_review`), goes straight to the review for a spec
  already in `po_review`, and offers a new spec for an unknown ID.
  `/fspec:validate` handles `unknown_spec` in one line. New seeds
  `export-csv-weak`, `export-csv-spec`, `export-csv-design`, `broken-spec`;
  evals `evals/spec-review/01-13` final (11-13 new);
  `plugin/cli/tests/test_skill_spec_review.py`.
- SKILL-SPEC (Step 1.5, 2026-12-01): `/fspec:spec` new-spec route is final
  (no DRAFT note): route order ID, `brainstorm`, one-line brainstorm offer,
  new spec; knowledge read from the app's `product.md`, `stack.md`,
  `domain.md` (plus `conventions.md`, `architecture.md` and `apps`-mode
  modules when relevant); a contradiction is its own question naming the
  file; every question ends with `Suggested:`, up to 4 independent ones per
  message, dependent ones later, obvious defaults written into the draft
  instead of asked; no file before the last answer; questions recorded
  with `fspec metrics add --question` right after `fspec new`; validate
  loop with a 3-round stop; lane proposal names all four `[quick]` limits
  with values, `exceeded` shown on refusal and `full` set; `[size]` check is
  a warning with a split by hand; every run ends with one `fspec next`
  step. Evals `evals/spec/01-07` final, new `08-lane-refused`; new seed
  `evals/seeds/knowledge-todo/`; new `plugin/cli/tests/test_skill_spec.py`
  (31 tests).
- SKILL-HELP (Step 1.4, 2026-12-01): `/fspec:help` is final (no DRAFT
  note): one `fspec next --json` call; not set up gives two fixed sentences
  (proof layer) and `/fspec:init` only; line 1 is `Next: <reason>. Run:
  <command>`; CLI errors shown, never guessed; five use-case lines; `all`
  adds `init` and `validate` marked advanced (also outside Claude Code);
  portable rule for the `fspec-help` copy. Evals 01-03 tightened, new 04
  (returning user) and 05 (portable, dist submodule); seed
  `todo-important-spec`; `test_skill_help.py`.
- SKILL-INIT (Step 1.4, 2026-12-01): `/fspec:init` and the
  `knowledge-curator` agent are final (no DRAFT note): one knowledge-mode
  question with a suggestion from the config or `fspec init --dry-run
  --knowledge apps --json`, stack batch of at most 4 questions, a
  dependency-free test command added as `test = "..."` only after a yes,
  curator per file (module files in `apps` mode), template rule and
  unified diff on approval, one next step; curator searches are always
  glob-scoped. Evals 08 (subagents off) and 09 (apps mode), seeds
  `app-with-docs` and `secret-files`; `test_skill_init.py`.
- INSTALL-ANY-TOOL (Step 1.4, 2026-12-01): `fspec init --tools
  claude,codex,cursor,gemini,copilot` places the 13 skills as `fspec-<skill>`
  folders in `.claude/skills/` (claude) and `.agents/skills/` (the other
  four), as relative symlinks when fspec is inside the project, else copies;
  re-runs report `unchanged` or `conflict` and modify nothing; unknown names
  exit 2 and write nothing; `fspec.init/1` gains `tools` and the warning
  `launcher_not_portable`. New `fspec.tools`, generated
  `templates/skills/fspec-*/`, `make skills` (`scripts/dist.py skills
  [--check]`); `make dist` refuses stale portable skills. The root `fspec`
  launcher ignores `CDPATH` and follows a symlink to itself. Evals 05
  (clone `--recursive`, links resolve) and 06 (next to Spec Kit and
  Superpowers); evals 01-03 add the submodule with `-b dist`.
- PLUGIN-BASE (Step 1.4, 2026-12-01): `make dist` (`scripts/dist.py`) builds
  `build/dist/` and the slim `dist` branch from `HEAD` with git plumbing (a
  `Source-Commit:` trailer, compare-and-swap ref update, never pushes,
  refuses before the first commit and on a hand-made `dist` branch);
  `make plugin-check`; `plugin/cli/bin/fspec` is an sh / Python file and,
  like the root `fspec` launcher, exits 2 with "fspec needs Python 3.11 or
  newer (found none)" and the download link when `python3` is missing; the
  Python-too-old message also gives the link; `fspec init` prefers an fspec
  git submodule (`.gitmodules`) over a CLI outside the project, so the
  launcher is relative and works after `git clone --recursive`;
  `fspec status` lists the specs that wait for the user first, then the
  rest, each by ID; `/fspec:status` keeps that order and is no longer a draft.
- E2E fixes (2026-12-01): `placeholder_text` validate error for unfilled
  `fspec new` template text; `fspec next` field `cli_command` and action
  `re-approve`; init writes `.fspec/.gitignore` (`*.lock`), prints the
  detected facts and next steps, and warns `launcher_absolute`,
  `test_command_not_found`, `knowledge_mode_invalid`; context warns
  `knowledge_mode_invalid` and `file_over_budget` and prints warnings in
  text output; PEP 420 folders are Python modules; a route group `(x)` that
  clashes with `x` is `x-group`; module names stay stable on re-runs.
- E2E fixes, behaviour: `testrun` exit 126/127 is never a matched red run;
  `dirty` ignores `.fspec/`; a waived finding keeps its waiver when reported
  again with the same lens, slug and file; a second waiver is refused; the
  launcher works from any folder and exits 2 (with `fspec.error/1` under
  `--json`) when the CLI is missing; init no longer asks to add an AGENTS.md
  section that is already there; `.gitignore` anchors `/build/` and
  `/dist/` so `plugin/skills/build/` is kept.
- Repository setup: Python CLI skeleton (`fspec --version`, `--json` error
  format), tests, lint, type check, CI, templates, project brief, roadmap and
  decision records.
- Phase 1 Step 1.1 (CLI-CORE, CLI-PROJECT, CLI-VALIDATE, CLI-TRACE):
  - Shared CLI plumbing: command registry, global `--json` and `--root`
    flags on either side of the command, exit codes 0/1/2, and the
    `fspec.error/1` payload for every error (including `--json` with no
    command). A closed stdout pipe exits quietly.
  - Project root discovery from any subfolder via `.fspec/config.toml`, with
    a `fspec init` hint (exit 2) when no config is found.
  - One secret-file denylist and a shared file walker that lists only regular
    files: secret names, ignored folders, symlinks, FIFOs and devices are
    never opened. Reads are bounded in size.
  - `fspec validate [ids] [--require-tests]` (`fspec.validate/1`): front
    matter, spec ID and folder, required sections, AC headings and unique AC
    IDs, Given/When/Then lines (fenced code ignored), open questions, unreadable
    or over-1 MB specs, and a check registry for other modules.
  - `fspec trace [ids]` (`fspec.trace/1`): finds test files (default globs plus
    each spec's `tests`), records AC mentions in hyphen or underscore form with
    file and line, and adds the `unknown_ac`, `untested_ac` and
    `test_file_skipped` checks to `fspec validate`. Matching runs in linear
    time and test files over 1 MB are skipped with a warning.
  - JSON schemas for both payloads in `docs/schemas/` and `docs/cli-json.md`.
- Phase 1 Steps 1.2 and 1.3:
  - `fspec state get|set|list` (`fspec.state/1`, `fspec.state-list/1`,
    `fspec.move/1`): state file per spec, transition table with rework and
    quick-lane moves, blocked/cancelled/done rules, guards, forced moves with
    a note, a file lock and atomic writes (CLI-STATE).
  - `fspec findings add|waive` (`fspec.findings/1`): review findings stored
    as SARIF in `review.sarif`, fixed when no longer reported, and an
    `open_blockers` guard (CLI-FINDINGS).
  - `fspec approve` (`fspec.approve/1`): AC hashes, stale-approval check and
    guard, untested ACs as errors in `reviewing`, `verifying` and `done`
    (CLI-APPROVE). `fspec validate` reports such an issue once, as the error.
  - `fspec new`, `fspec lane`, `fspec testrun`, `fspec status` with the plan,
    red-before-green and done guards (CLI-WORKFLOW). `testrun` runs with an
    empty stdin, keeps only the output tail in memory, kills the whole
    process group at the timeout and refuses app paths outside the project.
  - `fspec metrics add|record` (`fspec.metrics/1`, CLI-METRICS).
  - `fspec context`, `fspec next` (works without a config; rule order in
    `docs/cli-json.md`) and `fspec handoff` (CLI-CONTEXT).
  - `fspec stack detect [--write]` (`fspec.stack/1`): Python and Node apps,
    runtimes, frameworks, dependencies resolved from lockfiles, and
    `stack.md` diffs; broken or too-deeply nested manifests are warnings
    (CLI-STACK).
  - `fspec init [--app NAME=PATH] [--dry-run]` (`fspec.init/1`): config,
    knowledge files, AGENTS.md section and a project launcher (CLI-INIT).
  - The shared file walker uses `git ls-files` in a git repository and
    skips hidden folders otherwise (CLI-PROJECT-AC04).
  - Fixture matrix `python3 evals/mass/runner.py` (`fspec.mass-run/1`,
    QA-MASS-AC01).
- `fspec map <files...>` (`fspec.map/1`): maps changed files to the specs
  whose `code` or `tests` globs match them (trace's glob matcher; folder
  entries ending in `/` match every file below), lists those specs' ACs and
  the unmapped files. Read-only: the given files are never opened, and a
  path outside the project root (or the root itself) gives exit 1 with
  `fspec.error/1` (CLI-MAP).

### Changed

- Owner-accepted recommendations, spec text (2026-12-01; no code yet): ACs
  of ADOPT, HOST-SPECKIT and HOST-SUPERPOWERS approved; approved ACs changed
  in CLI-APPROVE (new AC05), CLI-STATE, CLI-WORKFLOW (new AC07), CLI-FINDINGS,
  CLI-CONTEXT, CLI-TRACE, CLI-INIT, CLI-STACK (new AC07), INSTALL-ANY-TOOL
  (new AC04, AC05), PLUGIN-BASE, SKILL-INIT and SKILL-SPEC-REVIEW;
  amendments to D0028 and D0036; brief section 5 and ROADMAP updated.
- Applied the cleanup proposal
  (`docs/proposals/2026-12-01-cleanup-after-proof-layer.md`, 41 of 47
  items): brief v0.3, roadmap, amendments to D0021, D0025 and D0027, shared
  blocks in all skills and agents, new PLUGIN-BASE-AC06, eval fixture names,
  `make` `BIN` variable.
- `fspec init` writes a `[size]` section (`max_acs`, `max_estimated_files`,
  `max_apps`) for the "too large" warning instead of `[split]` and
  `[parallel]`; spec splitting and parallel worktrees are dropped (D0031).
- Templates moved from `templates/` to `plugin/templates/` so an installed
  plugin can reach them (D0028, D0029); `design.md` is a thin plan that can
  point to the host tool's plan; `AGENTS.md` rule 1 asks for a change
  proposal instead of editing approved ACs (D0034).
- CI runs `make lint typecheck coverage` instead of repeating the recipes.
- Common knowledge ships inside fspec (D0035): `fspec init` copies any
  missing starter file from `plugin/templates/knowledge/common/` into
  `.fspec/knowledge/common/` and never overwrites one; the `common_missing`
  warning, the `fspec-knowledge-common` submodule and CI's submodule fetch
  are gone (CLI-INIT-AC04 changed by the product owner).
- Knowledge mode, common or app-based (D0036): `[knowledge] mode` in the
  config and `fspec init --knowledge common|apps`. In `apps` mode init reads
  each app's folders by the framework's standard layout (Django `apps.py`
  folders, Python packages of the main package, Next.js/Node route or
  feature folders) and writes one create-only module file per module with
  `paths` and `source`; `fspec context` adds the module files whose `paths`
  overlap the spec's `code` or `tests`. `fspec.init/1` gains
  `knowledge_mode` and `modules`; `fspec.context/1` gains `warnings`
  (CLI-INIT-AC03, CLI-INIT-AC06, CLI-CONTEXT-AC01 and SKILL-INIT-AC01
  changed by the product owner).

### Security
- Spec IDs read from front matter must match the spec ID format before they
  name a state, metrics or handoff file, so an ID such as `../../x` cannot
  write outside `.fspec/`.
- A commit read from a state file is used by `fspec handoff` only when it is
  a full object name, so it can never become a git option.
- `design.md`, `review.sarif`, manifests and lockfiles are read without
  following symlinks, without blocking on FIFOs and with a size limit.
- State, findings, metrics and handoff files are written with the normal
  file mode (umask), not 0600.
