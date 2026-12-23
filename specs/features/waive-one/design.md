# Design: One waive command with a reason type; help lists commands only (WAIVE-ONE)

## Host plan

None.

## Approach

Reuse the existing waive path; no new pattern.

- Waive (AC01): `findings waive` takes `ID finding... --type --reason [--by]`. `run` checks `--type` against `WAIVER_TYPES` (`false-positive`, `accepted-risk`, `wont-fix`, exact case) before anything is read: else exit 2 naming the three. `_waive` dedupes the IDs, checks every one (`_find`, `_refuse_closed`) before any changes (all or nothing, exit 1), then stores `waiver = {by, reason, type, at}`. `sarif_result` adds `properties.type` to the suppression. `owner.waive_argv` reads `<ID> <finding>... <type> <reason...>`: the findings are the words before the first type word; no type word, no finding or no reason exits 2 with the new usage. The advisory form is unchanged.
- Shown (AC02): `findings list` text adds one line per waived finding with its type and reason. `metrics.summarize` counts `by_status` over `open`, `fixed`, `waived` and adds `waived_by_type`; `review_text` appends ` Waived: ...` when waived is above 0. The done skill's `## Waivers` names the type. Schemas: `waiver.type`; metrics `waived_by_type` and `accepted` optional.
- Removed (AC03): a hidden `findings accept` parser (no `help`, so `--help` does not list it) whose run exits 2 naming the waive command with the typed ID and findings; `owner accept` exits 2 naming `/specone:waive ... accepted-risk <reason>` before any delegation. The `open_majors` refusal, `next`'s blocker step, the top-level epilog and every help name only waive.
- Old files (AC04): `load_findings` reads status `accepted` (its `acceptance` still checked) as `waived` with `waiver {by, at, type: accepted-risk, reason: "accepted in review"}` and drops `acceptance`; the next write stores that form.
- Skills and docs (AC05): delete `plugin/skills/accept/`; waive skill argument-hint and the three types; the shared questions block and review/done skills ask for the type with the reason; `make skills`; README, guide, cli-json, security, troubleshooting, install, CHANGELOG.
- Help (AC06): the help skill runs no `specone next`, lists the commands and ends with `` See what to do next: `/specone:status` ``.
- Guard (AC07): `findings accept` and `owner accept` stay refused; their reason names the waive usage.

