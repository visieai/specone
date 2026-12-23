---
id: SECRET-LIST-MORE
title: More token files on the secret list
status: draft
owner: akmamun
app: [cli, action]
code: [plugin/cli/src/specone/secrets.py, review/src/specone_review/secrets.py]
test: make check
tests: [plugin/cli/tests/, review/tests/]
depends_on: [SECRET-LIST, CLI-PROJECT, PLUGIN-BASE, SKILL-TRIM]
last_reviewed: 2026-12-23
---

# More token files on the secret list

## Purpose

SECRET-LIST grows specone's secret list to 27 patterns. It left out a few token files that the GitHub `.gitignore` templates and the tools' own docs name. These are Terraform variables in JSON, Terraform state backups, the Terraform CLI config, the Windows PostgreSQL password file, the yarn 1 config and the s3cmd config. Each can hold a password, an API token or cloud keys. This spec adds them to the same one list. Every SECRET-LIST mechanism then covers them: specone's own reads, the hook, review diffs, init deny rules, the review Action mirror and the skills block. Nothing else changes.

## Users and scenarios

- A developer keeps `prod.tfvars.json` and `terraform.tfstate.backup` in a Terraform project; no agent reads them, and the review diff leaves them out.
- A Windows developer asks an agent to read `%APPDATA%\postgresql\pgpass.conf`; the hook refuses.
- A yarn 1 project has a `.yarnrc` with an `_authToken`; agents and specone never open it.
- A developer asks an agent to `cat ~/.s3cfg` or `~/.terraformrc`; the hook refuses.

## Expected outcome

| Measure | Before (after SECRET-LIST) | After |
|---|---|---|
| Built-in secret patterns | 27 | 34 |
| Token files of this spec an agent can open with Claude Code file tools (plugin on) | 8 | 0 |
| Deny rules `specone init` writes for the built-in list | 54 | 68 |
| Ordinary files such as `config.json`, `variables.tf` and `.yarnrc.yaml` refused | 0 | 0 |

## Requirements

- When any specone command, the hook, init or the review Action checks a file, the system shall treat a file that one of the seven new patterns matches as a secret file.

## Acceptance criteria

### SECRET-LIST-MORE-AC01: The list holds the seven new patterns

- **Given** `plugin/cli/src/specone/secrets.py`
- **When** the unit tests read `DENYLIST` and call the matcher
- **Then** `DENYLIST` holds SECRET-LIST-AC01's 27 patterns in their order, then `*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`, `postgresql/pgpass.conf`, `.yarnrc` and `.s3cfg`, in that order (34 patterns)
- **And** the matcher says secret for `prod.tfvars.json`, `terraform.tfstate.backup`, `terraform.tfstate.1700000000.backup`, `.terraformrc`, `terraform.rc`, `.yarnrc`, `.s3cfg`, `C:\Users\u\AppData\Roaming\postgresql\pgpass.conf` and `D:/pg/PostgreSQL/PGPASS.CONF`, also in other case (`PROD.TFVARS.JSON`, `.S3CFG`)
- **And** it says not secret for `variables.tf.json`, `prod.tfvars.jsonc`, `.yarnrc.yaml`, `.s3cfg.example`, `terraform.rc.md`, a bare `pgpass.conf`, `docs/pgpass.conf` and `postgresql/pgpass.conf.bak`
- **And** `review/src/specone_review/secrets.py` holds the same 34 patterns in the same order, and the test that keeps both lists equal passes

### SECRET-LIST-MORE-AC02: Every secret-file mechanism covers the new files

- **Given** a Claude Code session with the specone plugin, and a spec branch that changes `src/app.py`, `infra/prod.tfvars.json`, `terraform.tfstate.backup` and `.yarnrc`
- **When** an agent calls Read on `infra/prod.tfvars.json` or `~/.terraformrc`, or a Bash command names `~/.s3cfg`, `%APPDATA%\postgresql\pgpass.conf` or `.yarnrc` as a word; `specone findings scope <ID> --json` builds the review diff; the review Action builds its model request; and `specone init` runs
- **Then** `specone guard` refuses each call with SECRET-LIST-AC06's deny reason, which names the matched file (`postgresql/pgpass.conf`, not only `pgpass.conf`)
- **And** the three secret files appear only as left-out secret paths in the diff and the request, with none of their lines; `src/app.py` is in both
- **And** `.claude/settings.json` gets `Read(<rule>)` and `Edit(<rule>)` for each new pattern in list order, the path pattern as `Read(**/postgresql/pgpass.conf)`; on a project set up with SECRET-LIST's 54 rules, a re-run appends only the 14 new rules, keeps every other rule and setting, and another run changes nothing
- **And** a Read of `config.json`, `variables.tf` and `.yarnrc.yaml`, and `cat package.json`, are allowed with no output and exit 0

### SECRET-LIST-MORE-AC03: Skills, agents and docs name the new patterns

