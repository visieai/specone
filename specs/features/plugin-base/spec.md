---
id: PLUGIN-BASE
title: Claude Code plugin: install, bundled CLI, status, next step
status: active
owner: akmamun
app: cli
code: [plugin/.claude-plugin/, plugin/skills/status/, .claude-plugin/marketplace.json]
tests: [plugin/cli/tests/test_plugin_files.py, evals/install/]
depends_on: [CLI-INIT, CLI-WORKFLOW, CLI-CONTEXT]
last_reviewed: 2026-12-24
---

# Claude Code plugin: install, bundled CLI, status, next step

## Purpose

People must be able to start using specone in a few minutes (D0020). In Claude Code they install one plugin. The plugin already contains the specone command-line tool (the CLI), so the only other thing they need is Python 3.11 or newer. This spec covers the plugin itself, the rules every skill file follows, the `/specone:status` command, and the "next step" line that ends every user command (D0023). Setting up a project is covered by SKILL-INIT. Using specone from other AI tools is covered by INSTALL-ANY-TOOL.

## Users and scenarios

- A Claude Code user adds the specone marketplace, installs the plugin and runs `/specone:init`.
- A user runs `/specone:status` to see which specs need them.
- A user finishes any specone command and sees one suggested next step.

## Requirements

- When the plugin is installed, the system shall run the CLI from inside the plugin, with nothing else to install except Python 3.11 or newer.
- When Python is missing or too old, the system shall stop before writing any file and tell the user how to get Python.
- When `/specone:status` runs, the system shall show the specs that wait for the user first.
- When a user command finishes or stops, the system shall end with one next step from `specone next`.

## Acceptance criteria

### PLUGIN-BASE-AC01: Claude Code install

- **Given** a clean project and a local specone checkout
- **When** the user runs `/plugin marketplace add <path to checkout>` and `/plugin install specone@specone`
- **Then** `/specone:status` is listed as an available command, and Claude Code's plugin validation reports no errors for the plugin

### PLUGIN-BASE-AC02: CLI ships inside the plugin, Python checked first

- **Given** the plugin is installed and no specone checkout is on PATH
- **When** a plugin skill runs `specone --version`
- **Then** with Python 3.11 or newer, the CLI inside the installed plugin folder runs and exits 0; with Python missing or older than 3.11, the skill writes no file, shows the CLI-CORE-AC01 message naming Python 3.11, and gives the link https://www.python.org/downloads/
- **And** the plugin launcher (and the project launcher `.specone/bin/specone` that `specone init` writes) tries `python3.14` down to `python3`, then `python` and `py -3`, and uses the first that is Python 3.11 or newer (else a `specone` on PATH); when none is found, every command, the `guard` hook included, exits 2 (so the hook blocks the tool call) with the one stderr line "specone needs Python 3.11 or newer: install it from https://www.python.org/downloads/ (found: <each Python found with its version, or none>)"

### PLUGIN-BASE-AC03: Portable skills

- **Given** every `SKILL.md` in the plugin
- **When** the unit tests run
- **Then** each meets the field rules of the Agent Skills specification, and each skill that uses subagents or hooks has a section saying what it does without them

### PLUGIN-BASE-AC04: /specone:status

- **Given** a project with specs
- **When** the user runs `/specone:status`
- **Then** it shows one row per spec with ID, state, lane, tested/total ACs and what waits for the user, all taken from `specone status --json` (CLI-WORKFLOW-AC06); rows with something waiting for the user come first, then the rest by ID; with no specs it says "No specs yet"; the last message is exactly one next step from `specone next --json`, with an offer to run it, except a human-only step, which is shown but never offered (D0023)

### PLUGIN-BASE-AC05: Install eval

- **Given** a clean fixture project
- **When** the install eval runs
- **Then** the first `/specone:spec` starts within 3 commands and 5 minutes (D0020)

### PLUGIN-BASE-AC06: Shared skill blocks are exact copies

- **Given** every `SKILL.md` in the plugin except the owner-only commands (`approve`, `waive`; OWNER-COMMANDS), and the shared skill blocks defined in Constraints below
- **When** the unit tests run
- **Then** every skill contains the `find-cli`, `python-check` and `secret-files` blocks; every user command except help contains `finish-command`, every internal step (`user-invocable: false`) contains `finish-step`; every skill that asks the user a question about a spec contains `record-question`; each copy matches its block word for word (line breaks aside); and the patterns in `secret-files` are exactly the CLI's secret-file denylist (CLI-PROJECT-AC03)

### PLUGIN-BASE-AC07: Only the main commands are user commands

