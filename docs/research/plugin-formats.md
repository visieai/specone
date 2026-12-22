# Research: plugin and skill formats (fspec Step 1.4)

> **Record.** Written when specone was named fspec; read fspec as specone
> ([D0037](../decisions/0037-rename-to-specone.md)).

All sources read on 2026-12-01. "Not documented" means the page read did not say.
Abbreviation: CC = Claude Code. `CCD` = `https://code.claude.com/docs/en`.

> Note (2026-12-01): fspec no longer has a common-knowledge submodule
> (D0035); the remarks about it below are kept as history.
>
> Update (2026-12-01, second read): section 5 re-checks every source against
> the live docs. Where section 5 differs from sections 1-3, section 5 wins.
> Biggest change: Gemini CLI has been replaced by Antigravity CLI (`agy`).

## Summary of recommendations

1. **D0020 item 6: choose (b), move the CLI inside `plugin/`.** Keep a marketplace file at
   the repo root (`.claude-plugin/marketplace.json`, plugin `source: "./plugin"`). Reasons:
   - For any marketplace installed from git, CC copies **only the plugin directory** into
     `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`. Files outside it are not
     copied, and `../` paths do not resolve. So the CLI must sit inside the plugin root (1c).
   - (a) is officially supported (`"source": "./"`), but then the **whole repo** is copied
     per version, the root `CLAUDE.md` makes `validate --strict` fail, and our local-URL
     submodule is fetched if any plugin file mentions its path.
   - A symlink from `plugin/` to `packages/cli` is rejected (it leads outside the plugin).
   - Cost of (b): move `packages/cli` into `plugin/` and fix `pyproject.toml`, Makefile, CI.
2. **Plugin layout:** `plugin/.claude-plugin/plugin.json` (only `name` is required). Add
   `version`, `description` and `author`, or validate warns. Put `skills/<name>/SKILL.md`,
   `agents/*.md` and `hooks/hooks.json` at the plugin root, not inside `.claude-plugin/`.
   Validate with `claude plugin validate ./plugin --strict` and `claude plugin validate .`.
3. **CLI path at run time:** use `${CLAUDE_PLUGIN_ROOT}` in hook `command`/`args`, MCP/LSP
   config, and the **Markdown body** of skills and agents, where CC substitutes it inline.
   It is **not** in the Bash tool's environment, so skill bodies must contain the literal
   `${CLAUDE_PLUGIN_ROOT}/...` text (substituted at load). The path changes on every update:
   keep state in `${CLAUDE_PLUGIN_DATA}` or the project's `.fspec/`.
4. **D0020 install commands confirmed:** `/plugin marketplace add <owner>/<repo>`,
   `/plugin install fspec@fspec` (marketplace and entry both named `fspec`), `/fspec:init`.
5. **Portable skills:** follow agentskills.io (`name` 1-64 chars `[a-z0-9-]`, equals the
   folder name; `description` 1-1024 chars). `fspec init --tools`: `.agents/skills/` serves
   Codex, Gemini, Cursor, Copilot; `.claude/skills/` serves CC. AGENTS.md is read natively by
   Codex, Cursor, Copilot and CC (CC only without CLAUDE.md); Gemini needs `context.fileName`.
6. **Naming tension:** CC uses the folder name as the slash command (`/fspec:<folder>`), and
   the spec requires `name` == folder. A folder `init` gives `/fspec:init` in CC but a bare
   `init` skill in other tools. Decide whether the portable copies get a prefix.

## 1. Claude Code plugins

### 1a. `plugin.json` and folder layout
Source: CCD/plugins-reference, served as "Plugin manifest reference" (canonical
CCD/plugins/manifest-reference.md).
- The manifest is optional. It lives at `.claude-plugin/plugin.json`. "Put every other
  plugin file at the plugin root, not inside `.claude-plugin/`."
- **Required:** `name`, "the only required key". It must be non-empty, with no spaces, `@`,
  `:` or path separators. Use kebab-case. Names starting with `claude-`, `anthropic-` or
  `cc-plugin-` are reserved and cause an error.
- **Optional:** metadata `$schema`, `displayName`, `version`, `description`, `author`
  (`name` required; `email`, `url`), `homepage`, `repository`, `license`, `keywords`,
  `metadata`; listing `icon`, `documentationUrl`, `supportUrl`, `privacyPolicyUrl`,
  `termsOfServiceUrl`; behaviour `defaultEnabled`, `engines`, `dependencies`, `network`,
  `userConfig`, `types`, `channels`; components `skills`, `commands`, `agents`, `hooks`,
  `mcpServers`, `lspServers`, `outputStyles`, `workflows`, `experimental.*`.
- Unknown top-level keys are stripped. `validate` warns about them. It also warns about a
  missing `version`, `description` or `author`.
- **Path rules:** every component path is relative and must start with `./`. Paths must
  resolve inside the plugin root and must exist. A `..` path is an error.
