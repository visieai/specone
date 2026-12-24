# Change note: Claude Code plugin: install, bundled CLI, status, next step (PLUGIN-BASE)

- Type: feature
- Date: 2026-12-24
- Spec: `specs/features/plugin-base/spec.md`
- Commit range: 3eca73295cf46909e9ec878e321dbef74493eb08..HEAD
- Review: 1 finding; by severity: blocker 0, major 0, minor 1, nit 0; by lens: spec-compliance 1; open 0, fixed 1, waived 0.

## What changed

- Baseline spec; this is its first change note and covers the v0.32 changes only.
- AC02: the plugin, root and project launchers also try `python` and `py -3`; a missing or too-old Python exits 2, so the guard hook blocks instead of turning off. The project launcher uses a `specone` on PATH when no Python 3.11+ is found.
- AC04, AC06 and AC07 now state today's behavior: a human-only next step is shown without an offer to run it; the owner-only skills `approve` and `waive` carry no shared blocks and count besides the six user commands.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| PLUGIN-BASE-AC01 Claude Code install | unchanged | `evals/install/01-plugin-install.toml`, `plugin/cli/tests/test_plugin_files.py` |
| PLUGIN-BASE-AC02 CLI ships inside the plugin, Python checked first | changed | `evals/install/02-cli-inside-plugin.toml`, `evals/install/03-python-missing.toml`, `evals/install/04-python-too-old.toml`, `plugin/cli/tests/test_cli_core.py`, `plugin/cli/tests/test_init.py`, `plugin/cli/tests/test_plugin_files.py` |
| PLUGIN-BASE-AC03 Portable skills | unchanged | `plugin/cli/tests/test_plugin_files.py` |
| PLUGIN-BASE-AC04 /specone:status | changed | `plugin/cli/tests/test_plugin_files.py`, `plugin/cli/tests/test_workflow.py` |
| PLUGIN-BASE-AC05 Install eval | unchanged | `evals/install/05-first-spec-budget.toml`, `plugin/cli/tests/test_plugin_files.py` |
| PLUGIN-BASE-AC06 Shared skill blocks are exact copies | changed | `plugin/cli/tests/test_plugin_files.py`, `plugin/cli/tests/test_skill_review16.py` |
| PLUGIN-BASE-AC07 Only the main commands are user commands | changed | `plugin/cli/tests/test_skill_agentic.py`, `plugin/cli/tests/test_skill_contract.py` |

## Decisions made during the work

- Owner decision 2026-12-23 ("Find more, then block") for AC02; AC02, AC04, AC06 and AC07 amended before baseline approval; owner re-approval.
- End review F1 (minor, project launcher had no PATH fallback) fixed test-first.
- No waived findings and no forced moves.

## Follow-ups

- None.
