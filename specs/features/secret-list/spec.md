---
id: SECRET-LIST
title: Common token files on the secret list
status: active
owner: akmamun
app: [cli, action]
code: [plugin/cli/src/specone/secrets.py, plugin/cli/src/specone/guard.py, plugin/cli/src/specone/init.py, plugin/cli/src/specone/validate.py, review/src/specone_review/secrets.py]
test: make -C ../.. test-spec SPEC=SECRET-LIST
tests: [plugin/cli/tests/, review/tests/]
depends_on: [CLI-PROJECT, SECRET-GUARD, PLUGIN-BASE, REVIEW-HARDEN, AUDIT-PRIVATE, SKILL-TRIM]
last_reviewed: 2026-12-24
---

# Common token files on the secret list

## Purpose

specone keeps agents away from secret files: no specone command opens them, the Claude Code hook refuses agent tool calls that name them, review diffs leave them out, and `specone init` writes Claude Code deny rules for them. The list has 12 patterns today. It misses token files that secret scanners, `.gitignore` templates and other AI tools cover. Examples are git and package manager logins, Terraform variables and state, the PostgreSQL password file, Docker and Kubernetes logins, Java key stores, and the `.ssh/`, `.aws/` and `secrets/` folders. It also blocks `.env.example`, which holds no secrets and tells an agent which settings a project needs. Projects cannot add their own files, as Cursor, Kiro, Aider and Claude Code allow. This spec grows the built-in list and allows the three example env files. It also adds a `[secrets] files` setting, and the docs say plainly what the hook does and does not block.

## Users and scenarios

- A developer with `.git-credentials`, `terraform.tfvars` or `terraform.tfstate` in the project runs `/specone:spec`; no agent reads them, and the review diff leaves them out.
- specone's commands, and agents in tools without deny rules, read `.env.example` to learn which settings the app needs; `.env.local` stays refused. In Claude Code the read works after the user narrows the `Read(.env.*)` rule; init warns about it.
- A team keeps certificates in `certs/`; it adds `"certs/"` to `[secrets] files`, and agents can no longer read that folder.
- A team tracks a `pip.conf` with only a mirror URL; it adds `"!pip.conf"`, so specone and the hook allow that one file and every other `pip.conf` stays refused. In Claude Code the user also narrows the `Read(pip.conf)` rule; init warns about it.
- A developer asks an agent to read `~/.ssh/config` or `~/.kube/config`; the hook refuses and says the user must handle it.

## Expected outcome

| Measure | Before | After |
|---|---|---|
| Built-in secret patterns | 12 | 34 (27 here, 7 more from SECRET-LIST-MORE) |
| Token files and folders of this spec an agent can open with Claude Code file tools (plugin on) | 15 | 0 |
| Deny rules `specone init` writes for the built-in list | 24 | 54 |
| Example env files (`.env.example`, `.env.sample`, `.env.template`) readable by specone and the hook | 0 | 3 |
| Project-specific secret files a team can add | 0 | any, through `[secrets] files` |
| Ordinary `config.json` and `config` files refused | 0 | 0 |
| Route skill size (SKILL-TRIM-AC01 limit 56,915 bytes) | 53,445 | under the limit |

## Requirements

- When any specone command lists, reads or diffs project files, the system shall treat a file that the built-in list or the project's `[secrets] files` matches as a secret file.
- When a file is `.env.example`, `.env.sample` or `.env.template`, the system shall not treat it as secret because of `.env.*`.
- When a `[secrets] files` entry starts with `!`, the system shall allow only the exact project file it names.
- If `[secrets] files` is invalid or the config cannot be read, then the system shall still apply the built-in list and allow nothing extra.
- When an agent's tool call names a secret file, the system shall refuse it as it refuses the other secret files.
- When `specone init` sets up Claude Code, the system shall add Read and Edit deny rules for the built-in list and the project's added entries, and keep every other rule.
- When the docs describe secret files, the system shall say the hook blocks agent tool calls, not every process, and name the host's sandbox for full blocking.

## Acceptance criteria

### SECRET-LIST-AC01: The built-in list holds the new name patterns

