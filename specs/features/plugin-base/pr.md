feat(PLUGIN-BASE): Claude Code plugin: install, bundled CLI, status, next step

## What changed

- Baseline spec; this is its first change note and covers the v0.32 changes only.
- AC02: the plugin, root and project launchers also try `python` and `py -3`; a missing or too-old Python exits 2, so the guard hook blocks instead of turning off. The project launcher uses a `specone` on PATH when no Python 3.11+ is found.
- AC04, AC06 and AC07 now state today's behavior: a human-only next step is shown without an offer to run it; the owner-only skills `approve` and `waive` carry no shared blocks and count besides the six user commands.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| PLUGIN-BASE-AC01 | Claude Code install | evals/install/01-plugin-install.toml, plugin/cli/tests/test_plugin_files.py |
| PLUGIN-BASE-AC02 | CLI ships inside the plugin, Python checked first | evals/install/02-cli-inside-plugin.toml, evals/install/03-python-missing.toml, evals/install/04-python-too-old.toml, plugin/cli/tests/test_cli_core.py, plugin/cli/tests/test_init.py, plugin/cli/tests/test_plugin_files.py |
| PLUGIN-BASE-AC03 | Portable skills | plugin/cli/tests/test_plugin_files.py |
| PLUGIN-BASE-AC04 | /specone:status | plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_workflow.py |
| PLUGIN-BASE-AC05 | Install eval | evals/install/05-first-spec-budget.toml, plugin/cli/tests/test_plugin_files.py |
| PLUGIN-BASE-AC06 | Shared skill blocks are exact copies | plugin/cli/tests/test_plugin_files.py, plugin/cli/tests/test_skill_review16.py |
| PLUGIN-BASE-AC07 | Only the main commands are user commands | plugin/cli/tests/test_skill_agentic.py, plugin/cli/tests/test_skill_contract.py |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red (first) | `make -C ../.. test-spec SPEC=PLUGIN-BASE` | 2 | 2026-12-23T18:18:05Z |
| green (last) | `make -C ../.. test-spec SPEC=PLUGIN-BASE` | 0 | 2026-12-23T18:18:58Z |

Verify: `make -C ../.. check` passed (exit 0).

## Review

Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-plugin-base.md](changes/2026-12-24-plugin-base.md)
