# 0037: Rename fspec to specone

- Status: accepted; changes every spec, skill, agent, doc and the CLI by
  name only (no behavior change)
- Date: 2026-12-02
- Decided by: product owner (named the repo
  `https://github.com/visieai/specone.git`, "use this", then "command will
  be spec prefix wise not fspec" and chose `specone` everywhere)

## Problem
`fspec` is already used by a similar public tool (sengac/fspec). The product
needs one unique name before it goes public. `specone` is free on GitHub,
PyPI and npm.

## Decision
1. The product, repo, CLI, plugin and Python package are named `specone`:
   - CLI: `specone <command>` (was `fspec`); root launcher `./specone`,
     project launcher `.specone/bin/specone`.
   - Python package: `specone` (was `fspec`), under `plugin/cli/src/specone`.
   - Plugin and marketplace name `specone`: slash commands `/specone:spec`,
     `/specone:fix` and so on (was `/fspec:*`; the user command list is in
     PROGRESS "Settled 2026-12-02" B).
   - Portable skills `specone-*` (was `fspec-*`); project folder `.specone/`
     (was `.fspec/`).
   - JSON schema names `specone.<name>/1` (was `fspec.<name>/1`).
   - The `AGENTS.md` marker `<!-- specone -->`; branches `specone/<id>`.
2. The review Action follows: renamed and moved into this repo as
   `review/` ([D0038](0038-review-is-free-and-in-specone.md)), with its
   environment variables and git ref renamed the same way.
3. This is a rename only. Every approved AC keeps its meaning; spec and
   decision text that names fspec is read as specone. Each changed spec gets
   one History line citing this decision.
4. No legacy support for `.fspec/`: the only existing setups are the
   owner's pilot repos, which are set up again with `specone init`.
5. Older decisions keep their text; this decision overrides the name in them.
