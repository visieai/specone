# 0028: The CLI lives inside the plugin; portable skill copies get an `fspec-` prefix

- Status: accepted (resolves D0020 item 6 and the PLUGIN-BASE open question)
- Date: 2026-12-01
- Decided by: lead engineer, as delegated by D0020 ("Step 1.4 decides"),
  based on `docs/research/plugin-formats.md` (official docs read 2026-12-01)

## Facts
- A plugin installed from a marketplace is copied to
  `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`; files outside
  the plugin folder are not copied, and `..` paths or symlinks leading
  outside it are rejected.
- `${CLAUDE_PLUGIN_ROOT}` is substituted in skill and agent Markdown and in
  hook commands, but is not set in the Bash tool environment; the path
  changes on every plugin update.
- Agent Skills: `name` must equal the folder name (1-64 chars, a-z, 0-9,
  hyphens). `.agents/skills/` is read by Codex, Gemini CLI, Cursor and
  Copilot; Claude Code uses `.claude/skills/` or plugins.

## Decision
1. Move the CLI from `packages/cli/` to `plugin/cli/` (same inner layout:
   `bin/fspec`, `src/fspec/`, `tests/`, `pyproject.toml`). The marketplace
   file at the repo root points to `"source": "./plugin"`. A root launcher
   `./fspec` runs `plugin/cli/bin/fspec` for submodule use (D0007).
2. Skills call the CLI as `"${CLAUDE_PLUGIN_ROOT}/cli/bin/fspec"` in the
   plugin; `fspec init` writes `.fspec/bin/fspec`, which every skill uses
   in other tools. Project state stays in the project's `.fspec/`.
3. Plugin skill folders are short (`init`, `spec`, ...) so Claude Code shows
   `/fspec:init`. `fspec init --tools` writes portable copies as
   `fspec-init`, `fspec-spec`, ... with `name` rewritten to match, so other
   tools never see a bare `init` skill.
4. Internal step skills (plan, implement, review, verify, done) use
   `user-invocable: false` so they do not appear in the `/` menu (D0023).
5. The install eval installs from a git source (a local-path marketplace
   loads in place and would not prove the CLI is copied).

## Timing
The move happens right after Step 1.1 finishes and before Steps 1.2 and 1.3
start; spec `code:`/`tests:` paths, the Makefile, CI, CLAUDE.md and the
brief are updated in the same change.

## Amendment (2026-12-01, product owner, owner-accepted recommendations)

Changed by owner-accepted recommendation (`docs/PROGRESS.md`, "Step 1.4
review fixes" owner question 1, and
`docs/proposals/2026-12-01-step-1-4-review-followups.md` items 4 and 7):

- Item 3: besides `name`, a portable copy also carries the agent and
  template files its skill names, as `references/<file>` inside the skill
  folder; a named file that is missing is refused. The plugin skills keep
  their layout.
- Host-only front matter fields (`argument-hint`, `user-invocable`,
  `allowed-tools`) stay in the portable copies; they are stripped only when a
  tool is seen rejecting them (PLUGIN-BASE Constraints).
- Facts: Gemini CLI was replaced by Antigravity CLI (`agy`); both read
  `.agents/skills/`, and `fspec init --tools` accepts `antigravity` as a
  second name for that folder (INSTALL-ANY-TOOL-AC02).
