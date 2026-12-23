# Design: Stored waivers for audit advisories, with an expiry date (WAIVER-STORE)

## Host plan

None.

## Approach

All store logic sits in `audit.py`, next to the report code it feeds.

- Store: `WAIVER_FILE = ".specone/audit-waivers.toml"`. `load_waivers(root, today)` reads it with `tomllib` (missing file: nothing, no warning; a folder, a symlink or an unreadable file is broken, never followed). Each `[[waivers]]` table must have exactly `id`, `by`, `reason` (non-empty strings), `at` and `until` (`YYYY-MM-DD` dates); a broken entry waives nothing and gives one `waiver_invalid` warning naming the file and the ID (or `line <n>` of its `[[waivers]]` header); an entry whose `until` is before today gives `waiver_expired` (`waiver for <ID> expired on <until>`); a file that is not valid TOML gives `waiver_invalid` with the parse error. It returns the active entries, the kept (valid) entries, the warnings and whether the file is broken.
- Matching (AC02): after the lookup each advisory gets `waiver`: the active entry under its own ID, else under its first alias with one, as `{by, at, reason, until}`; else null.
- Report run (AC01, AC04): after the waiver check, a broken file exits 1 naming it (nothing written). The new store is the kept entries minus expired ones, with each input advisory waiver (masked `by`/`reason`, `at` today, `until` today + 30 days) replacing the entry of its listed ID; written atomically (first line `# Written by specone audit; edit until or delete entries by hand.`, entries sorted by `id`, `\n` endings) only when an input advisory waiver exists or an entry expired. A folder or symlink at the path, a `.specone` outside the root or an `OSError` exits 1 naming the file, before the report is written. The report marks a stored-waived advisory as waived with the stored values; an input waiver's values win for its advisory. Code-finding waivers are never stored.
- Outputs (AC02): text lines end `waived until <until>`; `next` uses only advisories with `waiver: null`; `issue_text` leaves waived rows out and adds `<N> waived in .specone/audit-waivers.toml until their dates.` (counted in the 60,000 limit).
- Guard (AC05): `audit-waivers.toml` (any case) joins the proof-file names in `guard.py`, anywhere in the tree; its deny reason says only the specone CLI writes it and the owner edits it by hand.
- Skill (AC03): step 4 collects `waiver`; step 5 lists waived advisories under `Waived:` and never offers or asks about them; step 8 sends no input waiver for them and says new waivers are stored for 30 days; step 9 counts them as waived and says `Waived until <until>` for this run's waivers. `make skills` renders the portable copy.
- Schema and docs: optional `advisories[].waiver` (object of four strings, or null) in `audit-1.schema.json`; `docs/cli-json.md` describes the store, warnings and outputs.

Rejected: a new command or flag (Constraints: one waive path); a lock for concurrent runs (last writer wins); keeping hand comments (whole-file rewrite).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/audit.py | store read/write, matching, report, text, next, issue | WAIVER-STORE-AC01, WAIVER-STORE-AC02, WAIVER-STORE-AC04 |
| plugin/cli/src/specone/guard.py | waiver file is a proof file with its own reason | WAIVER-STORE-AC05 |
| plugin/skills/security/SKILL.md | steps 4, 5, 8, 9 | WAIVER-STORE-AC03 |
| plugin/cli/src/specone/templates/skills/specone-security/ | rendered by `make skills` | WAIVER-STORE-AC03 |
| docs/schemas/audit-1.schema.json | optional `advisories[].waiver` | WAIVER-STORE-AC02 |
| docs/cli-json.md | store, warnings, outputs | WAIVER-STORE-AC01, WAIVER-STORE-AC02, WAIVER-STORE-AC04 |
| plugin/cli/tests/test_waiver_store.py | New: AC tests (in process, fake OSV) | WAIVER-STORE-AC01, WAIVER-STORE-AC02, WAIVER-STORE-AC03, WAIVER-STORE-AC04, WAIVER-STORE-AC05 |
| specs/features/cli-audit/spec.md | History line (amend AC02) | WAIVER-STORE-AC01 |
| specs/features/skill-secure/spec.md | History line (amend AC05) | WAIVER-STORE-AC03 |
| specs/features/audit-no-fix/spec.md | History line (amend AC02) | WAIVER-STORE-AC03 |
| specs/features/human-only/spec.md | History line (amend AC06) | WAIVER-STORE-AC05 |
| specs/features/security-next/spec.md | AC02 text: count only unwaived advisories | WAIVER-STORE-AC02 |
| specs/features/scheduled-audit/spec.md | AC03 text: waived advisories left out | WAIVER-STORE-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `tomllib`, `datetime` | python >=3.11 | already imported in plugin/cli/src/specone/audit.py:26 and :30 |
| `specone.state.write_text_atomic` | in repo | plugin/cli/src/specone/state.py:743 |

## New dependencies

None.

## Tasks

### 1. Failing tests (plugin/cli/tests/test_waiver_store.py)

- [x] 1.1 Write failing tests for the report run storing waivers and the write rules (covers: WAIVER-STORE-AC01; reuse: AuditTestCase (plugin/cli/tests/test_audit.py:120))
- [x] 1.2 Write failing tests for stored waivers in JSON, text, report, next and issue (covers: WAIVER-STORE-AC02; reuse: FakeOsv (plugin/cli/tests/osv_records.py:110))
- [x] 1.3 Write failing tests for the skill wording and both copies (covers: WAIVER-STORE-AC03; reuse: render_portable (plugin/cli/src/specone/tools.py))
- [x] 1.4 Write failing tests for expired and broken waivers (covers: WAIVER-STORE-AC04; reuse: AuditTestCase)
- [x] 1.5 Write failing tests for the guard (covers: WAIVER-STORE-AC05; reuse: proof_file_write (plugin/cli/src/specone/guard.py:978))

### 2. Code

- [x] 2.1 Waiver store, matching, report and outputs in `audit.py`, schema and docs (covers: WAIVER-STORE-AC01, WAIVER-STORE-AC02, WAIVER-STORE-AC04; reuse: report (plugin/cli/src/specone/audit.py:1926), write_text_atomic (plugin/cli/src/specone/state.py:743))
- [x] 2.2 Guard denies writes to the waiver file (covers: WAIVER-STORE-AC05; reuse: _proof_file (plugin/cli/src/specone/guard.py:842))
- [ ] 2.3 Security skill steps 4, 5, 8, 9 and `make skills` (covers: WAIVER-STORE-AC03; reuse: render_portable)

### 3. Records

- [ ] 3.1 History lines in CLI-AUDIT, SKILL-SECURE, AUDIT-NO-FIX, HUMAN-ONLY; AC text in SECURITY-NEXT-AC02 and SCHEDULED-AUDIT-AC03 (covers: WAIVER-STORE-AC02, WAIVER-STORE-AC03; reuse: specone amend (plugin/cli/src/specone/amend.py))
