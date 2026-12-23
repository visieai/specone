# Install specone

The short version is in the [README](../README.md#quick-start). This page
has the details: each install way, Windows, each AI tool, CI, and Spec Kit
and Superpowers.

specone needs Python 3.11 or newer and git. Without Python, every
launcher stops with "specone needs Python 3.11 or newer" and a link to
https://www.python.org/downloads/.

## One person: uv or pipx

```sh
uv tool install "git+https://github.com/visieai/specone.git@v0.31.0#subdirectory=plugin/cli"
# or
pipx install "git+https://github.com/visieai/specone.git@v0.31.0#subdirectory=plugin/cli"
```

- `@v0.31.0` pins the version: you stay on it until you upgrade.
- Upgrade: run the install line again with the new tag and `--force`,
  then run `specone init` once in each project (it updates old records;
  `specone next` tells you when it is needed). A skill you edited is a
  `conflict`; `specone init --replace-skills` backs it up to
  `.specone/backup/` and places the new one. Problems:
  [troubleshooting](troubleshooting.md).
- Always the newest release: install `@dist` instead of a tag. The `dist`
  branch moves only when a release is published, so
  `uv tool upgrade specone` (or `pipx upgrade specone`) brings the newest
  release, never unreleased work.
- Uninstall: `uv tool uninstall specone` (or `pipx uninstall specone`).

Then, in your project: `/specone:spec <idea>` with the Claude Code plugin
(below), or `specone init --tools <name>` once for another AI tool (names
below).

**New releases:** `specone next` (and so `/specone:help`, `/specone:status`
and the end of `/specone:spec`) says when a newer release is out, with the
update command for your install. It asks GitHub at most once a day and sends
no project data; turn it off with `SPECONE_NO_UPDATE_CHECK=1` or
`[updates] check = false` in `.specone/config.toml` (it is off in CI).

## Claude Code plugin

In Claude Code:

```text
/plugin install specone --marketplace visieai/specone#dist-v0.31.0
```

This needs Claude Code 2.1.275 or later. On older versions:
`/plugin marketplace add visieai/specone#dist-v0.31.0`, then
`/plugin install specone@specone`. From a shell (2.1.292 or later):
`claude plugin install specone --marketplace visieai/specone#dist-v0.31.0`.

Then run `/specone:spec <idea>` in your project; the first run sets the
project up. `/specone:init` is only for setting up again or changing
settings.

Upgrade: `claude plugin marketplace remove specone`, then the install
line with the new tag. Restart Claude Code, then update with
`/specone:init`, or `specone init` in a terminal, once in each project.

**Always the newest release:** add the marketplace from the `dist` branch,
which moves only when a release is published, and turn on auto-update:

```text
/plugin marketplace add visieai/specone#dist
/plugin install specone@specone
```

Then run `/plugin`, open **Marketplaces**, select `specone` and turn on
auto-update. Claude Code keeps auto-update off for marketplaces other than
the official ones, and a marketplace cannot turn it on by itself. Without
auto-update, `claude plugin update specone@specone` updates by hand. A tag
such as `#dist-v0.31.0` stays on that release, even after `claude plugin update`.
Uninstall: `claude plugin marketplace remove specone` (it also removes the
plugin).

The plugin brings its own copy of the CLI, so it works without the uv or
pipx install. It uses the newest `python3.11` or later on PATH (stock macOS
`python3` is 3.9), else a `specone` on PATH (from a uv or pipx install).
Skills call it as `${CLAUDE_PLUGIN_ROOT}/cli/bin/specone`. With the plugin,
leave `claude` out of `--tools`, or each skill shows twice. To use the CLI
in a terminal too, install it with uv or pipx.

## Team: git submodule

A submodule pins one specone version for everyone in the project. It uses
the slim `dist` branch: only the launcher, the plugin and the CLI (no docs,
specs or tests).

```sh
git submodule add -b dist https://github.com/visieai/specone.git tools/specone
tools/specone/specone init --tools codex,cursor
git add .gitmodules tools/specone .specone AGENTS.md .agents/skills/specone-*
git commit -m "chore: add specone"
```

- `init` prints the exact `git add` line for the paths it wrote (with
  `--tools claude` that includes `.claude/skills/specone-*`).
- `init` writes `.specone/bin/specone`, a launcher with a relative path to
  the submodule, so it works in every clone.
- Teammates run `git clone --recursive <your repo>`, or
  `git submodule update --init` in a clone they already have.
- Each skill folder is a relative link into `tools/specone`, so updating
  the submodule updates the skills. When a link cannot be made, the folder
  is copied.

**Update:** `git submodule update --remote tools/specone`, check with
`tools/specone/specone --version`, then
`git add tools/specone && git commit -m "chore: update specone"`.
Teammates run `git submodule update --init` after they pull. Then run
`.specone/bin/specone init` once in the project, through the project
launcher, to update the skills and files init writes.

**specone in a local folder (no URL):** git blocks the `file` transport,
so allow it for that command:
`git -c protocol.file.allow=always submodule add -b dist /path/to/specone tools/specone`.
Teammates need the same path and the same `-c` option when they clone.

## Windows

specone runs on Windows, and CI tests every change on Windows and macOS as
well as Linux.

- **uv or pipx:** the `specone` command works as on any other system.
- **Claude Code plugin:** its launcher and hooks are shell scripts; they run
  with Git Bash (Git for Windows), which Claude Code on Windows needs anyway.
- **Team submodule:** for the first `init`, run
  `py -3 tools\specone\plugin\cli\bin\specone init --tools codex` (or
  `python` instead of `py -3`). After that, use `.specone\bin\specone.cmd`
  for project commands: `.specone/bin/specone` is a shell script.
- **Test commands** run in `cmd.exe`, so write them as you would type them
  there (for example `python -m pytest`).

A clone without symlink support (git `core.symlinks=false`, the Windows
default) turns each linked `specone-*` skill folder into a small text
file. Run `init --tools` again and it replaces each one with a copy. Then
commit only the paths init prints, never `git add -A`.

## Supported AI tools

`specone init --tools <names>` places the skills as `specone-<name>`
folders (for example `specone-spec`) where each tool reads them, and
records the names in `.specone/config.toml`. A later `specone init`
without `--tools` checks those skills again.

| Tool | `--tools` name | Skills folder | How to start | Support | Status |
|---|---|---|---|---|---|
| Claude Code | plugin, or `claude` | plugin, or `.claude/skills/` | `/specone:spec` or `/specone-spec` | full (plugin, helper agents, hooks); add `@AGENTS.md` to a `CLAUDE.md` | verified |
| OpenAI Codex | `codex` | `.agents/skills/` | `$specone-spec` (or choose it from `/skills`) | skills + `AGENTS.md` | integration files verified |
| GitHub Copilot | `copilot` | `.agents/skills/` | skill `specone-spec` | skills; VS Code needs `chat.useAgentsMdFile` for `AGENTS.md` | integration files verified |
| Cursor | `cursor` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Antigravity CLI (`agy`), Gemini CLI | `antigravity` or `gemini` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` (older Gemini CLI needs `context.fileName`) | compatible |
| Windsurf | `windsurf` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Cline | `cline` | `.cline/skills/` | skill `specone-spec` | skills | compatible |
| OpenCode | `opencode` | `.agents/skills/` | skill `specone-spec` | skills | compatible |
| Zed | `zed` | `.agents/skills/` (trusted worktree) | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Aider | none | none | `aider --read AGENTS.md`, then `specone next` | CLI + `AGENTS.md` only | compatible |

**Verified** means the whole flow was run in that tool and recorded.
**Integration files verified** means the skills and `AGENTS.md` were checked
against the tool's own docs. A full run there is not recorded yet.
**Compatible** means the skills install there, but neither check was done.

### Live checks

One headless run of a fixed spec scenario per tool (`make tool-live`, owner only); a pass does not change the Status above.

| Tool | Model | Tool version | specone version | Date | Result |
|---|---|---|---|---|---|
| gemini | gemini-3.1-flash-lite | not yet run | - | - | not yet run |
| opencode | deepseek/deepseek-flash | not yet run | - | - | not yet run |
| codex | gpt-6.2-sol | not yet run | - | - | not yet run |
| antigravity | gemini-3.1-flash-lite | not yet run | - | - | not yet run |

When lost, ask for the skill `specone-help`.

The owner's steps come as slash commands only with the Claude Code plugin:
`/specone:approve`, `/specone:waive` and `/specone:accept`, which only a
person can start. Everywhere else, run the CLI command the agent shows (such
as `specone approve <ID>`) in a terminal.

Good to know:

- Running `init` again changes nothing that is already in place
  (`unchanged`). A skill folder that differs from specone's (your edit, or
  a copy from an older specone) is a `conflict` and is left as it is.
  Run `specone init --replace-skills` to replace it: your copy is moved to
  `.specone/backup/` and the release's skill is placed.
- `init` only touches `specone-*` entries. Spec Kit's `speckit-*` skills,
  Superpowers and your own skills stay as they are.
- Cursor, Copilot, Cline and OpenCode also read `.claude/skills/`. With
  `claude` plus one of them, each skill shows twice there; init warns
  `skills_duplicated`.
- In a git repository init warns `tools_ignored` when a `.gitignore` rule
  hides the skills, `.specone` or `AGENTS.md`.
- When your project already has an `AGENTS.md`, init prints the specone
  section to add. Keep the line `<!-- specone -->` in it, so a later init
  knows the section is there.
- A linked skill is specone's own file. To customise one, replace the link
  with a copy first.

## CI

`specone validate --require-tests --from-state implementing` exits 1 when
a spec is malformed, an acceptance criterion of a spec in `implementing`
or later has no test, a test names an unknown criterion, or approved
criteria changed. Draft specs have no tests yet, so `--from-state
implementing` keeps them as warnings. It reads each spec folder's
`state.json`, so commit those files.

GitHub Actions, with specone as a submodule in `tools/specone`:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with: {submodules: recursive}
- uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
  with: {python-version: "3.12"}
- run: tools/specone/specone adopt --check   # only with Spec Kit or Superpowers
- run: tools/specone/specone validate --require-tests --from-state implementing
```

Without a submodule, install it in the job instead:
`pipx install "git+https://github.com/visieai/specone.git@v0.31.0#subdirectory=plugin/cli"`,
then run `specone validate ...`. Third-party actions are pinned to a full
commit SHA; keep it that way.

Use `tools/specone/specone` (not `.specone/bin/specone`) in CI when init
warned `launcher_absolute`.

Privacy: `specone approve` stores the approver's `git config user.name`
and `user.email` in `<spec folder>/state.json`, because the file records
who approved. Free text (`--note`, waiver reasons, questions, knowledge
summaries) is stored and committed as typed; only secret values are
masked.

For a spec-aware review of each pull request, see the free
[review Action](../review/README.md).

### Weekly dependency check

`specone init --audit-schedule` (or answering yes when setup asks) writes
`.github/workflows/specone-audit.yml`. Every Monday, and from the "Run
workflow" button, it runs `specone audit` and keeps one open issue with the
label `specone-audit` that lists the advisories; with none, it closes that
issue. It needs only the job's `GITHUB_TOKEN` (`contents: read`,
`issues: write`). Setup asks once in a GitHub project; a no is saved as
`[audit] schedule = false` (`specone init --no-audit-schedule`). It is free
in public repositories and uses Actions minutes in private ones. GitHub
pauses scheduled workflows in a public repository after 60 days without
activity; re-enable it on the repository's Actions tab. To update the
workflow after upgrading specone, delete the file and run
`specone init --audit-schedule` again. A Go project with private modules
must add `GOPRIVATE: <patterns>` to the `env` of the workflow's "Check
dependencies" step; else the private module paths are sent to OSV.

