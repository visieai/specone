# Design: Small v0.32 finishing touches (FINISH-TOUCHES)

## Host plan

None.

## Approach

Five small, independent changes. AC01: the launcher `plugin/cli/bin/specone`
sets `sys.pycache_prefix` to the user cache folder and allows bytecode only
when the command is `guard`; any failure to make or write the folder leaves
`sys.dont_write_bytecode` on, and a prefix the user set is kept. AC02:
delete the nine unused plugin templates, move `decision.md` to
`docs/decisions/TEMPLATE.md`, and point every test, script and current doc at
the CLI's packaged copy. AC03: drop `next` from `USER_COMMANDS`. AC04:
`_shared_proof` returns a note for uncommitted feature files, and `testrun`
puts any refusal note in `reuse_refused`. AC05: drop the `pragma: no cover`
in `launcher_argv`, test it with `os.name` patched, and merge the two
DIST-SMOKE constraint bullets. Rejected: a `compileall` step at install
time (the plugin has no install hook), a separate cache module (the
launcher must not import specone before the prefix is set). Risk: Python
ignores a failed `.pyc` write silently, which is what AC01 wants.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/bin/specone | bytecode cache for `guard` | FINISH-TOUCHES-AC01 |
| plugin/templates/ | remove 9 files, move decision.md | FINISH-TOUCHES-AC02 |
| docs/decisions/TEMPLATE.md | the moved decision template | FINISH-TOUCHES-AC02 |
| docs/decisions/README.md, docs/decisions/0013-engineering-standards.md, docs/decisions/0029-*.md, docs/decisions/0035-common-knowledge-ships-inside-fspec.md | template path, Status notes | FINISH-TOUCHES-AC02 |
| CONTRIBUTING.md, plugin/cli/ARCHITECTURE.md, docs/PROJECT_BRIEF.md | template paths | FINISH-TOUCHES-AC02 |
| scripts/tool_check.py | fill `SPEC_TEMPLATE` | FINISH-TOUCHES-AC02 |
| plugin/cli/src/specone/cli.py | `next` leaves "you use" | FINISH-TOUCHES-AC03 |
| README.md, plugin/skills/help/SKILL.md, plugin/cli/src/specone/templates/skills/specone-help/SKILL.md | help groups | FINISH-TOUCHES-AC03 |
| plugin/cli/src/specone/workflow.py | dirty-files note, `reuse_refused` | FINISH-TOUCHES-AC04 |
| docs/cli-json.md, docs/schemas/testrun-1.schema.json | `reuse_refused` | FINISH-TOUCHES-AC04 |
| scripts/dist_smoke.py, specs/features/dist-smoke/spec.md | Windows launcher form | FINISH-TOUCHES-AC05 |
| CHANGELOG.md | [Unreleased] lines | FINISH-TOUCHES-AC01, FINISH-TOUCHES-AC02, FINISH-TOUCHES-AC03, FINISH-TOUCHES-AC04, FINISH-TOUCHES-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `sys.pycache_prefix` | Python 3.11+ (stdlib, 3.8+) | launcher requires 3.11 (`plugin/cli/bin/specone`) |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for FINISH-TOUCHES-AC01 to AC05 and update the amended CLI-CORE-AC05, INIT-NUDGE-AC02 and template tests (covers: FINISH-TOUCHES-AC01, FINISH-TOUCHES-AC02, FINISH-TOUCHES-AC03, FINISH-TOUCHES-AC04, FINISH-TOUCHES-AC05)
- [ ] 1.2 Launcher bytecode cache for `guard` (covers: FINISH-TOUCHES-AC01; new pattern: the launcher sets the prefix before importing specone)
- [ ] 1.3 Remove the unused plugin templates and fix every reference (covers: FINISH-TOUCHES-AC02; reuse: SPEC_TEMPLATE (plugin/cli/src/specone/workflow.py:113))
- [ ] 1.4 Move `next` to the skills' help group (covers: FINISH-TOUCHES-AC03; reuse: USER_COMMANDS (plugin/cli/src/specone/cli.py:111))
- [ ] 1.5 Refusal note for uncommitted feature files and `reuse_refused` (covers: FINISH-TOUCHES-AC04; reuse: _shared_proof (plugin/cli/src/specone/workflow.py:2723))
- [ ] 1.6 DIST-SMOKE Windows launcher form and F3 (covers: FINISH-TOUCHES-AC05; reuse: launcher_argv (scripts/dist_smoke.py:217))