- **Given** the `shared:secret-files` block (PLUGIN-BASE), the secret-file line of every agent in `plugin/agents/`, their portable copies under `plugin/cli/src/specone/templates/`, `docs/install.md` "Secret files" and `docs/security.md`
- **When** the unit tests read them
- **Then** the block and every agent line name the 34 built-in patterns in list order; the block stays one exact copy in every skill (PLUGIN-BASE-AC06)
- **And** `docs/install.md` lists the same 34 patterns
- **And** `docs/security.md` says specone never reads `.yarnrc` either, next to `.npmrc`, `.yarnrc.yml` and `pip.conf`
- **And** the five route skills stay under the SKILL-TRIM-AC01 limit

## Constraints and non-goals

- Owner scope (2026-12-23, v0.32): the token files SECRET-LIST left out. Same mechanisms as SECRET-LIST; no new rule, setting, warning or matcher.
- Standard: GitHub's `Terraform.gitignore` template lists `*.tfvars.json`, `*.tfstate.*`, `.terraformrc` and `terraform.rc` (read 2026-12-23). Terraform's CLI config docs name `.terraformrc`, and `terraform.rc` in `%APPDATA%` on Windows. PostgreSQL's docs name `%APPDATA%\postgresql\pgpass.conf` on Windows. yarn 1 reads `_authToken` from `.yarnrc`; s3cmd keeps access keys in `.s3cfg`.
- `*.tfstate.*`, not only `*.tfstate.backup` (recommended default, owner to confirm): Terraform's state commands also write timestamped backups such as `terraform.tfstate.1700000000.backup`, and the GitHub template uses `*.tfstate.*`. It also refuses `terraform.tfstate.lock.info` and a file such as `x.tfstate.md`; that over-match is safe.
- `terraform.rc` (recommended default, owner to confirm): it is the Windows name of `.terraformrc`, so it is added with it, as `pgpass.conf` is added for Windows.
- `pgpass.conf` is a path pattern (`postgresql/pgpass.conf`): the name alone is too wide on Linux and macOS, where the file is `.pgpass` (already on the list). It uses SECRET-LIST-AC03's path rules: it matches the path's last two parts, ignoring case, with `/` or `\`.
- `.yarnrc` holds registry settings too. `specone audit` has never read it (no `yarnrc` read in `plugin/cli/src/specone/`, checked 2026-12-23), so audit results do not change.
- Terraform keeps non-default workspace state in a `terraform.tfstate.d/` folder. That folder matches `*.tfstate.*` by name; as SECRET-LIST says for such folders, the hook refuses a path that names the folder itself, and the `terraform.tfstate` files inside are secret by `*.tfstate`.
- Terraform's login tokens in `credentials.tfrc.json` are already secret through `credentials*`.
- Deny rules cover the project only; home files (`~/.terraformrc`, `~/.s3cfg`, `%APPDATA%` files) are covered by the hook, as SECRET-LIST says.
- Skill text grows by about 100 bytes per skill, inside the SKILL-TRIM limit.
- Tests name their AC IDs (`test_SECRET_LIST_MORE_AC01_...`) and build fixtures in temp folders; no real secret-named file is committed.
- Not in scope: a file named by `PGPASSFILE`, other s3 tool configs (`.boto`, `rclone.conf`), `.git/config` with tokens, other kubeconfig names, and secret values inside ordinary files. Adding them is a later proposal.
- No new dependency, no network call.
- Build order: this spec is built after SECRET-LIST, on its code.
- Amends, through `specone amend` and the owner's approval once this spec is approved: SECRET-LIST-AC01 (27 patterns become 34; `.yarnrc` and `terraform.tfstate.backup` leave its not-secret list), SECRET-LIST-AC07 and AC09 ("27 patterns"), its Expected outcome and its "Not in scope" constraint; CLI-PROJECT-AC03 ("exactly the 27 patterns"). Each has a History line now.

## Glossary

- **Secret list**: `DENYLIST` in `plugin/cli/src/specone/secrets.py`, plus the project's `[secrets] files` (SECRET-LIST).
- **Path pattern**: a built-in entry with an inner `/`, such as `postgresql/pgpass.conf`; it matches a file only directly inside a folder of that name.
- **Hook**: `specone guard`, which Claude Code runs before each agent tool call; it refuses calls that name a secret file (SECRET-GUARD).
- **Matcher**: the one function in `secrets.py` that decides whether a path is secret (SECRET-LIST).
- **Token file**: a config file that often holds a login token, password or cloud key, such as `.s3cfg`.
- **Deny rule**: a `permissions.deny` entry in `.claude/settings.json`, such as `Read(.yarnrc)`.
- **Route skills**: the five quick-lane skills: spec, implement, review, verify and done (SKILL-TRIM).

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

## History

- 2026-12-23: Created (owner put it into v0.32 on 2026-12-23: the token files SECRET-LIST left out).
- 2026-12-23: Spec review applied: `terraform.tfstate.d/` folder case, a real Windows-style `pgpass.conf` example, Hook and Matcher in the Glossary.