### Pull request check

`specone init --pr-check` (or answering yes when setup asks, in the same
batch as the weekly check) writes `.github/workflows/specone-check.yml`. On
each pull request, and from the "Run workflow" button, it runs
`specone validate --require-tests` and fails the job when that fails. It
needs only `contents: read`. A no is saved as `[ci] pr_check = false`
(`specone init --no-pr-check`). An existing file is never changed; to
update it, delete it and run `specone init --pr-check` again.

Setup prints the `git add ...` command for the files it wrote (its `commit`
field); specone commits nothing itself. After a spec is done, the spec and
fix skills ask "Push `<branch>` and open a PR?". Only on your yes they run
`specone pr <ID>`. It pushes the spec's branch and opens the PR with `gh`.
Without `gh` it prints the commands to run by hand.

## Spec Kit and Superpowers

specone can check the output of these tools without changing their files.

- `specone adopt` gives Spec Kit acceptance scenarios and Superpowers plan
  tasks stable IDs in `.specone/adopted.json` and writes a spec for each in
  `specs/features/` (commit both). Then
  `specone validate --require-tests` shows what has no test.
- `specone adopt --check` writes nothing and exits 1 when a source file
  changed since the last `specone adopt`. Run `specone adopt` and commit
  the result.
- **Spec Kit:** the extension in `plugin/integrations/speckit/` lists
  untested acceptance scenarios after each `/speckit.implement`. Install:
  `specify extension add --dev tools/specone/plugin/integrations/speckit`
  ([its README](../plugin/integrations/speckit/README.md)).