- **Given** `plugin/cli/src/specone/secrets.py`
- **When** the unit tests read `DENYLIST`
- **Then** it holds today's 12 patterns in today's order, then `.yarnrc.yml`, `.git-credentials`, `pip.conf`, `pip.ini`, `*.tfvars`, `*.tfstate`, `.pgpass`, `.dockercfg`, `.docker/config.json`, `.kube/config`, `*.jks`, `*.keystore`, `.ssh/`, `.aws/` and `secrets/`, then SECRET-LIST-MORE-AC01's seven patterns, in that order (34 patterns)
- **And** no other CLI module holds its own copy of these names: the hook, the deny rules, the walker, the readers and the diff filters all use `DENYLIST` through one matcher
- **And** the matcher says secret for `.yarnrc.yml`, `.git-credentials`, `pip.conf`, `pip.ini`, `prod.tfvars`, `prod.auto.tfvars`, `terraform.tfstate`, `.pgpass`, `.dockercfg`, `app.jks` and `release.keystore`, also in other case (`PIP.CONF`, `Prod.TFVARS`)
- **And** it says not secret for `pip.config`, `variables.tf`, `prod.tfvars.example`, `config.json`, `config`, `jks.txt`, `keystore.md` and `secrets.py`

### SECRET-LIST-AC02: Example env files are allowed

- **Given** files named `.env.example`, `.env.sample`, `.env.template`, `.ENV.Example`, `.env`, `.env.local`, `.env.production`, `.env.example.local`, `.env.examples` and `app/.env.sample`
- **When** the matcher checks each one
- **Then** `.env.example`, `.env.sample`, `.env.template`, `.ENV.Example` and `app/.env.sample` are not secret, and the other five are
- **And** the exception is fixed in code, applies only to the built-in `.env.*` pattern, and a `[secrets] files` entry that matches one of the three still makes it secret

### SECRET-LIST-AC03: Path and folder patterns match only inside that folder

