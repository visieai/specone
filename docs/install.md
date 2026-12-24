# Install specone

specone needs Python 3.11 or newer and git. Without it, every launcher
stops with "specone needs Python 3.11 or newer: install it from
https://www.python.org/downloads/" and names the Pythons it found; the
plugin's guard hook then blocks every tool call (exit 2) instead of turning
itself off.

## Quick install

**Claude Code** (2.1.275 or later), in Claude Code:

```text
/plugin install specone --marketplace visieai/specone#dist-v0.32.0
```

**Any other AI tool, or a terminal:** install the CLI with uv (or pipx):

```sh
uv tool install "git+https://github.com/visieai/specone.git@v0.32.0#subdirectory=plugin/cli"
```

Then run `specone init` once in your project. It finds the agents the
project already uses from their folders (`.codex/`, `.cursor/`, `.gemini/`,
`.github/copilot-instructions.md`, `.windsurf/`, `.clinerules` or `.cline/`,
`opencode.json` or `.opencode/`), sets up their skills and prints
`detected: ...`. Pass `--tools <name>` to choose yourself (names:
[Supported AI tools](#supported-ai-tools)); once a tool list is recorded,
init uses it and detects nothing. When the project already has an
`AGENTS.md`, init adds the specone section at its end between
`<!-- specone -->` lines and changes nothing else in the file.

## Check it works

Run `specone --version` in a terminal, or `/specone:help` in Claude Code.
Then start with `/specone:spec <idea>`; the first run sets the project up.

## Claude Code plugin

- Older Claude Code: `/plugin marketplace add visieai/specone#dist-v0.32.0`,
  then `/plugin install specone@specone`. From a shell (2.1.292 or later):
  `claude plugin install specone --marketplace visieai/specone#dist-v0.32.0`.
- `/specone:init` is only for setting up again or changing settings.
- **Upgrade:** `claude plugin marketplace remove specone`, then the install
  line with the new tag. Restart Claude Code, then update with
  `/specone:init`, or `specone init` in a terminal, once in each project.
- **Always the newest release:** `/plugin marketplace add visieai/specone#dist`,
  then `/plugin install specone@specone`; the `dist` branch moves only when a
  release is published. Turn on auto-update in `/plugin`, **Marketplaces**,
  `specone` (Claude Code keeps it off for non-official marketplaces), or run
  `claude plugin update specone@specone`. A tag such as `#dist-v0.32.0`
  stays on that release, even after `claude plugin update`.
- **Uninstall:** `claude plugin marketplace remove specone` (it also removes
  the plugin).
- The plugin brings its own CLI (`${CLAUDE_PLUGIN_ROOT}/cli/bin/specone`,
  run with the newest `python3.11` or later on PATH, then `python` or
  `py -3` when it is 3.11 or newer, else a `specone` on PATH; stock macOS
  `python3` is 3.9). For a terminal CLI too, install it
  with uv or pipx. Leave `claude` out of `--tools`, or each skill shows twice.
- Setup turns on prompt suggestions in Claude Code
  (`"promptSuggestionEnabled": true`, only when absent; turn off in
  `/config`), so the `Next:` step can show as grey text
  ([guide](guide.md)).

## One person: uv or pipx

- Instead of uv: `pipx install "git+https://github.com/visieai/specone.git@v0.32.0#subdirectory=plugin/cli"`.
- `@v0.32.0` pins the version: you stay on it until you upgrade.
- **Upgrade:** run the install line again with the new tag and `--force`,
  then `specone init` once in each project (`specone next` tells you when;
  an edited skill: `specone init --replace-skills`,
  [troubleshooting](troubleshooting.md)).
- **Always the newest release:** install `@dist` instead of a tag; then
  `uv tool upgrade specone` (or `pipx upgrade specone`) brings the newest
  release, never unreleased work.
- **Uninstall:** `uv tool uninstall specone` (or `pipx uninstall specone`).
- **New releases:** `specone next` (and `/specone:status`)
  names a newer release and its update command. Turn it off with
  `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false` (off in CI).

## Team: git submodule

A submodule pins one specone version for everyone. It uses the slim `dist`
branch: only the launcher, the plugin and the CLI.

```sh
git submodule add -b dist https://github.com/visieai/specone.git tools/specone
tools/specone/specone init --tools codex,cursor
git add .gitattributes .gitmodules tools/specone .specone AGENTS.md .agents/skills/specone-*
git commit -m "chore: add specone"
```

- `init` prints the `git add` line for what it wrote, including
  `.specone/bin/specone`, a launcher that works in every clone. Each skill
  folder links into `tools/specone` (or is copied), so updating the
  submodule updates the skills.
- Teammates run `git clone --recursive <your repo>`, or
  `git submodule update --init` in a clone they already have.
- **Update:** `git submodule update --remote tools/specone`, then
  `git add tools/specone && git commit -m "chore: update specone"` and
  `.specone/bin/specone init` once. Teammates run
  `git submodule update --init` after they pull.
- **specone in a local folder:** git blocks the `file` transport, so use
  `git -c protocol.file.allow=always submodule add -b dist /path/to/specone tools/specone`.
  Teammates need the same path and `-c` option when they clone.

## Windows

specone runs on Windows; CI tests every change on Windows, macOS and Linux.

- **Claude Code plugin:** install Git for Windows and Python 3.11 or newer
  (python.org; the launcher finds `py -3` or `python`). Claude Code runs
  hook commands in Git Bash when it is installed, else in PowerShell, where
  the guard hook cannot start, so Claude Code blocks the tool calls it
  guards. uv and pipx work as anywhere else.
- **Team submodule:** for the first `init`, run
  `py -3 tools\specone\plugin\cli\bin\specone init --tools codex` (or
  `python` instead of `py -3`). After that, use `.specone\bin\specone.cmd`.
- **Test commands** run in `cmd.exe` (for example `python -m pytest`).
- Without symlink support (git `core.symlinks=false`, the Windows default) a
  linked `specone-*` skill folder becomes a small text file. Run
  `init --tools` again to replace it with a copy, then commit only the paths
  init prints, never `git add -A`.

## Supported AI tools

`specone init --tools <names>` places the skills as `specone-<name>`
folders where each tool reads them and records the names in
`.specone/config.toml`; a later `specone init` checks them again.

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
| codex | gpt-6.2-sol | codex-cli 0.180.0 | 0.32.0 | 2026-12-24 | pass |
| antigravity | gemini-3.1-flash-lite | not yet run | - | - | not yet run |
| copilot | default | not yet run | - | - | not yet run |

### Good to know

Other agents whose own docs say they read `.agents/skills/` (Kiro CLI
3.7.1 or later, goose, Junie; read 2026-12-24) get the skills with
`specone init --tools codex`; none of them is tested with specone.

When lost, ask for the skill `specone-help`. The owner's slash commands
(`/specone:approve` and `/specone:waive`, which only a
person can start) exist only with the Claude Code plugin; elsewhere, run
the CLI command the agent shows (such as `specone approve <ID>`) in a
terminal. Re-running init, skill conflicts and init warnings:
[troubleshooting](troubleshooting.md#skill-folders-and-init-warnings).

## CI

`specone validate --require-tests --from-state implementing` exits 1 when a
spec is malformed, a spec in `implementing` or later has an untested
criterion, a test names an unknown criterion, or approved criteria changed
(drafts stay warnings). Commit each spec's `state.json`; it reads them.
GitHub Actions, with specone as a submodule in `tools/specone`:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with: {submodules: recursive}
- uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
  with: {python-version: "3.12"}
- run: tools/specone/specone adopt --check   # only with Spec Kit or Superpowers
- run: tools/specone/specone validate --require-tests --from-state implementing
```

Without a submodule, install it in the job with the pipx line above. Keep
third-party actions pinned to a full commit SHA. When init warned
`launcher_absolute`, use `tools/specone/specone`, not `.specone/bin/specone`.
Spec-aware PR review: the free [review Action](https://github.com/visieai/specone/blob/main/review/README.md). What
`specone approve` stores: [troubleshooting](troubleshooting.md#is-my-email-stored).

### Weekly dependency check

`specone init --audit-schedule` adds a weekly `specone audit` workflow that
keeps one open issue with the advisories. GitHub pauses scheduled workflows
in a public repository after 60 days without activity.
[Details](guide.md#weekly-dependency-check).

### Pull request check

`specone init --pr-check` adds a workflow that runs
`specone validate --require-tests` on each pull request.
[Details](guide.md#pull-request-check).

## Spec Kit and Superpowers

specone checks these tools' output without changing their files.

- `specone adopt` gives Spec Kit acceptance scenarios and Superpowers plan
  tasks stable IDs in `.specone/adopted.json` and a spec each in
  `specs/features/` (commit both); `specone validate --require-tests` shows
  what has no test. `specone adopt --check` exits 1, writing nothing, when a
  source changed since the last `specone adopt`.
- **Spec Kit:** `specify extension add --dev tools/specone/plugin/integrations/speckit`
  lists untested acceptance scenarios after each `/speckit.implement`
  ([its README](https://github.com/visieai/specone/blob/main/plugin/integrations/speckit/README.md)).
- **Superpowers (with the Claude Code plugin):** the plugin's hook adopts
  each plan as soon as Superpowers writes it and tells the agent the IDs.
  Untested plan tasks show in `specone validate --require-tests`, in CI and
  in `/specone:status`. Without Superpowers the plugin stays quiet.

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
open them; in Claude Code a hook and deny rules enforce it. How, its limits
and other AI tools: [security](security.md#secret-files).

## Network use

Four commands use the network. `specone audit` sends package names and
versions to OSV (osv.dev), never packages from a private registry, those in
`[audit] private_packages`, or Go modules matching `GOPRIVATE` (also read
from `go env`) ([details](security.md#what-the-audit-checks)).
`specone approve --pr` reads the spec pull request from GitHub through `gh`,
with your login. `specone next` asks GitHub's releases API at most once a
day and sends no project data. `specone pr`, only after your yes, pushes the
spec branch and opens a pull request through `gh`. More:
[SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md).
