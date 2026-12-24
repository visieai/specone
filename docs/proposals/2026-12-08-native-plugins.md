# Native plugin packages for other AI tools (draft proposal)

**Closed 2026-12-20 (proposals audit): not built; kept as a frozen idea in PROGRESS. D0055 labels cover the current `specone init --tools` route.**

**Earlier status (closed, see the line above): proposed, 2026-12-08. For the next checkpoint (D0034).**
All facts come from vendor docs read on 2026-12-08. "Unknown" means the
page read did not say. Nothing here was tested.

## The short answer

Most of the tools specone supports now have a plugin system. A shared
open standard exists too: **Agent Plugins 1.0** (agent-plugins.org,
published August 2026 by Amazon, Cursor, Microsoft, OpenAI and Vercel;
Google joined). But that standard covers only **skills and MCP servers**.
Hooks, subagents, commands and rules stay vendor-specific, in a
reverse-domain folder such as `com.github.copilot/`.

The big surprise: several tools already read a **Claude Code plugin
layout** (`.claude-plugin/plugin.json`) or expand `${CLAUDE_PLUGIN_ROOT}`.
So specone's existing `plugin/` folder may install in some of them with
no new manifest. That needs a test, not a guess.

## Per tool

### GitHub Copilot (VS Code, Copilot CLI, Copilot app, cloud agent)

| Item | Fact |
|---|---|
| Mechanism | Copilot plugins. Agent Plugins 1.0 or the "legacy" format |
| Manifest | Root `plugin.json`; legacy also `.plugin/`, `.github/plugin/`, **`.claude-plugin/plugin.json`** |
| Marketplace | `marketplace.json` in `.github/plugin/`; the CLI also looks in **`.claude-plugin/`** |
| Install | `copilot plugin install OWNER/REPO:PATH` or `plugin@marketplace`; VS Code: Customize panel or `chat.plugins.marketplaces` |
| Skills | Yes |
| Subagents | Yes (`*.agent.md`; Agent Plugins: under `com.github.copilot/`) |
| Hooks | Yes (`hooks.json` or `hooks/hooks.json`) |
| MCP | Yes |
| Bundled script | Yes, via `${PLUGIN_ROOT}`; `CLAUDE_PLUGIN_ROOT` is an alias |
| Maturity | Agent Plugins 1.0 **GA** on VS Code, CLI, SDK and app (changelog 2026-08-12). VS Code marketplace settings still say "Experimental" |
| Docs | https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference , https://docs.github.com/en/copilot/concepts/agents/about-plugins , https://code.visualstudio.com/docs/agents/reference/agent-plugin-reference |

VS Code says Claude-format plugins "provide the same capabilities from
different locations". Whether our `agents/*.md` (not `.agent.md`) and our
Claude tool-name hook matchers work there: unknown.

### OpenAI Codex (CLI, ChatGPT desktop app, Codex Cloud)

| Item | Fact |
|---|---|
| Mechanism | Codex / ChatGPT plugins |
| Manifest | Root `plugin.json` (Agent Plugins); `.codex-plugin/plugin.json` still accepted; "legacy and Claude-compatible manifests" accepted |
| Marketplace | `.agents/plugins/marketplace.json`; legacy **`.claude-plugin/marketplace.json`** read by the desktop app |
| Install | `codex plugin marketplace add owner/repo`, then `/plugins` in the CLI |
| Skills | Yes |
| Subagents | Unknown (not mentioned) |
| Hooks | Yes, but "plugins with hooks aren't eligible for the public directory"; not in cloud ChatGPT Work |
| MCP | Yes |
| Bundled script | Not a formal component; Codex sets `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` for hooks |
| Maturity | Unknown (no label). IDE extension does not support plugins |
| Docs | https://developers.openai.com/codex/plugins/build , https://learn.chatgpt.com/docs/plugins |

### Cursor (docs now served as "Grok Build", still `.cursor` paths)

