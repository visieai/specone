# Design: Only the owner stores an advisory waiver (WAIVER-HUMAN)

## Host plan

None.

## Approach

Reuse the human-only mechanism of review findings (HUMAN-ONLY, OWNER-COMMANDS): a plain CLI subcommand only a person runs, refused by the guard, plus the `/specone:waive` owner skill. No new pattern.

- `specone audit waive` (AC01): `audit.register` adds optional subcommands (`dest="audit_action"`, not required, so plain `specone audit` keeps all its flags). `waive` takes `ID`, `--reason` (required) and `--by`, with the global flags. `run_waive` refuses (exit 2, nothing written) when an audit option (`--sarif`, `--input`, `--issue`) came before `waive`, for an ID that does not match `ADVISORY_ID_RE` (the Glossary prefixes), and for an empty or whitespace-only reason or one holding a `<...>` placeholder (the owner module's placeholder pattern). `by` is `--by`, else `git_identity(project)["name"]` (as `findings._owner_name`); both empty exits 2 naming `git config user.name` and the `--by` command. It reads the store with `load_waivers`; `broken` exits 1 naming the file. The new entry (`id` as typed, masked `by`/`reason`, `at` today, `until` today + 30) goes through `new_store` and `write_waivers` (atomic, sorted, first line). No OSV call. Result `specone.audit-waive/1` with `waiver`; text `Waived <ID> until <until>.`.
- Report run (AC02): the store write, `restore_waivers` and the re-mark after the write are removed; input waivers go into `report()` only. `load_waivers`, `mark_waived` and the broken-file exit stay (WAIVER-STORE-AC02, AC04).
- Owner (AC03): `waive_argv` gets an `is_spec` check. First word a spec (as `find_spec` resolves it): today's `findings waive` argv. Else an advisory ID: `["audit", "waive", <ID>, "--reason=<rest>"]`, the reason read as today. Else, or no reason: exit 2 with both usages. `_parse` also registers `audit`; `_typed_ids` gives no spec for `audit waive`, so the next step is the project's. The waive skill's `description` and `argument-hint` name both forms.
- Guard (AC04): `HUMAN_ONLY` gains `("audit", "waive")`; `SLASH_COMMANDS["audit waive"]` is `/specone:waive <advisory ID> <reason>`; the refusal head lists `audit waive`. The help-word and other-command rules are unchanged. The waiver-file write refusal (WAIVER-STORE-AC05 as amended) names `/specone:waive`.
- Skill (AC05): security step 8 says each input waiver is kept in this report only; step 9 lists `Kept in this report only. To keep a waiver for 30 days, type:` with one owner command per advisory (Claude Code: `/specone:waive <ID> <their reason>`; other tools: `specone audit waive <ID> --reason '<their reason>'`, `'` written `'\''`), and drops `Waived until <until>` for this run's waivers. `make skills` renders the portable copy.
- Schema and docs: new `docs/schemas/audit-waive-1.schema.json`; `docs/cli-json.md` lists it, the report run no longer stores, `owner waive` takes an advisory, `specone.owner/1` may print `specone.audit-waive/1`, the guard list gains `audit waive`.

Rejected: a new top-level command (the spec names `audit waive`); an OSV check of the ID (Constraints: none of the similar tools checks online).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/audit.py | `audit waive` subcommand; report run stores nothing | WAIVER-HUMAN-AC01, WAIVER-HUMAN-AC02 |
| plugin/cli/src/specone/owner.py | `waive` takes `<advisory ID> <reason>` | WAIVER-HUMAN-AC03 |
| plugin/skills/waive/SKILL.md | description and argument-hint name both forms | WAIVER-HUMAN-AC03 |
| plugin/cli/src/specone/guard.py | `audit waive` is human-only; waiver-file reason names `/specone:waive` | WAIVER-HUMAN-AC04 |
| plugin/skills/security/SKILL.md | steps 8 and 9 | WAIVER-HUMAN-AC05 |
| plugin/cli/src/specone/templates/skills/specone-security/ | rendered by `make skills` | WAIVER-HUMAN-AC05 |
| docs/schemas/audit-waive-1.schema.json | New: the `audit waive` JSON | WAIVER-HUMAN-AC01 |
| docs/schemas/owner-1.schema.json | `specone.audit-waive/1` in the schema list | WAIVER-HUMAN-AC03 |
| docs/cli-json.md | `audit waive`, report run, owner waive, guard list | WAIVER-HUMAN-AC01, WAIVER-HUMAN-AC02, WAIVER-HUMAN-AC03, WAIVER-HUMAN-AC04 |
| plugin/cli/tests/test_waiver_human.py | New: AC tests | WAIVER-HUMAN-AC01, WAIVER-HUMAN-AC02, WAIVER-HUMAN-AC03, WAIVER-HUMAN-AC04, WAIVER-HUMAN-AC05 |
| plugin/cli/tests/test_waiver_store.py | Tests follow the amended WAIVER-STORE ACs | WAIVER-HUMAN-AC02 |
| specs/features/{waiver-store,human-only,owner-commands,audit-no-fix,cli-audit,skill-secure}/spec.md | Amended AC text and History | WAIVER-HUMAN-AC02, WAIVER-HUMAN-AC03, WAIVER-HUMAN-AC04, WAIVER-HUMAN-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `argparse` subparsers, `datetime` | python >=3.11 | already used in plugin/cli/src/specone/findings.py:1006 and plugin/cli/src/specone/audit.py |
| `specone.approve.git_identity` | in repo | plugin/cli/src/specone/findings.py:1150 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_waiver_human.py)

