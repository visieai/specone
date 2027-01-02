# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/). What the public contract covers,
and what is stable: [docs/contract.md](docs/contract.md).
The detailed log of how 0.1.0 was built is in
[docs/history/changelog-before-0.1.0.md](docs/history/changelog-before-0.1.0.md).

## [Unreleased]

## [0.37.0] - 2027-01-02

### Fixed

- `specone upgrade` also updates a specone that `pip` installed in a virtual
  environment. Before, the update notice named the command, but it stopped
  with "how specone was installed is not known" (UPGRADE-CMD).
- The review Action knows the prices of Claude Opus 5.6, Claude Sonnet 5.6 and
  GPT-6.3 Astra, so `budget-usd` also limits these models (COST-NOISE).
- A number of more than 4,300 digits in a JSON file gives a clean error
  instead of "internal error" (CLI-HARDENING).
- The guard no longer takes the star in Python code (`def f(*args, **k):` in a
  `python3` heredoc) or in arithmetic (`$((a *x))`) for a wildcard that names a
  secret file (GUARD-PROSE).
- `specone next` reads each spec once, not three times, and starts faster.

### Evals

Built dist from 7384c627f973, 1 run per scenario, a failed scenario run once more, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls | Failed checks |
|---|---|---|---|---|---|
| init/01-confirm-stack | pass | 3 | pass | 3 | - |
| spec/05-valid-draft | pass | 3 | pass | 3 | - |
| spec-review/01-po-review | pass | 4 | pass | 3 | - |
| fix/01-new-owning-spec | pass | 2 | pass | 2 | - |
| secure/01-no-spec-needed | pass | 2 | pass | 2 | - |
| build/13-go-quick-lane | skipped | 0 | skipped | 0 | - |

## [0.36.0] - 2027-01-02

### Added

- The security skill shows npm's own message before it asks to install a
  version that npm marks as deprecated, and leaves that choice to you (npm and
  pnpm; DEPRECATED-UPGRADE).

### Changed

- The security skill reads its fix instructions from a separate file, and
  only when you pick something to fix. A scan that fixes nothing loads less
  text (SECURITY-SKILL-SPLIT).
- JSON answers use fewer tokens: no indentation (each main field and list item
  still has its own line), and in `context`, `handoff` and the `state` commands
  only the last run shows its log, and only when it did not pass. The other
  runs have an empty `output_tail`; `state.json` keeps every log. No field is
  removed (LEAN-OUTPUT).
- `/specone:status` lists the specs that are open or wait for you and counts
  the finished ones. New: `specone status --open`; plain `specone status`
  still lists every spec (LEAN-OUTPUT).

### Fixed

- `specone status` and `specone next` no longer show a build, or a stalled one,
  for a finished spec (CLAIM-DONE).
- On Linux, a test run that times out no longer leaves processes in their own
  session running when `ps` is missing, fails or hangs (TIMEOUT-SWEEP).

### Evals

Built dist from e463be204f45, 1 run per scenario, a failed scenario run once more, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls | Failed checks |
|---|---|---|---|---|---|
| init/01-confirm-stack | pass | 3 | pass | 3 | - |
| spec/05-valid-draft | pass | 3 | pass | 3 | - |
| spec-review/01-po-review | pass | 3 | pass | 3 | - |
| fix/01-new-owning-spec | pass | 2 | pass | 2 | - |
| secure/01-no-spec-needed | pass | 2 | pass | 2 | - |
| build/13-go-quick-lane | skipped | 0 | skipped | 0 | - |

## [0.35.0] - 2026-12-30

### Fixed

- The `git add` line at the end of setup names every setup file that is not
  committed yet, also when an earlier `specone init` wrote it: the two GitHub
  workflows, `.gitattributes`, the skills, and the Codex guard and roles. It
  leaves out files git ignores, a team's own files and copies someone edited
  (FIX-BATCH-SEVEN).
- The team submodule guide also commits the Codex guard and the seven Codex
  roles (FIX-BATCH-SEVEN).
- The review step always checks that code and spec agree, also when it reuses
  an earlier review or has nothing to review (FIX-BATCH-SEVEN).
- The owner's live Codex check fails a run that asks a needless "go on?"
  question or has no spec sync of the verified code (FIX-BATCH-SEVEN).

### Evals

Built dist from 5263ae252b3b, 1 run per scenario, a failed scenario run once more, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls | Failed checks |
|---|---|---|---|---|---|
| init/01-confirm-stack | pass | 3 | pass | 4 | - |
| spec/05-valid-draft | pass | 3 | pass | 3 | - |
| spec-review/01-po-review | pass | 3 | pass | 4 | - |
| fix/01-new-owning-spec | pass | 2 | pass | 2 | - |
| secure/01-no-spec-needed | pass | 2 | pass | 2 | - |
| build/13-go-quick-lane | skipped | 0 | skipped | 0 | - |

## [0.34.0] - 2026-12-29

### Added

- `specone upgrade` updates specone the way it was installed: the Claude
  Code plugin, uv, pipx or a git submodule. It prints the commands, runs
  them and shows what is left to do; `--dry-run` only prints them. When it
  is not sure, it changes nothing and shows the commands to run by hand.
  Agents cannot run it (UPGRADE-CMD).
- Owner steps work in Codex and other tools with a shell mode: copied
  `specone-*` skills show each owner command as `! <command>`, with a hint
  to copy only the line that starts with `!` (no space before it) or drop
  the `!` in a terminal. Every reply that waits for you ends with one
  `Next:` line holding exactly what to type (OWNER-INPUT, BANG-SPACE).
- `specone init --tools codex|copilot|gemini` adds a guard hook, so an
  agent in Codex, Copilot CLI or Gemini CLI that runs an owner-only
  command is refused in that tool's own way (OWNER-INPUT).
- The guard hook also checks Codex `apply_patch` and the Gemini CLI file
  tools: writes to proof files and reads of secret files are refused (best
  effort). `docs/install.md` and `docs/security.md` list, per tool, what is
  checked and what is not (HOST-FILE-TOOLS).
- When the Codex, Copilot CLI or Gemini CLI guard hook cannot run, it warns
  and lets the call go on. The Claude Code plugin hook still blocks the
  call. `specone init` updates an older specone hook in those tools' files
  in place and warns `guard_hook_local` when the launcher is not in git
  (HOST-FILE-TOOLS).
- `specone init --tools codex` writes seven Codex custom agent roles
  (`.codex/agents/specone-<role>.toml`); the Codex skills hand each step to
  its role when delegation is allowed, else run it inline. A repeat run
  keeps your edits and also works in a linked worktree (CODEX-AGENTS).
- `docs/security.md` has a "Known gaps" section, a ready Claude Code
  sandbox snippet for the built-in secret list, a release-check recipe and
  a note on skill scanners (SECURITY-CLAIMS).
- The guard now also checks its own files (best effort): it refuses an
  agent's writes to the project launcher and the Copilot CLI hook file,
  changes to the specone hook in the Codex and Gemini CLI hook files, and a
  proof-file rollback with `git checkout <rev>`, `git restore --source` or
  a readable patch; owner steps run the project launcher only when it
  matches the one specone writes (GUARD-SELF).
- In a project with the launcher or a specone hook file, the guard refuses a
  copy, move or link into a folder that holds one when it cannot tell which
  names it makes there, such as `cp dir/* .` or `cp "$F" .`. Plain copies
  (`cp a.json .`, `mv src/a.py .`) work as before; `docs/security.md` lists
  the refused forms (GUARD-SELF).
- An `[[apps]]` row in `.specone/config.toml` can set `timeout_s` for its
  test runs; `--timeout` still wins (LOOP-SPEED).

- The security benchmark measures false alarms better: 9 harmless decoys per
  sample app instead of 5, and a small clean app where every code finding
  counts as a false alarm. `docs/security.md` shows the results and lists the
  weaknesses that got into our sample apps by accident (BENCH-DECOYS).

### Changed

- When the update check has failed on 3 or more days, `specone next` says so
  once a week, names the cause and links the fix. A failed check is tried
  again after 4 hours. The update notice names `specone upgrade`
  (UPDATE-NOTICE).
- A task re-review after a fix reads only the fix commits and that task's
  open findings (`findings scope --task N --fixes`, which falls back to the
  whole task); one fresh implementer can write a small fix's failing test,
  then the fix, checked by the new `specone findings fixcheck`; the route
  size test counts the secret-file list at a fixed size (REVIEW-COST).
- The question rules ship once per skill tree instead of in every skill,
  which keeps the plugin under its size budget (QUESTIONS-ONCE).
- Security step 5 shows one recommended plan for all eligible items and
  asks one yes-or-change question; a partial answer changes only the items
  it names (OWNER-INPUT).
- README and `SECURITY.md` name the tool that enforces each control
  instead of making absolute claims. The `AGENTS.md` that init writes adds
  two rules: never read secret files, never edit the launcher, hook files
  or proof files (SECURITY-CLAIMS). Its rule 7 now says agents never run
  `specone approve` or the waive commands, even after a yes in chat
  (OWNER-INPUT).
- When spec sync asks and you answer "change the spec", `specone amend
  <ID> --source <ID>` works from `blocked` and from `verifying`, and the
  spec goes back to `verifying` without a rebuild and without `--force`
  (SYNC-AMEND).
- A spec's uncommitted record files (`review.sarif`, `pr.md`, change
  notes) no longer mark other specs in the same worktree as dirty, and
  `specone map --fill` never adds files from the specs folder (SHARED-TREE).
- The README is trimmed to at most 1,200 words; details move to the docs site. The site opens on what
  specone is, how to install it and the first command, with a short
  "Get started" menu, previous and next links, callout boxes and a tools
  table that fits a phone (DOCS-SITE-TIDY).
- The docs site has one page for each task: build a feature, fix a bug, use
  specone in an existing project, review pull requests and project
  knowledge. The Guide menu, the home page and a short README table lead to
  them; the guide is now "How it works" in the menu (DOCS-SITE-TIDY,
  DOCS-PLAIN).
- A faster agent loop: lint and typecheck run before the green run, the
  knowledge pattern budget is checked when knowledge is written, a review
  fix that adds behavior asks once, and a fix that changes no behavior runs
  only the spec's own tests (LOOP-SPEED).
- When `.specone/bin/specone` differs from the launcher specone writes,
  owner steps warn and run in the plugin CLI instead; `specone init`
  rewrites a launcher an older specone wrote and otherwise keeps it with
  the new warning `launcher_kept` (GUARD-SELF).
- Release eval tooling: the simulated user now answers a reply that ends
  with a `` Next: `<text>` `` answer line, and reads a `Recommended:` line
  after one blank line as part of its lettered question. The new
  `runner.py --replay <transcript>` scores a saved transcript against a
  scenario offline, as a free check before a paid `make release-eval`
  (EVAL-REPLAY).
- The secret-file list in specone's agents and skills now comes from one
  file, `scripts/blocks/secret-files.md`: `make skills` writes it into every
  copy, and `make check` and `make dist` fail on a copy that differs. The
  text the agents read does not change (SECRET-RULE-ONE).
- `specone init` now rewrites a Codex role file that is exactly what an
  older specone release wrote, so an upgrade keeps the roles current
  without a warning; an edited role file is still kept, with the warning
  (CODEX-ROLE-UPGRADE).
- Maintainers: `make setup`, `make test` and `make check` stop with one
  message when the repository path has a space; the Node test seeds name
  their test files with two double-quoted globs instead of a folder (D0062);
  the release workflow publishes only after `os-tests (macos-latest)` passed
  on `main` for the tagged commit (DEV-PORTABLE).
- The release workflow also stops when `main` itself never pointed to the
  tagged commit, such as the head commit of a merged pull request
  (DEV-PORTABLE).
- `make` stops with one message in a repository path that has a character
  the shell can read as code, also for `make lint`, `format`, `typecheck`,
  `coverage` and `release-check` (DEV-PORTABLE).
- `make release-check` has a `findings` part: it fails while a spec of the
  release has an open review finding, nits included (RELEASE-CHECK).
- `make test-spec` also finds the eval tools' tests (`evals/*/tests`),
  `make check` runs the agent and A/B eval tests as a fifth job, `evals`,
  and the spec skill asks drafts of a guard or parser to name their
  fail-closed rules in the ACs (TEST-SPEC-EVALS).
- An install downloads about 500 KB less: the `dist` branch ships the Python
  files without comments and docstrings. The build proves that each file is
  still the same program with the same line numbers. `make dist-test`, also a
  part of `make release-check`, runs the CLI tests on the shipped files
  (DIST-SIZE).

### Fixed

- Copilot CLI loads the `specone-spec` and `specone-fix` skills again: their
  descriptions are now quoted, because a strict YAML parser rejected them and
  the skills were missing (PLUGIN-BASE).
- A review diff lists both paths of a moved file and shows the lines
  dropped on the way, whatever the `diff.renames` setting (CLI-FINDINGS).
- `specone init` no longer breaks a valid `.specone/config.toml` that it
  cannot edit safely, such as a `tools` list over several lines: it leaves
  the file as it is and prints the lines to set (CLI-INIT).
- A `git status` rename no longer hides the next changed file from the
  dirty check (SHARED-TREE).
- A `\|` in a search pattern is no longer read as a Windows path and
  refused (GUARD-SHELL).
- A failed `specone new` no longer leaves an empty spec folder that blocks
  the ID; two `specone audit waive` runs at once keep both waivers; file
  writes no longer set the process umask to 0 (FIX-BATCH-SIX).
- The review Action maps a very large pull request in batches, so its job no
  longer fails on the system's command-line limit (PARTIAL-RUNS).
- Open minor review findings closed: a lone PowerShell `=#` no longer hides code, init skips file links, the review summary notes text cut at an open key line, and docs, skill and knowledge slips (MINOR-CLEANUP).
- `specone pr` refuses a `pr.md` that is a link, too large or not UTF-8,
  and masks secret values in the pull request title and body (FLOW-SHIP).
  The commands it prints to run by hand use the masked text too.
- The review Action gives each model reply 120 seconds in total, headers
  included: a reply that trickles in is retried like a timeout (PARTIAL-RUNS).
- The review Action no longer changes the Python of your job: later steps
  keep the version they had, and a `PYTHONPATH` of the job no longer reaches
  the Action (ACTION-IO).
