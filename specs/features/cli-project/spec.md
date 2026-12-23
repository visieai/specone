---
id: CLI-PROJECT
title: Find the project root and never open secret files
status: draft
owner: akmamun
app: cli
code: [plugin/cli/src/specone/project.py, plugin/cli/src/specone/secrets.py]
tests: [plugin/cli/tests/test_project.py]
depends_on: [CLI-CORE]
last_reviewed: 2026-11-30
---

# Find the project root and never open secret files

## Purpose

Every specone command must know which project it works on. A developer often runs specone from a subfolder, so specone looks upward for the project's config file. specone also walks and reads project files. It must never open files that hold secrets, such as `.env` or private keys. One shared list of secret file names keeps every command safe in the same way (brief section 14).

## Users and scenarios

- A developer runs `specone status` from `apps/web/src` and gets the status of the whole project.
- A developer runs `specone validate` in a folder where specone was never set up and is told to run `specone init`.
- `specone stack detect` and `specone trace` walk the project and skip `.env` and key files.

## Requirements

- When no `--root` is given, the system shall use the nearest folder, starting at the current folder and going up, that contains `.specone/config.toml`.
- When `--root <path>` is given, the system shall use that path as the project root.
- When a command needs the config and none is found, the system shall exit 2 with a hint to run `specone init`.
- When any command walks or reads project files, the system shall never open a file that matches the secret denylist.

## Acceptance criteria

### CLI-PROJECT-AC01: Root found from a subfolder

- **Given** a project whose root contains `.specone/config.toml`, and no `--root` flag
- **When** a command runs from the subfolder `apps/web/src`
- **Then** the project root used is the folder that contains `.specone/config.toml`; with no such folder above, a command that does not need the config (such as `specone init`) uses the current folder

### CLI-PROJECT-AC02: No config found

- **Given** a folder with no `.specone/config.toml` in it or in any parent folder
- **When** a command that needs the config runs, for example `specone validate`
- **Then** the exit code is 2 and the error message contains `specone init`

### CLI-PROJECT-AC03: Secret files are never opened

- **Given** a project with files named `.env`, `.env.local`, `server.pem`, `server.key`, `cert.p12`, `cert.pfx`, `id_rsa`, `id_ed25519`, `credentials.json`, `.npmrc`, `.netrc` and `.pypirc`, some of them inside test folders
- **When** the shared project file walker lists the project, and `is_secret(name)` is called for each file name
- **Then** the walker never returns or opens these files; `is_secret(name)` is true for each of them and false for `config.py`; and the denylist patterns are exactly the 34 patterns SECRET-LIST-AC01 and SECRET-LIST-MORE-AC01 name, starting with `.env`, `.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`, `credentials*`, `.npmrc`, `.netrc`, `.pypirc`

### CLI-PROJECT-AC04: The file walker follows git's view of the project

- **Given** a git repository with `.next/` and `dist/` listed in `.gitignore`, a nested git worktree at `.claude/worktrees/x/` with its own copy of `src/`, an untracked but not ignored file `src/new_test.py`, and a second folder that is not a git repository containing `.next/`, `.claude/` and `coverage/`
- **When** the shared file walker lists each project
- **Then** in the git repository it returns exactly the tracked files plus the untracked files that are not ignored (as `git ls-files --cached --others --exclude-standard` lists them), so nothing under `.next/`, `dist/` or the nested worktree is returned; in the other folder it skips hidden folders and `node_modules`, `.venv`, `venv`, `__pycache__`, `dist`, `build`, `out`, `coverage` and `.next`; in both cases secret files are never returned (AC03); and when `git` is not installed it falls back to the second behavior

## Constraints and non-goals

- An invalid `.specone/config.toml` (bad TOML, or `specs_dir` that is not a string or points outside the root) exits 1 with a message naming the file.
- The denylist is defined in one module and is the same list as brief section 14. Commands use that module and never keep their own copy.
- Name patterns match the file name; the path and folder patterns of SECRET-LIST-AC03 match the path inside that folder.
- Commands that do not need `.specone/config.toml`: `specone --version`, `specone init` and `specone next` (which returns the action `init` when there is no config, CLI-CONTEXT). Every other command exits 2 as in AC02.
- AC03 tests the shared module directly. Each command that walks files (`validate`, `trace`, `stack detect`, `init`) checks end to end in its own spec that it uses this module.
- Non-goal: scanning file contents for secrets. That is the security reviewer's job.

## Glossary

- **Project root**: the folder that holds `.specone/config.toml`. All paths in the config are relative to it.
- **Denylist**: a list of file name patterns that specone must never open.
- **File walker**: the shared code that lists a project's files for every command.
- **Pattern** (glob): a file name with wildcards; `*` matches any text, so `*.pem` matches `server.pem`.

## Open questions

## History

- 2026-11-30: Created by splitting CLI-CORE after product-owner review (findings [45], [52]).
- 2026-11-30: Fixed cross-spec issues and trimmed (AC03 now tests the shared denylist module directly; added the list of commands that run without config; ACs unchanged at 3).
- 2026-12-01: ACs approved by the product owner (akmamun) to start Phase 1.
- 2026-12-01: Clarification from the Step 1.1 review added to Constraints (owner may object).
- 2026-12-01: Added AC04 (git-aware walker) from the pilot website check; approved by the product owner.
- 2026-12-02: Renamed fspec to specone (D0037), name only.
- 2026-12-23: SECRET-LIST (draft) extends the secret list (token files, `.ssh/`, `.aws/` and `secrets/` folders, path rules), allows `.env.example`, `.env.sample` and `.env.template`, and adds `[secrets] files` in `.specone/config.toml`; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST is approved.
- 2026-12-23: SECRET-LIST-MORE (draft) adds seven token-file patterns (`*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`, `postgresql/pgpass.conf`, `.yarnrc`, `.s3cfg`), so the list grows from 27 to 34; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST-MORE is approved.
- 2026-12-23: AC03 amended by SECRET-LIST-MORE: the denylist holds exactly the 34 patterns SECRET-LIST-AC01 and SECRET-LIST-MORE-AC01 name.