- **Superpowers (next to the Claude Code plugin):** the plugin's hook
  adopts each plan as soon as Superpowers writes it, and tells the agent
  the IDs. Plan tasks without a test show in
  `specone validate --require-tests`, in CI and in `/specone:status`.
  The plugin stays quiet without Superpowers.

## Secret files

specone keeps agents away from secret files: `.env` and `.env.*`, keys
(`*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`),
`credentials*`, `.npmrc`, `.netrc`, `.pypirc`, `.yarnrc.yml`,
`.git-credentials`, `pip.conf`, `pip.ini`, `*.tfvars`, `*.tfstate`,
`.pgpass`, `.dockercfg`, `.docker/config.json`, `.kube/config`, `*.jks`,
`*.keystore`, every file under a `.ssh/`, `.aws/` or `secrets/` folder,
and `*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`,
`postgresql/pgpass.conf`, `.yarnrc` and `.s3cfg`.
`.env.example`, `.env.sample` and `.env.template` are allowed. Add your own
files with `[secrets] files` in `.specone/config.toml` (see the
[guide](guide.md)): gitignore-style patterns such as `"certs/"` or
`"*.secret.txt"`. A tracked file with no secret in it, such as `pip.conf`,
stays refused until the project allows that one file with `!<path>`, such
as `"!pip.conf"`; `!` never opens a key file. Every skill says never to
open them, and in Claude Code this is enforced:

