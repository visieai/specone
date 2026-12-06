# specone Claude Code plugin

Developer doc for the plugin in `plugin/`. To install and use it, see the
[README](../README.md#quick-start). Format rules come from the official
Claude Code docs (https://code.claude.com/docs; notes in
`docs/research/plugin-formats.md`) and decisions D0020 and D0028.

## Layout

```text
.claude-plugin/marketplace.json   # repo root: marketplace "specone", source "./plugin"
plugin/
  .claude-plugin/plugin.json      # manifest: name specone, version, author, license
  skills/
    spec/SKILL.md                 # /specone:spec     idea to done; setup on first use (SKILL-SPEC, SKILL-BUILD)
    spec/new-spec.md, review-and-approval.md, reopen.md  # parts of /specone:spec read on demand
    fix/SKILL.md                  # /specone:fix      (SKILL-FIX)
    status/SKILL.md               # /specone:status   (PLUGIN-BASE)
    help/SKILL.md                 # /specone:help     (SKILL-HELP)
    security/SKILL.md             # /specone:security (SKILL-SECURE)
    init/SKILL.md                 # /specone:init     re-setup and settings (SKILL-INIT)
    plan/SKILL.md                 # hidden step     (SKILL-PLAN)
    implement/SKILL.md            # hidden step     (SKILL-IMPLEMENT)
    review/SKILL.md               # hidden step     (SKILL-REVIEW)
    verify/SKILL.md               # hidden step     (SKILL-VERIFY)
    done/SKILL.md                 # hidden step     (SKILL-DONE)
  agents/
    spec-reviewer.md              # read-only spec review (SKILL-SPEC-REVIEW)
    architect.md                  # drafts design.md (SKILL-PLAN)
    test-writer.md                # failing tests per task (SKILL-IMPLEMENT)
    implementer.md                # code until tests pass (SKILL-IMPLEMENT)
    reviewer-spec-compliance.md   # review lens (SKILL-REVIEW)
    reviewer-security.md          # review lens (SKILL-REVIEW, SKILL-SECURE)
    knowledge-curator.md          # read-only knowledge drafting (SKILL-INIT, SKILL-DONE)
  hooks/
    hooks.json                    # PostToolUse Write|Edit: adopt Superpowers plans (HOST-SUPERPOWERS)
    superpowers-plan.sh           # POSIX wrapper: runs `specone superpowers hook`, always exits 0
  templates/                      # spec, design, change note, decision, AGENTS.md, knowledge starters
  integrations/speckit/           # Spec Kit extension (HOST-SPECKIT), installed with `specify`
  cli/                            # the specone CLI, shipped inside the plugin (D0028)
    bin/specone                   # sh / Python file: finds Python 3.11+, then runs the CLI
```

There is no `bin/` folder at the plugin root (claude.ai and Cowork refuse
plugins with one), and no `engines` field (it
breaks Claude Code before v2.1.323). Skills call
`"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone"`; the variable is substituted in the
skill text, not set in the Bash environment.

Folder names, the portable `specone-<name>` copies, how skills find the CLI
(`${CLAUDE_PLUGIN_ROOT}`) and hidden internal steps are defined in
[D0028](../docs/decisions/0028-plugin-layout-and-portable-names.md). Every
skill ends with one next step from `specone next --json` (D0023) and has a
"Without subagents or hooks" section (D0014).

## Install

In Claude Code (2.1.275 or later):

```text
/plugin install specone --marketplace visieai/specone#v0.10.0
```

Older Claude Code versions: `/plugin marketplace add visieai/specone#v0.10.0`, then
`/plugin install specone@specone`. Then run `/specone:spec <idea>`; the
first run sets the project up. More ways (uv, pipx, a team submodule):
the [README](../README.md#quick-start) and
[docs/install.md](../docs/install.md).

## Validate

```sh
make plugin-check   # claude plugin validate ./plugin --strict; claude plugin validate . --strict
```

The unit tests (`plugin/cli/tests/test_plugin_files.py`) check the fields
the docs require and run the same validation when `claude` is on PATH.
