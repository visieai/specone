# Design: SCHEDULED-AUDIT

## Host plan

None.

## Approach

`specone audit --issue` turns the audit payload into escaped Markdown for one GitHub issue. A template `templates/specone-audit.yml.tmpl` holds the workflow (pinned action SHAs, minimal permissions, concurrency, label and bot-author lookup, `--body-file`); `specone init --audit-schedule` renders it with the running version as a planned file, the same way init writes the launcher, and warns when a file exists; `--no-audit-schedule` writes `[audit] schedule = false`. The init skill asks once in GitHub projects. Docs say how to turn it on.

## Files to change

- plugin/cli/src/specone/audit.py (SCHEDULED-AUDIT-AC03)
- plugin/cli/src/specone/init.py, plugin/cli/src/specone/templates/specone-audit.yml.tmpl (SCHEDULED-AUDIT-AC01, SCHEDULED-AUDIT-AC02)
- plugin/skills/init/SKILL.md (SCHEDULED-AUDIT-AC04)
- docs/install.md, README.md, docs/cli-json.md, docs/schemas/audit-1.schema.json, docs/schemas/init-1.schema.json, plugin/cli/ARCHITECTURE.md (SCHEDULED-AUDIT-AC03, SCHEDULED-AUDIT-AC04)

## Tasks

- [x] 1. Tests for all four ACs (SCHEDULED-AUDIT-AC01, SCHEDULED-AUDIT-AC02, SCHEDULED-AUDIT-AC03, SCHEDULED-AUDIT-AC04). new pattern: tests that read a generated workflow file
- [ ] 2. `specone audit --issue` (SCHEDULED-AUDIT-AC03). reuse: plugin/cli/src/specone/audit.py:1409 (_payload)
- [ ] 3. Workflow template and init options (SCHEDULED-AUDIT-AC01, SCHEDULED-AUDIT-AC02). reuse: plugin/cli/src/specone/init.py:1062 (_launcher_file)
- [ ] 4. Init skill question and docs (SCHEDULED-AUDIT-AC04). new pattern: a one-time setup question saved in the config
- [x] 5. Amended AC04: tests, then init skill text (no CI question in the automatic first-run setup; one line naming the init skill) (SCHEDULED-AUDIT-AC04). new pattern: skill wording only
- [x] 6. Amended AC04 (CLEAR-QUESTIONS): the weekly-check question ends with the recommended answer `yes` in the CLEAR-QUESTIONS form, not `Suggested: yes`; tests check that form (delivered by the CLEAR-QUESTIONS skill text) (SCHEDULED-AUDIT-AC04). new pattern: skill wording only
