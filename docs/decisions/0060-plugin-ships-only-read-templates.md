# D0060: The plugin ships only the templates a skill reads

- Status: accepted; supersedes the template-list parts of D0029 and D0035, and the decision-template path in D0013's design-records row (now `docs/decisions/TEMPLATE.md`)
- Date: 2026-12-23
- Decided by: product owner ("do all in 32"; "those are not need or unused
  remove properly", 2026-12-23)
- Recorded by: FINISH-TOUCHES (FINISH-TOUCHES-AC02)

## Context

`plugin/templates/` held 12 files. The plan and done skills read two of
them through `${CLAUDE_PLUGIN_ROOT}/templates/` (`design.md`,
`change-note.md`). The other 10 were copies that no command or skill
reads: `AGENTS.md` and `knowledge/common/*` duplicate the CLI's packaged
copies in `plugin/cli/src/specone/templates/` (D0035 item 2 kept the two
identical by a test), `feature-spec.md` duplicates the spec template in
`workflow.py`, and `decision.md` is the maintainers' ADR template. D0029
lists `templates` among the plugin parts the `dist` branch ships.

## Decision

1. `plugin/templates/` holds only `design.md` and `change-note.md`.
2. `AGENTS.md`, `feature-spec.md` and `knowledge/common/` are removed from
   `plugin/templates/`. The CLI's packaged copies
   (`plugin/cli/src/specone/templates/AGENTS.md`,
   `plugin/cli/src/specone/templates/knowledge/common/`) and the spec
   template in `workflow.py` are the one source. This replaces D0035 item 2
   (the starter files no longer also ship at
   `plugin/templates/knowledge/common/`, and no test compares two copies).
3. `decision.md` moves to `docs/decisions/TEMPLATE.md`; it is not shipped.
4. D0029's `dist` list keeps "templates": the `dist` branch ships the two
   files above.

## Consequences

- `specone init` and `specone new` write the same files as before.
- Tests that compared the plugin copies with the CLI copies read the CLI
  copy only; INIT-NUDGE-AC02 is amended to one `AGENTS.md` copy.
- `CONTRIBUTING.md`, `docs/decisions/README.md`, `plugin/cli/ARCHITECTURE.md`
  and `docs/PROJECT_BRIEF.md` stop naming the removed paths when
  FINISH-TOUCHES is built. Dated history and research files stay as written.
