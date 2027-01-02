# Install specone

specone needs Python 3.11 or newer and git. Without Python 3.11 or newer,
every launcher stops with "specone needs Python 3.11 or newer: install it from
https://www.python.org/downloads/" and names the Pythons it found. The
plugin's guard hook then blocks every tool call (exit 2) instead of turning
itself off.

## Quick install

**Claude Code** (2.1.275 or later; 2.1.287 or later for the `Next:` prompt
suggestion), in Claude Code:

```text
/plugin install specone --marketplace visieai/specone#dist
```

**Any other AI tool, or a terminal:** install the CLI with uv (or pipx):

```sh
uv tool install "git+https://github.com/visieai/specone.git@v0.37.0#subdirectory=plugin/cli"
```

Then run `specone init` once in your project. It finds the agents the
project already uses by their folders (`.codex/`, `.cursor/`, `.gemini/`,
`.github/copilot-instructions.md`, `.windsurf/`, `.clinerules` or `.cline/`,
`opencode.json` or `.opencode/`). It sets up their skills and prints
`detected: ...`. To choose the tools yourself, pass `--tools <name>` (names:
[Supported AI tools](#supported-ai-tools)). Once a tool list is recorded,
init uses it and detects nothing. When the project already has an
`AGENTS.md`, init adds the specone
[section](https://github.com/visieai/specone/blob/main/plugin/cli/src/specone/templates/AGENTS.md)
at its end between `<!-- specone -->` lines and changes nothing else in the
file.

Then follow the steps init prints: check the detected stacks and test
commands (Node covers JavaScript and TypeScript), fix warnings, run
`specone stack detect --write --confirmed`, fill the TODO notes in
`.specone/knowledge/`, and commit what init created, skills folder included.

## Check it works

Run `specone --version` in a terminal, or `/specone:help` in Claude Code.
Then start with `/specone:spec <idea>`; the first run sets the project up.

## Claude Code plugin

- Older Claude Code: `/plugin marketplace add visieai/specone#dist`, then
  `/plugin install specone@specone`. From a shell (2.1.292 or later):
  `claude plugin install specone --marketplace visieai/specone#dist`.
- `/specone:init` is only for setting up again or changing settings.
- The `dist` branch moves only when a release is published, never with
  unreleased work. Turn on auto-update in Claude Code's plugin manager
  (**Marketplaces**, **specone**; Claude Code keeps it off for non-official
  marketplaces), or follow [Upgrade](#upgrade). To uninstall: [Remove](#remove).
- The plugin brings its own CLI, `${CLAUDE_PLUGIN_ROOT}/cli/bin/specone`.
  It runs with the first Python 3.11 or newer it finds: `python3.14` down
  to `python3.11`, then `python3`, `python` and `py -3`. With none, it runs
  a `specone` on PATH, else it stops and names what it found. Stock macOS
  `python3` is 3.9. For a terminal CLI too, install it
  with uv or pipx. Leave `claude` out of `--tools`, or each skill shows twice.
- Setup turns on prompt suggestions in Claude Code
  (`"promptSuggestionEnabled": true`, only when absent; turn off in
  `/config`), so the `Next:` step can show as gray text
  ([guide](guide.md); none showing:
  [troubleshooting](troubleshooting.md#prompt-suggestion-missing)).

### Share the plugin with a team

`--scope project` records only `enabledPlugins` in the repository's
`.claude/settings.json`. The marketplace goes to the installer's user
settings. So each teammate also runs the same install line, inside the
repository:

```sh
claude plugin install specone --marketplace visieai/specone#dist --scope project
```

In Claude Code, use the same line as `/plugin install`.

So that Claude Code offers the plugin when a teammate trusts the folder,
commit this block in `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "specone": {
      "source": {"source": "github", "repo": "visieai/specone", "ref": "dist"}
    }
  },
  "enabledPlugins": {"specone@specone": true}
}
```

These two commands, run inside the repository, write it for you:

```sh
claude plugin marketplace add visieai/specone#dist --scope project
claude plugin install specone@specone --scope project
```

### Pin a version

To stay on one release, install from its tag:

```text
/plugin install specone --marketplace visieai/specone#dist-v0.37.0
```

A pinned install gets no updates, even after `claude plugin update`.
Claude Code knows a marketplace by one source, so remove it first
(`claude plugin marketplace remove specone`) before you add it from another
source, such as `#dist` again.

## One person: uv or pipx

- Instead of uv: `pipx install "git+https://github.com/visieai/specone.git@v0.37.0#subdirectory=plugin/cli"`.
- `@v0.37.0` pins the version: you stay on it until you upgrade.
- **Always the newest release:** install `@dist` instead of a tag; then
  `uv tool upgrade specone` (or `pipx upgrade specone`) brings the newest
  release, never unreleased work.
- Upgrade and uninstall: [Upgrade](#upgrade), [Remove](#remove).
- **New releases:** `specone next` (and `/specone:status`)
  names a newer release; `specone upgrade` installs it. Turn it off with
  `SPECONE_NO_UPDATE_CHECK=1` or `[updates] check = false` (off in CI).

## Codex in a linked worktree

If the local launcher or skills are ignored, run setup inside each new
worktree with your installed Specone CLI. In a Specone source checkout,
use `./specone` in place of `specone`.

```sh
cd "/path/to/linked worktree"
specone init --tools codex
.specone/bin/specone --version
```

You can repeat setup or preview it with `--dry-run`. Start a fresh Codex
session there and check `/skills` for the 11 `specone-*` skills. Init also
reports seven project roles in `.codex/agents/specone-*.toml`. It keeps
edits and warns if a name is taken or a file differs. Review the conflict
before using a custom role. When delegation is unavailable or unauthorized,
Specone uses the inline checklist.

Check the guard separately. If `.codex/hooks.json` is missing, rerun setup
and check for warnings. In a trusted project, use `/hooks` to review the
guard and decide whether to trust it. Init cannot confirm trust and leaves
your global Codex settings alone.

## Team: git submodule

A submodule pins one specone version for everyone. It uses the slim `dist`
branch: only the launcher, the plugin and the CLI.

```sh
git clone --depth 1 -b dist https://github.com/visieai/specone.git tools/specone
git submodule add -b dist https://github.com/visieai/specone.git tools/specone
git config -f .gitmodules submodule.tools/specone.shallow true
tools/specone/specone init --tools codex,cursor
git add .gitattributes .gitmodules tools/specone .specone AGENTS.md .agents/skills/specone-* .codex/hooks.json .codex/agents/specone-*.toml
git commit -m "chore: add specone"
```

- `init` prints the `git add` line for what it wrote, including
  `.specone/bin/specone`, a launcher that works in every clone. Use that line
  when it names more files, for example in a project with a `.claude/`
  folder. Each skill
  folder links into `tools/specone` (or is copied), so updating the
  submodule updates the skills.
- Teammates clone your repo, then run these two lines in it:

  ```sh
  git clone --depth 1 -b dist https://github.com/visieai/specone.git tools/specone
  git submodule update --init --depth 1
  ```

  The two lines are for a fresh clone. If `tools/specone` is already
  filled, run only `git submodule update --init --depth 1`.
- `git clone --recursive <your repo>` also works, but it downloads one
  commit of every specone branch, not only `dist`.
- **Update:** `git submodule update --remote tools/specone`, then
  `git add tools/specone && git commit -m "chore: update specone"` and
  `.specone/bin/specone init` once. Teammates run
  `git submodule update --init --depth 1` after they pull.
- **specone in a local folder:** git blocks the `file` transport, so use
  `git clone --depth 1 -b dist file:///path/to/specone tools/specone`, then
  `git -c protocol.file.allow=always submodule add -b dist file:///path/to/specone tools/specone`.
  The shallow clone keeps the download to one commit of `dist`.
  Teammates need the same path and `-c` option:
  `git clone --depth 1 -b dist file:///path/to/specone tools/specone`, then
  `git -c protocol.file.allow=always submodule update --init --depth 1`.

## Upgrade

Run `specone upgrade` (in a project with the launcher:
`.specone/bin/specone upgrade`). It finds out how specone was installed,
shows the commands below, runs them and says what is left to do.
`specone upgrade --dry-run` only shows them. Only a person runs it; an agent
is refused. When it is not sure (a pinned plugin, an unknown install, a
changed submodule, no answer from GitHub), it changes nothing and shows the
commands. On Windows, run the uv, pipx or pip command yourself, in
PowerShell or cmd: Windows cannot replace a program while it runs.

By hand:

- **Claude Code plugin:** `claude plugin marketplace update specone`, then
  `claude plugin update specone@specone`. Restart Claude Code, then update
  with `/specone:init`, or `specone init` in a terminal, once in each
  project. For a project install, run the update with `--scope project`
  inside that project:
  `claude plugin update specone@specone --scope project`.
- **A pinned install (`#dist-v...`)** moves to `#dist` once:
  `claude plugin marketplace remove specone`, then the install line,
  `/plugin install specone --marketplace visieai/specone#dist`.
- **uv or pipx:** run the `uv tool install` (or `pipx install`) line again
  with the new tag and `--force`; with `@dist`, run `uv tool upgrade specone`
  (or `pipx upgrade specone`). Then `specone init` once in each project.
- **pip in a virtual environment:** with that environment's Python, run
  `python -m pip install --upgrade "git+https://github.com/visieai/specone.git@v0.37.0#subdirectory=plugin/cli"`
  with the new tag. Then `specone init` once in each project.
- **Submodule:** `git submodule update --remote tools/specone`, then commit
  and run `.specone/bin/specone init` once
  ([Team: git submodule](#team-git-submodule)).
- Until you run init, `specone next` shows one line that counts the skill
  copies older than the CLI and names the init command that updates them.
  Linked copies (a submodule install) follow the CLI and are not counted.
- An edited skill copy: `specone init --replace-skills` backs it up and
  places the new one ([troubleshooting](troubleshooting.md)).

## Update check fails

When the check for a new release failed on 3 days, `specone next` shows one
line with the cause, at most one day a week:

- **Certificate problem:** Python cannot check GitHub's certificate. On macOS
  with Python from python.org, open the folder `/Applications/Python 3.x`
  (your version) and run `Install Certificates.command` once. Behind a
  company proxy with its own certificate, set `SSL_CERT_FILE` to your
  company's certificate file.
- **Network problem:** no connection to `api.github.com`, or a slow one. Behind
  a proxy, set `HTTPS_PROXY`.
- **GitHub limit:** GitHub refused the request for now. specone asks again
  after 4 hours.
- **Other problem:** GitHub's answer could not be read. If it stays, look for
  a new release at
  [the releases page](https://github.com/visieai/specone/releases).

To turn the check off, set `SPECONE_NO_UPDATE_CHECK=1` or
`[updates] check = false` in `.specone/config.toml`.

## Remove

- **Claude Code plugin:** `claude plugin uninstall specone@specone`, then
  `claude plugin marketplace remove specone`. For a project install, run
  the uninstall inside that project with `--scope project`:
  `claude plugin uninstall specone@specone --scope project`.
- **CLI:** `uv tool uninstall specone` (or `pipx uninstall specone`).
- To take specone's files out of a project too:
  [troubleshooting](troubleshooting.md#remove-specone-from-a-project).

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
- Without symlink support (git `core.symlinks=false`, the Windows default),
  a linked `specone-*` skill folder becomes a small text file. Run
  `init --tools` again to replace it with a copy, then commit only the paths
  init prints, never `git add -A`.

## Supported AI tools

`specone init --tools <names>` places the skills as `specone-<name>`
folders where each tool reads them. It records the names in
`.specone/config.toml`, and a later `specone init` checks them again.

| Tool | `--tools` name | Skills folder | How to start | Support | Status |
|---|---|---|---|---|---|
| Claude Code | plugin, or `claude` | plugin, or `.claude/skills/` | `/specone:spec` or `/specone-spec` | full (plugin, helper agents, hooks); add `@AGENTS.md` to a `CLAUDE.md` | verified |
| OpenAI Codex | `codex` | `.agents/skills/` | `$specone-spec` (or choose it from `/skills`) | skills + project agents + `AGENTS.md` | integration files verified |
| GitHub Copilot | `copilot` | `.agents/skills/` | skill `specone-spec` | skills; VS Code needs `chat.useAgentsMdFile` for `AGENTS.md` | integration files verified |
| Cursor | `cursor` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Antigravity CLI (`agy`), Gemini CLI | `antigravity` or `gemini` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` (older Gemini CLI needs `context.fileName`) | compatible |
| Windsurf | `windsurf` | `.agents/skills/` | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Cline | `cline` | `.cline/skills/` | skill `specone-spec` | skills; `AGENTS.md` not checked | compatible |
| OpenCode | `opencode` | `.agents/skills/` | skill `specone-spec` | skills; `AGENTS.md` not checked | compatible |
| Zed | `zed` | `.agents/skills/` (trusted worktree) | skill `specone-spec` | skills + `AGENTS.md` | compatible |
| Aider | none | none | `aider --read AGENTS.md`, then `specone next` | CLI + `AGENTS.md` only | compatible |

**Verified** means the whole flow was run in that tool and recorded. Claude Code is also checked in automated evals.
**Integration files verified** means the skills and `AGENTS.md` were checked
against the tool's own docs. A full run there is not recorded yet.
**Compatible** means the skills install there, but neither check was done.

### Owner steps and the guard hook

An owner step is one only a person may take: approve a spec or waive a
finding. The skill ends its reply with a `Next:` line that holds exactly
what to type. In copied skills it starts with `!`, such as
`! .specone/bin/specone approve`. The local Codex CLI and Copilot CLI run a
prompt line that starts with `!` as a shell command, so you paste only the
code span into the prompt. In a terminal or a tool without that shell mode,
drop the `!`. With the Claude Code plugin you get the slash command, and it
shows as the prompt suggestion.

`specone init --tools codex`, `copilot` or `gemini` also adds a guard hook.
It refuses an agent's shell command that would approve or waive for you,
and names the command you type instead: `! .specone/bin/specone approve ABC`
in Codex and Copilot CLI, the bare `.specone/bin/specone approve ABC` in
Gemini CLI. It also refuses the same proof-file writes and secret files as
in Claude Code, on the tools in the table below. The hook files are
`.codex/hooks.json` (Codex, `PreToolUse`), `.github/hooks/specone.json`
(Copilot CLI, `preToolUse`, bash only) and `.gemini/settings.json` (Gemini
CLI, `BeforeTool`). Each host checks only the tools its docs confirm:

| Host | Checked by the hook | Not guarded |
|---|---|---|
| Codex | shell commands (`Bash`), `apply_patch` file edits | `write_stdin` (input to a shell that is already running), MCP tools |
| Copilot CLI | `bash` (init adds only this `preToolUse` entry); the guard also reads `Read`, `Write` and `Edit` in the `PreToolUse` (VS Code) form, but only from a `PreToolUse` hook you add | `powershell` (Windows), `edit`, `create` and `view` (GitHub's docs do not name their path field), `glob`, `grep`, MCP tools |
| Gemini CLI | `run_shell_command`, `write_file`, `replace`, `read_file`, `glob`, `grep_search` | `read_many_files`, `list_directory`, MCP and extension tools |

An installed hook is not yet an active one: init reports the file it
wrote, and the tool decides when to load it. The guard covers these tools
only while the hook is active. It does not promise to stop every file edit
an agent makes.

Each host's hook fails open: a missing launcher, a hook error or a host
timeout lets the call go on (Copilot CLI's docs say timeouts always fail
open). When the launcher is missing or fails, the hook writes one line on
stderr, "specone guard did not run (.specone/bin/specone missing or
failed); this call was not checked. Run `specone init`.", and exits 0;
whether the tool shows that line is up to the tool. When the launcher is
not in git (`absolute` or `plugin` mode), init warns `guard_hook_local`:
the hook works only where `specone init` ran, and is off in other clones
until init runs there. Each file-tool call adds one hook run, about 80 ms.

For Codex, the hook in `.codex/hooks.json` runs only in a trusted project,
after you review and trust it in `/hooks`. Codex asks you to trust the hook
again after a change to its definition, such as the new `apply_patch`
matcher after you run `specone init` again. In a linked worktree, check in
`/hooks` which copy of the file Codex loaded. A tool with no specone hook is
not guarded: there the human-only rule is an instruction to the agent.

What you type for an owner step, and whether the guard hook covers it:

- **Claude Code:** slash command or `!`, suggested; guarded.
- **OpenAI Codex:** local Codex CLI: paste the code span starting with `!`;
  other surfaces: run the command in a terminal without `!`; guard hook once
  trusted in `/hooks`.
- **GitHub Copilot:** Copilot CLI: paste the code span starting with `!`,
  guard hook (not on Windows PowerShell); other surfaces: run the command in
  a terminal without `!`, not guarded.
- **Cursor:** run the command in a terminal without `!`; not guarded.
- **Antigravity CLI (`agy`), Gemini CLI:** run the command in a terminal
  without `!`; Gemini CLI: guard hook; Antigravity: not guarded.
- **Windsurf:** run the command in a terminal without `!`; not guarded.
- **Cline:** run the command in a terminal without `!`; not guarded.
- **OpenCode:** run the command in a terminal without `!`; not guarded.
- **Zed:** run the command in a terminal without `!`; not guarded.
- **Aider:** run the command in a terminal without `!`; not guarded.

### Live checks

One headless run of a fixed spec scenario per tool (`make tool-live`, owner only). A pass does not change the Status above.

| Tool | Model | Tool version | specone version | Date | Result |
|---|---|---|---|---|---|
| gemini | gemini-3.1-flash-lite | not yet run | - | - | not yet run |
| opencode | deepseek/deepseek-flash | not yet run | - | - | not yet run |
| codex | gpt-6.2-sol | codex-cli 0.180.0 | 0.32.0 | 2026-12-24 | pass |
| antigravity | gemini-3.1-flash-lite | not yet run | - | - | not yet run |
| copilot | default | not yet run | - | - | not yet run |

### Good to know

!!! note "Only in Claude Code"
    the native plugin, the hook on every file tool, and the owner's slash
    commands. Codex, Copilot CLI and Gemini CLI also get the guard hook for
    owner steps, proof files and secret files, on the tools listed above.
    Every other tool gets the skills and `AGENTS.md` only, so there those
    rules are instructions, not enforced.

**Helper agents:** the steps use fresh subagents where the tool has them.
Without subagents, the session does the step itself. Native plugins for
other tools are a proposal
([proposals/2026-12-08-native-plugins.md](https://github.com/visieai/specone/blob/main/docs/proposals/2026-12-08-native-plugins.md)).

Several tools at once: `specone init --tools codex,cursor`. With the
plugin, leave `claude` out, or each skill shows twice.

Other agents whose own docs say they read `.agents/skills/` (Kiro CLI
3.7.1 or later, goose, Junie; read 2026-12-24) get the skills with
`specone init --tools codex`. None of them is tested with specone.

When lost, ask for the skill `specone-help`. The owner's slash commands
(`/specone:approve` and `/specone:waive`, which only a
person can start) exist only with the Claude Code plugin. Elsewhere, paste the `Next:` code span that starts with `!` into a
tool with shell mode, or run it without the `!` in a terminal. Re-running init, skill conflicts and init warnings:
[troubleshooting](troubleshooting.md#skill-folders-and-init-warnings).

## CI

`specone validate --require-tests --from-state implementing` exits 1 when a
spec is malformed, a spec in `implementing` or later has an untested
criterion, a test names an unknown criterion, or approved criteria changed.
Drafts stay warnings. Commit each spec's `state.json`, since it reads them.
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
[Details](review-pull-requests.md#weekly-dependency-check).

### Pull request check

`specone init --pr-check` adds a workflow that runs
`specone validate --require-tests` on each pull request.
[Details](review-pull-requests.md#pull-request-check).

## Spec Kit and Superpowers

specone checks these tools' output without changing their files.

- `specone adopt` gives Spec Kit acceptance scenarios and Superpowers plan
  tasks stable IDs in `.specone/adopted.json` and a spec each in
  `specs/features/` (commit both). `specone validate --require-tests` shows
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

specone keeps agents away from secret files. They are `.env` and `.env.*`,
and keys (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `id_rsa*`, `id_ed25519*`).
The list also covers `credentials*`, `.npmrc`, `.netrc`, `.pypirc`, `.yarnrc.yml`,
`.git-credentials`, `pip.conf`, `pip.ini`, `*.tfvars`, `*.tfstate`,
`.pgpass`, `.dockercfg`, `.docker/config.json`, `.kube/config`, `*.jks`,
`*.keystore`, and every file under a `.ssh/`, `.aws/` or `secrets/` folder.
It also covers `*.tfvars.json`, `*.tfstate.*`, `.terraformrc`, `terraform.rc`,
`postgresql/pgpass.conf`, `.yarnrc`, `.s3cfg`, `id_ecdsa*`, `id_dsa*`,
`*.ppk`, `*.p8`, `_netrc`, `.envrc`, `.vault-token`, `gh/hosts.yml`
(`github cli/hosts.yml` on Windows), and every file under a `.gnupg/` or
`.azure/` folder. It also covers env files by any name (`*.env`), `.dev.vars`, `local.settings.json`,
`application_default_credentials.json`, `.credentials.json`, `.codex/auth.json`,
`composer/auth.json`, `.composer/auth.json`, `service-account*.json` and
`*-service-account*.json`. A harmless env file such as
`test.env` stays refused until the project allows that one file with
`!<path>`. A root `auth.json` is left out, because many apps keep
translations in it; a Composer project adds it with
`[secrets] files = ["/auth.json"]`.
`.env.example`, `.env.sample` and `.env.template` are allowed. Add your own
files with `[secrets] files` in `.specone/config.toml` (see the
[guide](guide.md)): gitignore-style patterns such as `"certs/"` or
`"*.secret.txt"`. A tracked file with no secret in it, such as `pip.conf`,
stays refused until the project allows that one file with `!<path>`, such
as `"!pip.conf"`. `!` never opens a key file. Every skill says never to
open secret files, and in Claude Code a hook and deny rules enforce it. How it
works, its limits and other AI tools: [security](security.md#secret-files).

## Network use

Five commands use the network. `specone audit` sends package names and
versions to OSV (osv.dev). It never sends packages from a private registry,
those in `[audit] private_packages`, or Go modules matching `GOPRIVATE` (also read
from `go env`) ([details](security.md#what-the-audit-checks)).
`specone approve --pr` reads the spec pull request from GitHub through `gh`,
with your login. `specone next` asks GitHub's releases API at most once a
day (4 hours after a failure) and sends no project data. `specone upgrade` asks it too, then starts
`claude`, `uv`, `pipx`, `pip` or `git`, which download the release. `specone pr`, only after your yes, pushes the
spec branch and opens a pull request through `gh`. More:
[SECURITY.md](https://github.com/visieai/specone/blob/main/SECURITY.md).
