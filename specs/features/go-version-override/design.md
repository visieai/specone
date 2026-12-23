# Design: Set the Go version the stdlib check uses (GO-VERSION-OVERRIDE)

## Host plan

None.

## Approach

All logic sits in `audit.py`, next to `go_stdlib` and `public_hosts`.

- Setting (AC02): `go_version_override(config)` reads `[audit] go_version` like `public_hosts`: absent (or no `[audit]` table) gives None; a value that is not a `str` read by `_go_release` (digits only, `<major>.<minor>[.<patch>]`, at most `GO_VERSION_MAX` characters) raises `SpeconeError(GO_VERSION_ERROR)` (exit 1). `run` calls it right after `public_hosts`, before detection and any OSV call, so nothing is sent or written.
- Override (AC01): `go_stdlib(root, detection, override)`. With an override, every Go app gets the item `{app, version, directive: "config", written: <config value>, source: ".specone/config.toml", line: null}`, and the one query `Query("Go", "stdlib", <v>)` lists each app with its own go.mod and `line: null`; go.mod is not read for it, so no stdlib `not_checkable` row is made (a broken go.mod still warns `manifest_invalid` from detection). Module queries are untouched. With no override the function is today's.
- Text (AC01): a `config` item prints "Go standard library <v> for <app> (from [audit] go_version, .specone/config.toml)"; other items keep today's line.
- SARIF (AC01): `line: null` is already a source-only location (lockfile rows do the same).
- Skill (AC03): step 4 shows a `config` item as "Go standard library <version> for <app>, from [audit] go_version"; `upgrades.md` "Go standard library" gains a bullet for a stdlib advisory whose `go_stdlib` items have directive `config`: fix line "build with Go <upgrade_to> or later, then set [audit] go_version to <upgrade_to>", not in the upgrade plan, no command, open item `/specone:fix build with Go <upgrade_to> or later, then set [audit] go_version to <upgrade_to> (<advisory ID>)`; `upgrade_to: null` keeps AUDIT-NO-FIX. Step 9 names that open item. `make skills` renders the portable copies.
- Schema and docs (D0011, additive): `go_stdlib[].directive` gains `config`, `line` becomes integer or null; `docs/cli-json.md` and the `docs/guide.md` config table describe the key.

Rejected: a CLI flag (non-goal); reading go.mod for a `config` app (the spec says it is not used, and an unreadable go.mod must not drop the item).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/audit.py | `go_version_override`, `go_stdlib` override, text line | GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC02 |
| docs/schemas/audit-1.schema.json | `directive` `config`, `line` null | GO-VERSION-OVERRIDE-AC01 |
| docs/cli-json.md | the key and the `config` item | GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC02 |
| docs/guide.md | config table row | GO-VERSION-OVERRIDE-AC01 |
| plugin/skills/security/SKILL.md | step 4 item, step 9 open item | GO-VERSION-OVERRIDE-AC03 |
| plugin/skills/security/upgrades.md | "Go standard library" config bullet | GO-VERSION-OVERRIDE-AC03 |
| plugin/cli/src/specone/templates/skills/specone-security/ | rendered by `make skills` | GO-VERSION-OVERRIDE-AC03 |
| plugin/cli/tests/test_go_version_override.py | New: AC tests (in process, fake OSV) | GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC02, GO-VERSION-OVERRIDE-AC03 |
| specs/features/audit-go-stdlib/spec.md | AC01, AC02, AC04 text and History line | GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC03 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `_go_release`, `GO_VERSION_MAX` | in repo | plugin/cli/src/specone/audit.py:1095, plugin/cli/src/specone/stack/go.py:36 |
| `public_hosts` check before detection | in repo | plugin/cli/src/specone/audit.py:2677 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_go_version_override.py)

- [x] 1.1 Write failing tests for the override query, items, text, SARIF, unreadable go.mod, no Go app and no key (covers: GO-VERSION-OVERRIDE-AC01; reuse: StdlibCase (plugin/cli/tests/test_audit_go_stdlib.py:69))
- [x] 1.2 Write failing tests for bad values (covers: GO-VERSION-OVERRIDE-AC02; reuse: StdlibCase (plugin/cli/tests/test_audit_go_stdlib.py:69))
- [x] 1.3 Write failing tests for the skill wording in both copies (covers: GO-VERSION-OVERRIDE-AC03; reuse: skill_texts (plugin/cli/tests/test_audit_go_stdlib.py:337))

### 2. Code

- [x] 2.1 Setting, override and text in `audit.py`, schema and docs (covers: GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC02; reuse: go_stdlib (plugin/cli/src/specone/audit.py:1103), public_hosts (plugin/cli/src/specone/audit.py:196))
- [x] 2.2 Security skill step 4, step 9, upgrades.md and `make skills` (covers: GO-VERSION-OVERRIDE-AC03; reuse: render_portable (plugin/cli/src/specone/tools.py))

### 3. Records

- [x] 3.1 AUDIT-GO-STDLIB AC01, AC02, AC04 text, History line and `specone amend` (covers: GO-VERSION-OVERRIDE-AC01, GO-VERSION-OVERRIDE-AC03; reuse: specone amend (plugin/cli/src/specone/amend.py))