| Item | Fact |
|---|---|
| Mechanism | Cursor/Grok Build Plugins, plus Agent Plugins 1.0 |
| Manifest | `.cursor-plugin/plugin.json` (full) or root `plugin.json` (standard) |
| Marketplace | Official marketplace, every plugin manually reviewed; team marketplaces from a git repo; `.cursor-plugin/marketplace.json` |
| Install | Customize panel in the editor / Agents Window; local `~/.cursor/plugins/local` |
| Skills | Yes |
| Subagents | Yes ("agents"), Cursor format only |
| Hooks | Yes, Cursor format only (own event names, e.g. `beforeShellExecution`) |
| MCP | Yes |
| Bundled script | Yes (`scripts/`, `bin/`); expands `${CURSOR_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_ROOT}` |
| Maturity | Unknown (no label) |
| Docs | https://cursor.com/docs/reference/plugins (308 to https://docs.grok.com/build/agents-window/reference/plugins) |

Reading `.claude-plugin/plugin.json`: not stated.

### Antigravity (CLI `agy` and IDE; replaced Gemini CLI on 2026-06-18)

| Item | Fact |
|---|---|
| Mechanism | Antigravity plugins (Gemini CLI extensions became these) |
| Manifest | `plugin.json` or `.antigravity-plugin/plugin.json` (wins); schema is closed (`additionalProperties: false`) |
| Marketplace | `antigravity-plugins-official` and `-partners`; third parties apply through a partner intake form |
| Install | `agy plugin install <path>` / GitHub URL / `name@antigravity-plugins-partners`; `agy plugin import claude` converts an installed Claude Code plugin |
| Skills | Yes |
| Subagents | Yes (`agents/<name>.md`) |
| Hooks | Yes (`hooks.json`) |
| MCP | Yes (`mcp_config.json`) |
| Bundled script | Yes (`scripts/`, `${PLUGIN_ROOT}`, `${PLUGIN_DATA}`) |
| Maturity | Unknown (no label) |
| Docs | https://antigravity.google/docs/plugins?tab=cli , https://antigravity.google/docs/build-plugins/ |

Gemini CLI extensions (`gemini-extension.json`) still exist for paid
Gemini CLI users, but Google moves everyone to Antigravity. Not worth a
package.

### Windsurf / Devin Desktop

| Item | Fact |
|---|---|
| Mechanism | Devin plugins (Devin CLI, Devin Desktop, Devin cloud). "Windsurf Plugins" is a different thing: IDE extensions |
| Manifest | `.devin-plugin/plugin.json` > **`.claude-plugin/plugin.json`** > root `plugin.json` |
| Install | `devin plugins install owner/repo#subfolder` |
| Skills | Yes (`/<plugin>:<skill>`) |
| Subagents | Yes, local agents only |
| Hooks | Yes, but "best effort and fail open" |
| MCP | Yes |
| Bundled script | Yes; expands `${CLAUDE_PLUGIN_ROOT}` and `${PLUGIN_ROOT}` |
| Maturity | Unknown; early signs (hooks fail open) |
| Docs | https://docs.devin.ai/cli/extensibility/plugins/overview.md , https://docs.devin.ai/desktop/cascade/skills |

Whether the classic Windsurf editor (Cascade) loads Devin plugins:
unknown.

### Cline

npm/git packages with a `cline` field in `package.json`; TypeScript
entry points that add tools, hooks and commands. `cline plugin install`.
Only Cline SDK, CLI and Kanban, **not** VS Code or JetBrains. Skills,
subagents and MCP in plugins: not stated. No marketplace. Docs:
https://docs.cline.bot/customization/plugins . Not a fit: specone would
have to write TypeScript.

### OpenCode

JS/TS plugin modules, from npm or `.opencode/plugins/`;
`opencode plugin add github:owner/repo`. Adds "tools, hooks,
integrations, commands, agents". Skills and MCP: not stated. No
marketplace. Docs: https://opencode.ai/docs/plugins/ . Not a fit for the
same reason as Cline.

### Zed