- **The plugin's hook** refuses any Read, Edit, MultiEdit, Write,
  NotebookEdit, Grep, Glob or Bash call that names one of these files, in the main session and in subagents.
  Claude is told why and asks you to handle the file yourself. It also
  refuses an agent's change to `[secrets]`: you change it yourself.
- **`specone init`** adds matching `Read(...)` and `Edit(...)` deny rules to
  `.claude/settings.json` when the project uses Claude Code (`--tools claude`
  or an existing `.claude/` folder), also for your `[secrets] files`
  entries (not for one that would hide specone's own files, which
  `specone validate` reports as `secrets_entry_ignored`). Your other settings are kept, and no rule is ever removed: a
  deny rule has no exceptions, so init warns (`secret_allow_denied`) when
  one still refuses an allowed file.

Setup turns on prompt suggestions in Claude Code. `specone init` sets
`"promptSuggestionEnabled": true` in that file when the key is absent.
Claude Code can then show your likely next prompt, such as the `Next:`
step, as grey text; accept it with the right arrow or Tab. Suggestions are
best-effort. Claude Code skips them in some turns, for example after an
error, in plan mode or near a usage limit. Then copy the command from the
`Next:` line. Turn it off in `/config`; an existing value is
never changed.

This is not airtight: a script that opens the file itself, or a search over
a whole folder, is not caught. For a hard boundary use Claude Code's
sandbox.

Other AI tools have their own controls. specone sets none of them up; its
rule there is the instruction in each skill.

- **OpenAI Codex** has a sandbox mode (`read-only`, `workspace-write` or
  `danger-full-access`) and an approval policy (`on-request` or `never`).
  Together they decide what Codex may run and when it asks you first. Even
  `workspace-write` lets Codex read the files in the project folder, so it
  does not keep secret files away. See OpenAI's
  [Agent approvals & security](https://learn.chatgpt.com/docs/agent-approvals-security)
  (checked 2026-12-09).
- **GitHub Copilot** has its own content exclusion setting.

## Network use

Four commands use the network. `specone audit` sends package names and
versions to OSV (osv.dev) and nothing else; git URLs and local paths are
never sent. For Go the name is the module path, unless it matches
`GOPRIVATE` (also read from `go env` when the environment has none);
packages from a private registry, and those named in
`[audit] private_packages`, are never sent
([details](security.md#what-the-audit-checks)). `specone approve --pr`
reads the spec pull request and its reviews from GitHub through `gh`,
with your `gh` login. `specone next` asks
GitHub's releases API
(`https://api.github.com/repos/visieai/specone/releases/latest`) for the
latest release at most once a day; it sends no project data (only the
header `User-Agent: specone/<version>`) and shows nothing when the request
fails. Turn it off with `SPECONE_NO_UPDATE_CHECK=1` or
`[updates] check = false` in `.specone/config.toml`; it is off in CI.
`specone pr`, only after your yes, pushes the spec branch with `git` and
opens a pull request with the spec's `pr.md` through `gh`. The
[weekly dependency check](#weekly-dependency-check) runs `specone audit`
in GitHub Actions.