- **Given** a project root and the paths `.docker/config.json`, `deploy/.KUBE/Config`, `.ssh/config`, `infra/.aws/config`, `k8s/secrets/db.yaml`, `secrets/a/b/token.txt`, and outside the project `~/.ssh/known_hosts` and `C:\Users\u\.kube\config`
- **And** the paths `config.json`, `docker/config.json`, `.docker/sub/config.json`, `.docker/config.json.bak`, `.kube/config.yaml`, `ssh/config`, `src/secrets.py`, `my-secrets/x.txt` and a file named `secrets`
- **When** the matcher checks each path (root-relative or absolute, `/` or `\` separators)
- **Then** every path of the first list is secret and every path of the second is not
- **And** a pattern with an inner `/` (`.docker/config.json`) matches the path's last parts exactly, ignoring case; a pattern ending in `/` matches any file whose folder parts include that folder, at any depth
- **And** for a file inside the project, only the folder parts below the project root count. So a project at `/srv/secrets/app` is not secret as a whole. For a file outside the project, every folder part counts.
- **And** when no folder above the file holds `.specone/config.toml`, the current folder (`cwd`) is the project root for this rule; above it, every folder part counts, and that over-match is accepted
- **And** a bare file name never matches a path or folder pattern
- **And** every CLI caller that checks a file passes its path, not only its name

### SECRET-LIST-AC04: Projects add or allow files with `[secrets] files`

- **Given** `.specone/config.toml` with `[secrets] files = ["certs/", "*.secret.txt", "/config/prod.yaml", "!pip.conf", "!tools/.env.ci"]`
- **When** any specone command or the hook checks files
- **Then** files under any `certs/` folder, files named like `*.secret.txt`, and `config/prod.yaml` (anchored to the project root by the leading `/`) are secret; `deploy/config/prod.yaml` is not
- **And** the root `pip.conf` and `tools/.env.ci` are not secret; `app/pip.conf` and `tools/.env.prod` still are
- **And** entries use gitignore-style patterns: `*`, `?`, `[...]` and `**`; a trailing `/` means a folder; a leading `/` or an inner `/` anchors the pattern to the project root; matching ignores case
- **And** a `!` entry must be one root-relative file path with no glob character, no `..`, no leading `/` and no trailing `/`; it allows only that exact file
- **And** a `!` entry can never allow a key-type file: a path that matches `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa*` or `id_ed25519*`, or that has `.ssh` as a folder part (owner decision 2026-12-23)
- **And** the rules apply in order: the built-in list first, then the entries as written, and the last entry that matches a file decides; so `["!pip.conf", "pip.conf"]` leaves the root `pip.conf` secret
- **And** with no `[secrets]` table, or `files = []`, only the built-in list applies

### SECRET-LIST-AC05: A bad or unreadable setting fails safe

- **Given** `[secrets] files` set to a value that is not a list of strings, or with an empty entry, a line break or NUL, an entry longer than 256 characters, more than 200 entries, or a `!` entry that breaks AC04's rules (`"!*.key"`, `"!.env.*"`, `"!../x"`, `"!/abs"`, `"!certs/"`, `"!deploy/server.pem"`, `"!.ssh/config"`)
- **When** `specone validate`, `specone init`, `specone findings scope`, `specone audit` or the hook runs
- **Then** `specone validate` reports the error `secrets_config_invalid`, naming the first bad entry and the rule it breaks, for example "[secrets] files: `!*.key` is not allowed: `!` takes one exact file path, so a pattern can never open every matching secret file"; for a key-type file, "[secrets] files: `!deploy/server.pem` is not allowed: `!` never opens a key file (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa*`, `id_ed25519*` or a file under `.ssh/`)"
- **And** `specone init`, `findings scope` and `audit` add the warning `secrets_config_invalid` with the same message and go on
- **And** while any entry is bad, the built-in list and every valid adding entry still apply. No `!` entry applies, so a bad value never opens a file.
- **And** the hook, given a project whose `.specone/config.toml` is missing, unreadable, a symlink, larger than 1 MB or not valid TOML, uses the built-in list only, prints nothing extra and exits 0 for calls that name no secret file
- **And** the other commands handle a missing or invalid config file as they do today
- **And** a `[secrets]` value that is not a table is reported as `secrets_config_invalid`, with the same fail-safe rule
- **And** matching an entry takes time linear in the path and pattern length (as Git's wildmatch), so no pattern within the 256-character limit can make a check slow; the Action does not apply an entry over the limit
- **And** an adding entry never applies to `.specone/` or to `spec.md`, `design.md`, `state.json` and `review.sarif` under `specs_dir`, so specone keeps working; `specone validate` warns `secrets_entry_ignored` naming the entry (for example `"*.md"` or `"specs/"`)

### SECRET-LIST-AC06: The hook refuses the new files

- **Given** a Claude Code session with the specone plugin in a project with AC04's config
- **When** an agent calls Read, Edit, Write, MultiEdit or NotebookEdit on `.git-credentials`, `infra/prod.tfvars`, `terraform.tfstate`, `~/.ssh/config`, `~/.kube/config` or `certs/server.crt`; or a Grep `glob` or Glob `pattern` names `pip.conf`, `.kube/config`, `**/.docker/config.json` or `secrets/`; or a Bash command names `~/.aws/config`, `.docker\config.json`, `.kube/config*`, `k8s/secrets/db.yaml` or `release.keystore` as a word
- **Then** `specone guard` refuses each call with today's deny reason; the reason names the matched file or path (`.kube/config`, `.ssh/config`), never only `config`
- **And** the hook checks each whole value with the path and folder rules, not only its last part, and strips a trailing glob as it does for `.env*`
- **And** a file tool `file_path`, a Grep `path` or a Bash word that resolves from `cwd` to a file allowed by a `!` entry is allowed; a Grep `glob` or Glob `pattern` with no `/` (such as `pip.conf`) stays refused, because it also reaches `app/pip.conf`
- **And** a Bash command longer than the hook's word-split limit that names `certs/server.crt` is refused: the candidate pieces and glob samples include the project's adding entries
- **And** an agent's Edit, Write or MultiEdit call on `.specone/config.toml` whose new text contains `secrets`, and a Bash command that writes `.specone/config.toml` (a redirect, `tee`, `sed -i`, or a `cp` or `mv` target, as HUMAN-ONLY-AC06 detects for `state.json`), is refused with a reason saying the user changes `[secrets]` themselves; an Edit, Write or MultiEdit of this or another project's `.specone/config.toml` whose parsed `[secrets]` value stays the same is allowed, and one of a config the hook cannot read (a link, too large, not TOML) is refused
- **And** a Read of a link named `notes.txt` that points to `~/.ssh/id_x` is refused (the link target is checked, as today); a file tool path or a Bash word that leads through a link to a secret folder (`public/a.crt` where `public` links to `certs/`) is checked with its links resolved and refused
- **And** a Read of `.env.example`, `config.json`, `docker/config.json`, `src/secrets.py`, the root `pip.conf` (allowed by `!pip.conf`) `cat pip.conf` from the project root, and `cat package.json` are allowed with no output and exit 0
- **And** the hook finds the project from the call's `cwd` (the nearest folder with `.specone/config.toml`), reads only the hook input and that one file (and, for an edit of another project's config, that config, read the same way), and starts no process (SECRET-GUARD-AC03)