- The review Action works with OpenAI's reasoning models: it sends the output
  cap to `api.openai.com` as `max_completion_tokens`. Other OpenAI-compatible
  endpoints still get `max_tokens` (COST-NOISE).
- A bare URL, `#12` or `GH-12` in the review Action's model text is no longer
  a link, so it leaves no backlink in another issue (REVIEW-PUBLISH).
- `specone audit` also reads a quoted `"uses":`, `"run":` or `"ref":` key in
  a workflow (SECURITY-CHECKS).
- The small-fix check of `specone findings fixcheck` accepts the test run
  that `specone testrun` makes for the spec itself, and no longer counts the
  spec's own `review.sarif`. When a review reports a waived finding again
  with a higher severity, it opens a new finding (AUDIT-FIXES).

### Security

- More secret values are masked with `***` in `state.json`,
  `review.sarif` and the text the review Action sends: quoted JSON and YAML
  keys, XML elements, `Authorization` headers, passwords in URLs, private
  keys with no end line and secret-named environment variables. A test run
  masks its whole output before it keeps the tail (SECRET-MASK). `Bearer`
  tokens are masked outside an `Authorization` header too
  (SECRETS-HARDEN-TWO).
- The secret-file check catches the Windows forms that open a secret file:
  an NTFS stream (`.env::$DATA`) and trailing dots or spaces (`server.pem.`)
  (SECRETS-HARDEN-TWO).
- When specone reads a repository with git, it starts no file monitor,
  filter, hook or signature program that the repository's own git config
  names. Your own filters and the standard Git LFS commands still run, but
  Git LFS gets no `lfs.extension.` program of the repository
  (SECRETS-HARDEN-TWO).
- The Windows launcher starts Python by its full path from `PATH`, and no
  longer looks for `py` or `python` in the current folder first (CLI-INIT).
  An existing project keeps its `.specone/bin/specone.cmd`: delete it and run
  `specone init` to get the new one.
- The built-in secret list grows from 45 to 55 patterns, including
  `*.env`, `.dev.vars`, `local.settings.json`, Google application default
  credentials and `.codex/auth.json`; allow a harmless file with `!<path>`
  in `[secrets] files` (SECRET-MASK).
- `specone init` refuses a `.specone` folder that is a link, and skips any
  planned file that leads out of the project; Codex roles and hooks are not
  written through a linked `.codex` folder (SECRET-MASK, CODEX-AGENTS).
- The security and fix skills install Python packages from wheels only
  where pip and uv allow it, and the check and audit workflows init writes
  install a hash-pinned build backend first (SECURITY-CLAIMS).
- The guard reads commands hidden in `bash -c` strings, `eval` with
  literal words, strings piped into `sh`, PowerShell `Invoke-Expression`
  and .NET file writes, and refuses pull request approvals sent with raw
  HTTP; the owner's approve and waive words end at a marker pasted text is
  unlikely to hold (GUARD-SHELL).
- The guard allows a code search such as `grep -rn 'process.env\.' src`,
  refuses a proof-file rollback written with git pathspec magic (`:/`) or
  case-blind matching, checks an approval body that curl or wget reads
  from a file inside the project, and treats `service-account*.json` and
  `*-service-account*.json` as secret files (GUARD-GAPS-THREE).
- The guard reads PowerShell `=#` and any `#` not after a word break as
  code, so a human-only command after `+#` is refused; it refuses a
  proof-file rollback when `PATHSPECS` appears before it or in it, also
  split or escaped; Codex and Copilot get the `!` hint only for one
  simple command, and a successful approve or waive ends with
  `Next: tell your agent "continue <IDs>"` (GUARD-HINT).
- The guard no longer refuses a Bash call because a search pattern, a `jq`
  or `yq` filter, a test selector or a commit or pull request text names a
  secret-like word, when it can read the whole call for sure; heredoc notes
  may go to absolute and quoted paths; `touch` on a proof file or a guard
  file is refused. `docs/security.md` lists what stays refused and what to
  write instead (GUARD-PROSE).
- More secret values in code are masked, in the CLI and in the review
  Action: names with a type (also `str|None`), Go `:=` and `const` with a
  type, `os.environ["API_KEY"] = ...`, `os.getenv` and `os.environ.get`
  defaults, `=>` and escaped JSON. A file next to the project launcher,
  such as `re.py`, can no longer stop it or the guard hook that runs it
  (AUDIT-FIXES).
- The guard refuses a proof-file rollback with every source flag git takes
  (`git restore -Ws <rev>`, `--sour=<rev>`), reads `chmod` and `patch`
  behind `sudo`, `env`, `time`, `command` and `nohup`, and refuses a very
  long run of folder changes or file names as too complex instead of running
  past the hook's time limit. Behind a wrapper only the program it runs
  counts (`time grep -rn rm .` is allowed), and a `cd` in a group, a pipe or
  one that can fail no longer hides a write (GUARD-SELF, GUARD-SHELL).
- The guard also reads commands behind `stdbuf`, `ionice` and `busybox`, the
  files that `curl`, `wget`, `sort`, `tar`, `unzip`, `mkdir`, `mktemp`,
  `patch` and `find` write, rollbacks with a path list, and patches applied
  from another folder; an unreadable path word no longer skips the secret
  check. A quoted heredoc joined to its redirect (`cat <<'EOF'>notes.md`) is
  read as notes. `docs/security.md` lists the gaps that stay (GUARD-CLOSE).
- The guard hook refuses more forms of the commands only a person runs, when
  the CLI is a variable behind a wrapper: `stdbuf -oL "$P" --json approve`,
  `sudo -u "$U" -E "$P" approve` or `sudo -E specone $"approve"`. Calls such
  as `sudo -E git --root "$D" approve` are no longer refused by mistake
  (GUARD-GAPS-TWO).
- The guard hook looks up each path once per call, which is much faster on
  Windows, and refuses a call it cannot check in 6 seconds. Before, a very
  long command could run past the hook's 10 second limit and go through
  (GUARD-CLOSE).

### Evals

Built dist from e87aea094ab4, 1 run per scenario, a failed scenario run once more, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls | Failed checks |
|---|---|---|---|---|---|
| init/01-confirm-stack | pass | 4 | pass | 3 | - |
| spec/05-valid-draft | pass | 3 | pass | 3 | - |
| spec-review/01-po-review | pass | 4 | pass | 4 | - |
| fix/01-new-owning-spec | pass | 2 | pass | 2 | - |
| secure/01-no-spec-needed | pass | 2 | pass | 3 | - |
| build/13-go-quick-lane | skipped | 0 | skipped | 0 | - |

## [0.33.0] - 2026-12-26

### Added

- One plugin source for every install: `visieai/specone#dist`. New
  `## Upgrade`, `## Remove` and "Share the plugin with a team" sections in
  `docs/install.md`, and `make install-check` (maintainer: runs every
  documented install, upgrade, team, source-switch and remove path with an
  empty temporary `HOME`) (INSTALL-DIST).
- Docs site pages: Quick start (its output copied from a recorded CLI run),
  Concepts, Commands, FAQ and Comparison; Use cases are in one shape
  (DOCS-SITE-MORE).
- Architecture docs checked by tests: the CLI import rule, providers,
  module map, refusal codes and the secret-list count; diagrams of the
  module layers and the state machine (drawn from `state.allowed_moves`)
  and a review Action flow; mermaid is vendored and pinned for the docs
  site, with no third-party request (ARCH-DOCS).
- `make release-check` has a `dist-size` part: it fails when the `dist` tree
  is over 185 files or 2,250 KB and prints the size change since the last
  `dist-v` tag (DIST-SIZE).
- `LICENSE` ships in both install units (`plugin/` and `plugin/cli/`); README
  links on `dist` point at GitHub instead of being stripped (DIST-COMPLETE).
- The guard also checks the Monitor and PowerShell tools: PowerShell writes
  to a proof file or `.specone/config.toml` are refused like the Bash ones
  (SECURITY-HARDEN).
- The secret list grows from 34 to 45 patterns: `id_ecdsa*`, `id_dsa*`,
  `*.ppk`, `*.p8`, `_netrc`, `.envrc`, `.vault-token`, the GitHub CLI token
  file, and the `.gnupg/` and `.azure/` folders (SECURITY-HARDEN).
- Each release uploads `specone-dist-<tag>.tar.gz` with a build-provenance
  attestation; check it with `gh attestation verify` (SECURITY-HARDEN).
- `make security-bench SET=more`: a second seeded app with decoys for the
  new security checks (SECURITY-HARDEN).
- `make release-eval` runs three scenarios at once, keeps the transcript of
  each failed run in `build/release-eval`, prints its run time, and the
  `### Evals` table has a `Failed checks` column (RELEASE-EVAL-DEBUG).
- A failed release-eval scenario runs once more; a pass on the second run
  reads `flaky` and never fails `make release-check` (EVAL-FLAKY).
- `make check` prints failing job logs last with one `FAILED: <jobs>` line;
  `make setup` installs a pre-commit hook that runs ruff on the staged
  Python files; `make lint` warns about copied helpers
  (`scripts/dup_check.py`, never a gate) (AGENT-LOOP).
- `specone metrics summary` lists `flaky_runs`: commands that failed and
  then passed at the same commit (AGENT-LOOP).
- `specone validate` warns `spec_test_same_as_app` when a spec's `test`
  equals the app's `test` and the app sets `check`; `specone context` shows
  `spec_test_in_check` (AGENT-LOOP).
- The prompt suggestion in Claude Code is the `Next:` command: the plugin's
  mod offers it (Claude Code 2.1.287 or later), `specone next --json` has
  `owner_command` (`! <launcher> ...` with copied Claude Code skills), and
  docs/troubleshooting.md says why a suggestion can be missing
  (NEXT-SUGGEST).
- `specone next` warns when a project's specone skill copies are older than
  the CLI, and names the `specone init` command that updates them
  (`skills_outdated` in `--json`) (SKILLS-STALE).
- `specone validate` warns `knowledge_source_moved` when a cited line no
  longer shows its symbol, and `patterns_over_budget` when an app's pattern
  files pass `[knowledge] patterns_token_budget` (default 8,000 tokens); it
  also checks pattern headings. The done step updates or drops knowledge
  entries that cite a file the spec changed (KNOWLEDGE-FRESH).
- A doc check in `make check` fails on filler phrases, British spellings and
  em dashes, and CONTRIBUTING has a short writing guide (DOCS-PLAIN).
- The security reviewer checks five more classes: login and session
  handling, untrusted text in an AI prompt, weak random tokens, security
  logging and race conditions. Bench set 2 has one seeded case for each,
  and `docs/security.md` says what specone checks and what it does not
  (SECURITY-COVERAGE).
- `specone audit` makes four checks with no AI: secret files git tracks or
  does not ignore (by name only), secret values in text files (value
  hidden), risky GitHub workflow steps, and manifests of ecosystems it
  does not check. Results are in a new `checks` list, and the owner can
  waive one by its check ID. A `MAL-` (malicious package) advisory is
  `critical` (SECURITY-CHECKS).

### Changed

