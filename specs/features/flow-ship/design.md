# Design: FLOW-SHIP

## Host plan

None.

## Approach

A new `specone pr <ID>` command (`pr.py`) checks the branch against `specone branch`'s record, then runs git and `gh` with argument lists, never a shell. It splits pr.md into the title and a body file. `specone init --pr-check` renders a second workflow template, like the audit workflow. `findings.sarif_result` maps `fixed` to `kind: pass`, `level: none`; `audit.report` accepts `status` `fixed` or `open` in its input. Skills: approve continues the build; spec and fix ask before `specone pr`; init asks the PR check question; security passes `status: fixed`.

## Files to change

- plugin/cli/src/specone/pr.py, plugin/cli/src/specone/cli.py (FLOW-SHIP-AC02)
- plugin/cli/src/specone/init.py, plugin/cli/src/specone/templates/specone-check.yml.tmpl (FLOW-SHIP-AC03)
- plugin/cli/src/specone/findings.py, plugin/cli/src/specone/audit.py (FLOW-SHIP-AC04)
- plugin/skills/approve/SKILL.md (FLOW-SHIP-AC01)
- plugin/skills/spec/SKILL.md, plugin/skills/fix/SKILL.md, plugin/skills/done/SKILL.md (FLOW-SHIP-AC02)
- plugin/skills/init/SKILL.md (FLOW-SHIP-AC03)
- plugin/skills/security/SKILL.md (FLOW-SHIP-AC04)
- docs/cli-json.md, docs/schemas/pr-1.schema.json, docs/schemas/init-1.schema.json, docs/install.md, README.md, plugin/cli/ARCHITECTURE.md (FLOW-SHIP-AC02, FLOW-SHIP-AC03, FLOW-SHIP-AC04)
- specs/features/owner-commands/spec.md, skill-done/spec.md, skill-spec/spec.md, cli-findings/spec.md: History lines only (FLOW-SHIP-AC01, FLOW-SHIP-AC02, FLOW-SHIP-AC04)

## Tasks

- [x] 1. Failing tests for all four ACs (FLOW-SHIP-AC01, FLOW-SHIP-AC02, FLOW-SHIP-AC03, FLOW-SHIP-AC04). new pattern: fake git and gh on PATH for `specone pr`
- [ ] 2. `specone pr` (FLOW-SHIP-AC02). reuse: plugin/cli/src/specone/branch.py:166 (run)
- [ ] 3. PR check workflow and init flags (FLOW-SHIP-AC03). reuse: plugin/cli/src/specone/init.py:1128 (_audit_workflow_file)
- [ ] 4. Fixed findings in SARIF (FLOW-SHIP-AC04). reuse: plugin/cli/src/specone/findings.py:331 (sarif_result)
- [ ] 5. Skill text and History lines (FLOW-SHIP-AC01, FLOW-SHIP-AC02, FLOW-SHIP-AC03, FLOW-SHIP-AC04). new pattern: skill wording only
- [x] 6. Amended AC03 with SCHEDULED-AUDIT-AC04: no PR check question in the automatic first-run setup (FLOW-SHIP-AC03). new pattern: skill wording only
- [x] 7. Amended AC02 and AC03 (CLEAR-QUESTIONS): the push and PR-check questions end with the recommended answer `yes` in the CLEAR-QUESTIONS form, not `Suggested: yes`; tests check that form (delivered by the CLEAR-QUESTIONS skill text) (FLOW-SHIP-AC02, FLOW-SHIP-AC03). new pattern: skill wording only