### SECRET-LIST-AC07: Diffs, reviews and CLI reads leave secret files out

- **Given** a spec branch that changes `src/app.py`, `config.json`, `.env.example`, `.git-credentials`, `infra/prod.tfvars`, `.docker/config.json`, `.aws/config`, `k8s/secrets/db.yaml` and `certs/a.crt` (AC04's config)
- **When** `specone findings scope <ID> --json` builds the review diff, and the review Action builds its model request for the same changes
- **Then** the six secret files appear only as left-out secret paths, as `.env` does today, and none of their lines is in the diff or the request; `src/app.py`, `config.json` and `.env.example` are in both
- **And** `review/src/specone_review/secrets.py` holds the same 34 patterns in the same order, with the same `.env` example exception and path and folder rules, and the test that keeps both lists equal passes
- **And** the Action applies the adding entries of `[secrets] files` from both the base branch config and the head config (their union), and never a `!` entry, so a pull request can neither remove an entry nor add an allow to send a secret file to the model provider
- **And** when an adding entry that only the head config has hides changed files that neither the built-in list nor a base entry hides, the Action still leaves them out and reports one deterministic major finding per such entry, on its config line, naming the entry and the hidden files (count and paths, never their contents)
- **And** for a project with npm, pnpm and Python apps that has `.yarnrc.yml`, `pip.conf`, `pip.ini` and `.aws/config`, `specone context`, `specone map`, `specone knowledge` and `specone audit` open none of these files (a test fails on any `open` of one), and the audit result equals the result without them
- **And** a lockfile, manifest or registry setting file a user entry makes secret is never opened by `specone audit`. A setting file is treated as unreadable, so its packages are withheld (AUDIT-PRIVATE fail-safe rule). A lockfile or manifest is treated as absent.
- **And** `specone audit` opens no `.env` file, the example env files included
- **And** a CLI read checks the path as given and with its links resolved, so a file reached through a link to a secret folder is never opened

### SECRET-LIST-AC08: init writes deny rules for the list and the added entries

- **Given** a project set up for Claude Code (`specone init --tools claude`, or a `.claude/` folder exists) with AC04's config
- **When** `specone init` runs
- **Then** `.claude/settings.json` `permissions.deny` gets `Read(<rule>)` and `Edit(<rule>)` for each built-in pattern in list order, then for each adding entry in config order; no rule is written for a `!` entry, nor for an adding entry that would hide specone's own files (the `secrets_entry_ignored` case of AC05, such as `*.md`), which gets only that warning
- **And** a name pattern is written as it is; a path pattern as `**/<pattern>` (`Read(**/.docker/config.json)`); a folder pattern as `**/<folder>/**` (`Read(**/.ssh/**)`, `Read(**/certs/**)`); an anchored entry as `/<path>` relative to the project (`Read(/config/prod.yaml)`)
- **And** on a project set up with today's 24 rules, a re-run appends only the missing rules at the end; the user's own rules, their order and every other setting are kept, a rule the user already has is not added twice, and another run changes nothing
- **And** init never removes a deny rule, also when the user removes a config entry
- **And** when a file allowed by the `.env` example exception or a `!` entry exists and a deny rule in the settings still matches it (such as `Read(.env.*)` for `.env.example`), init adds one warning `secret_allow_denied` per file naming the file and the rule, because Claude Code deny rules have no exceptions; the rule is kept, as the safe default (owner decision 2026-12-23)
- **And** a settings file that is not valid JSON is left as it is with `claude_settings_invalid`, as today

### SECRET-LIST-AC09: Skills, agents and docs name the list and its limits

- **Given** the `shared:secret-files` block (PLUGIN-BASE), the secret-file line of every agent in `plugin/agents/`, their portable copies under `plugin/cli/src/specone/templates/`, `docs/install.md` "Secret files", `docs/security.md`, `docs/guide.md` and `plugin/cli/ARCHITECTURE.md`
- **When** the unit tests read them
- **Then** the block and every agent line name the 34 built-in patterns in list order, the three allowed example env files, and "the `[secrets] files` entries in `.specone/config.toml`"; the block stays one exact copy in every skill (PLUGIN-BASE-AC06)
- **And** `docs/install.md` lists the same patterns, the exception and the setting, and says a tracked file with no secret (such as `pip.conf`) stays refused until the project allows it with `!<path>`
- **And** `docs/security.md` gets a "Secret files" section: the hook refuses the agent's file tools and the shell commands it can check; it is not an OS-level block, so a script or a program the agent starts can still open a file; for that, use the host's sandbox (in Claude Code, `sandbox.filesystem.denyRead`); it still says specone never reads `.npmrc`, `.yarnrc.yml` or `pip.conf`
- **And** `docs/guide.md` has a `[secrets] files` row in the config table, with AC04's pattern rules and AC05's failure rule
- **And** the README "Secrets stay out" line says "keys, credentials and token files"
- **And** the five route skills stay under the SKILL-TRIM-AC01 limit

## Constraints and non-goals

- Owner scope (2026-12-23): the 11 token files first approved, plus `*.tfstate`, the folders `.ssh/`, `.aws/` and `secrets/`, the three allowed example env files, and the `[secrets] files` key. Not added, by owner decision: `secret*`, `*.json`, `*.yaml`, `.htpasswd`, `*.ovpn`.
- Evidence (read 2026-12-23): the list is `DENYLIST` in `plugin/cli/src/specone/secrets.py:20-33`; `is_secret` matches the lower-case name only (`secrets.py:208-218`); the hook takes the last path part (`guard.py:75-94`) and builds its samples and candidate words from `DENYLIST` (`guard.py:58-72`); the hook reads only stdin today (`guard.py:962-999`); init builds `Read`/`Edit` rules from `DENYLIST` (`init.py:814-822`) and appends missing ones (`init.py:897-905`); the Action's copy is `review/src/specone_review/secrets.py:14-27`, kept equal by `review/tests/test_review_secrets.py`; config is read by `load_config` (`project.py:59-86`); a list setting is checked like `[audit] private_packages` (`audit.py:193-221`); callers pass `path.name` in `context.py`, `findings.py`, `map.py`, `knowledge.py` and `audit.py`.
- One matcher: the CLI's list and rules live in `secrets.py`; every caller, the hook and init use it. The Action keeps its mirror because it never imports the CLI (REVIEW-HARDEN-AC01).
- Standard: the pattern style follows `.gitignore`, as do Claude Code permission rules, Cursor's `.cursorignore`, Kiro and Aider's ignore files. `!` re-includes as in `.gitignore`, but only for one exact file. `!*.key` is refused, not warned, so a broad pattern can never open every key file without notice (AC05).
- Order: built-in first, then entries in order, last match wins (gitignore rule). The `.env` example exception is part of the built-in step.
- Agent edits: `[secrets]` is the user's setting. The hook refuses agent writes that touch it (AC06), so an agent or an injected prompt cannot add `!.env` and then read `.env`. Skills already tell agents never to edit the config by hand.
- `!` on key files (owner decision 2026-12-23): `!` never allows a key-type file (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`, `*.keystore`, `id_rsa*`, `id_ed25519*`, files under `.ssh/`); such an entry is invalid (AC04, AC05). Token-config files such as `pip.conf`, `.env.*` and `*.tfvars` can be allowed one path at a time.
- Fail safe: any bad entry turns off every `!` entry until it is fixed; adding entries still apply. The hook never fails a session over the config (SECRET-GUARD-AC03); it only reads a regular file of at most 1 MB.
- Path patterns are matched on the path's last parts after `\` becomes `/`. A project whose root folder is itself named `.docker` has its root `config.json` refused; that over-match is safe.
- Deny rule forms follow Claude Code's permission syntax: a bare name matches at any depth, `**/` reaches any folder, `/path` is relative to the project. The plan checks these against the current permissions docs (CLAUDE.md rule 8) before building. Deny rules cover the project only; home files (`~/.ssh/config`) are covered by the hook (AC06); init writes no `~/` rules.
- Claude Code deny rules have no exceptions, so `Read(.env.*)` still refuses `.env.example` in Claude Code until the user removes or narrows that rule; init keeps the rule and warns `secret_allow_denied` (AC08). This is the safe default the owner chose on 2026-12-23; leaving the rule out would open `.env.*` files in Claude Code projects without the plugin. Other tools and specone's own commands follow the exception.
- Case: matching ignores case on every OS, as today (Windows and macOS disks ignore case). On Linux `PIP.CONF` is also refused; that over-match is safe.
- Folders named like a name pattern: a folder `pip.conf/` or `x.keystore/` is not a file; files inside it are not secret by name, but the hook refuses a path or word that names the folder itself, as it does for `.env/` today. A file named `secrets` is not a folder and is not secret.
- Symlinks: the walker and readers already skip links, and the hook checks a file tool's link target (SECRET-GUARD); the new patterns get the same handling. Readers and the hook (file tools and Bash words) also match the path with its links resolved, so a link to a secret folder leads nowhere (review F13).
- A tracked file with no secret (`pip.conf`, `terraform.tfvars`, `debug.keystore`) stays refused until the project adds `!<path>`; the docs say so. No other opt-out.
- Best effort, as SECRET-GUARD says: `cd ~/.docker && cat config.json`, a glob inside a path pattern (`.docker/c*.json`, `*/config.json`), or a bare word `secrets` (without `/`) is not caught by the hook; the host's sandbox is the hard limit, and docs/security.md says so (AC09).
- This repo: `evals/mass/fixtures/secrets/` becomes secret under the new `secrets/` folder rule; it is renamed to `evals/mass/fixtures/secret-values/` and its references updated, so the mass eval still reads it.
- Skill text: the block lists the patterns. A short "and other token files (see docs/security.md)" was rejected: `docs/` is not in the user's project, and portable copies in other tools have no hook, so the model must see the names. The block grows by about 300 bytes per skill (about 1,500 for the route), inside the SKILL-TRIM limit.
- Audit: `.yarnrc.yml`, `pip.conf` and `pip.ini` were never read (AUDIT-PRIVATE, PRIVATE-REGISTRY); AC07 keeps that true.
- Tests name their AC IDs (`test_SECRET_LIST_AC03_...`). Test files hold secret names only as text in code; fixtures are built in temp folders, never committed as real secret-named files.
- Amends, each through `specone amend` and the owner's approval once this spec is approved: CLI-PROJECT-AC03 (its "exactly" list), its Constraint "Patterns match the file name only" and its Glossary entries Denylist and Pattern; the PLUGIN-BASE `shared:secret-files` block; SECRET-GUARD-AC01 and AC02 (path and folder rules, `[secrets] files`), SECRET-GUARD-AC03 (the hook also reads `.specone/config.toml`), its Constraints "No opt-out flag in this version" (now `!<path>` only) and "the hook adds no list of its own" (it adds the project's `[secrets] files`), SECRET-GUARD-AC04 (rule forms and added entries) and its 2026-12-05 answer that kept `.env.example` and `.env.sample` blocked (owner reversed it 2026-12-23); REVIEW-HARDEN-AC08 (the mirror holds the new rules and reads adding entries from base and head); HUMAN-ONLY-AC06 (the hook also refuses agent writes of `[secrets]` in `.specone/config.toml`); the AUDIT-PRIVATE Constraint naming `.env*` (now `.env` and `.env.*`; audit still opens no example env file). Each has a History line now.
- Not in scope: `.git/config` with tokens, other kubeconfig names, secret values inside ordinary files (masking already covers known token formats), and a user setting that removes a built-in pattern as a whole. Adding them is a later proposal.
- No new dependency, no network call, no change to secret value masking.

## Glossary

- **Secret list**: `DENYLIST` in `plugin/cli/src/specone/secrets.py` plus the project's `[secrets] files`; files that match are never opened by specone or an agent.
- **Name pattern**: a list entry with no `/`, such as `*.tfstate`; it matches the file name at any depth.
- **Path pattern**: a built-in entry with an inner `/`, such as `.kube/config`; it matches a file only directly inside a folder of that name. (A user entry with a `/` is anchored instead.)
- **Anchored entry**: a `[secrets] files` entry with a leading or inner `/`; it matches from the project root only.
- **Matcher**: the one function in `secrets.py` that decides whether a path is secret.
- **Example env files**: `.env.example`, `.env.sample` and `.env.template`.
- **Project root**: the nearest folder above a file that holds `.specone/config.toml`.
- **Folder pattern**: a list entry ending in `/`, such as `.ssh/`; it matches every file inside that folder, at any depth.
- **Adding entry / `!` entry**: a `[secrets] files` entry that adds a pattern, or one that starts with `!` and allows one exact file.
- **Token file**: a config file that often holds a login token or password, such as `.git-credentials`.
- **Deny rule**: a `permissions.deny` entry in `.claude/settings.json`, such as `Read(.env)`.
- **Route skills**: the five quick-lane skills: spec, implement, review, verify and done (SKILL-TRIM).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner scope 2026-12-23: add the usual token files to the secret list).
- 2026-12-23: Spec review applied: CLI-PROJECT and SECRET-GUARD-AC04 amends, hook checks whole Glob/Grep values and names folder patterns in its reason, trailing globs, audit check folded in.
- 2026-12-23: Owner scope 2026-12-23 after a standards check: `*.tfstate`, `.ssh/`, `.aws/` and `secrets/` folders, allowed example env files, the `[secrets] files` key, and honest docs on what the hook blocks.
- 2026-12-23: Second spec review applied: agent writes of `[secrets]` refused, Action uses base and head entries, `!` allows only resolved paths in the hook, audit fail-safe for setting files, protected specone files, folder rule without a project, long commands, amend list, glossary.
- 2026-12-23: Owner answers 2026-12-23: init keeps deny rules and warns `secret_allow_denied` (safe default); `!` never allows a key-type file.
- 2026-12-23: SECRET-LIST-MORE (draft) adds seven token-file patterns (`*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`, `postgresql/pgpass.conf`, `.yarnrc`, `.s3cfg`), so the list grows from 27 to 34; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST-MORE is approved.
- 2026-12-23: AC05 (review F12): an entry longer than 256 characters is `secrets_config_invalid`; entries match in linear time, in the CLI and the Action (owner decision 2026-12-23).
- 2026-12-23: AC06, AC07 (review F13): readers and the hook resolve links before matching, so a file reached through a link to a secret folder is refused (owner decision 2026-12-23).
- 2026-12-23: AC06 (review F15): an edit of another project's `.specone/config.toml` that keeps its parsed `[secrets]` value is allowed, as for this project's config; the hook reads that config the same safe way (owner decision 2026-12-23).
- 2026-12-23: AC08: an adding entry that would hide specone's own files (`secrets_entry_ignored`, such as `*.md`) gets no deny rule, only the warning; the code already did this (owner decision 2026-12-23).
- 2026-12-23: Front matter `test` is now `make -C ../.. test-spec SPEC=SECRET-LIST` (`make check` has no target in `plugin/cli`). The red evidence for this spec is the test-first commit 2df0c16c: the recorded red run used a command that could not run.
- 2026-12-23: AC01, AC07, AC09, Expected outcome and "Not in scope" amended by SECRET-LIST-MORE: the list holds 34 patterns; two names leave AC01's not-secret list and the seven new files leave "Not in scope".
- 2026-12-23: SECRET-LIST-AC01, SECRET-LIST-AC05, SECRET-LIST-AC06, SECRET-LIST-AC07, SECRET-LIST-AC08, SECRET-LIST-AC09 amended: AC05 pattern bound and linear matching (F12), AC06/AC07 links resolved (F13), AC06 other project config edits (F15), AC08 ignored entries get no deny rule, AC01/AC07/AC09 amended by SECRET-LIST-MORE (owner decisions 2026-12-23)
- 2026-12-23: SECRET-LIST-AC07 amended: AC07: audit 2026-12-23 (owner decision): a head-only [secrets] files entry that hides changed files is still applied, and the Action reports a deterministic major finding naming the entry and the hidden files.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-secret-list.md.
