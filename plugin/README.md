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
    spec/new-spec.md, questions.md, review-and-approval.md,
         build-exceptions.md, reopen.md  # parts of /specone:spec read on demand
    fix/SKILL.md                  # /specone:fix      (SKILL-FIX)
    status/SKILL.md               # /specone:status   (PLUGIN-BASE)
    help/SKILL.md                 # /specone:help     (SKILL-HELP)
    security/SKILL.md             # /specone:security (SKILL-SECURE)
    init/SKILL.md                 # /specone:init     re-setup and settings (SKILL-INIT)
    approve/SKILL.md              # /specone:approve  owner only: approve ACs (OWNER-COMMANDS)
    waive/SKILL.md                # /specone:waive    owner only: waive findings with a reason type, false-positive|accepted-risk|wont-fix (OWNER-COMMANDS, WAIVE-ONE)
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
    hooks.json                    # PreToolUse: `specone guard` refuses secret files (SECRET-GUARD); agent runs of human-only commands,
                                  # `gh pr review --approve` and writes to state.json or review.sarif (HUMAN-ONLY);
                                  # PostToolUse Write|Edit: adopt Superpowers plans (HOST-SUPERPOWERS)
    next-suggest.js               # offers the reply's `Next:` command as the prompt suggestion (NEXT-SUGGEST)
    superpowers-plan.sh           # POSIX wrapper: runs `specone superpowers hook`, always exits 0
  templates/                      # design.md and change-note.md (the skills read them)
  integrations/speckit/           # Spec Kit extension (HOST-SPECKIT), installed with `specify`
  cli/                            # the specone CLI, shipped inside the plugin (D0028)
    bin/specone                   # sh / Python file: finds Python 3.11+, then runs the CLI
```

There is no `bin/` folder at the plugin root (claude.ai and Cowork refuse
plugins with one), and no `engines` field (it
breaks Claude Code before v2.1.323). Skills call
`"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone"`. Claude Code substitutes the
variable inline in skill, command and agent Markdown bodies. It is not set
in the environment of commands Claude runs with the Bash tool. Hook
commands get it both ways (official plugins manifest reference,
"Where each variable resolves").

Folder names, the portable `specone-<name>` copies, how skills find the CLI
(`${CLAUDE_PLUGIN_ROOT}`) and hidden internal steps are defined in
[D0028](../docs/decisions/0028-plugin-layout-and-portable-names.md). Every
skill but help ends with one `Next:` step (D0023): from `specone next
--json`, or for the owner's `approve` and `waive` the `Next:` line their one
CLI command prints; help lists commands only and names no step
(WAIVE-ONE). Every skill but `approve` and `waive` has a "Without subagents
or hooks" section (D0014).

## Install

See [docs/install.md](../docs/install.md#claude-code-plugin).

## Validate

```sh
make plugin-check   # claude plugin validate ./plugin --strict; claude plugin validate . --strict
```

The unit tests (`plugin/cli/tests/test_plugin_files.py`) check the fields
the docs require and run the same validation when `claude` is on PATH.