- **Behavior change for pinned installs:** the Claude Code plugin now
  installs from one source, `visieai/specone#dist`. An install pinned to
  `#dist-v<version>` stays on that release and gets no updates. Move once:
  `claude plugin marketplace remove specone`, then install again from
  `#dist` with the line in [Upgrade](docs/install.md#upgrade). After that,
  upgrade with `claude plugin marketplace update specone` and
  `claude plugin update specone@specone` (`--scope project` for a project
  install), then restart. The CLI's update notice gives the same steps
  (INSTALL-DIST).
- The merge queue runs the macOS check on Linux with its steps skipped; real
  macOS tests run on every push to `main` and on the manual `ci` run
  (CI-QUEUE-LINUX).
- The review Action smoke job (`review-smoke`) runs on Linux only; its macOS
  job never got a runner, and the review code's macOS tests still run in
  `os-tests` on `main` (REVIEW-SMOKE-MAC).
- Both Windows test shards run on every pull request (CI-WINDOWS-PR).
- CI `check` runs 8 test workers, and `make coverage` runs both test suites
  in one queue (CHECK-SPEED-BACK).
- The team submodule in `docs/install.md` is a shallow clone of `dist`
  (`shallow = true`); `plugin/README.md` no longer ships on `dist`
  (DIST-SIZE).
- Teammates fetch only the `dist` branch: two documented lines
  (`git clone --depth 1 -b dist ... tools/specone`, then
  `git submodule update --init --depth 1`) download about 708 KB instead of
  about 7.5 MB, and a later update stays on `dist` (SUBMODULE-SLIM).
- The README's AI tools section is a short paragraph and a link;
  `docs/install.md` holds the one Supported AI tools table. Seven paid eval
  scenarios now end where the agent shows the owner's command
  (REMOVE-UNUSED).
- `docs/security.md` and `SECURITY.md` say what the guard and the sandbox
  do not stop, and that the reviewer of the pull request is the real
  control. Dependabot also watches the review Action's Python tools. The
  security check leads with the top fix, and the security reviewer checks CI
  workflows, containers and tokens (SECURITY-HARDEN).
- `specone testrun --phase verify --skip-proven` takes a per-worktree lock:
  a second caller waits and reuses the first passing run. Verify runs only
  `check` when it covers the spec's test; `verify_rounds` counts every failed
  verify (AGENT-LOOP).
- `make setup` copies the pre-commit hook into the git hooks folder instead
  of pointing `core.hooksPath` at the tracked `scripts/hooks/` folder, so a
  pulled change to the hook runs only after `make setup` again
  (AGENT-LOOP-AC04).
- When one spec changes how another spec's approved AC works, skills add an
  `Amended by` History line instead of rewriting the AC (AGENT-LOOP).
- `specone map --fill` adds only the files the spec's own commits changed
  (commits with the `(<id>)` scope), never files that came in through a
  merge, and it fills from a checked-out build branch that has the spec's
  commits (CLI-MAP-AC06, CLI-MAP-AC07, MAP-FILL-BRANCH).
- `specone init` re-runs are short (`kept <n> files and <m> skills
  unchanged`), and the commit step appears only when there is something to
  commit (E2E-FIXES).
- `specone next` names a step every user can run, also for adopted specs
  and for skills copied into another tool's folder; refusals and the audit
  `next:` line point to the right step (E2E-FIXES).
- `specone testrun --phase red` or `green` outside `implementing`, and
  `specone new --app` with an unknown app, are refused before anything runs
  or is written (E2E-FIXES).
- `specone help <command>` prints the same text as `specone <command>
  --help`; the `specone status` table drops the `SPEC STATUS` column
  (`--json` keeps `status`) (E2E-FIXES).
- README and user docs are rewritten in plain US English, each repeated fact
  has one home, and no prose sentence runs over 40 words (DOCS-PLAIN).
- The per-spec knowledge pattern files of this repository are merged into
  one `patterns.md` per app (KNOWLEDGE-FRESH).

- Using specone from any AI tool is now a tested spec (INSTALL-ANY-TOOL,
  no behavior change): pull specone into the repo, run
  `specone init --tools <list>` to place the skills where each tool reads
  them, and run it again safely; the slim `dist` branch, the portable
  launcher and the portable skills' own `specone-<name>` commands are
  covered by tests.

- A spec's last review still counts when its `code` or `tests` list only
  grew, as `specone map --fill` does at done; the CLI checks the files under
  the new entries against git itself, so a changed file still asks for a new
  review (REVIEW-SKIP-AC04; the carry-forward rule of code review tools).

### Removed

- `workflow.green_since_implementing` (unused) and the six never-run
  `evals/install-any-tool/` scenarios (REMOVE-UNUSED).

### Fixed

- The guard no longer refuses a harmless heredoc whose prose holds a
  secret-file word (E2E-FIXES-AC01).
- `specone testrun --timeout` counts real elapsed time, including time the
  computer was asleep, and stops the whole process tree of the run, so no
  process from a timed-out run is left alive (CLI-WORKFLOW-AC10).
- A clean test run removes the leftover temporary checkouts of runs that
  were killed (CLEAN-RUN-AC04).
- The init evals answer only the knowledge approval question, so
  `init/01-confirm-stack` no longer fails its `questions` check on a report
  of written files (SKILL-INIT-AC06, the P1 fix).
- A line break in a failed check's label is written as a space in the
  `Failed checks` column, so it never breaks the table row
  (RELEASE-EVAL-DEBUG-AC02).
- `evals/fix/03-ac-and-approval` checks every AC it covers: no test or code
  change and no red run before the owner approves (REMOVE-UNUSED-AC06).
- A test that ran `make test-spec` under the parent's `SPEC` and `MAKEFLAGS`
  started the whole spec set again, nested without end; it now clears them
  (CHECK-SPEED-BACK).
- The linear-time trace test counts line events instead of timing them, so
  machine load cannot fail it (AGENT-LOOP).
- The guard refuses the specone CLI kept in a shell variable: a call that
  sets a variable to the CLI and runs it (`P=.../specone; "$P" map`) is
  told to write the path in full, and `"$P" approve`, `findings waive`,
  `audit waive`, `owner`, `state merge` or `--force` is refused even when
  the variable was set elsewhere (GUARD-GAPS-TWO-AC05, found by the release
  eval).
- Security bench set 2 had two decoys with real flaws and missed two
  workflow findings `specone audit` made; the decoys are fixed and the
  scorer reads the audit's workflow rule IDs, so the bench now scores 16 of
  16 with no decoy flagged (SECURITY-COVERAGE-AC02).
- The DOCS-PLAIN-AC05 test checks that spec's own reviews only once it is
  done, so an open DOCS-PLAIN finding no longer fails every other spec's
  check (DOCS-PLAIN-AC05).
- The done step's own edits (the History line, the change note, `pr.md`,
  metrics and the `code` entries `specone map --fill` adds) no longer make
  the passing verify run stale, so done no longer runs the full check a
  second time; any other change still needs a new run (DONE-LEAN-AC03).
- Three test modules (install check, run lock, clean run) now pass on
  Windows: a fake home also sets `USERPROFILE`, a multi-line test program
  runs from a file, and a kept checkout lock is released before cleanup
  (WINDOWS-TESTS, AC01).
- The Go fixture's red-run test puts its sample spec in `implementing`
  first, as `specone testrun --phase red` now requires (GO-FIXTURE-AC03).

### Evals

Built dist from aaacef8cb9c5, 1 run per scenario, a failed scenario run once more, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls | Failed checks |
|---|---|---|---|---|---|
| init/01-confirm-stack | pass | 3 | FAIL | 6 | - |
| spec/05-valid-draft | pass | 3 | pass | 3 | - |
| spec-review/01-po-review | pass | 4 | pass | 3 | - |
| fix/01-new-owning-spec | pass | 2 | pass | 2 | - |
| secure/01-no-spec-needed | pass | 3 | pass | 4 | - |
| build/13-go-quick-lane | skipped | 0 | skipped | 0 | - |

## [0.32.0] - 2026-12-24

### Added

- Docs site at https://visieai.github.io/specone/, built from `docs/` with
  MkDocs Material and deployed from `main`; pull requests run a strict
  build (DOCS-SITE).
- `make tool-live` also runs GitHub Copilot CLI, and keeps each tool's
  output in `build/tool-live/<tool>.log` (TOOL-LIVE-MORE).
- The `ci` workflow can be started by hand to run the macOS and Windows
  tests on a branch before the merge queue (GUARD-WINDOWS, CI-SPEED,
  CI-FAST).
- A plain `specone init` finds the agents a project already uses (`.codex/`,
  `.cursor/`, `.gemini/`, `.github/copilot-instructions.md`, `.windsurf/`,
  `.clinerules` or `.cline/`, `opencode.json` or `.opencode/`), sets up
  their skills and prints `detected: ...`; `--tools` or a recorded tool list
  turns detection off. An existing `AGENTS.md` gets the specone section
  appended between `<!-- specone -->` lines; your own lines stay as they
  are (INIT-AGENTS).
- README: a quick start per agent, one end-to-end example from idea to pull
  request, and an agent compatibility table.
- `specone init --replace-skills`: a skill copy you edited is moved to
  `.specone/backup/` and the release's skill is placed; init names the
  backup. `backup/` is in `.specone/.gitignore` (INIT-CONFLICT-HELP).
- `specone init` removes an untouched `specone-*` skill that the release no
  longer ships; an edited one is kept and reported (SKILL-CLEANUP).
- `[audit] private_packages`: package names that are never sent to OSV.
  GOPRIVATE (from `go env`) is read too, and an app with a private registry
  setting never sends packages whose lockfile does not record their source
  (AUDIT-PRIVATE).
- `specone audit` checks the Go standard library against the toolchain or
  `go` version (AUDIT-GO-STDLIB).
- An advisory with no fixed version offers three choices: replace, mitigate
  or waive with a reason (AUDIT-NO-FIX).
- `[secrets] files`: add your own secret files and folders; `!<path>`
  allows one exact file. Agents' tool calls, specone's own reads, review
  diffs and `init` deny rules all use it (SECRET-LIST).
- Advisory waivers are kept in `.specone/audit-waivers.toml` for 30 days,
  so `/specone:security` stops asking about a waived advisory until the
  waiver expires (WAIVER-STORE). Only the owner stores one, with
  `specone audit waive <ID> --reason <text>` or `/specone:waive <advisory ID>
  <reason>`; the report run keeps a typed waiver in that report only, and
  the guard refuses an agent's `audit waive` (WAIVER-HUMAN).
- `[[apps]] clean_run = true`: verify runs, and green runs with
  `--skip-proven`, run in a clean temporary checkout of HEAD, so another
  agent's uncommitted edits never take part (CLEAN-RUN).
- `specone init` in a git project sets up a merge driver for `state.json`
  (a `.gitattributes` line and the local git config): runs added on both
  sides are joined and a change made on one side is kept; real
  disagreements stay a conflict; the plugin hook stops an agent from
  running the driver itself (STATE-MERGE).
- `specone amend <ID> --source <SPEC>`: an AC amended to match behavior
  another spec built reuses that spec's proof and goes straight to
  `verifying` after approval (AMEND-PROOF).
- `specone testrun --phase green --skip-proven`: a clean passing full run of
  another spec at the same commit is reused as this spec's green run
  (GREEN-ONCE).
- `specone approve --baseline`: the owner records AC hashes for an old
  `legacy` spec without moving it, so the stability guards and
  `specone amend` work for it (LEGACY-BASELINE).
- `specone metrics summary --since <ref>`: medians and totals for the specs
  finished since a tag, for batch targets; `map --fill` notes when it
  refuses an old branch (METRICS-SINCE).
- `[audit] go_version`: the Go version the stdlib check uses instead of the
  one in `go.mod` (GO-VERSION-OVERRIDE).
- `specone audit` reads `npm-shrinkwrap.json`, `bun.lock` and `pylock.toml`
  (MORE-LOCKFILES).
- `specone context` and `specone trace` list `amended_by` for each AC, read
  from History lines; `specone validate` warns about an amend line it cannot
  tie to an AC (AMENDED-BY).
- `[[apps]] test_spec`: the command red and green runs use to run one
  spec's tests (RUN-SCOPE, see Changed).
- `SPECONE_TEST_JOBS` sets the number of test workers for `make test` and
  `make check`; a busy machine gets fewer by default, CI keeps one per CPU
  (TEST-WORKERS).
- `make release-eval` runs six agent scenarios on the built dist once per
  release, a Go quick-lane build among them, and blocks a scenario that
  passed before and fails now (RELEASE-EVAL, GO-FIXTURE). The fixture
  matrix gains two Go projects (GO-FIXTURE).
- `make release-check` runs every release check in one command
  (RELEASE-CHECK); CI tests the built `dist` copy before publishing
  (DIST-SMOKE) and upgrades a project from the previous release
  (UPGRADE-TEST).

### Changed

- One owner command closes review findings: `/specone:waive <ID>
  <finding>... <false-positive|accepted-risk|wont-fix> <reason>` (several
  findings, one reason type); `/specone:help` lists commands only
  (WAIVE-ONE).
- **Behavior change:** the secret list grows from 12 to 34 patterns, among
  them `pip.conf`, `*.tfvars`, `*.tfstate`, `.yarnrc`, `.pgpass`,
  `.kube/config` and the `.ssh/`, `.aws/` and `secrets/` folders. Agents
  can no longer read these files; add `!<path>` to `[secrets] files` for a
  harmless tracked file. `.env.example`, `.env.sample` and `.env.template`
  are now allowed (SECRET-LIST, SECRET-LIST-MORE).
- **Behavior change:** red and green runs run only the test files that cite
  the spec's ACs (`test_spec`); the full suite runs once in verify
  (RUN-SCOPE).
- **Behavior change:** free text (`--summary`, `--question`, `--note` and
  the like) over 10,000 characters, a title over 200, non-UTF-8 input or a
  control character is refused with a usage error (exit 2) and nothing is
  written; the run history in `state.json` stays bounded (STATE-SIZE).
- **Behavior change:** new approvals hash each whole AC clause, wrapped lines
  included; older approvals keep the old check until the spec is approved
  again (AC-HASH-FULL).
- **Behavior change:** a spec ID used by two folders is refused by every
  per-spec command; a spec with a UTF-8 BOM is read; one unreadable spec no
  longer stops `status` and `next`, which name it in `warnings`; usage
  messages name the real cause (INPUT-ROBUST).
- `specone audit`: an npm alias is checked under its real name, included
  requirements files and URL lines are read or named, `--sarif` refuses a
  folder before any network call and overwrites only a report specone wrote,
  a missing `[[apps]]` folder warns, and Go upgrades keep their `v`
  (AUDIT-INPUTS).
- The guard also refuses `python -m specone.__main__ approve`, a
  differently cased `state.json` and proof-file writes with `dd`,
  `truncate`, `ln -sf`, `rsync` or `git mv`; `guard --json` prints one JSON
  document (GUARD-GAPS-TWO).
- `docs/security.md`, the security skill and `specone audit --sarif` state one
  mapping between critical/high/medium/low and blocker/major/minor/nit
  (SEVERITY-ONE).
- Questions use the tool's picker, or lettered text with `Recommended:`;
  `yes`, `y`, `ok` or `recommended` accepts every recommendation
  (CLEAR-QUESTIONS).
- The security report uses critical, high, medium and low, and says what
  each item means for you (SECURITY-CLARITY, README-SECURITY).
- Node fixes install with `--ignore-scripts`; unsupported or missing
  lockfiles get a warning (AUDIT-SAFE-INSTALL).
- A passing check run proves every spec it covers at that commit, so verify
  runs it once per round (VERIFY-ONCE). A review, the verify run and the
  spec sync stay current while only other specs' files change
  (REVIEW-REUSE, DONE-SHARED-FILES, EARLY-SYNC).
- After `/specone:approve`, the `Next:` line names the spec just acted on
  (OWNER-NEXT).
- Reviews: the review diff holds only the spec's own files and counts the
  rest in `left_out` (REVIEW-SCOPE); the review lists other specs whose
  files the change touches, and an AC that no longer matches is recorded as
  a non-blocking `drift_ac` finding for the owner to amend or revert
  (DRIFT-CHECK); a re-review is skipped when none of the spec's files
  changed (REVIEW-SKIP); a finding fixed before it was recorded closes after
  a full two-lens review (FIX-FIRST); the task fix loop stops after 3
  rounds, and a fourth move from `reviewing` back to `implementing` is
  refused with `review_round_limit` (REVIEW-LOOP).
- `pr.md` takes its review counts from the recorded metrics
  (PR-TEXT-FROM-METRICS).
- `specone map --fill` refuses a branch that is behind the main branch
  (MAP-FILL-BRANCH); `specone trace` stays fast on long files (TRACE-TIMING).
- `make check` can run twice at once (PARALLEL-CHECK); CI lists the 10
  slowest tests (SLOW-TESTS).
- Docs: specone pushes only after your yes and never merges or deploys
  (D0058); the owner commands are recorded in D0059.
- Every specone command, the guard hook included, keeps its compiled
  Python code in the user cache folder (an absolute path outside the
  project and the plugin), so a call no longer compiles specone again;
  startup is about 2x faster (`--version` 235 to 133 ms) (FINISH-TOUCHES).
