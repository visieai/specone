---
id: UPGRADE-CMD
title: specone upgrade updates specone the way it was installed
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/self_upgrade.py, plugin/cli/src/specone/update.py, plugin/cli/src/specone/guard.py, docs/schemas/upgrade-1.schema.json, docs/cli-json.md, docs/install.md, docs/commands.md, docs/security.md, SECURITY.md, plugin/skills/help/SKILL.md, plugin/cli/ARCHITECTURE.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md, CHANGELOG.md]
tests: [plugin/cli/tests/]
depends_on: [UPDATE-NOTICE, HUMAN-ONLY, INSTALL-DIST]
last_reviewed: 2027-01-02
---

# specone upgrade updates specone the way it was installed

## Purpose

Today a user who wants a newer specone must know how it was installed and
copy the matching commands from the docs. There are five sets of them, and the
update notice shows a long line for each. With this change the user types one
command, `specone upgrade`. It finds out how specone was installed, shows the
commands, runs them and says what is left to do. When it is not sure, it
changes nothing and shows the command to run by hand.

## Users and scenarios

- A Claude Code user sees "specone 0.35.0 is out. Update:
  `.specone/bin/specone upgrade`", runs it, restarts Claude Code and runs init.
- A developer with a uv install runs `specone upgrade --dry-run` to see the
  command first, then `specone upgrade`.
- A team has specone as a submodule. One person runs the command, checks the
  change and commits it.
- A user on a pinned install runs it. Nothing changes, and it shows how to
  leave the pin.

## Requirements

- When a person runs `specone upgrade`, the system shall update this install
  to the latest release with the commands for its install type.
- When the install type, a tool or the latest version is not known, the system
  shall change nothing and show the command to run by hand.
- When an agent runs it, the system shall refuse the call.

## Acceptance criteria

### UPGRADE-CMD-AC01: One command updates this install

- **Given** a newer release, asked from GitHub now (no cache), and an install
  of one of the types below
- **When** a person runs `specone upgrade`
- **Then** it prints the install type, the current and the latest version and
  the commands, then runs the commands in order:
  - **plugin**: `claude plugin marketplace update specone`, then
    `claude plugin update specone@specone --scope <scope>` once for each scope
    that applies here: `user`, and `project` or `local` when that install
    belongs to this project;
  - **uv** from a release tag: `uv tool install --force
    "git+https://github.com/visieai/specone.git@v<latest>#subdirectory=plugin/cli"`;
    from `@dist`: `uv tool upgrade specone`;
  - **pipx**: the same with `pipx install --force` and `pipx upgrade specone`;
  - **submodule** (run from a specone submodule of this project that follows
    the `dist` branch): `git submodule update --remote -- <its path>`
- **And** on success it exits 0 and ends with what is left to do: for a plugin,
  restart Claude Code; for a submodule, the `git add` and `git commit` line
  (it never commits); for all, the init command once in each project:
  `/specone:init` (plugin), `.specone/bin/specone init` (submodule) or
  `specone init` (uv, pipx)
- **And** with `--dry-run` it prints the same and what is left, runs none of
  these commands and exits 0
- **And** when the running version, and for a plugin the version in each scope
  that applies here, is the latest or higher, it says so, runs nothing and
  exits 0, whatever the install type

### UPGRADE-CMD-AC02: It stops at the first failure

- **Given** an upgrade that runs one or more commands
- **When** a command exits with a code other than 0, cannot start or runs
  longer than 10 minutes
- **Then** no later command runs, and specone prints that command, its output
  (secret values masked) and its exit code or "timed out", then the commands
  that did not run, if any
- **And** it exits 1

### UPGRADE-CMD-AC03: When it is not sure, it changes nothing

- **Given** an install that AC01 does not find to be the newest, and one of
  these cases:
  - a plugin pinned to `#dist-v...`;
  - a plugin whose marketplace is not `visieai/specone` at `dist`, or with no
    scope that applies here;
  - a uv or pipx install from anything else than a release tag or `dist` of
    the specone repo;
  - a submodule with changed or untracked files, or at another commit than
    the one the project records;
  - a submodule that is not the specone repo or does not follow `dist`;
  - any other install, such as a source checkout;
  - `claude`, `uv`, `pipx` or `git` is missing, or its answer cannot be read;
  - no answer from GitHub, or a latest release that is not exactly `vX.Y.Z`
- **When** `specone upgrade` runs, with or without `--dry-run`
- **Then** it runs no command that changes anything and exits 1
- **And** it names the case in one line and shows the commands to run by hand
  for this install type, as docs/install.md "Upgrade" gives them; for an
  unknown type it shows the link to that section
- **And** an unknown option exits 2, as in every command

### UPGRADE-CMD-AC04: On Windows, uv and pipx installs are done by hand

- **Given** Windows, where a running program cannot be replaced
- **When** `specone upgrade` runs in a uv or pipx install with a newer release
- **Then** it changes nothing, says why, prints the one command to run and
  exits 1; with `--dry-run` it prints the same and exits 0
- **And** plugin and submodule installs work as in AC01

### UPGRADE-CMD-AC05: Only a person runs it