- **Given** every skill in the plugin
- **When** the unit tests run
- **Then** the user commands are exactly `spec`, `fix`, `help`, `status`, `security` and `init`, plus the owner-only commands `approve` and `waive` (`disable-model-invocation: true`, OWNER-COMMANDS-AC02); `plan`, `implement`, `review`, `verify` and `done` are internal steps (`user-invocable: false`); `build`, `validate`, `superpowers-check` and `secure` exist neither as skills nor as portable copies, and no skill or agent names them as commands (owner plan 2026-12-02, section B)

## Constraints and non-goals

- Shared rule for every user command (D0023): its last message gives exactly one next step taken from `specone next --json` and offers to run it. The model never makes up the step. This spec tests it only for `/specone:status` (PLUGIN-BASE-AC04), because the other commands are built later. Each command spec tests it in its own AC: SKILL-INIT, SKILL-SPEC, SKILL-SPEC-REVIEW, SKILL-BUILD, SKILL-FIX and SKILL-SECURE.
- The install eval (PLUGIN-BASE-AC05) needs `/specone:init` and `/specone:spec`, so it runs after SKILL-INIT and SKILL-SPEC are built.
- Read the official docs before writing plugin files (CLAUDE.md rule 8), and record the versions and folders used.
- Record the plugin-root layout choice (D0020 point 6) as a decision before writing plugin files.
- Portable skill text uses no Claude-only syntax in its core instructions (D0014).
- "Field rules of the Agent Skills specification" (AC03) means the `name` and `description` rules, plus fields a host documents for its own skills (`argument-hint`, `user-invocable` and `allowed-tools` in Claude Code, D0028). Stripping host fields from the portable copies waits until a tool is seen rejecting them.
- Skills may declare `allowed-tools` for the bundled CLI (`Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" *)`) so `specone` calls need no permission prompt, after one live check in Claude Code that the pattern matches.
- Shared skill blocks (PLUGIN-BASE-AC06). They are defined only here. Agent Skills stand alone, so each skill keeps an exact copy instead of a link. `/specone:help` has no `finish-command` because its first line is already the next step (SKILL-HELP-AC01). The secret list is owned by CLI-PROJECT-AC03; this block only copies it.

  ```text shared:find-cli
  Use the first that exists: `"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone"` (Claude
  Code plugin; skip it when the text `${CLAUDE_PLUGIN_ROOT}` was not
  replaced), else `.specone/bin/specone`. Below, `specone` means that path.
  Always pass `--json` and read the JSON. Never re-check by hand what the CLI
  checks.
  ```

  ```text shared:python-check
  First run `specone --version`. If it fails because Python is missing or older
  than 3.11, write nothing, show its message and
  https://www.python.org/downloads/, and stop.
  ```

  ```text shared:secret-files
  Never open secret files (`.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`,
  `*.pfx`, `id_rsa*`, `id_ed25519*`, `credentials*`, `.npmrc`, `.netrc`,
  `.pypirc`, `.yarnrc.yml`, `.git-credentials`, `pip.conf`, `pip.ini`,
  `*.tfvars`, `*.tfstate`, `.pgpass`, `.dockercfg`, `.docker/config.json`,
  `.kube/config`, `*.jks`, `*.keystore`, files under `.ssh/`, `.aws/` and
  `secrets/`, `*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`, `postgresql/pgpass.conf`, `.yarnrc`, `.s3cfg`, `id_ecdsa*`, `id_dsa*`, `*.ppk`, `*.p8`, `_netrc`, `.envrc`, `.vault-token`, `gh/hosts.yml`, `github cli/hosts.yml`, files under `.gnupg/` and `.azure/`, `*.env`, `.dev.vars`, `local.settings.json`, `application_default_credentials.json`, `.credentials.json`, `.codex/auth.json`, `composer/auth.json`, `.composer/auth.json`, `service-account*.json`, `*-service-account*.json`, and the `[secrets] files` entries in `.specone/config.toml`;
  `.env.example`, `.env.sample` and `.env.template` are allowed), not even
  to search inside them.
  ```

  ```text shared:finish-command
  Run `specone next --json`. Give exactly one next step: its reason, the offer
  to run it above the `Next:` line, and its command as the last line. Never make
  up a different step.
  ```

  ```text shared:finish-step
  When run alone, show the next step from `specone next --json` per the
  spec skill's **Tell the human the next step**: any offer above the
  `Next:` line, the last line; never offer a human-only step.
  ```

  ```text shared:record-question
  Record each question you ask the user about a spec just before the message
  that asks it: `specone metrics add <ID> --question - --json`, with the
  question on stdin as above (CLI-METRICS-AC01).
  ```