- [x] 1.1 Write failing tests for `specone audit waive` (covers: WAIVER-HUMAN-AC01; reuse: AuditTestCase (plugin/cli/tests/test_audit.py:120))
- [x] 1.2 Write failing tests for the report run storing nothing (covers: WAIVER-HUMAN-AC02; reuse: StoreCase (plugin/cli/tests/test_waiver_store.py:63))
- [x] 1.3 Write failing tests for `specone owner waive` with an advisory and the skill front matter (covers: WAIVER-HUMAN-AC03; reuse: owner (plugin/cli/tests/test_owner_commands_cli.py:43))
- [x] 1.4 Write failing tests for the guard (covers: WAIVER-HUMAN-AC04; reuse: reason (plugin/cli/tests/test_guard_gaps_two.py:40))
- [x] 1.5 Write failing tests for the security skill steps 8 and 9 (covers: WAIVER-HUMAN-AC05; reuse: portable_skill_text (plugin/cli/tests/flow_support.py:270))

### 2. Code

- [x] 2.1 `audit waive`, the report run, schema and docs (covers: WAIVER-HUMAN-AC01, WAIVER-HUMAN-AC02; reuse: new_store (plugin/cli/src/specone/audit.py:2061), write_waivers (plugin/cli/src/specone/audit.py:2076))
- [x] 2.2 `owner waive` with an advisory and the waive skill (covers: WAIVER-HUMAN-AC03; reuse: waive_argv (plugin/cli/src/specone/owner.py:98))
- [x] 2.3 Guard refuses `audit waive` (covers: WAIVER-HUMAN-AC04; reuse: HUMAN_ONLY (plugin/cli/src/specone/guard.py:423))
- [x] 2.4 Security skill steps 8 and 9 and `make skills` (covers: WAIVER-HUMAN-AC05; reuse: render_portable (plugin/cli/src/specone/tools.py:422))

### 3. Records

- [ ] 3.1 Amended AC text and History in WAIVER-STORE, HUMAN-ONLY, OWNER-COMMANDS, AUDIT-NO-FIX, CLI-AUDIT, SKILL-SECURE, and their tests (covers: WAIVER-HUMAN-AC02, WAIVER-HUMAN-AC05; reuse: specone amend (plugin/cli/src/specone/amend.py))