- **Given** an AI tool where the specone guard hook runs
- **When** an agent's shell call runs `specone upgrade` in any form that
  HUMAN-ONLY-AC01 reads, also with `--dry-run`
- **Then** the guard refuses it, and the reason tells the agent to show the
  owner the command on the `Next:` line as the owner types it in that tool,
  such as `! .specone/bin/specone upgrade`, or `! specone upgrade` in a project
  without the launcher; it has no slash command
- **And** `specone upgrade --help`, `uv tool upgrade specone` and
  `pipx upgrade specone` are not refused by this rule

### UPGRADE-CMD-AC06: A pip install in its own environment is updated too

- **Given** a newer release, and a specone that `pip` installed in a Python
  virtual environment outside this project, from a release tag or `dist` of
  the specone repo
- **When** a person runs `specone upgrade`
- **Then** it does the same as AC01 does for uv, with the install type `pip`
  and this one command, run with that environment's own Python:
  `<python> -I -m pip install --upgrade
  "git+https://github.com/visieai/specone.git@v<latest>#subdirectory=plugin/cli"`;
  from `dist`, `@dist` takes the place of `@v<latest>`
- **And** it changes nothing, names the case, shows this command to run by
  hand and exits 1 when the environment is inside this project or has no
  `pip`, or when specone was installed from anything else than a release tag
  or `dist` of the specone repo
- **And** on Windows it does what AC04 says for uv and pipx
- **And** a `pip` install outside a virtual environment stays an unknown
  install (AC03)

## Constraints and non-goals

- Commands are fixed argument lists, never a shell line. The only parts that
  vary are the scope (one of three fixed words), the submodule path (after
  `--`) and the version, used only when the tag is exactly `v`, three numbers
  and two dots.
- Each tool is started by its full path, found on `PATH`. A tool found inside
  the project folder counts as missing, so a repository cannot supply it. On
  Windows this also covers `claude.cmd`.
- Commands get no input, so none can wait for an answer. `specone upgrade`
  asks no question either: typing it is the yes.
- How the type is found: plugin and submodule as UPDATE-NOTICE does today; uv
  or pipx by the file each tool keeps in its environment (`uv-receipt.toml`,
  `pipx_metadata.json`); pip by the installer name in the package's metadata
  and a running Python that belongs to a virtual environment; tag or `dist` from the package's `direct_url.json`;
  scopes and the pin from `claude plugin list --json` and
  `claude plugin marketplace list --json`. These calls only read.
- The GitHub request is the one of UPDATE-NOTICE, with 10 seconds in all. It
  does not read or write the notice's cache, and the off switches do not stop
  it. A failure is named with the four causes of UPDATE-NOTICE-AC05.
- After the first command specone loads no more of its own files, since the
  command may have replaced them.
- Works without a project: a submodule needs one, the other types do not.
- `--json` prints one `specone.upgrade/1` object with `install`, `current`,
  `latest`, `commands`, `status` (`upgraded`, `newest`, `dry_run`, `refused`
  or `failed`), `reason` and `left`. `install` is `plugin`, `uv`, `pipx`,
  `pip`, `submodule` or `unknown`. `commands` holds the commands to run by hand when
  `refused`. Output of the tools never goes to stdout as such; on a failure it
  is part of `reason`. The schema and docs/cli-json.md describe the object.
- SECURITY.md, docs/security.md and docs/install.md "Network use" name
  `specone upgrade` as one more use of the network.
- The command joins the guard's `HUMAN_ONLY` table. This amends
  HUMAN-ONLY-AC01, which has a History line. The help skill's list of
  human-only commands and docs/commands.md name it.
- UPDATE-NOTICE-AC04 names this command. Both ship in the same release.
- No new dependency. The package grows by at most 15 KB (about 20 KB are left
  in the size budget).
- Tests use fake tools on `PATH` and no network. They run on Linux, macOS and
  Windows.
- Default: a release tag install (`@v0.34.0`, the install line in the docs)
  is upgraded to the new tag. Only a plugin's `#dist-v...` counts as pinned.
- Non-goal: automatic updates, going back to an older version or choosing one.
- Non-goal: running `specone init`, restarting Claude Code, or updating a
  plugin install that belongs to another project.
- Non-goal: other AI tools' own plugin or extension managers.

## Glossary

- **Install type**: how the running specone was installed: plugin, uv, pipx,
  pip or submodule.
- **Virtual environment**: a folder with its own Python and packages, made
  with `python -m venv`.
- **Scope**: where Claude Code records a plugin: for the user, for a project
  (shared) or locally (this person, this project).
- **`dist`**: the branch that holds the latest published release.
- **Pinned install**: a plugin installed from one release (`#dist-v0.34.0`); it
  gets no updates.

## Open questions

## History

- 2026-12-29: Created (owner: one command that updates specone the way it was
  installed, for v0.34).
- 2026-12-29: Done (full lane); change note changes/2026-12-29-upgrade-cmd.md.
- 2027-01-02: UPGRADE-CMD-AC06 amended: fix: specone upgrade does not update a plain pip install, although the update notice names it
- 2027-01-02: Done (full lane); change note changes/2027-01-02-pip-install.md.