- **Default layout:** `skills/<name>/SKILL.md`, `commands/` ("Prefer `skills/` for new
  plugins"), `agents/` (`.md` files), `hooks/hooks.json`, `.mcp.json`, `.lsp.json`,
  `output-styles/`, `workflows/`, `themes/`, `monitors/monitors.json` and `bin/`.
  `bin/` goes on the Bash PATH ("claude.ai and Cowork don't install a plugin that has this
  directory"). A root `SKILL.md` with no `skills/` loads as one skill. A root `CLAUDE.md`
  is not loaded, and validate warns.
- `skills` in the manifest adds to `skills/`. `commands` and `agents` replace their
  defaults. `hooks` and `mcpServers` merge with their default files.

### 1b. `marketplace.json`
Sources: CCD/plugins/marketplace-reference.md and CCD/plugin-marketplaces (shown as
"Create a marketplace").
- The file lives at `<root>/.claude-plugin/marketplace.json`. Relative sources resolve from
  `<root>`, not from `.claude-plugin/`.
- **Required:** `name`, `owner` (`owner.name` is required; `email` and `url` are optional)
  and `plugins` (an array).
- **Optional:** `$schema`, `description` (warned if missing), `version`, `metadata.*`
  (incl. `pluginRoot` for bare names), `forceRemoveDeletedPlugins`,
  `allowCrossMarketplaceDependenciesOn`, `renames`.
- **Entry:** `name`, `source` required; optional `description`, `version`, `category`,
  `tags`, `strict` (default true), `relevance`, `dependencies`, `engines`, `defaultEnabled`,
  `displayName`, `metadata`, `headers`, `headersHelper`, plus any `plugin.json` field.
  Keep the entry name equal to the manifest name.
- **Source forms:**
  - Relative path: `"./plugins/x"`. It "Must start with `./`". "`"."` on its own means the
    root itself", and the docs also show `"source": "./"` for "A plugin at the marketplace
    root". **So yes, the repo root can be the plugin root.** Paths containing `..` fail.
  - `{"source":"github","repo":"owner/repo","ref":"v2.0.0","sha":"<40 hex>"}`
  - `{"source":"url","url":"https://host/x.git","ref":"main"}`, for any git URL.
  - `{"source":"git-subdir","url":"owner/repo or git URL","path":"tools/x"}`, a sparse
    checkout of one folder.
  - Also `npm` (`package`, `version`, `registry`), `archive` (`url`, `sha256`) and
    `command` (`command`, `timeout`, `mode`).
- Relative paths resolve only when the marketplace was added from github, git, a file or a
  directory. They do not resolve from a `url` marketplace, which fetches only the JSON file.

### 1c. What gets installed, and the path variables
Sources: CCD/plugins/loading.md, CCD/plugins/manifest-reference.md and
CCD/plugins/marketplace-reference.md.
- A git marketplace is cloned into `~/.claude/plugins/marketplaces/<name>/`.
  - **"Every other marketplace plugin: Claude Code copies the plugin into
    `cache/<marketplace>/<plugin>/<version>/` at install and loads that copy. Files outside
    the plugin directory aren't copied, so when a script inside a copied plugin reads a path
    above the plugin root, such as `../shared`, it doesn't find them."**
- **Loaded in place, not copied:** `--plugin-dir` and skills-directory plugins, and
  relative-path plugins in a marketplace added from a **local path** (`CLAUDE_PLUGIN_ROOT`
  points at the source folder). A local install therefore does not test the copy.
- **Escaping the plugin root:** CC rejects component paths outside the plugin root, such as
  `../x`, and "A symlink that leads outside the plugin". The only exception is links
  between plugins within one marketplace.
- **Submodules:** a root plugin (`"source": "./"`) "gets every submodule ... or none".
- **`${CLAUDE_PLUGIN_ROOT}`** is the "Absolute path of the plugin's installed version". It
  resolves in hook `command`/`args` (also exported to the process), MCP stdio
  `command`/`args`/`env` (exported), MCP `url`/`headers`, LSP config, and "Skill, command,
  and agent content: Anywhere in the Markdown body".
- "The variables aren't present in the environment of commands Claude runs through the Bash
  tool". In skill text, write `${...}` in the body and it is substituted inline.
- Also: `${CLAUDE_PLUGIN_DATA}` (`~/.claude/plugins/data/<id>/`, kept across updates),
  `${CLAUDE_PROJECT_DIR}`, and in skills `${CLAUDE_SKILL_DIR}` (source: CCD/skills.md).
- The root path changes per version (old one removed 14 days later). Only Node deps
  (`package.json` + lockfile) are auto-installed; none for Python. D0003 fits.

### 1d. SKILL.md frontmatter in Claude Code
Source: CCD/skills.md.
- `name` (slash name; defaults to folder name), `description` (recommended; with
  `when_to_use` truncated at 1,536 chars), `argument-hint`, `arguments` (named positional),
  `disable-model-invocation` (default false), **`user-invocable: false` (hides from the `/`
  menu; only Claude invokes)**, `allowed-tools`, `disallowed-tools`, `model`, `effort`,
  `context: fork` + `agent`, `hooks`, `paths`, `shell`, `background`, `metadata`,
  `license`, `compatibility`. Unknown fields are ignored without error.
- **Arguments:** `$ARGUMENTS` (all; if no placeholder is used CC appends
  `ARGUMENTS: <value>`), `$ARGUMENTS[N]` / `$N` (0-based, shell-style quoting), `$name`.
- `` !`cmd` `` (or a fenced ```` ```! ```` block) runs before the skill is sent to Claude
  and inlines the output.
- `${CLAUDE_PLUGIN_ROOT}` is substituted inline in skill, command and agent Markdown
  bodies (CCD/plugins-reference.md, "Where each variable resolves", checked
  2026-12-23). It is not set in the environment of Bash tool commands.
- A plugin skill is invoked as `/plugin-name:skill-name`.

### 1e. Subagent (`agents/*.md`) frontmatter
Source: CCD/sub-agents.md.
- **Required:** `name` (at most 256 chars, no `:`) and `description`.
- **Optional:** `tools` (inherits all if omitted), `disallowedTools`, `model` (`sonnet`,
  `opus`, `haiku`, `fable`, full ID, `inherit`), `permissionMode`, `maxTurns`,
  `autoCompactWindow`, `skills` (preloaded), `mcpServers`, `hooks`, `memory`, `background`,
  `omitClaudeMd`, `effort`, `isolation: worktree`, `color`, `initialPrompt`, `experimental`.
- **Plugin subagents ignore `hooks`, `mcpServers`, `permissionMode` and `initialPrompt`.**
  Ship hooks in `hooks/hooks.json` instead.

### 1f. `hooks/hooks.json`: PreToolUse on Bash
Sources: CCD/hooks.md and CCD/plugins/manifest-reference.md. The file needs the top-level
`"hooks"` wrapper.
```json
{ "description": "fspec dependency gate",
  "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [
    { "type": "command", "if": "Bash(git commit *)",
      "command": "python3", "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/gate.py"], "timeout": 30 } ] } ] } }
```
- With `args`: exec form, no shell; without: `sh -c` (quote `"${CLAUDE_PLUGIN_ROOT}"`).
  `if` holds one permission rule, "best-effort". Stdin has `tool_name`, `tool_input.command`,
  `cwd`, `session_id`, `hook_event_name`.
- **Block:** exit 2, or print
  `{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"..."}}`.
  Values `allow`, `deny`, `ask`, `defer` (`-p` only); precedence deny > defer > ask > allow;
  `updatedInput` and `additionalContext` also supported.

### 1g. Validate and install locally
Sources: CCD/plugins/cli-reference.md and CCD/plugin-marketplaces.
- **Validate:** `claude plugin validate <path> [--strict] [--json]` (exit 0 pass, 1 fail,
  2 unexpected). Checks `marketplace.json` if present, else `plugin.json`, else component
  files; a marketplace run does not open plugins in other folders, so validate each plugin
  folder too. In a session: `/plugin validate <path>`.
- **Session only:** `claude --plugin-dir ./plugin` (repeatable; loads as `<name>@inline`).
- **Local marketplace:** `claude plugin marketplace add ./` (also `../path`, `/path`,
  `~/path`), then `claude plugin install fspec@fspec [--scope user|project|local]`, then
  `/reload-plugins`; check with `claude plugin list`.
- **Remote:** `claude plugin marketplace add owner/repo[@ref]`. Inside a session:
  `/plugin marketplace add ...` and `/plugin install name@marketplace`.

## 2. Agent Skills open standard
Source: https://agentskills.io/specification.
- **Layout:** `skill-name/SKILL.md` is required. `scripts/`, `references/`, `assets/` and
  other folders are optional.
- **`name`:** required. 1-64 chars, only `a-z`, `0-9` and `-`, no leading or trailing
  hyphen, no `--`, and it "Must match the parent directory name".
- **`description`:** required, 1-1024 chars. It should say what the skill does and when to
  use it.
- **Optional:** `license`; `compatibility` (1-500 chars); `metadata` (string-to-string
  map); `allowed-tools` (space-separated; "Experimental", support varies).
- **Body:** no format rules. Recommended under 500 lines and under 5000 tokens. Move detail
  into referenced files.
- **Scripts and files:** use "relative paths from the skill root", for example
  `scripts/extract.py`. Keep references one level deep.
- **Validation:** `skills-ref validate ./my-skill`
  (github.com/agentskills/agentskills/tree/main/skills-ref).
- CC states it "follow[s] the Agent Skills open standard" and extends it (source:
  CCD/skills.md).

## 3. Project skill folders and AGENTS.md, per tool

| Tool | Project skills folder | Reads AGENTS.md |
|---|---|---|
| Claude Code | `.claude/skills/<name>/SKILL.md`. `.agents/skills` is not documented | Yes, from v2.1.277, but by default only when no CLAUDE.md/CLAUDE.local.md is in the cwd or above. Setting `claude-md-and-agents-md` loads both. Our repo has CLAUDE.md, so use `@AGENTS.md` import or that setting |
| OpenAI Codex | `.agents/skills` in each folder from cwd up to the repo root. User: `~/.agents/skills`. Admin: `/etc/codex/skills` | Yes. Global `~/.codex/AGENTS.override.md` or `AGENTS.md`, then one file per folder from the git root down to cwd. Default 32 KiB cap (`project_doc_max_bytes`) |
| Cursor | `.agents/skills/` and `.cursor/skills/`. Also loads `.claude/skills/` and `.codex/skills/` "for compatibility" | Yes, root `AGENTS.md`, picked up automatically. Nested files not documented |
| Gemini CLI | `.gemini/skills/` or the `.agents/skills/` alias (the alias wins) | Not by default (default is GEMINI.md). Set `"context": {"fileName": ["AGENTS.md", ...]}` in settings.json |
| GitHub Copilot | `.github/skills`, `.claude/skills` or `.agents/skills`. VS Code Local sessions use `.github/skills/` and also read the other two | Yes. "nearest `AGENTS.md` ... takes precedence". VS Code: root file needs `chat.useAgentsMdFile`; nested needs `chat.useNestedAgentsMdFiles` (experimental, off by default) |

Sources for the table (all read 2026-12-01):
- **Claude Code:** CCD/skills.md, CCD/memory.md (section "AGENTS.md").
- **Codex:** https://developers.openai.com/codex/skills, which 308-redirects to
  https://learn.chatgpt.com/docs/build-skills. https://developers.openai.com/codex/guides/agents-md.md,
  which redirects to https://learn.chatgpt.com/docs/agent-configuration/agents-md.md.
- **Cursor:** https://cursor.com/docs/skills.md and https://cursor.com/help/customization/rules.md.
  Both 308-redirect to docs.grok.com/build/agents-window/... pages titled "Grok Build" that
  still use `.cursor` paths. The facts above come from those redirected pages. Re-check when
  Cursor's own docs are reachable.
- **URLs in `tools.py`** (Step 1.7b, P25, re-checked 2026-12-01): codex now points at
  https://learn.chatgpt.com/docs/build-skills and cursor at
  https://docs.grok.com/build/agents-window/skills, the targets of the 308 redirects. Both
  pages still list `.agents/skills` for project skills (the cursor page, titled "Agent
  skills | SpaceXSI Docs", lists `.agents/skills/` and `.cursor/skills/` and no longer
  names Cursor).
- **Gemini CLI:** https://geminicli.com/docs/cli/skills/ and https://geminicli.com/docs/cli/gemini-md/.
- **Copilot:** https://docs.github.com/en/copilot/concepts/agents/about-agent-skills,
  https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/add-custom-instructions/add-repository-instructions,
  https://code.visualstudio.com/docs/agents/reference/agent-skills-reference.md and
  https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference.md.
  Skills work in the Copilot app, CLI, cloud agent, code review, and agent mode in VS Code,
  Visual Studio and JetBrains. VS Code also supports `argument-hint`, `user-invocable`,
  `disable-model-invocation`.

Consequence for `fspec init --tools`:
one `.agents/skills/` copy covers Codex, Cursor, Gemini and Copilot; Claude Code needs
`.claude/skills/` (or the plugin); Gemini needs the settings snippet to read AGENTS.md.

## 4. D0020 item 6: (a) repo root as plugin root, or (b) CLI inside `plugin/`

Facts that decide it (1c):
- A git-installed plugin is copied, and only its own folder is copied.
- `..` paths and outward symlinks are rejected.
- `"./"` as a plugin source is allowed.

| | (a) repo root = plugin root (`"source": "./"`) | (b) everything under `plugin/` (`"source": "./plugin"`) |
|---|---|---|
| Works per docs | Yes. The docs mention "A repository that is both a project and a plugin" | Yes. This is the standard layout |
| What users get in the cache | The whole repo, per version (packages ~4.2 MB, plus specs, docs and evals) | Only the plugin: skills, agents, hooks and CLI |
| `validate --strict` | Fails while root `CLAUDE.md` exists (warning) | Clean. The root CLAUDE.md is outside the plugin |
| Submodules | All or none. Mentioning `.fspec/knowledge/common` in plugin files would trigger fetching a local-URL submodule | Fetched only if inside the plugin folder |
| Root clutter | `skills/`, `agents/` and `hooks/` sit beside `packages/`, `specs/` and `docs/` | Repo root unchanged, apart from `.claude-plugin/marketplace.json` |
| Restructure cost | None | Move `plugin/cli` into `plugin/` and fix the build, Makefile and CI paths |
| Submodule users (`tools/fspec`) | CLI at `tools/fspec/plugin/cli` | CLI at `tools/fspec/plugin/...`. A root `fspec` wrapper can hide this |

**Recommendation: (b).**
Small install, `validate --strict` usable as a CI gate, no CLAUDE.md or submodule edge
cases, and it meets D0020 ("the plugin root must contain everything a user needs"). (a)
stays a valid fallback; its price is shipping the whole repo and a non-strict validate.

**Test note for the install eval:** a marketplace added from a local path loads plugins in
place. To prove the CLI is inside the copied plugin, install from a git source, such as
GitHub or a `git` URL, so CC uses the cache. Not documented: whether a `file://` git URL
works as a *marketplace* source. It is documented only for the plugin `url` source.

## 5. Re-check of the live docs (2026-12-01, second read)

Read on 2026-12-01 for the sharing and launcher work (owner decisions: share as a git
submodule on the dist branch; portable launcher; host tools first are Spec Kit and
Superpowers). Facts only. **[uncertain]** marks anything the docs leave open or where two
official pages disagree.

### 5a. Claude Code: still matches sections 1a-1g

Sources: CCD/plugins-reference (served as CCD/plugins/manifest-reference.md),
CCD/plugin-marketplaces (served as "Create a marketplace"), CCD/plugins/marketplace-reference.md,
CCD/plugins/cli-reference.md, CCD/plugins/loading.md, CCD/skills.md, CCD/sub-agents.md,
CCD/hooks.md, CCD/memory.md.

No change to anything we rely on. New or sharper details:
- **Re-read 2026-12-01 for SKILL-PLAN** (skills and sub-agents pages): still no change to
  what fspec uses. Skills: `user-invocable: false`, `metadata`, `${CLAUDE_PLUGIN_ROOT}`,
  `${CLAUDE_SKILL_DIR}`; Agent Skills fields outside Claude Code unchanged. Sub-agents:
  `tools` comma string, `model: inherit`, `maxTurns`; plugin agents ignore `hooks`,
  `mcpServers`, `permissionMode` (and `initialPrompt`); scoped name `<plugin>:<agent>`.
- **Re-read 2026-12-01 for SKILL-VERIFY** (skills page): no change to what fspec uses
  (`user-invocable: false` hides from the `/` menu, `metadata`, `license`,
  `${CLAUDE_PLUGIN_ROOT}` in plugin skills only). Sharper: `description` plus `when_to_use`
  is cut at 1,536 characters in the listing; the body should stay under 500 lines.
- **plugin.json:** `name` is still the only required key. Reserved prefixes now also include
  `anthropics-`; the exact names `claude`, `anthropic`, `anthropics`, `claude-code`,
  `claude-mods` are errors; a whole-word `claude`/`anthropic` elsewhere is a warning. `fspec`
  is clear. New optional fields: `engines` (`{"claude-code": ">=x"}`, needs v2.1.323+; older
  v2.0.15-v2.1.75 reject the manifest with it), `network` (v2.1.328+), `experimental.evals`.
  `themes` and `monitors` now sit under `experimental` (top-level still loads, with a warning).
- **Path rules unchanged:** component paths start with `./`, must exist, must stay inside the
  plugin root (`..` is an error). New: on macOS/Linux a path containing a backslash is refused.
- **marketplace.json:** required `name`, `owner` (`owner.name`), `plugins`. Name: letters,
  digits, `.`, `_`, `-`, starting alphanumeric. Reserved-name list is longer (e.g.
  `agent-skills`, `claude-plugins-official`, names starting `claudeai-`, `inline`,
  `skills-dir`, `synced`). Plugin source types unchanged: relative `./x` (or `"."`),
  `github` (`repo`, `ref`, `sha`), `url` (`url`, `ref`, `sha`; `https://`, `http://`,
  `file://` or `git@`), `git-subdir` (`url`, `path`, `ref`, `sha`), `npm`, `archive`,
  `command` (`copy` or `link` mode).
- **Submodules (v2.1.295+):** cloning a marketplace fetches only submodules that hold plugin
  files. For a plugin in a subdirectory: a submodule that contains the plugin, is inside it,
  or is the target of a committed symlink. A root plugin (`"source": "./"`) gets all or none.
  `--sparse` / `sparsePaths` fetches no submodule.
- **`claude plugin marketplace add <source>`** (`--scope user|project|local`, default `user`;
  `--sparse <paths...>`; `--json` v2.1.287+). Source forms:
  - `owner/repo`, `owner/repo#ref`, `owner/repo@ref` -> `github`;
  - `user@host:path[.git][#ref]` or an `https://...git[#ref]` URL -> `git` (clone);
  - `./path`, `../path`, `/path`, `~/path` to a directory -> `directory`, **read in place, not
    cloned** (no git involved); the same to a `.json` file -> `file`.
  - `file://` is **not** listed as a marketplace-add form. It is listed only for the plugin
    `url` source. **[uncertain]** whether `marketplace add file:///x/repo.git` works.
  - Marketplace source `ref` may be a branch, tag, or full SHA (SHA needs v2.1.324+).
- **In place vs copied (loading.md):** `--plugin-dir`, skills-directory plugins and
  relative-path plugins of a marketplace added from a local path load **in place**
  (`CLAUDE_PLUGIN_ROOT` = the source folder). Every other marketplace plugin is copied to
  `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`; files outside the plugin
  folder are not copied. Version order: manifest `version`, then entry `version`, then the
  git commit SHA (12 chars) for git sources, `unknown` for a non-git local folder. Old
  versions are removed 14 days after update. Only Node deps (`package.json` + npm or bun
  lockfile) are auto-installed; Python deps are explicitly the plugin's own job (from a hook
  into `${CLAUDE_PLUGIN_DATA}`).
- **`claude plugin validate <path> [--strict] [--json]`:** exit 0 pass (warnings allowed
  unless `--strict`), 1 fail, 2 validator error. A directory with both
  `.claude-plugin/marketplace.json` and `.claude-plugin/plugin.json` is validated as both
  (v2.1.289+). A marketplace run still does not open plugin files in other folders: validate
  `./plugin` separately. Validate warns about a root `CLAUDE.md` and does not check a root
  `SKILL.md`. It does not follow symlinks. New (v2.1.295+): an `Advice` block when the README
  has no install line (not a warning; does not fail `--strict`).
- **SKILL.md (CC):** all fields optional (`description` recommended). Unchanged list from
  1d. `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_SESSION_ID}`,
  `${CLAUDE_EFFORT}`; `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}` in plugin skills
  only. Outside Claude Code (claude.ai uploads, Skills API) only `name`, `description`,
  `license`, `compatibility`, `metadata`, `allowed-tools` are accepted; other fields are a
  validation error there. The name `anthropic-skills` is reserved.
- **Skill locations (CC):** `~/.claude/skills/`, `.claude/skills/` (cwd and parents up to the
  repo root; nested `<subdir>/.claude/skills/` on demand), plugin `skills/`. CC does **not**
  read `.agents/skills/` (memory.md: "Not read: ... anything under a `.agents/` directory").
- **Agents:** required `name` (<= 256 chars, no `:`, not starting with `-`) and
  `description`. Plugin agents still ignore `hooks`, `mcpServers`, `permissionMode`,
  `initialPrompt`. Plugin agent subfolders become part of the id (`plugin:sub:name`).
- **Hooks:** shape unchanged (`{"hooks": {Event: [{matcher, hooks: [handler]}]}}`, the
  wrapper is required in `hooks/hooks.json`). Command handler fields: `type`, `command`,
  `args` (exec form, no shell), `if`, `timeout` (default 600 s), `statusMessage`, `async`,
  `asyncRewake`, `shell` (`bash` | `powershell`, ignored with `args`), `onFailure`
  (`continue` | `block`, v2.1.295+). Block with exit 2 or
  `hookSpecificOutput.permissionDecision: "deny"`. **Windows:** shell form runs Git Bash if
  installed, else PowerShell; exec form needs a real executable (`.cmd`/`.bat` shims cannot
  be spawned directly). Without Git Bash, a shell-form PreToolUse hook's exit codes other
  than 0 and 2 count as failure. Relevant to the portable launcher.
- **AGENTS.md (CC, v2.1.277+):** default `claude-md-or-agents-md`: reads `AGENTS.md` and
  `.claude/AGENTS.md` only when no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md`
  exists in cwd or above. Other values: `claude-md-and-agents-md`, `claude-md`,
  `managed-only` (set via `/config` "Project instructions", or `pluginConfigs` ->
  `cc-plugin-agents-md@builtin` -> `options.instructionFiles` in user/flag/managed settings
  only; not project settings). `@AGENTS.md` import from CLAUDE.md still works everywhere.
  `AGENTS.override.md` and `AGENTS.local.md` are not read.

- **Re-read for SKILL-HELP (2026-12-01, CCD/skills.md, CCD/cli-reference.md):** no change.
  Sharper: Claude Code ignores unrecognized frontmatter fields without an error;
  `argument-hint` is an autocomplete hint only; `$ARGUMENTS` is substituted in every skill
  (with no placeholder, CC appends `ARGUMENTS: <value>`), `${CLAUDE_PLUGIN_ROOT}` only in
  plugin skills. One-session plugin load in print mode: `claude -p "/fspec:help"
  --plugin-dir ./plugin` (`--allowedTools`, `--max-turns`, `--output-format json`).

- **Re-read for SKILL-SPEC (2026-12-01, CCD/skills.md, CCD/sub-agents.md):** no change
  for the `spec` skill. Still valid: `name`, `description`, `argument-hint`, `license`,
  `metadata`; unknown fields ignored; `description` plus `when_to_use` truncated at 1,536
  characters in the listing (Agent Skills keeps 1,024 for `description`); keep `SKILL.md`
  under 500 lines. New fields seen (not used): `when_to_use`, `arguments`,
  `disallowed-tools`, `effort`, `background`. Subagents: `AskUserQuestion` is removed from
  every subagent, so an interview must stay in the main session (SKILL-SPEC Constraints);
  plugin agents are named `<plugin>:<agent>` and ignore `hooks`, `mcpServers`,
  `permissionMode`.

- **Re-read for SKILL-SPEC-REVIEW (2026-12-01, CCD/sub-agents.md, CCD/skills.md):** no
  change for `product-owner` or `validate`. Agent frontmatter: only `name` and
  `description` required; `tools` as a comma string or YAML list; plugin agents ignore
  `hooks`, `mcpServers`, `permissionMode` and `initialPrompt`; scoped name
  `fspec:product-owner`. A subagent starts with a fresh context (no conversation) but
  still loads CLAUDE.md unless `omitClaudeMd: true` (not used, design Risks). Subagents
  may nest up to three levels; leaving `Agent` out of `tools` stops it. Skills:
  `${CLAUDE_SKILL_DIR}` also exists (not used); `description` plus `when_to_use` cap
  1,536 characters (Agent Skills keeps 1,024).
- **Re-read for SKILL-IMPLEMENT (2026-12-01, CCD/sub-agents.md, CCD/skills.md):** no
  change for `test-writer` or `implementer`. `maxTurns` is still a listed agent field;
  `AskUserQuestion` is still removed from every subagent (only the skill asks);
  nesting is still on by default (depth 3, `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`), so
  both agents leave `Agent` out of `tools`. Skills: `user-invocable: false`,
  `metadata` and `license` unchanged.
- **Re-read for SKILL-REVIEW (2026-12-01, sub-agents and skills pages):** no change
  for `reviewer-spec-compliance` or `reviewer-security`. `tools` is still a comma
  string or YAML list, `model: inherit` and `maxTurns` are still listed plugin agent
  fields (`permissionMode`, `hooks`, `mcpServers`, `initialPrompt` are ignored for
  plugin agents, not used); subagents still run in parallel (default limit 20) and
  never get `AskUserQuestion`; plugin agents are still scoped `fspec:<agent>`.
  Skills: `user-invocable: false`, `metadata`, `license` and `${CLAUDE_PLUGIN_ROOT}`
  unchanged.
- **Re-read for SKILL-BUILD (2026-12-01, skills and sub-agents pages):** no change
  for `/fspec:build`. `user-invocable: false` still hides a skill from the `/` menu
  while "Claude can invoke: Yes" (the build loads `fspec:plan` and the other steps
  with the Skill tool); `$ARGUMENTS` is everything after the name; `context: fork`
  still starts a subagent without the conversation (rejected for steps). Subagents
  still return only their final report, never get `AskUserQuestion`, nest up to three
  levels, and `maxTurns` still returns partial output.

### 5b. Other tools: exact folders and formats today

| Tool | Skills (project / user) | Instructions files | Other "rules" |
|---|---|---|---|
| **Codex** (CLI, IDE ext., ChatGPT app) | `.agents/skills/` in cwd, each parent inside the git repo, and repo root / `~/.agents/skills/`; admin `/etc/codex/skills`; system bundled. `~/.codex/skills` not mentioned | `AGENTS.override.md` else `AGENTS.md` in `$CODEX_HOME` (default `~/.codex`); then from project root down to cwd one file per folder: `AGENTS.override.md`, `AGENTS.md`, then `project_doc_fallback_filenames`. Concatenated root-first; cap `project_doc_max_bytes` = 32 KiB | `.rules` files (Starlark `prefix_rule(pattern, decision=allow|prompt|forbidden, ...)`) in `~/.codex/rules/` and trusted `<repo>/.codex/rules/`. Command approval policy, not instructions. Experimental |
| **Cursor** | `.agents/skills/`, `.cursor/skills/` / `~/.agents/skills/`, `~/.cursor/skills/`; also loads `.claude/skills/`, `.codex/skills/` (and `~/` forms) for compatibility | `AGENTS.md` in project root and subdirectories (nested combine; more specific wins) | `.cursor/rules/*.mdc` (plain `.md` ignored), frontmatter `description`, `globs`, `alwaysApply`; User Rules in settings. `.cursorrules` not mentioned |
| **Antigravity CLI** (`agy`, replaces Gemini CLI) | `.agents/skills/<name>/` / global **[uncertain]**: skills page says `~/.gemini/config/skills/`, migration page says `~/.gemini/skills/` stays (or `~/.gemini/antigravity-cli/skills/`). Plugin skills `~/.gemini/config/plugins/<p>/skills/` | Per level from workspace up to repo root: `AGENTS.md` or `GEMINI.md`, `.agents/AGENTS.md` or `.agents/GEMINI.md` (no frontmatter, always on). Global `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/AGENTS.md`, `~/.gemini/config/GEMINI.md`. Not below the workspace folder. Cumulative | `.agents/rules/*.md` (flat; legacy `.agent/rules/`), frontmatter `trigger` (`always_on`, `model_decision`, `glob`, `manual`), `description`, `globs`; global `~/.gemini/config/rules/*.md`. MCP: `.agents/mcp_config.json` |
| Gemini CLI (legacy) | `.gemini/skills/` or `.agents/skills/` (alias wins) / `~/.gemini/skills/` or `~/.agents/skills/` | `GEMINI.md` (global `~/.gemini/GEMINI.md`, workspace + ancestors, just-in-time). AGENTS.md only with `"context": {"fileName": ["AGENTS.md", ...]}` | - |
| **GitHub Copilot** | `.github/skills/`, `.claude/skills/`, `.agents/skills/` / `~/.copilot/skills/`, `~/.agents/skills/` (VS Code also `~/.claude/skills/`) | `.github/copilot-instructions.md`; `.github/instructions/**/*.instructions.md` (`applyTo` globs); `AGENTS.md` anywhere (nearest wins); `CLAUDE.md` (+ `.claude/CLAUDE.md`) and `GEMINI.md`. CLI user: `~/.copilot/copilot-instructions.md`, `~/.copilot/instructions/**/*.instructions.md`; `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` | VS Code settings `chat.useAgentsMdFile`, `chat.useNestedAgentsMdFiles` (experimental), `chat.useClaudeMdFile`; `chat.agentSkillsLocations` deprecated |

Details and caveats:
- **Codex skills:** `SKILL.md` must have `name` and `description`; no length limits stated
  on the page (agentskills.io limits apply). Optional `agents/openai.yaml` (UI metadata,
  `policy.allow_implicit_invocation`, tool dependencies). Invoked with `/skills` or `$name`.
  Skill list budget: 2% of context (or 8,000 chars), `skills.max_context_tokens`.
- **Codex plugins (new):** portable root `plugin.json` + `mcp.json` + `skills/` + `assets/`;
  compatibility layout `.codex-plugin/plugin.json` (+ `.mcp.json`, `hooks/`, ...).
  Marketplace at `$REPO_ROOT/.agents/plugins/marketplace.json`, personal
  `~/.agents/plugins/marketplace.json`, and **legacy-compatible
  `$REPO_ROOT/.claude-plugin/marketplace.json`**; `codex plugin marketplace add <path>`.
  **[uncertain]** whether Codex can install a Claude Code plugin folder (with
  `.claude-plugin/plugin.json`) through that legacy marketplace; not stated.
- **Cursor:** every `cursor.com/docs/...` URL now 308-redirects to `docs.grok.com/build/
  agents-window/...` pages titled for "Grok Build" / "Agents Window" that still use
  `.cursor` paths. **[uncertain]** whether these pages describe the Cursor editor as
  shipped; facts above come from the redirected pages. SKILL.md: `name` (required, matches
  folder), `description` (required), optional `paths`, `disable-model-invocation`, `icon`,
  `color`, `metadata`; legacy `globs` accepted.
- **Gemini CLI -> Antigravity CLI:** geminicli.com states "Gemini CLI was replaced by
  Antigravity CLI on June 18th, 2026". Google's announcement says Antigravity CLI keeps Agent
  Skills, hooks, subagents and extensions (now plugins; `agy plugin import gemini`). Gemini
  commands become skills. Antigravity skill frontmatter: `description` required, `name`
  optional (defaults to folder name). For fspec this means `.agents/skills/` and `AGENTS.md`
  now work without the `context.fileName` setting.
- **Copilot:** skills in the Copilot app, Copilot CLI, cloud agent, code review, and agent
  mode in VS Code, Visual Studio, JetBrains (IDE support depends on version). VS Code:
  `name` required, <= 64, `[a-z0-9-]`, must equal the folder (invalid names fail silently);
  `description` required, <= 1024; optional `argument-hint`, `user-invocable`,
  `disable-model-invocation`. Path-specific instructions on GitHub.com: cloud agent and code
  review only. Copilot CLI and the Copilot app do not read VS Code settings.
- **Agent Skills spec (agentskills.io):** unchanged from section 2.

### 5c. What this means for fspec (facts, not decisions)

- One `.agents/skills/<name>/SKILL.md` copy is read by Codex, Cursor, Antigravity, Gemini CLI
  and Copilot. Claude Code needs `.claude/skills/` or the plugin. Copilot and Cursor also
  read `.claude/skills/`.
- One root `AGENTS.md` is read natively by Codex, Cursor, Antigravity and Copilot. Claude Code
  reads it only without a CLAUDE.md (or with the setting / an `@AGENTS.md` import).
- Strict common frontmatter: `name` (== folder, `[a-z0-9-]`, <= 64) and `description`
  (<= 1024). Extra CC fields are ignored by CC elsewhere, but are a validation error on
  claude.ai / Skills API uploads.
- **Testing the dist branch as a git submodule:** a marketplace added from a local path loads
  the plugin in place, so it does not test the copy. To test the cache copy without a
  remote, use a plugin entry with `{"source": "url", "url": "file:///.../scratch.git",
  "ref": "dist"}` (documented) in a scratch marketplace; this needs at least one commit on
  the branch.
- **Open questions for the owner:** (1) Antigravity global skills path (two official pages
  disagree); (2) is Cursor's documentation really now Grok Build's, and does the Cursor
  editor still read `.cursor/rules/*.mdc` the same way; (3) should fspec also emit a Codex
  `plugin.json`, given Codex reads `.claude-plugin/marketplace.json` as legacy.

### 5d. Host tools next to fspec's skills (INSTALL-ANY-TOOL task 0.1, read 2026-12-01)

- **Spec Kit:** skills are installed as `.claude/skills/speckit-<command>/SKILL.md`
  (Claude integration) and `.agents/skills/speckit-<command>/SKILL.md` (Codex; "other
  integrations also use `.agents/skills/`"). Sources:
  https://github.github.io/spec-kit/integrations/claude.html ,
  https://github.github.io/spec-kit/integrations/codex.html (integration keys from
  https://github.github.io/spec-kit/integrations/index.html: `claude`, `codex`,
  `cursor-agent`, `gemini`, `agy`, `copilot`).
- **Superpowers:** the README installs it only through each tool's plugin system (Claude
  Code `/plugin install`, Codex plugins, Cursor `/add-plugin`, `agy plugin install`,
  `gemini extensions install`, `copilot plugin install`); nothing is written into a
  project's `.claude/skills/` or `.agents/skills/`. Source:
  https://github.com/obra/superpowers (README, main branch).
- **Claude Code skills, re-read:** project skills are `.claude/skills/<name>/SKILL.md`;
  "a `<skill-name>` entry ... can be a symlink to a directory elsewhere on disk" (so the
  `link` method works); `name` defaults to the folder name. Source: CCD/skills.md.
- **Spec Kit extensions (HOST-SPECKIT task 0.1, re-read 2026-12-01 at tag v1.4.5,
  the latest release, published 2026-11-25):** `extensions/template/extension.yml`,
  `docs/extensions/api.md`, `developing.md`, `cli.md` and `templates/commands/implement.md`
  match the design: manifest `schema_version: "1.0"`, `extension.id` `^[a-z0-9-]+$`,
  `version` PEP 440, `effect` `read-only | read-write`, `requires.speckit_version` a
  specifier (`>=X.Y.Z`), command names `^speckit\.[a-z0-9-]+\.[a-z0-9-]+$`, hook
  `optional` defaults to true; a hook with a non-empty `condition` is skipped by the
  command templates; `/speckit.implement` emits `EXECUTE_COMMAND: <command>` for each
  mandatory `after_implement` hook and must run it before its Completion Report.
  Command frontmatter `scripts:` paths `../../scripts/...` are rewritten at install;
  `{SCRIPT}` names the chosen variant. In skills mode (Claude integration) the
  command is invoked as `/speckit-fspec-verify`. `speckit_version` stays `>=1.4.5`.
- Consequence: the `fspec-` prefix never clashes with `speckit-*`, and `init --tools`
  looks only at `fspec-*` entries. The folders in `fspec.tools.TOOLS` match section 5b
  (checked 2026-12-01).

Sources for section 5 (all read 2026-12-01):
- Claude Code: https://code.claude.com/docs/en/plugins-reference ,
  https://code.claude.com/docs/en/plugin-marketplaces ,
  https://code.claude.com/docs/en/plugins/marketplace-reference.md ,
  https://code.claude.com/docs/en/plugins/cli-reference.md ,
  https://code.claude.com/docs/en/plugins/loading.md , https://code.claude.com/docs/en/skills.md ,
  https://code.claude.com/docs/en/sub-agents.md , https://code.claude.com/docs/en/hooks.md ,
  https://code.claude.com/docs/en/memory.md
- Agent Skills: https://agentskills.io/specification
- Codex: https://developers.openai.com/codex/skills (308 to https://learn.chatgpt.com/docs/build-skills),
  https://developers.openai.com/codex/guides/agents-md (308 to
  https://learn.chatgpt.com/docs/agent-configuration/agents-md),
  https://developers.openai.com/codex/rules (308 to https://learn.chatgpt.com/docs/agent-configuration/rules),
  https://developers.openai.com/codex/plugins/build
- Cursor: https://cursor.com/docs/skills (308 to https://docs.grok.com/build/agents-window/skills),
  https://cursor.com/docs/context/rules (308 to https://docs.grok.com/build/agents-window/rules)
- Gemini / Antigravity: https://geminicli.com/docs/cli/skills/ ,
  https://geminicli.com/docs/cli/gemini-md/ , https://antigravity.google/docs/skills ,
  https://antigravity.google/docs/rules , https://antigravity.google/docs/cli/gcli-migration ,
  https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/
  (seen in search results only, not opened)
- Copilot: https://docs.github.com/en/copilot/concepts/agents/about-agent-skills ,
  https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions ,
  https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions ,
  https://code.visualstudio.com/docs/agents/reference/agent-skills-reference ,
  https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference

## 5e. More tools for `fspec init --tools` (read 2026-12-01)

Easy-on-every-platform item 3 (owner-accepted 2026-12-01). Official docs read
on 2026-12-01:

| Tool | `--tools` name | Project skills folder fspec uses | Also reads | Source |
|---|---|---|---|---|
| Windsurf (Devin Desktop) | `windsurf` | `.agents/skills/` | `.devin/skills/`, legacy `.windsurf/skills/`; `AGENTS.md` always on | https://docs.devin.ai/desktop/cascade/skills (redirect from docs.windsurf.com) |
| Cline | `cline` | `.cline/skills/` (recommended) | `.clinerules/skills/`, `.claude/skills/` | https://docs.cline.bot/features/skills |
| OpenCode | `opencode` | `.agents/skills/` | `.opencode/skills/` (primary), `.claude/skills/` | https://opencode.ai/docs/skills/ |
| Zed | `zed` | `.agents/skills/` (trusted worktrees only; direct children) | `AGENTS.md`, `.rules` | https://zed.dev/docs/ai/skills |
| Aider | none | no skills folder | files given with `--read` or `read:` in `.aider.conf.yml` (use `aider --read AGENTS.md`) | https://aider.chat/docs/usage/conventions.html |

Cline and OpenCode also read `.claude/skills/`, so `--tools claude` with
either warns `skills_duplicated`.

## 5f. Skills page re-read for SKILL-FIX (2026-12-01)

https://code.claude.com/docs/en/skills read again on 2026-12-01 before
writing `/fspec:fix`. Nothing changes for fspec: the frontmatter fields
fspec uses (`name`, `description`, `argument-hint`, `license`, `metadata`,
`user-invocable`) are unchanged; `$ARGUMENTS` and `${CLAUDE_PLUGIN_ROOT}`
substitute as before; Claude can load any skill without
`disable-model-invocation: true` with the Skill tool, so `/fspec:fix` loads
`fspec:plan` and `fspec:build`. New on the page and not used: `when_to_use`,
`arguments`, `effort`, `disallowed-tools`, `background`, and the 1,536
character limit on `description` plus `when_to_use` in the listing (fspec
keeps the Agent Skills limit of 1,024).

## 5g. Skills and sub-agents pages re-read for SKILL-SECURE (2026-12-01)

https://code.claude.com/docs/en/skills and
https://code.claude.com/docs/en/sub-agents read again on 2026-12-01 before
writing `/fspec:secure`. Nothing changes for fspec. Skills: the fields fspec
uses are unchanged; `$ARGUMENTS` is substituted (and appended as
`ARGUMENTS: <input>` when a skill has no placeholder); `argument-hint` is an
autocomplete hint only; `metadata` and `license` are accepted and not acted
on. Sub-agents: a plugin agent is named `<plugin>:<agent>`
(`fspec:reviewer-security`); each starts with a fresh context and sees only
the delegation message; several run in parallel (default limit 20 at a
time); `AskUserQuestion` is removed from every subagent, so the skill asks
the user itself; `maxTurns` and `tools` are supported in plugin agents,
while `hooks`, `mcpServers` and `permissionMode` are ignored there. A
subagent can start subagents of its own (up to three levels) unless `Agent`
is left out of `tools`; `reviewer-security.md` lists only `Read, Grep,
Glob`, so it cannot.

## 5h. Hooks, plugins reference and skills re-read for HOST-SUPERPOWERS (2026-12-01)

https://code.claude.com/docs/en/hooks, `.../plugins-reference` and
`.../skills` read again on 2026-12-01 before writing `plugin/hooks/` and
`/fspec:superpowers-check`. Facts used:
- **PostToolUse input:** `tool_name`, `tool_input` (Write: `file_path`,
  `content`), `tool_response`, `tool_use_id`, `duration_ms`, plus the common
  `session_id`, `cwd`, `hook_event_name`. `tool_input.file_path` is always
  absolute for Write, Edit and Read (stated in the PreToolUse section; the
  PostToolUse example also uses an absolute path).
- **PostToolUse output:** `{"hookSpecificOutput": {"hookEventName":
  "PostToolUse", "additionalContext": "..."}}`, added next to the tool
  result. `additionalContext`, `systemMessage` and plain stdout are capped at
  10,000 characters; longer output is saved to a file and replaced by its
  path and a 2,000-character preview. Plain stdout is not documented as
  context for PostToolUse; use the JSON.
- **Exit codes (PostToolUse cannot block):** 0 applies the JSON; 2 shows
  stderr to Claude (the tool already ran); any other code is a non-blocking
  "hook error" notice in the transcript.
- **Matcher:** only letters, digits, `_`, `-`, spaces, `,` and `|` means an
  exact name or a list of exact names, so `Write|Edit` matches exactly those
  two (not `NotebookEdit`). `if` holds one permission rule and is evaluated
  only on tool events (not used).
- **Plugin hooks file:** `hooks/hooks.json` with the top-level `"hooks"`
  wrapper and an optional `description`; it loads by default and merges with
  any manifest `hooks` (fspec declares none). `timeout` is in seconds
  (default 600 for command hooks). Shell form: wrap `${CLAUDE_PLUGIN_ROOT}` in
  double quotes, or `claude plugin validate` warns; exec form (`args`) needs
  a real executable on Windows. Shell form runs Git Bash on Windows, else
  PowerShell. Hook processes get `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA`,
  `CLAUDE_PROJECT_DIR`.
- **Manifest:** `dependencies` is optional; fspec declares none.
- **Skills:** fields fspec uses unchanged (`name`, `description`,
  `argument-hint`, `license`, `metadata`); description plus `when_to_use`
  is truncated at 1,536 characters (fspec keeps 1,024).
- `claude plugin validate --strict` (local `claude`) passes with the hook;
  it also prints non-verdict "plugin directory" advice (no icon, no
  `network.hosts`) that does not change the result.