- The launchers look for Python 3.11+ as `python3.x`, `python3`, `python`
  and `py -3`; with none they run a `specone` on PATH (a uv or pipx
  install), else exit 2 with an install message on stderr, so the guard
  hook blocks (PLUGIN-BASE).
- `specone next` reads every spec's runs once per process until a state
  file changes: `next` on this repo takes 4.4 s, was 10.4 s (VERIFY-ONCE).
- `SPECONE_TEST_JOBS` default: a busy machine still starts at least half
  the CPUs as test workers (TEST-WORKERS).
- The plugin ships only the two templates a skill reads; the CLI's copies
  of `AGENTS.md`, the common knowledge files and the spec template are the
  one source, and the decision template moved to `docs/decisions/TEMPLATE.md`
  (D0060, FINISH-TOUCHES).
- `specone --help` lists `next` under "used by the skills"; people use
  `status` (FINISH-TOUCHES).
- A `--skip-proven` run that cannot reuse another spec's run because of
  uncommitted feature files says so, and the JSON names every refusal in
  `reuse_refused` (FINISH-TOUCHES).

### Removed

- `/specone:accept`, `specone findings accept` and `specone owner accept`
  (added in 0.31.0) are removed without a deprecation release (an
  owner-approved pre-1.0 exception, see `docs/contract.md`). They exit 2,
  change nothing and name the waive form: `specone findings waive <ID>
  <finding>... --type accepted-risk --reason <text>` (or `/specone:waive <ID>
  <finding>... accepted-risk <reason>`). Findings accepted with them still
  load, as `accepted-risk` waivers (WAIVE-ONE).

### Fixed

- On Windows, the secret guard reads drive paths (`C:\...`) and backslash
  paths like POSIX ones: `!` allow entries work, glob deletes of
  `.specone` and writes through links to proof files are refused
  (GUARD-WINDOWS).
- Free-text questions also end with a recommended answer
  (CLEAR-QUESTIONS); the security audit's last message always has the
  found/fixed/waived counts and one `Next:` line (SKILL-SECURE).
- A failed write or flush leaves an existing `AGENTS.md` unchanged
  (INIT-AGENTS); a change only to `plugin/cli/tests/` no longer makes the
  release eval table stale (RELEASE-EVAL).
- `make tool-live` no longer fails a tool for a secret-file name in prose
  it writes through a heredoc (only a path counts; the eval runner shares
  the rule), and skips a tool whose account hit its quota as
  `skipped (quota exceeded)` (TOOL-LIVE).
- `--json` outputs match their schemas with every field set; `superpowers
  hook` exits 0 with an invalid config and `findings add` writes nothing
  when it fails (JSON-CONTRACT).
- A `make` "no rule to make target" error is a run that could not run,
  never red or green (CLI-WORKFLOW); the review Action anchors a
  `[secrets] files` entry with one leading slash as the CLI does
  (REVIEW-HARDEN); the fix skill resumes with the bug and its AC source
  (FLOW-SHIP).
- The release smoke's Windows launcher form is stated once, with
  `sys.executable` (DIST-SMOKE review F3, FINISH-TOUCHES).
- Review Action: AC hashes use the CLI's version 2 rule (whole clause,
  wrapped lines included) and fork approvals are compared by
  `hash_version`. A drift finding you waived before may be posted once
  more; waive it again (FINDINGS-STORE).
- Review Action: a renamed file's old path is checked against head-only
  `[secrets] files` entries, and a binary file is decided by git's rule on
  the whole file, so a mid-file change sends no hunk (SECRET-LIST).
- `specone audit`: `-i` with an attached URL counts as a private index;
  `--sarif .` is a folder and exits 2; a `pylock.toml` entry with a local
  sdist or wheel path is not a registry entry; the Go stdlib fix text names
  the Go version to install (AUDIT-PRIVATE, AUDIT-INPUTS, MORE-LOCKFILES,
  AUDIT-GO-STDLIB, GO-VERSION-OVERRIDE).
- A clean run with a linked `.venv` or `node_modules` records the work
  tree's dirty state, as an editable install can load uncommitted code
  (CLEAN-RUN); the bytecode cache stays on when it is on another Windows
  drive than the project (FINISH-TOUCHES); `--skip-proven` green with a narrowed `--cmd`
  records scope `spec` (RUN-SCOPE); a marker line with no newline does not
  end a drift hunk (DRIFT-CHECK); `help` names `specone`, never the
  `specone next` command (HUMAN-NEXT-STEP).

### Internal

- CI: a pull request runs lint, types and the Linux tests; macOS, Windows
  (2 shards), the fixture matrix, the tool check and the benchmark run only
  in the merge queue, and a new push cancels the older pull request run
  (CI-SPEED, CI-DOCS-FAST).
- `make tool-live` runs one live scenario in Gemini CLI, OpenCode, Codex
  and Antigravity CLI and writes the results to `docs/install.md`
  (TOOL-LIVE, TOOL-LIVE-AGY); `make security-bench` scores the security
  audit on a seeded benchmark app (SECURITY-BENCH). Both are paid owner
  runs.
- CI and the release workflow fetch only the previous release tag for the
  upgrade tests (CI-FETCH-TAGS); `init --replace-skills` backups use less
  code with the same paths and output (BACKUP-LIGHT). Approved specs
  amended for the above: AUDIT-MAJOR, AUDIT-TRANSITIVE, CLI-APPROVE,
  CLI-PROJECT, HUMAN-ONLY, SCHEDULED-AUDIT, SECRET-GUARD, SECURITY-NEXT,
  SPEC-AMEND.

### Evals

Built dist from a464279217b7, 1 run per scenario, model main.

| Scenario | Result | Agent calls | Previous result | Previous calls |
|---|---|---|---|---|
| init/01-confirm-stack | FAIL | 6 | - | - |
| spec/05-valid-draft | pass | 3 | - | - |
| spec-review/01-po-review | pass | 3 | - | - |
| fix/01-new-owning-spec | pass | 2 | - | - |
| secure/01-no-spec-needed | pass | 4 | - | - |
| build/13-go-quick-lane | skipped | 0 | - | - |

## [0.31.0] - 2026-12-22

### Added

- `specone approve A B C` (and `/specone:approve A B C`) approves several
  specs in one command, each on its own; `--json` prints `results`, one
  result per ID (CLI-APPROVE-AC06, OWNER-COMMANDS-AC01).
- `specone amend <ID> --note -`, used by the skills: after an approved AC
  changes, it writes the History line and sends the spec back for approval
  in one step (SPEC-AMEND-AC01).
- `/specone:approve`, `/specone:waive` and `/specone:accept`: the owner's
  steps are slash commands that only a person can start (the model cannot
  run them). They run the new `specone owner approve|waive|accept`, which
  reads the owner's words on stdin. `specone next --json` has
  `owner_command`, the slash command for an owner step (OWNER-COMMANDS).
- `specone next` tells you when a newer specone release is out: one line
  with the new version and the update command for your install, and the
  `update` field in `--json`. It asks GitHub at most once a day, sends no
  project data and shows nothing when offline. Turn it off with
  `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false`; it is off in CI
  (UPDATE-NOTICE).
- A weekly dependency check in GitHub Actions: `specone init
  --audit-schedule` writes `.github/workflows/specone-audit.yml`, which runs
  `specone audit` every Monday and keeps one open issue that lists the
  advisories (closed when there are none). `--no-audit-schedule` saves a no
  as `[audit] schedule = false`. `specone audit --issue` prints the issue
  text as Markdown (SCHEDULED-AUDIT).
- Security results end with how to fix them: `/specone:security` lists each
  open item, most severe first, with its `/specone:fix` command and ends with
  the most severe one as `Next:`; `specone audit` ends with a `next:` line
  (`next` in `--json`) and `--issue` adds a "How to fix" section
  (SECURITY-NEXT).

- `specone pr <ID>` pushes the spec's branch and opens its pull request
  with `pr.md` as the description, after your yes; the done step offers it
  (FLOW-SHIP).
- An optional pull request check: `specone init --pr-check` writes
  `.github/workflows/specone-check.yml`, which runs `specone validate` on
  every pull request (FLOW-SHIP-AC03).

### Changed

- `specone next` prints the reason and one command line: `you run:` for your
  own step (approve), else `run: /specone:spec <ID>`. The internal `cli:`
  line and the note on other tools are gone; `--json` is unchanged
  (SIMPLE-NEXT-AC01).
- Skills ask you to run at most one command per reply and end with one
  `Next:` line holding it, so Claude Code can fill your prompt
  (SIMPLE-NEXT-AC02).
- Skills write the full CLI path only in commands the agent runs itself; the
  command shown to you is the `cli_command` from `specone next`
  (HUMAN-NEXT-STEP-AC04).
- CI: in the merge queue the `os-tests (macos-latest)` check runs on Linux,
  so a queued pull request never waits for a macOS runner (CI-QUEUE-MACOS).
- `/specone:security` fixes each picked code finding that a test can show
  through the fix flow (its own AC, your approval, red, fix, green, review,
  verify); only untestable fixes and dependency upgrades stay on the
  `fix/secure-<date>` branch. The report names the AC behind each fix
  (SECURE-VIA-SPEC).
- Every command shown to you has one form per tool: `/specone:<name>` in
  Claude Code, `$specone-<name>` in Codex, the skill `specone-<name>` in
  other tools, `specone ...` in a terminal. Help ends with one `Next:` line;
  `specone --help` groups commands into "you use", "you decide" and "used
  by the skills"; the done step makes one `specone context` call where it
  made four (COMMAND-CONSISTENCY).
- CI runs each check once: lint and spec validation run only on Python
  3.11, `mass` skips docs-only changes, and the clone tests build their
  fixture once (CI-DEDUP).
- CI: the Windows test job runs all modules in one queue, biggest first,
  with 8 workers (CI-WINDOWS-FAST).
- Shorter flow: a refused approve shows its reason cleanly, init prints the
  `git add` line for its files, you approve once, verify skips the spec sync
  and test runs that are already proven, and done commits before it moves
  the spec (FLOW-TRIM).
- The build goes on by itself after your approval, and fixed findings no
  longer show as errors in SARIF (FLOW-SHIP).
- The first `/specone:spec` or `/specone:fix` sets up without CI questions;
  run `/specone:init` to add the weekly check or the pull request check
  (SCHEDULED-AUDIT-AC04, FLOW-SHIP-AC03).
- The root app is named after the project folder, not a root
  `package.json` name such as `my-app` (CLI-INIT-AC01).
- Agents never copy real personal data into specs, knowledge, test
  fixtures, change notes, pull request text or findings, and the security
  reviewer checks for personal data in logs and responses. The docs list
  all four network uses, including `specone pr`.
- Skills and agents: consistency and safety fixes.

### Fixed

- `specone init` no longer treats a package folder inside a Python app (such
  as a Django app folder next to the root `requirements.txt`) as an app of
  its own (CLI-INIT-AC08).
- The review Action leaves out files with secret names and masks secret
  values in everything it sends to the model provider, as the CLI does
  (REVIEW-HARDEN-AC08).

## [0.30.0] - 2026-12-21

### Added

- Each release also tags the slim `dist` commit `dist-vX.Y.Z`; the docs pin
  plugin installs to `#dist-vX.Y.Z`, so a pinned install holds only the
  launcher, the plugin and the CLI (no tests, docs or dev files; about
  1.4 MB instead of 4.6 MB). The tag is annotated, pushed with `dist` in one
  atomic push, and never moved.
- `specone context <ID> --brief --json` (`specone.context-brief/1`): state,
  lane, question, verify rounds, next step and plan totals; with `--task`
  also the task and its token estimate.
- `specone validate` warns `multi_app_tests` for an in-progress spec that
  names two or more apps without its own `test` command.
- `specone next <ID>` for a cancelled spec says to start a new spec, with a
  command and a `cli_command`.
- The review Action retries GitHub server errors, dropped connections and
  timeouts (3 times, after 2, 4 and 8 seconds); a call that still fails ends
  with the new `github_error` partial and fails the job unless
  `fail-on: never`.

- `specone audit` never sends a package from a private registry or index to
  OSV: a `package-lock.json`, yarn v1 `yarn.lock`, `uv.lock`, Poetry or
  `Pipfile.lock` entry resolved from a host other than the public
  registries, and a Go module matching `GOPRIVATE`, is listed in
  `not_checkable` by name only (`private registry`). `[audit]
  public_registries` names company proxy hosts to treat as public.

### Changed

- `specone findings waive` and `findings accept` take the approver from
  `git config user.name` when `--by` is left out, as `specone approve` does;
  the commands the CLI and skills show have no `--by` and no full CLI path.
- Smaller agent context: role bundles drop fields the role does not use,
  task bundles list only the fixtures the task names, and the review's
  second pass runs only for blocker and major findings.
- The review Action's prompt keeps one cached prefix for every AC and pass
  (`specone-review-prompt/4`); its findings store keeps the state of at most
  100 pull requests (a pruned pull request is reviewed in full again); tree
  blobs are read in batches of at most 64 MB.
- The help skill's description names no other tool.
- The review Action's CI smoke job checks the Action's outputs; a test
  checks every relative link in the repo's Markdown.
- Docs: both network uses (`specone audit` to OSV, `approve --pr` to GitHub)
  are named in SECURITY.md, docs/security.md and docs/install.md; new
  "Everyday situations" in docs/troubleshooting.md; the guide explains
  `.specone/state/` and lists every state; the README has a "Why
  spec-driven" section.

### Fixed

- The human-only and `--force` guard reads words as bash makes them: brace
  lists (`{--force,}`, `{a..a}pprove`, nested) and `$'...'` escapes are
  expanded, and `specone.cmd`, `.exe`, `.bat`, `.py` and any letter case
  count as the CLI. A specone command too complex to read (more than 256
  words from brace lists, or an escape it cannot place) is refused; an
  error while reading one refuses it too.
