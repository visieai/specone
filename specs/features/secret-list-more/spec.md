---
id: SECRET-LIST-MORE
title: More token files on the secret list
status: active
owner: akmamun
app: [cli, action]
code: [plugin/cli/src/specone/secrets.py, review/src/specone_review/secrets.py]
test: make -C ../.. test-spec SPEC=SECRET-LIST-MORE
tests: [plugin/cli/tests/, review/tests/]
depends_on: [SECRET-LIST, CLI-PROJECT, PLUGIN-BASE, SKILL-TRIM]
last_reviewed: 2026-12-24
---

# More token files on the secret list

## Purpose

SECRET-LIST grows specone's secret list to 27 patterns. It left out a few token files that the GitHub `.gitignore` templates and the tools' own docs name. These are Terraform variables in JSON, Terraform state backups, the Terraform CLI config, the Windows PostgreSQL password file, the yarn 1 config and the s3cmd config. Each can hold a password, an API token or cloud keys. This spec adds them to the same one list. Every SECRET-LIST mechanism then covers them: specone's own reads, the hook, review diffs, init deny rules, the review Action mirror and the skills block. Nothing else changes, except one skill section move named in Constraints.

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

### SECRET-LIST-MORE-AC01: The list also holds the seven new patterns; SECRET-LIST's mechanisms apply unchanged

- **Given** `plugin/cli/src/specone/secrets.py`
- **When** the unit tests read `DENYLIST` and call the matcher
- **Then** `DENYLIST` holds SECRET-LIST-AC01's 27 patterns in their order, then `*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`, `postgresql/pgpass.conf`, `.yarnrc` and `.s3cfg`, in that order (34 patterns)
- **And** the matcher says secret for `prod.tfvars.json`, `terraform.tfstate.1700000000.backup`, `terraform.rc`, `.yarnrc`, `.s3cfg` and `C:\Users\u\AppData\Roaming\postgresql\pgpass.conf`, and not secret for `variables.tf.json`, `.yarnrc.yaml` and a bare `pgpass.conf`
- **And** every SECRET-LIST mechanism (hook, review diff, init deny rules, review Action mirror, skills block, agent lines and the `docs/install.md` list) reads the 34 patterns from the list with no other code change, and SECRET-LIST's existing tests pass on the longer list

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
- Skill text grows by about 100 bytes per skill. To stay inside the SKILL-TRIM limit, the "Without subagents or hooks" section of the implement skill moves to its `when-stuck.md` and that of the spec skill to its `build-exceptions.md`; each SKILL.md keeps the heading and a pointer that names the agent files. The SKILL-TRIM and SKILL-SPEC-REVIEW tests follow the move. This is the only change outside the secret list.
- Tests name their AC IDs (`test_SECRET_LIST_MORE_AC01_...`) and build fixtures in temp folders; no real secret-named file is committed.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks.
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
- 2026-12-23: Redundancy pass: three ACs merged into one; the hook, diff, deny-rule, skills and docs checks are SECRET-LIST's and are not restated; `docs/security.md` `.yarnrc` line cut.
- 2026-12-23: Review F1: Constraints name the move of the implement and spec skills' "Without subagents or hooks" sections into part files (to keep the SKILL-TRIM limit). AC text unchanged.
- 2026-12-23: Front matter `test` changed from `make check` (no Makefile in the app folder) to `make -C ../.. test-spec SPEC=SECRET-LIST-MORE` (v0.32 final audit); needs the owner's re-approval. AC text unchanged.
- 2026-12-24: Done (full lane); change note changes/2026-12-24-secret-list-more.md.