Extensions cover languages, themes, debuggers, snippets and MCP servers.
Agent server extensions are deprecated in favor of the ACP Registry. No
way to ship skills, hooks or subagents was found. Docs:
https://zed.dev/docs/extensions . No package possible.

### Aider

No plugin system found. No change.

## What specone would gain

- **One install, no `specone init --tools`.** Users would get skills, the
  CLI, the reviewer subagents and the secret guard hook in one step,
  like in Claude Code. Today they install the CLI with uv/pipx first.
- **Updates come through the tool.** Today a copy made by `init` goes
  stale until the user re-runs it.
- **The CLI path problem goes away** where the tool expands a plugin root
  variable. The skills already fall back when `${CLAUDE_PLUGIN_ROOT}` is
  not filled in, so nothing breaks where it is not.
- **Visibility.** Listings in Copilot's awesome-copilot, the Cursor
  marketplace and Antigravity partners would reach new users.

## Effort

1. **Test first, nearly free (about half a day).** Install the current
   `plugin/` folder as is in Copilot CLI, VS Code, Devin and Codex. Each
   one documents reading `.claude-plugin/`. Record what loads: skills,
   agents, hooks, the CLI path. No new files if it works.
2. **Add an Agent Plugins 1.0 root `plugin.json`** to `plugin/` (small).
   It carries skills for every standard client (Copilot, Codex, Cursor,
   Devin). Risk: Claude Code reads `.claude-plugin/plugin.json`, so both
   files would sit side by side. Copilot says a root manifest **wins over**
   `.claude-plugin/plugin.json`, which could hide our agents and hooks
   there unless they move to `com.github.copilot/`.
3. **Vendor folders for hooks and agents** (medium per tool): Copilot
   `com.github.copilot/`, Cursor `.cursor-plugin/`, Antigravity
   `.antigravity-plugin/`. Each has its own hook event names and tool
   names; our guard hook matches Claude tool names
   (`Read, Grep, ... Bash`).
4. **Marketplace listings** (small, but each has a review): Cursor and
   Antigravity review every plugin; Codex refuses public plugins with
   hooks.

## Risks

- **Many manifests drift.** Five manifest flavours (Claude, Agent Plugins,
  Copilot, Cursor, Antigravity) plus marketplace files. Every release must
  bump each version. A CI check that all versions match would be needed.
- **Hooks are code on the user's machine.** Each tool has its own trust
  prompt, event names and failure mode (Devin fails open; Codex blocks
  public plugins with hooks). A guard that silently does not run is worse
  than no guard, because users think they are protected. Docs must say
  per tool whether the secret guard runs.
- **The CLI needs Python.** Every package bundles a stdlib Python CLI; no
  tool installs Python for a plugin.
- **Standards move fast.** Agent Plugins is four months old; Cursor's docs
  now carry another product's name; Gemini CLI was replaced within the
  year. Vendor-specific work may need redoing.
- **Two installs at once.** A plugin plus `init --tools` in the same tool
  shows each skill twice (already true for Claude Code).

## Recommendation (in order)

1. **Now: test, do not build.** Run step 1 above for Copilot (CLI and VS
   Code) first, then Codex and Devin. If the existing Claude Code plugin
   loads, document the one-line install per tool in `docs/install.md`.
   No new manifest.
2. **Next, if step 1 shows gaps: an Agent Plugins 1.0 manifest** for
   skills only, because one file reaches Copilot, Codex, Cursor and Devin.
   Check first that it does not hide our Claude-format agents and hooks
   in Copilot.
3. **Later, on user demand: Antigravity** (`.antigravity-plugin/`), the
   only Google path, with full subagents and hooks.
4. **Later: Cursor vendor folder** for agents and hooks, once its docs
   settle.
5. **Not now: Cline, OpenCode, Zed, Aider, Gemini CLI.** No fit or no
   plugin system; `specone init --tools` stays the path.

Keep `specone init --tools` for every tool. It is the fallback that
always works and needs no marketplace review.