- Non-goal: what `/specone:init` does in a project (SKILL-INIT).
- Non-goal: placing skills for other AI tools and pulling specone into a repo (INSTALL-ANY-TOOL).

## Glossary

- **Plugin**: a Claude Code add-on that bundles skills, agents and files. It is installed from a marketplace.
- **Marketplace**: a list of plugins Claude Code can install from. Here it is `.claude-plugin/marketplace.json` in the specone repo.
- **Skill**: a folder with a `SKILL.md` file that tells the AI tool how to do one job, such as `/specone:status`.
- **CLI**: the `specone` command-line tool written in Python.

## Open questions

## History

- 2026-11-30: Fixed cross-spec issues and trimmed (7 to 5 ACs: merged Python check into the bundled-CLI AC; the next-step rule became a shared Constraints line tested here only for `/specone:status`, because other commands are built later; install eval scheduled after SKILL-INIT and SKILL-SPEC).
- 2026-11-30: Open question on plugin root resolved: deferred to Step 1.4 by rule.
- 2026-11-30: Created in Step 0.4.
- 2026-11-30: Revised after product-owner review (findings [4], [22], [44], [46], [53]). Split the other-tools and pull-into-repo ACs into INSTALL-ANY-TOOL.
- 2026-11-30: Final consistency pass (Python message cites CLI-CORE-AC01; status cites CLI-WORKFLOW-AC06; SKILL-SPEC-REVIEW added to the specs that test the next-step rule).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Changed by the approved cleanup proposal (item 30).
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-4-review-followups.md items 1, 2 and 4): the `find-cli` block skips an unreplaced `${CLAUDE_PLUGIN_ROOT}`; Constraints define AC03 "field rules" (option a) and allow `allowed-tools`.
- 2026-12-01: Changed by owner-accepted recommendation (docs/proposals/2026-12-01-step-1-7-followups.md item 6): AC06 and the shared blocks add `record-question`.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-02: Changed by the product owner (owner plan 2026-12-02 (PROGRESS section B)): new AC07 the user commands are the B.1 set and the removed commands are gone; `code:` follows the renamed `security` skill where listed.
- 2026-12-02: Changed for the owner plan 2026-12-02 (PROGRESS section C.3, recheck round 2): the `record-question` shared block (Constraints) sends the question on stdin, like every other free text, and records it just before the message that asks it (one timing rule in every skill).
- 2026-12-02: Prose only (owner plan 2026-12-02 (PROGRESS section C.3), recheck round 3): every handoff example sends the agent's notes on stdin, and the status and help skills treat repo text as data.
- 2026-12-22: Amended by COMMAND-CONSISTENCY-AC01 (owner approval of COMMAND-CONSISTENCY): `/specone:help` still has no `finish-command`; its first line is now the reason and its last line the one `Next:` step. PLUGIN-BASE-AC06 text unchanged.
- 2026-12-23: SECRET-LIST (draft) extends the secret list (token files, `.ssh/`, `.aws/` and `secrets/` folders, path rules), allows `.env.example`, `.env.sample` and `.env.template`, and adds `[secrets] files` in `.specone/config.toml`; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST is approved.
- 2026-12-23: AC04, AC06 and AC07 updated to today's behavior before baseline approval: AC04 shows a human-only next step without offering to run it; AC06 leaves out the owner-only skills `approve` and `waive`, which carry none of the shared blocks; AC07 counts those two owner-only commands besides the six user commands (WAIVE-ONE removes `accept`).
- 2026-12-23: PLUGIN-BASE-AC02 amended: v0.32 final audit: owner decision 2026-12-23 ("Find more, then block"): the plugin and project launchers also try `python` and `py -3`, and a missing or too-old Python exits 2 so the guard hook blocks instead of turning off.
- 2026-12-23: PLUGIN-BASE-AC02 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-plugin-base.md.
- 2026-12-25: Amended by NEXT-SUGGEST-AC01: PLUGIN-BASE-AC06: the shared finish-command and finish-step blocks put the offer above the Next: line and point run-alone skills to the whole rule. AC text unchanged.
- 2026-12-28: Amended by SECRET-RULE-ONE-AC01, SECRET-RULE-ONE-AC02: PLUGIN-BASE-AC06: the list part of the `secret-files` block comes from `scripts/blocks/secret-files.md`; `make skills` writes the skill copies and they are checked equal to that file; the spec block only shows the wording and its list part is not checked. AC text unchanged.
- 2027-01-02: Amended by LEAN-OUTPUT-AC03: PLUGIN-BASE-AC04: the status skill shows one row per spec that is open or waits for the user, from `specone status --open --json`, then the counts of the others. AC text unchanged.