Rejected: an `accept` alias (owner decision: removed with no alias).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | waive with type and several findings; hidden accept; old accepted load; list text; open_majors | WAIVE-ONE-AC01, WAIVE-ONE-AC02, WAIVE-ONE-AC03, WAIVE-ONE-AC04 |
| plugin/cli/src/specone/owner.py | waive words with a type; accept refused | WAIVE-ONE-AC01, WAIVE-ONE-AC03 |
| plugin/cli/src/specone/guard.py | accept reason names waive | WAIVE-ONE-AC07 |
| plugin/cli/src/specone/metrics.py | by_status, waived_by_type, review_text | WAIVE-ONE-AC02 |
| plugin/cli/src/specone/context.py | blocker step waive command with type | WAIVE-ONE-AC03 |
| plugin/cli/src/specone/workflow.py | no change expected (listed in the spec's code) | WAIVE-ONE-AC03 |
| plugin/cli/src/specone/cli.py | epilog names only waive | WAIVE-ONE-AC03 |
| plugin/skills/accept/ | deleted | WAIVE-ONE-AC05 |
| plugin/skills/waive/SKILL.md | argument-hint and three types | WAIVE-ONE-AC05 |
| plugin/skills/help/SKILL.md | commands only, last line status | WAIVE-ONE-AC06 |
| plugin/skills/done/SKILL.md | Waivers type; no accept | WAIVE-ONE-AC02, WAIVE-ONE-AC05 |
| plugin/skills/review/findings.md | waive with type | WAIVE-ONE-AC05 |
| plugin/skills/*/questions.md | waiver question asks the type | WAIVE-ONE-AC05 |
| plugin/skills/security/upgrades.md | unchanged advisory waiver question | WAIVE-ONE-AC05 |
| plugin/skills/spec/SKILL.md | no accept | WAIVE-ONE-AC05 |
| plugin/skills/fix/SKILL.md | no accept | WAIVE-ONE-AC05 |
| plugin/skills/review/SKILL.md | no accept | WAIVE-ONE-AC05 |
| plugin/skills/verify/failures.md | no accept | WAIVE-ONE-AC05 |
| plugin/.claude-plugin/plugin.json | no accept | WAIVE-ONE-AC05 |
| plugin/cli/src/specone/templates/skills/ | `make skills` | WAIVE-ONE-AC05, WAIVE-ONE-AC06 |
| docs/schemas/findings-1.schema.json | waiver.type; no accept output | WAIVE-ONE-AC01 |
| docs/schemas/metrics-1.schema.json | waived_by_type; accepted optional | WAIVE-ONE-AC02 |
| docs/schemas/owner-1.schema.json | no accept | WAIVE-ONE-AC03 |
| docs/cli-json.md | waive, metrics, owner, guard | WAIVE-ONE-AC01, WAIVE-ONE-AC02, WAIVE-ONE-AC03, WAIVE-ONE-AC05 |
| README.md | commands table | WAIVE-ONE-AC05 |
| docs/guide.md | waive with a type | WAIVE-ONE-AC05 |
| docs/security.md | waive with a type | WAIVE-ONE-AC05 |
| docs/troubleshooting.md | no accept | WAIVE-ONE-AC05 |
| docs/install.md | no accept | WAIVE-ONE-AC05 |
| CHANGELOG.md | one line under [Unreleased] | WAIVE-ONE-AC05 |
| evals/done/06-metrics-and-pr.toml | setup waive with `--type` | WAIVE-ONE-AC01 |
| evals/review/06-user-picks-fixes.toml | other findings stay open, no accept | WAIVE-ONE-AC03 |
| evals/tools/reject-findings-add | no `accepted` field | WAIVE-ONE-AC03 |
| evals/help/ | help eval scenarios: no `specone next`, no `Next:` line, status last | WAIVE-ONE-AC06 |
| plugin/cli/tests/test_waive_one.py | New: AC tests | WAIVE-ONE-AC01, WAIVE-ONE-AC02, WAIVE-ONE-AC03, WAIVE-ONE-AC04, WAIVE-ONE-AC05, WAIVE-ONE-AC06, WAIVE-ONE-AC07 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `argparse` subparsers | python >=3.11 | already used in plugin/cli/src/specone/findings.py:1135 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_waive_one.py)

- [x] 1.1 Write failing tests for waive with a type and several findings (covers: WAIVE-ONE-AC01; reuse: CloseCase (plugin/cli/tests/test_findings_close.py:37))
- [x] 1.2 Write failing tests for the type in list, metrics and done (covers: WAIVE-ONE-AC02)
- [x] 1.3 Write failing tests for removed accept (covers: WAIVE-ONE-AC03; reuse: owner (plugin/cli/tests/test_owner_commands_cli.py:43))
- [x] 1.4 Write failing tests for old accepted findings (covers: WAIVE-ONE-AC04)
- [x] 1.5 Write failing tests for skills and docs (covers: WAIVE-ONE-AC05, WAIVE-ONE-AC06; reuse: portable_skill_text (plugin/cli/tests/flow_support.py:270))
- [x] 1.6 Write failing tests for the guard (covers: WAIVE-ONE-AC07; reuse: denied (plugin/cli/tests/test_human_only.py:35))

### 2. Code

- [x] 2.1 Waive with a type, several findings, owner words, SARIF and schema (covers: WAIVE-ONE-AC01; reuse: _waive (plugin/cli/src/specone/findings.py:1985), waive_argv (plugin/cli/src/specone/owner.py:108))
- [x] 2.2 Type in list text, metrics and review_text (covers: WAIVE-ONE-AC02; reuse: summarize (plugin/cli/src/specone/metrics.py:267))
- [x] 2.3 accept removed with a clear message (covers: WAIVE-ONE-AC03; reuse: run (plugin/cli/src/specone/findings.py:1207))
- [x] 2.4 Old accepted findings load as accepted-risk (covers: WAIVE-ONE-AC04; reuse: load_findings (plugin/cli/src/specone/findings.py:499))
- [x] 2.5 Skills, portable copies and docs (covers: WAIVE-ONE-AC05, WAIVE-ONE-AC06; reuse: make skills (Makefile:98))
- [x] 2.6 Guard reason (covers: WAIVE-ONE-AC07; reuse: SLASH_COMMANDS (plugin/cli/src/specone/guard.py:503))
