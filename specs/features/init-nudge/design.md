# Design: specone init adds a rule that points feature work to specone (INIT-NUDGE)

## Host plan

None.

## Approach

Add `claude_md_file(root, want, skills)` to `init.py`: it returns a `PlannedFile` and an optional warning, like `claude_settings_file` (init.py:778). `run` appends it to the plan with the same `want` test as line 1317, plus launcher mode `plugin`. `write_claude_md` writes it after `apply_plan`, checking the target again (create with O_EXCL|O_NOFOLLOW; update through a temp file and `os.replace`). `[init] rule = false` skips the planner; `run` adds `rule` to the payload and `_report` prints the off line. `_next_lines` adds the path to `git add` when created or updated.

Rejected:
- Reuse `skill_ref` (project.py:123): its form rule differs from AC01 (no plugin or tools-line check).
- A new module for marked blocks: one caller, AC01 needs only one function.
- A `--no-rule` flag: AC03 asks for the config key only.

Risks: existing tests that pin init's `created`/`skipped` lists for a Claude project (test_init.py, test_skill_init.py, test_stack.py, test_adopt.py, test_skill_contract.py, test_dist.py) gain a `CLAUDE.md` entry; the test tasks update them, with the AC ID; CRLF files (keep line ends, compare markers after `rstrip`).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/init.py | `claude_md_file`, form choice, `rule` field, report line, `git add` path | INIT-NUDGE-AC01, INIT-NUDGE-AC03, INIT-NUDGE-AC04 |
| plugin/templates/AGENTS.md | Add the sentence after the sentence naming `specone-fix <bug>` | INIT-NUDGE-AC02 |
| plugin/cli/src/specone/templates/AGENTS.md | Same edit, byte-identical | INIT-NUDGE-AC02 |
| docs/schemas/init-1.schema.json | `rule` (on/off, required); `claude_md_skipped` in the warning enum | INIT-NUDGE-AC03, INIT-NUDGE-AC04 |
| docs/cli-json.md | `rule`, the `CLAUDE.md` entry, `claude_md_skipped` | INIT-NUDGE-AC01, INIT-NUDGE-AC03, INIT-NUDGE-AC04 |
| docs/guide.md | `[init] rule` row in the settings table | INIT-NUDGE-AC03 |
| specs/features/cli-init/spec.md | History line (spec Constraints) | INIT-NUDGE-AC01 |
| plugin/cli/tests/test_init_nudge.py | New: tests for all four ACs | INIT-NUDGE-AC01, INIT-NUDGE-AC02, INIT-NUDGE-AC03, INIT-NUDGE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`os.path.lexists`, `Path.resolve`, `Path.is_relative_to`, `tomllib`) | python >=3.11 | stack.md; code in plugin/cli/src/specone/init.py |
| `specone.secrets.read_text_bounded` | in repo | code in plugin/cli/src/specone/secrets.py |
| Claude Code `CLAUDE.md` `@AGENTS.md` import, `.claude/CLAUDE.md` | not versioned in stack.md | https://code.claude.com/docs/en/memory |

## New dependencies

None.

## Tasks

### Phase 1: AGENTS.md

- [x] 1.1 Write failing tests for INIT-NUDGE-AC02 in test_init_nudge.py: both copies identical, sentence place, shown section, no rule markers, existing file unchanged; reuse: `InitTestCase` (plugin/cli/tests/test_init.py:226), `REPO_AGENTS` (plugin/cli/tests/test_init.py:39) (covers: INIT-NUDGE-AC02)
- [x] 1.2 Add the sentence to both AGENTS.md copies; reuse: `agents_section` (plugin/cli/src/specone/init.py:508) unchanged (covers: INIT-NUDGE-AC02)

### Phase 2: the rule block

- [x] 2.1 Write failing tests for INIT-NUDGE-AC01: Given cases, target file choice, create, append, replace, same text skipped, CRLF, both command forms, `--dry-run`, `git add` line; reuse: `write_files` (plugin/cli/tests/test_init.py:106), `snapshot` (plugin/cli/tests/test_init.py:127) (covers: INIT-NUDGE-AC01)
- [x] 2.2 Add `claude_md_file` and the form choice; reuse: `claude_settings_file` shape (plugin/cli/src/specone/init.py:778), `claude_plugin_enabled` (plugin/cli/src/specone/init.py:750), `recorded_tools` (plugin/cli/src/specone/init.py:327), `read_text_bounded` (plugin/cli/src/specone/secrets.py:444) (covers: INIT-NUDGE-AC01)
- [x] 2.3 Wire it into `run` next to the settings file and name the file in `_next_lines`; reuse: `dataclasses.replace` on the plan (plugin/cli/src/specone/init.py:1321), `apply_plan` (plugin/cli/src/specone/init.py:1052) (covers: INIT-NUDGE-AC01)

### Phase 3: unsafe files

- [x] 3.1 Write failing tests for INIT-NUDGE-AC04, one per unsafe case, file bytes unchanged; reuse: `POSIX_ONLY` (plugin/cli/tests/test_init.py:34) for symlink cases (covers: INIT-NUDGE-AC04)
- [x] 3.2 Return skip plus `claude_md_skipped` for each case; add the code to the schema enum and docs/cli-json.md; reuse: warning dict shape of `_plugin_warning` (plugin/cli/src/specone/init.py:768), inside-root check as in `parse_app_args` (plugin/cli/src/specone/init.py:272) (covers: INIT-NUDGE-AC04)

### Phase 4: turning it off

- [x] 4.1 Write failing tests for INIT-NUDGE-AC03: no write, no list entry, no warning, `rule` field, report line also with `--dry-run`, non-boolean values count as on; reuse: `InitTestCase.init_ok` (plugin/cli/tests/test_init.py:249) (covers: INIT-NUDGE-AC03)
- [x] 4.2 Read `[init] rule`, add `rule` to the payload and the schema, print the off line in `_report`; reuse: table read as in `knowledge_mode` (plugin/cli/src/specone/init.py:423) (covers: INIT-NUDGE-AC03)

### Phase 5: docs

- [x] 5.1 Document `rule` and the `CLAUDE.md` entry in docs/cli-json.md, add the `[init] rule` row to docs/guide.md, add the CLI-INIT History line; reuse: the existing init section and settings table (covers: INIT-NUDGE-AC01, INIT-NUDGE-AC03)

### Amend (2026-12-24)

- [x] 9.1 The AGENTS.md tests follow amended INIT-NUDGE-AC02: the section is appended to an existing AGENTS.md (covers: INIT-NUDGE-AC02; reuse: `test_INIT_NUDGE_AC02_shown_section_has_sentence_existing_file_unchanged` (plugin/cli/tests/test_init_nudge.py:95); code in INIT-AGENTS task 1.3)