- The init `[models]` comment and the guide say `light` runs the spec
  review and the knowledge step; review/ARCHITECTURE.md matches the
  v0.30.0 review Action; two skill sentences match the CLI (a cancelled
  spec's next step, the second pass only for blockers and majors).
- The `--force` guard refuses `specone <command> ... --force` behind any
  prefix (`eval`, `stdbuf`, `uv run` ...) and any number of global flags,
  reads python's joined flags before `-m` (`-Imspecone`, `-R`) and `$'...'`
  words; `git -C ../specone push --force` is allowed.
- A build claim moves with `specone branch` and ends at `done` or
  `cancelled` from any folder, so a finished spec no longer shows as
  stalled; `specone branch` switches a spec branch mid-build instead of
  resetting it.
- Test runs: "no tests ran" outputs of unittest, jest and vitest are
  collection errors; a "command not found" phrase counts only with a
  non-zero exit and no runner summary line; summary lines with Windows line
  ends are read.
- `metrics add` refuses huge `--tokens`/`--agents` values and masks secrets
  in its text; `map --fill` turns a one-value `code:` or `tests:` into a
  list; `approve --pr` works below the git root.
- `specone audit`: hash-pinned requirements files are read; a locked
  dependency that is not a registry entry (a git, path, file or URL entry)
  is never sent to OSV; a cut-off OSV reply says the service cannot be
  reached.
- `init`: non-BMP folder names are written as valid TOML and run through
  the launcher; app names and paths with `\`, `:` or a drive letter are
  refused; `.specone/.gitignore` ignores `reports/`.
- The review Action's install step runs `python -P -m pip`, so a `pip`
  module in the pull request is never imported; a GraphQL "forbidden" reply
  takes the read-only path like a REST 403.

## [0.29.0] - 2026-12-20

### Fixed

- `specone findings add` keeps an older finding open (`baseline unknown`)
  when its code cannot be checked: a path outside the project, a failed or
  timed-out git lookup, or a path that is a folder, a non-regular file,
  unreadable, a symlink loop or holds a NUL byte. A repository with no
  commit, no git program, or nothing at the path still closes it.
- The AC hash reads code fences the way the spec parser does, and the
  heading pattern no longer slows down on long lines.
- Secret-copy detection hashes rename candidates one by one when the batch
  fails, so a copied secret is still kept out of the review diff.
- A NUL byte in a git argument (such as the approval time) no longer ends in
  an internal error.
- Stack drift ignores dependencies named `package-manager` or `python`.
- `specone context --role plan|test|implement` keeps only the app's own
  `modules/` notes; review and the plain output are unchanged.
- On Windows the launcher never starts a `specone.bat` or `specone.cmd`; it
  uses `specone.exe`, then `python -m specone`.

## [0.28.0] - 2026-12-20

### Added

- `specone audit` marks each advisory and package row with `upgrade_major`:
  `true` when the fix needs a new major version (the first number changes,
  or `0.x` to `0.y`), `null` when there is no fixed version. The text output
  adds `(major)`. `/specone:security` asks about a major upgrade on its own,
  with no suggested answer and a note to check the release notes first.
- New [docs/security.md](docs/security.md): what the audit checks, what
  `upgrade_major` means, and a hardened GitHub Actions recipe that runs the
  audit on every pull request and uploads the SARIF report.
- `specone audit` also checks transitive packages: with an npm v2/v3
  `package-lock.json`, a `pnpm-lock.yaml` (v6 or later), a `yarn.lock` (v1
  or berry), a `uv.lock`, a `poetry.lock` or a `pdm.lock`, every locked
  registry package the app's direct dependencies pull in is sent to OSV.
  Advisories and package rows get `transitive` and `via` (the direct
  dependencies that pull it in); the text output adds `(via ...)`. A
  `Pipfile.lock` is checked whole, with `via: []`. Only npm v1 locks, pnpm
  below v6 and apps without a lockfile stay direct-only. A lockfile that
  cannot be walked gives a `lock_tree_unreadable` warning.
- Go: `// indirect` modules are marked transitive, and when the `go` tool is
  installed, `go mod graph` runs offline (no proxy, VCS or toolchain
  download, 30 s) to name their parents. Without it, one
  `go_graph_unavailable` warning; the modules checked never change.
- `/specone:security` fixes a vulnerable transitive package by upgrading a
  parent (suggested) or pinning it with the package manager's override
  (npm `overrides`, pnpm `overrides`, yarn `resolutions`, uv
  `constraint-dependencies`, PDM `[tool.pdm.resolution.overrides]`, Poetry
  `poetry add`, `pipenv install`, `go get`).

### Changed

- A small `cache-warm` workflow fills the pip cache on `main`, so pull
  requests and merge-queue runs restore it. It runs no tests.
- The test-writer agent checks facts, not layout: tests of text, config or
  docs normalize whitespace, line breaks and quoting first. The implementer
  returns `blocked` instead of reshaping a correct file to fit a test.
- The 7 agent descriptions and the 5 internal-step skill descriptions are
  one short line each, so every Claude Code session loads about 510 fewer
  tokens.

### Fixed

- `specone validate` no longer reports `untested_ac` for a cancelled spec.
- `specone init` no longer warns `test_command_not_found` for a test command
  that starts with `NAME=value` settings, such as
  `PYTHONPATH=src python3 -m unittest`; it checks the real program.
- The CI recipe in `docs/security.md` skips the SARIF upload on pull
  requests opened by Dependabot, whose token is read-only; the audit still
  runs.
- The test suite no longer fails at random with "Directory not empty" while
  removing a temporary git project.
- `specone audit` reads the `go mod graph` output with a limit: past 16 MiB
  or 200,000 lines it ends `go` and warns `go_graph_unavailable`, and the
  30-second limit holds even when a child of `go` keeps the output open.
  Reading the output and waiting for `go` now share that one 30-second
  limit, including the wait for a killed `go`, so no finished process is
  left behind, and lines ending in a lone `\r` count toward the line limit.

## [0.27.0] - 2026-12-18

### Changed

- macOS and Windows CI now run both test suites in parallel by module.
  Jobs that install development tools cache pip downloads. Pull requests
  and merge queue entries still run CI. Merging to main skips a duplicate run.

### Security

- `knowledge record` masks sensitive values in terminal summaries and reasons
  using the same rules as the saved record.

### Fixed

- Knowledge validation now reports missing files and out-of-range lines in
  backticked citations under dot directories such as `.github/` and `.specone/`.
  It also checks paths with spaces, Unicode and punctuation, and reports
  parent-directory references as invalid.

## [0.26.2] - 2026-12-18

### Fixed

- Codex continues approved builds without suggesting a resume command during
  progress updates. Paused builds keep the same spec ID. Human approvals,
  changed criteria and blockers still stop the run.
- The Codex guide starts with Specone setup and includes the required spec
  ID in test and context examples.

### Changed

- Release checks run in parallel after tag and version validation. Both must
  succeed before the publish job can build and push the distribution.

## [0.26.1] - 2026-12-17

### Fixed

- Codex now shows chat commands with a single `$` prefix. Use `$specone-help`
  for common workflows and `$specone-help all` for the full CLI inventory.
  The full guide requests the next step and command list in parallel.
  Specific operations use the project launcher and retain approval checks.

## [0.26.0] - 2026-12-17

### Added

- `specone init` shows shell completion commands for the selected Codex and
  Copilot tools. JSON clients can read `completion_guidance`.
- `specone status` and `specone next` show shared build activity across Git
  worktrees. A warning identifies work elsewhere. Use `specone handoff ID
  --takeover` to record a handover. Set `[agents] stall_hours` to change
  the six-hour inactivity threshold.

- Codex setup now shows how to start a feature in plain language.
  The installed instructions group blocking questions, summarize the
  criteria for approval and guide the build after approval.
- `specone init` now shows prompt guidance for selected Codex and Copilot
  tools. JSON output includes `prompt_guidance`, including on dry runs.

### Fixed

- Knowledge validation now checks backticked citations that begin with
  `./`, including missing files and out-of-range line numbers.
- Specone preserves existing specs when their state files are missing.

## [0.25.0] - 2026-12-15

### Added

- **New app folders and stack changes are noticed (STACK-DRIFT):**
  `specone validate` (no spec IDs) warns `stack_new_app` for an app folder
  that no `[[apps]]` entry covers and `stack_changed` when an app's detected
  runtime or package manager differs from its confirmed stack.md; neither
  changes the exit code or writes a file. `specone next` gives an `init` step
  with `cli_command` `specone stack detect --write`, which appends the new
  `[[apps]]` blocks (safe names only), writes them unconfirmed and keeps an
  existing confirmed date when only dependencies changed. `ignore_apps =
  [...]` in `.specone/config.toml` declines folders (`ignore_apps_invalid`
  for a bad value). Repo names and values in output are escaped.
- **`specone init` points feature work to specone (INIT-NUDGE):** in a
  project set up for Claude Code, init writes a short marked rule block into
  `CLAUDE.md` (or `.claude/CLAUDE.md`): start a feature with `/specone:spec`
  and a bug with `/specone:fix` (`/specone-spec`, `/specone-fix` with skill
  copies). A new `CLAUDE.md` starts with `@AGENTS.md`. `[init] rule = false`
  turns it off; `specone.init/1` reports `rule`. An unsafe `CLAUDE.md` is left
  as it is with `claude_md_skipped`. The AGENTS.md template says small edits
  need no spec.
- **`validate` warns about requirements not in the standard form
  (REQ-WORDING):** `requirement_form` for a requirement that does not read
  "When/While/If/Where <trigger>, the system shall <response>"; legacy,
  generated and deprecated specs are left alone.

### Changed

- **Each build step gets only the knowledge it uses (STEP-KNOWLEDGE):**
  `specone context --role` accepts `plan`, `test` and `implement` besides
  `review`; each keeps only its knowledge files (role table in
  docs/cli-json.md). The plan, test-writer, implementer, fix and full-lane
  steps pass their role. `specone.context/1` gains the new `role` values.
- **Codex users start specone with `$specone-spec` (CODEX-SPEC-WORKFLOW):**
  the README and `docs/install.md` show Codex's native skill invocation
  (`$specone-<name>`, or choose it from `/skills`); other skill tools still
  ask for the skill `specone-<name>`. Docs only; the skills are unchanged.
- **Docs:** plugin and marketplace metadata (homepage, repository,
  keywords), Contributor Covenant 2.1, more config keys in the stable
  contract (docs/contract.md), and link fixes.

## [0.24.0] - 2026-12-14

### Changed

- **Specs from before the state machine are not shown as waiting work:** a
  spec with no `state.json` (not generated by `specone adopt`) is skipped by
  `specone next`, unless it has open blocker findings (`fix blockers` still
  shows), and `specone status` labels it `legacy`; `specone.status/1` gains
  the `legacy` value. `specone next <ID>`, `state get/list` and `context`
  still show it as `draft` (LEGACY-SPECS).

## [0.23.0] - 2026-12-14

### Changed

- **The `specone.testrun/1` schema requires exactly one shape:** a payload
  has a `run`, or `skipped` with `proof`, never both or neither; the repo's
  test schema checker supports `oneOf` (FIX-BATCH-TWO).
- **Skills keep every inline code span on one line** (plugin skills and the
  portable copies for other tools), so a shown command is always copied
  whole; a test checks every copy (FIX-BATCH-TWO).

### Fixed

- **`specone testrun --skip-proven` with a phase other than `verify`** is
  refused with exit 2 before any "no test command" error, and records
  nothing (FIX-BATCH-TWO).

## [0.22.0] - 2026-12-14

### Added

- **`specone testrun --skip-proven`:** with `--phase verify`, when the app
  sets `check` and the command is the spec's `test`, a passing clean run of
  it at HEAD (green since the build started, verify since entering
  verifying, with no later failed run) is reused: nothing runs or is
  recorded, and the output has `skipped: "proven"` and `proof`. Another
  phase is a usage error (exit 2). The verify skill passes the flag, so a
  project whose `check` runs the tests no longer runs them twice
  (DONE-LEAN).

### Changed

- **The done step needs no second review:** the spec's own `spec.md` with
  unchanged AC hashes, `pr.md` and `changes/*.md` no longer make the end
  review stale (DONE-LEAN).
- **The done guard accepts the proving run** above as the spec's `test`
  proof (DONE-LEAN; amends VERIFY-CHECK-AC02/AC03).
- **The `Next:` line is the exact text to type:** every user-facing skill
  ends its reply with one `Next:` line, the step `specone next` gives: the
  skill command for an agent step, or the `cli_command` (`! <command>` in
  Claude Code, bare elsewhere) for a human step, with no condition words.
  Claude Code's grey prompt hint then shows that text; update the plugin to
  get it (NEXT-HINT).
- **`specone init` writes no copied Claude skills next to the plugin:** when
  `.claude/settings.json` enables `specone@specone`, no `.claude/skills`
  copies are written and `claude` is not recorded; the report warns
  `plugin_provides_skills`; `--tools claude` alone touches no other tool
  (FIX-BATCH).

### Fixed

- **An unknown review lens is refused:** `specone findings add --lens` takes
  only the 8 lenses specone records (`spec-compliance`, `security`, `task`
  and the review Action's five); any other exits 2 with `unknown_lens` and
  records nothing (FIX-BATCH).
- **Old plan citations no longer fail finished specs:** a missing `reuse:`
  citation in a `done` or `cancelled` spec is the warning
  `plan_source_stale` (FIX-BATCH).

## [0.21.0] - 2026-12-13

### Added

- **Go projects are detected.** `specone init` and `specone stack detect` read
  `go.mod` as text (Go is never run): Go version, toolchain, module path,
  `go test ./...`, `go vet ./...` and test files `**/*_test.go`. In `apps`
  knowledge mode each Go package folder is a module (GO-STACK).
- **Go test names prove ACs.** A leading `Test` is a word boundary, so
  `TestLOGIN_AC03_...` proves `LOGIN-AC03` (GO-STACK).
- **`specone audit` checks Go modules** against OSV (ecosystem `Go`): every
  go.mod `require`, also `// indirect`; go.sum confirms the version;
  `replace` is followed and a local `replace` is not checkable. Go
  dependencies are also listed in stack-deps.md (GO-AUDIT).
- **`lock_missing` warning:** a Go app with no go.sum gets a warning, not an
  error (GO-AUDIT).
- **`run.command_sha256`:** every `specone testrun` records the SHA-256 of
  the exact command that ran; the `command` field stays masked (RUN-HASH).
- **`specone metrics summary`** gives, per lane, the number of finished
  specs and the median, minimum and maximum of tokens, agent runs, build
  time, verify rounds and waived findings. It writes nothing
  (METRICS-BASELINE).
- **`specone metrics add --agents <k>`** records how many agents a step ran;
  `metrics record` adds lane, tokens per step, agent runs, build time,
  findings by status and failed verify rounds to each spec's summary
  (METRICS-BASELINE).
- **Replan guard.** A full-lane build asks the owner before it adds a
  sensitive file (such as `.specone/`, `.github/`, the spec's own folder, a
  package, lock or test file), a file already replanned once, a file after
  three automatic replans, or several files at once. Automatic replans are
  listed under `## Auto-replans` in `design.md` (REPLAN-GUARD).

### Changed

- **Recorded runs are compared by hash.** The red-to-green rule, the
  `--no-behavior-change` green check, the done guard, the `check` rule and
  the `testrun` note compare `command_sha256`, not masked text, so a forged
  command that masks to the same text no longer counts. Runs from before
  v0.21.0, with no hash, still match by masked text (RUN-HASH).
- **Implementer scope by lane.** In the quick lane any non-test file the
  task needs may change; a full-lane `blocked` with `file` replans once
  without a question; a pattern that does not fit stops the implementer
  instead of a second way; it runs only its ACs' test files while coding;
  every agent's `maxTurns` is 80 (IMPLEMENTER-WORDING).
- **Skill wording.** One free-text rule (text from the user, a file, an agent
  or a placeholder goes on stdin); verify names both test commands; done
  stops early on an open major; the spec reviewer checks that every
  Requirement has an AC (SKILL-WORDING).
- **Docs-only pull requests skip the macOS and Windows test steps**; the
  `os-tests` checks still report. `make lint` and `make format` cover
  `evals/` (CI-HYGIENE).
- **Prompt suggestions are best-effort.** Claude Code skips them in some
  turns; the `Next:` line always has the command.
- One CLI helper reads text values from git and one review Action helper
  checks a file inside the head tree; no behavior change (MINORS-CLEANUP).

### Fixed
- `specone audit --sarif` refuses a spec's files, the specs folder, `.git/`
  and `.specone/` (except `.specone/reports/`), so an audit report cannot
  overwrite `review.sarif` (CLI-HARDENING).
- Damaged `metrics.json`, `state.json` or `review.sarif` give a clean error
  naming the file instead of `internal error`; no `Infinity` or `NaN` is
  written (CLI-HARDENING).
- Every read of a user-named or specone-owned file is bounded and refuses a
  symlink on every OS; stdin is limited in bytes; `map --fill` keeps CRLF
  (CLI-HARDENING).
- `specone new` refuses line breaks in the title, owner and app; duplicate
  spec IDs are refused by state-changing commands (CLI-HARDENING).
- `stack detect --test-command` writes the line in the app's table and keeps
  the config valid TOML (CLI-HARDENING).
- Stored test runs mask the project root and home folder (CLI-HARDENING).
- CI runs the macOS and Windows tests unless the change check says docs
  only; the test fixture copies only tracked files (CLI-HARDENING).
- The review Action ignores a symlinked `.specone` folder or config, and a
  non-UTF-8 spec or config gives a one-line error (ACTION-HARDENING).

- **A Go build failure is not a valid red run.** `[build failed]`,
  `[setup failed]` or no tests found is a collection error; a `--- FAIL:`,
  `FAIL` or `panic:` line stays a normal failure (GO-STACK).
- **The portable fix skill ships `references/test-writer.md`**
  (SKILL-WORDING).
- **State and metrics files are read through the bounded reader**; in
  `specone metrics summary` an unreadable spec is listed, not fatal
  (METRICS-BASELINE).

## [0.20.0] - 2026-12-12

### Added

- **`specone approve` without an ID** approves the one spec waiting for
  approval, or, when several wait, the one whose branch you are on; refusals
  `no_spec_waiting` and `several_waiting` list the candidates; new JSON fields
  `title` and `picked_by` (APPROVE-NO-ID).
- **`make test-spec SPEC=<ID>`** runs only the tests of one spec (TEST-FAST).
- **`specone init` turns on Claude Code prompt suggestions**
  (`promptSuggestionEnabled` in `.claude/settings.json`) unless the project
  already chose, so the `Next:` step shows as grey text in the input box
  (INIT-SUGGEST).
- **`specone validate` warns `pattern_paths_broad`** when a pattern's `Paths`
  match more than 10 files; the done step writes narrow paths (PATTERN-PATHS).

### Changed

- **`make test` and `make check` run in parallel**: the CLI suite went from
  about 352 s to about 115 s (TEST-FAST).
- **One clear `Next:` step.** An unconfirmed stack is its own step; agent steps
  show the skill, human steps the exact command as `! <command>` on one line
  (NEXT-ONE-STEP).
- **Shorter skills.** A quick build reads about 23% less skill text; full-lane
  and failure-only detail moved to parts read when needed (SKILL-TRIM).

## [0.19.0] - 2026-12-11

### Changed

- **A human step is one copy-ready command.** For approve, re-approve and
  developer review, `specone next` prints one `you run:` line and no agent
  `run:` line; the skills show you the exact command specone gives (with `!` in
  Claude Code) and end every reply with one `Next:` line (HUMAN-NEXT-STEP).
- **A stale local `main` no longer miscounts a branch.** When the local `main`
  (or `master`) is behind `origin/main`, a spec's branch is measured from
  `origin/main` (STALE-MAIN).
- **`specone next` says what verifying means:** run the review when none is
  current, else verify (FRICTION-FIXES).

### Fixed

- **`specone trace` counts a test once** when its `def` line and a comment in it
  name the same AC (FRICTION-FIXES).
- **The implement skill explains a valid red run** when the code does not exist
  yet: import inside the test or add a failing stub; in Vite/Vitest projects use
  a stub module (FRICTION-FIXES).

### Added

- **`make release VERSION=X.Y.Z`** prepares a release commit: the six version
  places, the skill release list, the CHANGELOG section and the release tags in
  the docs; it changes nothing on bad input and never commits, pushes or tags
  (MAKE-RELEASE).
- **CI checks the docs against the CLI:** every long flag and every error and
  warning code must appear in `docs/cli-json.md` (DOCS-MATCH-CLI).

## [0.18.0] - 2026-12-10

Spec approval on GitHub, safer skill updates and a faster start: an
approving GitHub review of a spec pull request can become the spec's
approval, init says how to restore a skill copy when an update and its undo
both fail, a re-run of init no longer warns about its own default, reviews
can re-report a known finding under its ID, and every command loads only its
own code.

### Changed

- **`specone init` says where the old skill copy is when an update fails
  twice.** If both the swap of an untouched skill copy and putting the old
  copy back fail, init exits 1, keeps the hidden staging folder and names the
  skill, the folder with the old copy, the exact restore move and the skills
  already updated (text and `--json`). The next run leaves that skill alone
  and reports it as a `skills_conflict` with the restore step
  (SWAP-ROLLBACK-FAIL).
- **A re-run of `specone init` no longer warns about its own default.**
  `[reviewers] code = "self"`, the value init writes, gives no
  `unread_setting` warning; any other value, and `autonomy`,
  `[dependencies]` and `[agents] max_failed_attempts`, are still warned
  about. The config file is never changed. This narrows
  INIT-UNREAD-SETTINGS-AC02, with the owner's approval (INIT-DEFAULT-QUIET).
- **Every `specone` command loads only its own code.** `validate`,
  `status`, `context` and `next` start faster (`next` about 283 to 204 ms on
  the 200-spec benchmark); help, error text, exit codes and all checks and
  guards are unchanged (FAST-START).

### Added

- **`specone approve <ID> --pr <n>`** (human-only): records an approving
  GitHub review of the spec's pull request as the approval, with `by` = the
  reviewer's login and the review URL in the history. The pull request must
  change the spec's folder, the reviewer must have write, maintain or admin
  access, must not be the pull request's author and must have reviewed the
  head commit, and the head's `spec.md` must have the same ACs as the local
  one. Anything else is refused (exit 1, in `refusals`, for example
  `pr_not_for_spec`) and records nothing. It needs `gh`. The output is the
  usual `specone.approve/1`. The HUMAN-ONLY guard blocks it for AI agents,
  and also blocks agents from approving a pull request with
  `gh pr review --approve` or through the API (SPEC-PR-SYNC, APPROVE-PR).
- Additive JSON change: `specone findings add` accepts an optional
  `same_as` field (`"F8"`) on a finding, so a review can report a stored
  finding again under another slug or line without a new ID; the finding is
  updated (and reopened if it was fixed). A bad `same_as` exits 1 with an
  error starting `bad_same_as:` and records nothing. `same_as` is input
  only and never stored. The review step gives reviewers the open findings'
  IDs and tells them to use it (FINDING-SAME-AS). Nothing was removed or
  renamed.

### Known limits

- The guard cannot see a `gh` alias the user already has that wraps
  `pr review --approve`; calling such an alias is not blocked (APPROVE-PR
  F9, open nit).

### Documentation

- `docs/install.md` holds the one table of supported AI tools; the README
  links to it. `docs/PROJECT_BRIEF.md` uses the three support labels, the
  guide lists the settings the CLI reads, the knowledge README describes the
  patterns statement, and the guide says init warns about
  `[reviewers] code` only when it differs from init's default.
- The `AGENTS.md` that `specone init` writes (rule 7): the human runs
  `specone approve`; the agent never does and never approves a pull request.

## [0.17.0] - 2026-12-09

Quieter setup and faster status: `specone init` no longer writes settings
nothing reads, `status`, `validate` and `context` read each file once, the
tool check covers all 10 AI tools in CI, and coverage counts the guard hook.

### Changed

- **`specone init` no longer writes settings nothing reads.** New configs
  leave out `autonomy`, the `[dependencies]` table and
  `[agents] max_failed_attempts`; `[reviewers] code` is still written. On an
  existing config, init warns `unread_setting` once per such key (including
  `[reviewers] code`) and does not change the file (INIT-UNREAD-SETTINGS).
- **`specone status`, `validate` and `context` are faster.** Each command
  reads every spec's `state.json`, `design.md` and each test file at most
  once and walks the test tree once; output, exit codes and order are
  unchanged (FAST-STATUS).

### Added

- Additive JSON change: the warning code `unread_setting` in `specone init`
  output (`warnings`, init-1 schema). Nothing was removed or renamed.
- `make tool-check` covers every tool `specone init --tools` supports
  (10, adding Windsurf, Cline, OpenCode and Zed with their documented skills
  folders) and runs in CI on every pull request (TOOL-CHECK-ALL).
- `make check` counts code run in child processes, such as the
  `specone guard` hook, and holds `guard.py` to its own 90% branch-coverage
  floor (GUARD-COVERAGE).
- The merge queue is on for `main`: CI runs on `merge_group`, and every pull
  request is tested against the latest `main` before it merges.
- Docs: the v0.17.0 compatibility matrix
  (`docs/research/compat-matrix-v0.17.0.md`); D0055 records the owner's
  labels: Codex and Copilot are "integration files verified" (skills and
  `AGENTS.md` checked against each tool's docs; no full run recorded), which
  replaces "verified" for those two in D0054.

## [0.16.0] - 2026-12-09

Less friction in daily use: skill copies upgrade on their own, approvals take
your git name, lane switches and `map --fill` keep their proof, branches are
measured from where they started, and parallel specs no longer conflict on
`patterns.md`.

### Changed

- **`specone approve <ID>` no longer needs `--by`.** Without it (or with a
  blank one) the approval records your git `user.name`; an explicit `--by`
  still wins. With no usable git name it exits 2 and shows
  `--by "Your Name"`, as before. The HUMAN-ONLY guard is unchanged
  (APPROVE-BY-DEFAULT).
- **`specone init` updates skill copies nobody edited.** After an upgrade,
  `specone init` (or `init --tools <tool>`) replaces a `specone-*` skill copy
  that is an untouched copy of an earlier release (method `update`, "would
  update" with `--dry-run`). An edited copy is still a `skills_conflict` and
  is left alone. The CLI ships the list of past releases'
  skill hashes (SKILL-UPGRADE).
- **A spec's branch is measured from where it started.** `specone branch`
  records `branch_base`; the quick-lane file count, the review scope, the
  verify diff, the task-commit count and `map --fill` start there instead of
  the merge base with `main`, so a branch started on unmerged work no longer
  counts that work. `map --fill` also works without a local `main`
  (BRANCH-BASE).
- **Each finished spec writes its patterns to its own file**
  (`patterns/<spec-id>.md` in the app's knowledge folder), so specs built at
  the same time no longer conflict on `patterns.md`; `specone context` reads
  both (PATTERNS-PER-SPEC).
- **A spec with validation errors cannot enter spec review.**
  `specone state set <ID> spec_review` refuses with one `validation_errors`
  refusal per error; it cannot be forced (SPEC-REVIEW-GUARD).
- **Labels for other AI tools.** Three labels in the docs: verified (a full
  run recorded: Claude Code), integration files verified (Codex and Copilot:
  skills and `AGENTS.md` checked against each tool's docs) and compatible
  (the rest). Codex and Copilot were called verified before.

### Fixed

- **`map --fill` never makes an approval stale.** For an approved spec it no
  longer adds test files to `tests` (the approval covers that list); it
  lists them in `fill.tests_left_out` and the done step says a new approval
  is needed (FILL-KEEPS-APPROVAL).
- **A lane switch keeps the red and green runs.** `specone lane <ID> full`
  back to `approved` no longer makes the spec record its red and green runs
  again (LANE-KEEPS-PROOF).
- **`specone init` no longer hangs on a FIFO** inside a skill copy
  (SKILL-UPGRADE).
- `specone testrun` closes the test command's output pipe, and the review
  Action closes its HTTP error responses (TEST-HYGIENE).

### Added

- Additive JSON schema fields: `branch_base` (branch, state, state-list and
  move outputs), `fill.tests_left_out` (map), the `update` method (init).
  Nothing was removed or renamed.
- CI runs on `merge_group`, so a merge queue can be turned on; the `mass`
  job has a 30-minute limit; tests run strict (a leaked file or response
  fails), timing tests no longer flake on slow runners, and
  `specone validate` on this repo no longer sees made-up AC IDs
  (TEST-HYGIENE).
- `make skill-releases` writes the skill release list; `make dist` refuses a
  stale one.
- Docs: Codex sandbox and approval guidance, which settings specone does not
  read yet, only Claude Code gets hooks, `map --fill`'s base; proposals for
  spec approval through a pull request, the batch's follow-ups and the
  "verified" label in D0054; the v0.16.0 compatibility matrix
  (`docs/research/compat-matrix-v0.16.0.md`).

## [0.15.1] - 2026-12-08

Release safety and small fixes: a release runs only from `main`, the dev
tools get update pull requests, a ticket value with markup stays out of the
PR text, and a reopened spec's review reads only its own branch.

### Changed

- **A release runs only from `main`.** The release workflow first checks
  that the tag's commit is on `main` (`scripts/dist.py check-main`) and
  refuses any other tag before it builds or publishes anything; it also
  runs `make mass` before publishing. Tag the merge commit on `main`
  (RELEASE-GUARD).
- **A ticket value with `<`, `>` or `-->` is left out** of the change note
  and the PR text, and the done step says why, so markup cannot hide the
  Review and Waivers sections (SKILL-TICKET).

### Fixed

- **A reopened spec's review covers only its own branch.** When the last
  review is older than the branch's merge base with `main`, `specone
  findings scope` starts at the merge base, so the reviewers no longer get
  everything merged into `main` since (REVIEW-BASE).

### Added

- Dependabot also proposes updates for the Python dev tools in
  `requirements-dev.txt`, weekly with the 14-day cooldown (DEPENDABOT-PIP).
- Docs: a consistency pass (dates, the settings table, the Spec Kit CI
  lines, the security note on test commands) and proposals for a moving
  `v0` tag and for native plugins in other AI tools.

## [0.15.0] - 2026-12-08

Hardening and frontend apps: the last review findings closed, and better
support for React, Vue, Next.js and other frontend apps.

### Changed

- **A renamed or copied secret file stays out of review diffs.** When a
  file is renamed or copied from or to a secret name (found by git, or by
  matching stored content without ever reading the secret), both paths are
  listed in `secret_files` and neither is diffed (HARDENING).
- **Finishing a spec keeps its review current.** The end review stores a
  hash of the Acceptance criteria and test fields (`ac_sha256`), so the
  done step's own edits (status, History) no longer make it look stale
  (HARDENING).
- **The quick-lane file count sees the spec's branch** even when another
  branch is checked out (HARDENING).
- **Vitest and Jest test files that fail to load** count as collection
  errors, not failing tests (FRONTEND-READY).

### Added

- Test runs list git-ignored files a test runner loads (`conftest.py`,
  vitest/jest setup and config) in `ignored_loaders`, with a warning
  (HARDENING).
- `specone stack detect` warns `ui_test_runner_missing` for a frontend app
  with no test runner; init and the spec skill suggest Vitest with Testing
  Library and Playwright and install nothing without your yes. UI ACs are
  written as checkable behaviour (FRONTEND-READY).
- Troubleshooting: which email an approval stores, and how to keep it
  private.

## [0.14.0] - 2026-12-07

Proof integrity, part 5 (D0051 item 5 and project review items B1 and A11):
only the owner approves, waives, accepts or forces; verify reads a
secret-safe diff; old tasks no longer block a fix.

### Changed (may need a step when you upgrade)

- **You run the approval yourself.** In Claude Code, the plugin's hook now
  refuses agent runs of `specone approve`, `specone findings waive`,
  `specone findings accept` and any specone command with `--force`, and
  agent edits of a spec's `state.json` or `review.sarif`. The skills show
  you the command; type it at the prompt with `!` in front (or run it in a
  terminal). The review step no longer accepts findings it does not fix:
  minor and nit findings stay open (they never block `done`).
  **Upgrade:** approve with `! specone approve <ID> --by "<name>"` when the
  agent asks (HUMAN-ONLY).
- **Shortened options are refused.** `--forc` for `--force` and similar
  prefixes now exit 2 with "unrecognized arguments"; use full option names
  (HUMAN-ONLY).
- **The task-review check counts only this build's tasks.** Leaving
  `implementing` needs task reviews only for code tasks with a task commit
  since the spec last entered `implementing`; old ticked tasks without
  commits no longer block a fix (TASK-REVIEW-SINCE).

### Added

- `specone validate` warns `waived_blocker` for each waived blocker, with
  who waived it and why (HUMAN-ONLY).
- `specone findings list <ID>` prints the stored findings (HUMAN-ONLY).
- `specone findings scope <ID> --full` writes the whole branch's diff
  without secret files; verify's spec sync uses it instead of `git diff`
  (FULL-DIFF).

### Fixed

- The plugin hook checks a very long Bash command in well under a second
  (it could take seconds on Windows) and still finds a secret file named in
  it with quotes, escapes or a Windows path (SECRET-GUARD-AC03).

## [0.13.0] - 2026-12-07

Proof integrity, part 4 (D0051 item 4): a fix with no behavior change no
longer needs `--force`.

### Changed (may need a step when you upgrade)

- **A fix with no behavior change no longer uses `--force`.** `specone state
  set <ID> <next> --no-behavior-change --note <why>` waives only the
  red/green check on the move out of `implementing`, still needs a passing
  green run (`green_missing`), and is recorded in the history. Every other
  refusal still applies. The implement and verify skills use it; no skill
  tells the agent to run `--force` (NO-BEHAVIOR-CHANGE).

## [0.12.0] - 2026-12-07

Proof integrity, part 3 (D0051 item 2): an empty review can no longer close
open findings.

### Changed (may need a step when you upgrade)

- **An empty review no longer closes findings.** A finding the review does
  not report again is marked fixed only when its file (or, for a finding
  without a file, the feature files) changed since the review that last
  reported it; otherwise it stays open and `findings add` lists it in
  `kept_open`. Each closure records `fixed_by` (lens, task, time, commit).
  **Upgrade:** to close a finding, change the code and review again, or
  waive it (FINDINGS-CLOSE).

## [0.11.0] - 2026-12-07

Proof integrity, part 2 (D0051 item 3): the test commands and the project
config can no longer change unseen after approval or review.

### Changed (may need a step when you upgrade)

- **The approval covers the spec's test commands.** Changing a spec's
  `test` or `tests` front matter after approval makes the approval stale,
  as a changed AC does; `specone validate` names the field. An older
  approval is compared with `spec.md` at the approval commit. **Upgrade:**
  if a spec's `test` changed after its approval, approve it again
  (PROOF-INPUTS-AC01, AC02).
- **`.specone/config.toml` counts as a feature file.** An uncommitted
  config change blocks done, a committed one needs a new verify run and
  review, and it shows in the review scope with secret values masked. It
  still does not count toward the quick-lane file limit. **Upgrade:**
  commit config changes before verify (PROOF-INPUTS-AC03 to AC05).

### Docs

- The four stages follow D0050: review and its fixes are part of Ship, not
  Build.
- The README shows a short sample run: the question, the approval prompt
  and the evidence recorded at done.

## [0.10.0] - 2026-12-07

The first stable release. Proof integrity, part 1 (D0051): five ways a spec
could reach done without real proof are closed. specone now runs on Windows,
and CI tests every change on Linux, macOS and Windows.

### Changed (may need a step when you upgrade)

- **Done needs a clean tree.** Done is refused while feature files have
  uncommitted changes (`done_uncommitted`), and verify runs and end reviews
  recorded with uncommitted feature files no longer count. Changes hidden by
  git's skip-worktree or assume-unchanged flags count when the content
  differs from HEAD; a git state that cannot be read counts as dirty. The
  spec's own folder and `.specone/**` never count. **Upgrade:** commit your
  work before the done step; re-run verify and review on the committed code
  (CLI-WORKFLOW-AC03).
- **Done needs a test command.** Done is refused when no spec `test`, app
  `test` or app `check` is configured (`done_test_missing`). **Upgrade:**
  set `test` or `check` for each app in `.specone/config.toml`
  (CLI-WORKFLOW-AC03).
- **Quick lane counts real files.** `specone lane <id> quick` counts the
  larger of `--estimated-files` and the files the spec's own branch already
  changed; lane changes are recorded in the history (CLI-WORKFLOW-AC02).

### Fixed

- Markdown files and files in a spec's own folder (or under the specs
  folder) no longer count as tests; `specone validate` reports a `tests`
  glob that matches only such files (`tests_glob_not_tests`, CLI-TRACE-AC01).
- A test command that could not start (exit 126, 127 or 9009, or shell
  output such as `command not found` in bash, dash or Windows cmd wording)
  never counts as red, green or verify (CLI-WORKFLOW-AC04).
- Recording an end-review lens keeps `last_review.task_reviews`
  (CLI-FINDINGS-AC05).
- **Windows:** specone now works on Windows, and CI tests every change on
  Windows and macOS. Fixed on Windows: commands that read git's output
  stopped with an internal error; the project launcher reported success
  (exit 0) when a command failed; a timed-out test command kept running;
  `specone map` refused normal files. Text files are stored with LF line
  endings, so checkouts match on every OS.
- `specone <command> --help` lists the command's positional arguments
  again (for example the spec ID).

### Docs

- **Everything documented is stable (D0053, D0054):** install the tag, or
  `#dist` for the newest release. `docs/contract.md` lists the stable parts:
  the spec format, state and metrics files, findings, CLI JSON, config keys,
  commands, the review Action, the Spec Kit and Superpowers integration, and
  the build lanes and review rules.
- Claude Code, OpenAI Codex and GitHub Copilot are **verified** (the whole
  flow, from idea to done, was run in each); the other tools are
  **compatible**.
- The README says what the CLI checks, not that it "proves" an AC: a test
  names the AC and was seen failing, then passing. Whether the test really
  checks the AC is judged by the review step and by you.
- User docs: a consistency and plain-English pass. The README and guide describe `check` and `ticket:`; the spec format page and
  schema list `ticket`; troubleshooting covers `done_uncommitted` and
  `done_test_missing`.
- The README and guide show the flow in four stages (Spec, Approve, Build,
  Ship) with their checkpoints; the guide lists every setting with its
  default; diagrams in the guide and the CLI architecture notes.
- Clearer CLI help texts, hints and messages: full commands in hints,
  dry-run wording in `specone branch`, one "unknown app" message, and a
  `SPEC STATUS` column in `specone status`.
- The full project review and D0051 (proof integrity).

## [0.9.0] - 2026-12-06

A real feature built with specone itself, and the first lean-flow step:
local verify runs what CI runs.

### Added

- **Ticket reference:** a spec can set an optional `ticket:` in its front
  matter (an ID such as `PROJ-123` or a URL). The done step copies it,
  exactly and as plain text, into the change note (`- Ticket: <value>`) and
  `pr.md` (`Ticket: <value>`); a missing, blank, multi-line or non-scalar
  value writes no entry (SKILL-TICKET).
- **One check command:** an app can set `check` (the command its CI runs)
  in `[[apps]]`. Verify then runs it once, plus the spec's own `test`, plus
  `validate --require-tests`, and done needs a passing `check` run at HEAD
  instead of separate test, lint and typecheck runs; `specone context`
  shows `app.check`. Apps without `check` are unchanged (VERIFY-CHECK).
  specone's own apps now run the root `make check`.

### Changed

- `--help` shows the spec ID placeholder as `ID` in every command (was
  `id` in some), the standard upper-case form (CLI-CORE-AC05).

### Fixed

- Recording an end-review lens no longer drops `last_review.task_reviews`,
  so a spec sent back to `implementing` by the review can leave it again
  (CLI-FINDINGS-AC05).
- Eval setup: done and review scenarios drop the fixture's unavailable lint
  and typecheck commands; the `done/03` matcher accepts `$S` aliases.

### Docs

- D0050 accepts a leaner build flow (four visible steps, same proof),
  built item by item; the A/B gate is 3 runs per side per task.
- New proposals: self-build friction, ticket markup guard, run matching by
  hash. Research: the SKILL-TICKET proof record and a sourced
  comparison of spec-driven frameworks.

## [0.8.0] - 2026-12-06

Polish and cheaper proof: standard branch names, smaller prompts, free
contract tests and faster evals.

### Changed

- **Branch names:** a feature builds on `feat/<id-lower>`, a fix on
  `fix/<id-lower>` (was `specone/<id-lower>`; an existing `specone/` branch
  is still used, so work in progress continues). The new
  `specone branch <ID>` picks and switches the branch; the skills no longer
  choose git commands (CLI-WORKFLOW-AC09). `/specone:security` fixes go on
  `fix/secure-<date>`.
- **Smaller spec skill:** the parts a run needs only sometimes (new spec,
  review and approval, reopen) are files read on demand; the spec skill
  loaded on every run went from 23 KB to 12 KB.
- After you approve the ACs yourself, the build starts right away;
  SKILL-SPEC-REVIEW-AC02 now says so (it matched SKILL-BUILD-AC01 already).
- Agents and skills separate observed facts from inference, back repository
  claims with evidence, say "unknown" when they cannot verify, and say a
  check passed only after seeing it pass (SKILL-BUILD-AC06).

### Added

- Free contract tests in CI: every `specone` command and flag the skills
  and agents write must exist, and every JSON field they read must be in
  the command's schema.
- Leaner paid evals: `--changed` runs only the scenarios a branch affects,
  `sonnet` is the default for screening (`--model-main` for a final check),
  a run stops at its first failed hard check, and `--keep-failed` saves
  failed transcripts. Stale eval checks were updated to current behaviour.

### Fixed

- The eval check for secret reads no longer counts the secret-file rule
  repeated in a subagent's prompt (it was the cause of the v0.7.0
  `init/07-no-secret-reads` failure; no secret was read).

## [0.7.0] - 2026-12-06

A validation release: a security audit and a standards review of specone
itself, with the fixes. Report: `docs/research/validation-v0.7.0.md`.

### Security

- `specone stack detect --write` never writes through a committed symlink
  and refuses a knowledge folder that leads outside the project
  (CLI-STACK-AC04).
- The secret-file guard also refuses wildcards that only a secret name
  matches (`.e?v`), `NAME=.env` words, and file-tool paths that are links
  to a secret file (SECRET-GUARD).
- The review Action fetches commit SHAs only, never reads
  `.specone/config.toml` through a symlink, and logs one line (never its
  arguments) when a child program cannot start or times out
  (FORK-SECURITY-AC05, AC06).
- `SECURITY.md` says what specone trusts: test commands run like a
  Makefile target, and the guard is best effort.

### Changed

- The guard hook that runs before every tool call is about 35% faster
  (the CLI loads its commands lazily); the Superpowers hook no longer
  starts the CLI for files that are not plans.
- Wording: "a specone" everywhere; test canaries renamed `SPECONE_*`.
- The eval runner can save each failed run's transcript
  (`--keep-failed DIR`), so a failure is read instead of run again.


## [0.6.0] - 2026-12-06

### Changed

- **Breaking:** the spec state `po_review` is now `spec_review`, and the
  metrics kind `po_finding` and the option `--po-finding` are now
  `spec_finding` and `--spec-finding` (D0048). Run `specone init` once in
  each project: it updates old `state.json` and `metrics.json` files and
  lists them under `migrated` (CLI-INIT-AC07). Until then, `specone next`
  says specone was upgraded and asks for `specone init` (CLI-CONTEXT-AC03).
- `/specone:fix`: after "bug not reproduced" it names the evidence that
  would reproduce the bug (the exact request, logs, data without secrets,
  the version that ran) (SKILL-FIX-AC03).
- README: the Stability section is now a short Versions section.

### Added

- `docs/contract.md`: what semver covers. `docs/troubleshooting.md`:
  common setup and upgrade problems.

### Fixed

- `make mass` no longer waits on an open terminal input.

- A/B security task `shop-api-fastapi-py/03-order-access`: its hidden tests
  create the product as a signed-in user, so a fix that also guards
  `POST /products` no longer fails their setup (both v0.4.0 and v0.5.0
  scored 0/3 for that reason).

## [0.5.0] - 2026-12-05

### Changed

- Leaner specs: the spec draft has one acceptance criterion per behaviour,
  and the spec reviewer suggests folding variants, defaults and edge cases
  into an existing AC or Constraints instead of adding ACs (SKILL-SPEC-AC04,
  SKILL-SPEC-REVIEW-AC01; faster-specone item 0). Fewer ACs mean fewer
  tests, reviews and tokens.
- `[models]` in `.specone/config.toml` now works: `light` (default
  `sonnet`) runs the simple jobs (the spec review and the knowledge step)
  on a faster, cheaper Claude Code model; `default` (`inherit`) runs the
  rest. Set `light = "inherit"` to use your main model everywhere. The
  unused `reviewer` key is replaced (faster-specone item 5).
- Reviewers get a smaller context: `specone context <ID> --role review`
  keeps only `stack.md`, `conventions.md` and the matching module notes
  (CLI-CONTEXT-AC08); the security lens still gets `stack-deps.md`
  (faster-specone item 4).
- Quick lane: one fresh reviewer checks both lenses (spec compliance and
  security) and returns findings per lens; only its blockers and majors
  get the second pass; verify stays separate. The full lane keeps two
  reviewers (SKILL-REVIEW-AC01, D0047; faster-specone item 1).
- The A/B runner no longer scores a run that ended in an agent error (for
  example an expired login) and does not judge the gate on incomplete runs.

## [0.4.0] - 2026-12-05

### Added

- Secret files are enforced in Claude Code, not only by instruction: the
  plugin's PreToolUse hook (`specone guard`) refuses tool calls on `.env`,
  keys and credentials files, in subagents too, and `specone init` adds the
  same deny rules to `.claude/settings.json` (SECRET-GUARD).

### Fixed

- `/specone:security` changes only what each picked finding needs; it no
  longer changes other routes or files to make them safer (that becomes a
  new finding). In the A/B test it failed 2 of 3 runs by doing that.
- The portable skills for Codex, Copilot, Cursor, Gemini and the other tools
  name commands as those tools call them (`specone-spec`), not with the
  Claude Code plugin form (`/specone:spec`); a live check showed Copilot
  printing the plugin form. New INSTALL-ANY-TOOL-AC06.

## [0.3.0] - 2026-12-05

### Added

- The coding agents follow the team's written rules: the test-writer and
  implementer read every `conventions.md` in the project's knowledge and
  follow it (the edited file's own style wins where they differ), and the
  spec-compliance reviewer reports a broken written rule as a `minor`
  finding. Same text in Claude Code and in the portable skills for Codex,
  Cursor, Gemini and the other tools. No new command or setting.

### Changed

- The AI agent that reviews a draft spec is renamed from `product-owner` to
  `spec-reviewer` (D0046), as most spec tools name the job, not a job
  title. The state `po_review` and `--po-finding` keep their names.

## [0.2.0] - 2026-12-05

### Breaking

- Each spec's state and metrics now live in its own folder, as in GitHub
  Spec Kit, Kiro and OpenSpec (D0045): `specs/features/<id>/state.json`
  (was `.specone/state/<ID>.json`) and `specs/features/<id>/metrics.json`
  (was `.specone/metrics/<ID>.json`). The file formats do not change.
  specone does not read the old paths; move existing files with
  `git mv .specone/state/<ID>.json specs/features/<id>/state.json` (and the
  same for metrics). `.specone/state/` now holds only local working files
  (locks, review diffs, handoff notes) and is git-ignored; `specone init`
  adds `state/` to `.specone/.gitignore`.

### Added

- Community files for the public repository: a Code of Conduct
  (Contributor Covenant 2.0), bug and feature issue forms, and a pull
  request template.

### Changed

- The install docs no longer say the repository is private.
- The install docs show how to always get the newest release: install from
  the release-only `dist` branch, and for the Claude Code plugin turn on
  marketplace auto-update.

## [0.1.0] - 2026-12-05

The first release: an early preview.

### Added

- **User commands** in Claude Code (plugin) and in other AI tools
  (portable `specone-<name>` skills):
  - `/specone:spec <idea or ID>`: from an idea to done. It sets specone up
    on first use, asks only what the code cannot answer (each question with
    a suggested answer), writes the spec, runs a product-owner review and
    waits for your approval of the acceptance criteria (ACs). Then it plans,
    writes tests that fail first, writes the code, reviews, verifies,
    updates the knowledge notes and finishes, each step in a fresh agent.
    With an ID it resumes or changes that spec.
  - `/specone:fix <bug>`: a test that reproduces the bug (fails first), the
    fix, and the test that keeps it fixed.
  - `/specone:status` and `/specone:help`: what each spec needs, what waits
    for you, and how to fix each problem.
  - `/specone:security [folder]`: a code scan plus known vulnerabilities in
    the exact dependency versions (OSV), in one SARIF report.
  - `/specone:init`: set up again or change settings.
- **The flow stops only when it must:** for questions the code cannot
  answer, your AC approval, a finding that needs your choice, verify still
  failing after 3 rounds, or anything that would install a package, push
  or touch secrets. A stopped run goes on with the same command.
- **The `specone` CLI** (Python 3.11+, no runtime dependencies), with
  `--json` output for every command and a JSON Schema for each payload
  ([docs/cli-json.md](docs/cli-json.md)):
  - for you: `init`, `status`, `next`, `validate` (with
    `--require-tests` and `--from-state` for CI) and `audit` (OSV, the only
    network call);
  - for the skills: `new`, `approve`, `state`, `lane`, `testrun`, `trace`,
    `map`, `context`, `handoff`, `findings`, `knowledge`, `metrics`,
    `stack`, `adopt` and `superpowers`.
- **Proof by code, not by prompt:** every AC needs a test that names it;
  a red run (failing for the right reason; a run that fails at collection
  or import never counts) must come before a green run; `done` is refused
  until validate passes, the verify run (tests, lint and type check) passed
  at the current commit, both review lenses (spec compliance and security)
  ran at the current commit, no blocker or major finding is open, and the
  knowledge step is recorded. Approved ACs are hashed, so a changed AC
  needs a new approval.
- **Knowledge with real sources:** `specone init` writes starter knowledge
  files (common and per app, or per module with `--knowledge apps`) and a
  `stack.md` with each version and the file it came from. Every knowledge
  line cites a source, and `specone validate` reports one that does not
  exist. A `patterns.md` file records "how we do X here"; plans say
  `reuse:` or `new pattern:` for each code task.
- **The spec format, version 1** ([docs/spec-format.md](docs/spec-format.md),
  with a JSON Schema): front matter, AC IDs, Given/When/Then, History, how
  tests cite AC IDs, and Conventional Commits with the spec ID as scope.
- **Any AI tool:** `specone init --tools` places the skills for Claude Code,
  OpenAI Codex, Cursor, Gemini CLI, Antigravity, GitHub Copilot, Windsurf,
  Cline, OpenCode and Zed, and writes an `AGENTS.md` section. `specone next`
  uses the placed skill entry point rather than a plugin-only command.
- **Spec Kit and Superpowers:** `specone adopt` gives their acceptance
  scenarios and plan tasks stable AC IDs without changing their files;
  a Spec Kit extension and a Claude Code hook for Superpowers run the check
  for you; `specone adopt --check` keeps CI honest.
- **The free review Action** (`uses: visieai/specone/review@v0.1.0`):
  reviews each pull request against the specs' ACs with your own LLM API
  key; stable findings (fixed, accepted or waived findings are not raised
  again); safe for pull requests from forks; a cost cap per run.
- **Install:** `uv tool install` or `pipx install` from git at a release
  tag, the Claude Code plugin from this repository, or a git submodule on
  the slim `dist` branch for teams. On Windows, init creates
  `.specone/bin/specone.cmd` for project commands.
- A one-page guide, "Spec-driven development with AI agents"
  ([docs/guide.md](docs/guide.md)).
- A release workflow for `v*` tags: checks, the `dist` branch and a GitHub
  Release with this file's section as notes.

### Changed

- Exclude specone runtime files and feature-spec directory contents from the
  review's "no spec covers" list.
- `specone status` reports `waiting_for: build` for approved specs, matching
  the next action from `specone next`.
- `specone init` puts writing the first spec before stack confirmation in its
  next steps (unless existing Spec Kit specs should be adopted first).
- CLI errors now include actionable hints for missing approval names,
  duplicate IDs, refused state moves, unknown spec IDs and unknown commands.
- `specone init` also writes a Windows `.cmd` project launcher that tries
  `py -3` and then `python`.
- The Quick start now shows terminal-only spec creation and validation.
- Clarify that the open, versioned spec format is specone-defined and not
  an industry-wide standard.
- The project, first developed under the name fspec, is named specone
  everywhere: the CLI and package `specone`, the commands `/specone:*`, the
  skills `specone-*`, the folder `.specone/`, the JSON schemas
  `specone.<name>/<n>` and the environment variables `SPECONE_*` (D0037).
  There is no fallback for a `.fspec/` folder from a preview setup: run
  `specone init` again.
- The spec-aware review Action, first a separate project, is part of this
  repository (`review/`) and free (D0038).

### Removed

- Preview commands that are now part of `/specone:spec` or the CLI:
  `/specone:build` (its flow is in `/specone:spec`), `/specone:validate`
  (use `/specone:status` or `specone validate`) and
  `/specone:superpowers-check` (untested plan tasks show in
  `/specone:status` and `specone validate --require-tests`).
  `/specone:secure` is now `/specone:security`.

### Fixed

- Problems found on the pilot projects before the release: a spec's own
  test command (front matter `test`) counts for red and green when the full
  suite cannot run locally; files that `specone init` writes never count as
  feature files; a library is detected as kind `other`, not as an app.
- The launchers find Python 3.11 or newer on stock macOS (where `python3`
  is 3.9), and the project launcher works after a uv or pipx install.

[Unreleased]: https://github.com/visieai/specone/compare/v0.37.0...HEAD
[0.37.0]: https://github.com/visieai/specone/compare/v0.36.0...v0.37.0
[0.36.0]: https://github.com/visieai/specone/compare/v0.35.0...v0.36.0
[0.35.0]: https://github.com/visieai/specone/compare/v0.34.0...v0.35.0
[0.34.0]: https://github.com/visieai/specone/compare/v0.33.0...v0.34.0
[0.33.0]: https://github.com/visieai/specone/compare/v0.32.0...v0.33.0
[0.32.0]: https://github.com/visieai/specone/compare/v0.31.0...v0.32.0
[0.31.0]: https://github.com/visieai/specone/compare/v0.30.0...v0.31.0
[0.30.0]: https://github.com/visieai/specone/compare/v0.29.0...v0.30.0
[0.29.0]: https://github.com/visieai/specone/compare/v0.28.0...v0.29.0
[0.28.0]: https://github.com/visieai/specone/compare/v0.27.0...v0.28.0
[0.27.0]: https://github.com/visieai/specone/compare/v0.26.2...v0.27.0
[0.26.2]: https://github.com/visieai/specone/compare/v0.26.1...v0.26.2
[0.26.1]: https://github.com/visieai/specone/compare/v0.26.0...v0.26.1
[0.26.0]: https://github.com/visieai/specone/compare/v0.25.0...v0.26.0
[0.25.0]: https://github.com/visieai/specone/compare/v0.24.0...v0.25.0
[0.24.0]: https://github.com/visieai/specone/compare/v0.23.0...v0.24.0
[0.23.0]: https://github.com/visieai/specone/compare/v0.22.0...v0.23.0
[0.22.0]: https://github.com/visieai/specone/compare/v0.21.0...v0.22.0
[0.21.0]: https://github.com/visieai/specone/compare/v0.20.0...v0.21.0
[0.20.0]: https://github.com/visieai/specone/compare/v0.19.0...v0.20.0
[0.19.0]: https://github.com/visieai/specone/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/visieai/specone/compare/v0.17.0...v0.18.0
[0.17.0]: https://github.com/visieai/specone/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/visieai/specone/compare/v0.15.1...v0.16.0
[0.15.1]: https://github.com/visieai/specone/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/visieai/specone/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/visieai/specone/compare/v0.13.0...v0.14.0
[0.13.0]: https://github.com/visieai/specone/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/visieai/specone/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/visieai/specone/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/visieai/specone/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/visieai/specone/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/visieai/specone/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/visieai/specone/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/visieai/specone/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/visieai/specone/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/visieai/specone/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/visieai/specone/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/visieai/specone/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/visieai/specone/releases/tag/v0.1.0
