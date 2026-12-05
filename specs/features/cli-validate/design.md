# Design: Validate spec format (CLI-VALIDATE)

## Approach

Three modules, as named in the spec's `code` field and in
`plugin/cli/ARCHITECTURE.md`:

1. `frontmatter.py` parses the documented subset (D0008) line by line and
   raises `FrontMatterError(message, line)` at the first problem. It returns
   `None` when the file does not start with `---`.
2. `spec.py` turns `spec.md` text into a `Spec`: front matter (or its
   error), `## ` sections and the `### ` AC headings inside Acceptance
   criteria, each with its body lines and 1-based line numbers. Fenced code
   blocks are skipped when looking for headings. `load_specs` reads every
   `specs_dir/*/spec.md`; a read or UTF-8 error becomes a `SpecLoadError`
   and the other specs still load. `select` applies the ID arguments.
3. `validate.py` runs the built-in checks, then every check registered with
   `register_check` (trace.py now, approve.py in Step 1.2), and builds the
   `specone.validate/1` result.

Validate always loads all specs, so duplicate AC IDs across specs are
found even when only some IDs are given; it reports issues only for the
selected specs (a duplicate is reported when any of its locations is
selected). Checks are plain functions; each returns a list of `Issue`.
Nothing from the project is run or imported: files are only read as text.

Rejected: a general YAML parser (D0001 forbids the dependency; the subset is
enough); one check class per rule (functions are simpler); stopping at the
first error per spec (the AC asks for one error per problem).

## Architecture

- **Components:**
  - `frontmatter.py`: `FrontMatter`, `FrontMatterError`,
    `parse_frontmatter` (AC01).
  - `spec.py`: `Section`, `AC`, `Spec`, `SpecLoadError`, `root_id`,
    `discover_specs`, `parse_spec`, `load_specs`, `select` (AC01 to AC05).
  - `validate.py`: `Issue`, `CheckContext`, `Check`, `register_check`,
    `validate`, `register`, `run`, and the built-in checks (AC01 to AC05).
  - `cli.py`: `COMMANDS = (validate.register,)` (AC05).
- **Flow:** `specone validate [ids] [--require-tests] [--json]` → `run` →
  `validate(project, ids, require_tests=...)` → `load_specs` → `select` →
  built-in checks on selected specs and load failures → registered checks
  with `CheckContext` → sort → `Result("specone.validate/1", {"issues",
  "counts"}, exit 1 if any error else 0, text)`.
- **Data:** shapes in `plugin/cli/ARCHITECTURE.md`. `counts.specs` is the
  number of selected specs plus selected load failures.
- **Interfaces:** as in `plugin/cli/ARCHITECTURE.md` (frontmatter.py,
  spec.py, validate.py). `--require-tests` is parsed here and passed in
  `CheckContext.require_tests`; only registered checks (trace) use it now.
- **Built-in checks (issue codes):**

| Code | Severity | Rule | File / line | AC |
|---|---|---|---|---|
| `read_error` | error | `spec.md` unreadable or not UTF-8 | spec file / null | AC05 |
| `frontmatter_missing` | error | line 1 is not `---` | spec file / 1 | AC01 |
| `frontmatter_syntax` | error | `FrontMatterError` (field checks then skipped) | spec file / error line | AC01 |
| `field_missing` | error | `id`, `title`, `status` or `owner` missing or empty | spec file / closing `---` line | AC01 |
| `id_format` | error | `id` not a string matching `SPEC_ID_RE` or root part not 2 to 40 chars | id line | AC01 |
| `folder_name` | error | folder != `id.lower()` | id line | AC01 |
| `status_invalid` | error | `status` not in `draft`, `active`, `deprecated` | status line | AC01 |
| `section_missing` | error | no `## Purpose`, `## Acceptance criteria` or `## Constraints and non-goals` (case-insensitive) | spec file / null | AC01 |
| `ac_heading` | error | `###` heading in Acceptance criteria not matching `AC_HEADING_RE` | heading line | AC02 |
| `ac_prefix` | error | AC ID prefix != spec root ID | heading line | AC02 |
| `ac_duplicate` | error | same AC ID twice, in one or several specs; one issue per ID, message lists every `file:line` | first location | AC02 |
| `gwt_missing` | error | AC body lacks Given, When or Then; message names the AC and the missing keywords | heading line | AC03 |
| `open_question` | error if `active`, warning if `draft`, none if `deprecated` | `- [ ]` line under `## Open questions` | that line | AC04 |
| `unknown_spec` | error | ID argument selects nothing; `spec_id` = the argument | null / null | AC05 |
| `no_specs` | warning | `specs_dir` missing or has no `*/spec.md` | `specs_dir` (relative) / null | AC05 |

  Given/When/Then matching (AC03): for each body line, strip whitespace,
  one list marker (`-`, `*`, `+`, `1.`), then `**`/`__` around the start;
  match `^(given|when|then|and|but)\b` ignoring case. `And`/`But` count as
  the previous keyword; before any keyword they count as nothing.
- **Errors and limits:** a parse problem in one spec never stops the run;
  every check is pure and works on already-read text. An exception inside a
  registered check is not caught (it is a bug; CLI-CORE turns it into exit
  1). Every issue has a non-empty `hint` telling what to change.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/frontmatter.py` | New: subset parser | CLI-VALIDATE-AC01 |
| `plugin/cli/src/specone/spec.py` | New: data classes, parse, discover, load, select | CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC04, CLI-VALIDATE-AC05 |
| `plugin/cli/src/specone/validate.py` | New: checks, hook, command | CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC04, CLI-VALIDATE-AC05 |
| `plugin/cli/src/specone/cli.py` | Add `validate.register` to `COMMANDS` | CLI-VALIDATE-AC05 |
| `plugin/cli/tests/test_validate.py` | New tests (front matter parser tests live here too) | CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC04, CLI-VALIDATE-AC05 |
| `docs/schemas/validate-1.schema.json` | Already written by the architect; keep in sync | CLI-VALIDATE-AC05 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `re` (lookbehind, `finditer`, `re.IGNORECASE`) | Python 3.11+ stdlib | Python docs |
| `pathlib.Path.read_text(encoding="utf-8")` raising `UnicodeDecodeError` | Python 3.11+ stdlib | Python docs |
| `dataclasses`, `typing.Literal` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: Front matter and spec parsing

- [x] 1.1 Write failing tests for `parse_frontmatter`: scalars, quoted values, `[a, b]`, `[]`, `key:` + `- item`, comments; errors with line numbers for a nested mapping, an indented key, a stray `- item`, a duplicate key, no closing `---` (covers: CLI-VALIDATE-AC01)
- [x] 1.2 Implement `frontmatter.py` (covers: CLI-VALIDATE-AC01)
- [x] 1.3 Write failing tests for `parse_spec`: sections with lines, AC headings with and without IDs, AC bodies, headings in code fences ignored (covers: CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03)
- [x] 1.4 Implement `spec.py` including `load_specs` and `select` (covers: CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC05)

### Phase 2: Checks

- [x] 2.1 Write failing tests, one per bad case of AC01, each asserting code, file, line and exit 1, plus one spec with several problems giving one error each (covers: CLI-VALIDATE-AC01)
- [x] 2.2 Write failing tests for missing AC IDs, wrong prefix, duplicates in one spec and across two specs (one issue listing all locations) (covers: CLI-VALIDATE-AC02)
- [x] 2.3 Write failing tests for Given/When/Then: missing Then; `**Given**` with list marker; lower case; `And` continuing (covers: CLI-VALIDATE-AC03)
- [x] 2.4 Write failing tests for open questions: `draft` → warning and exit 0; `active` → error and exit 1 (covers: CLI-VALIDATE-AC04)
- [x] 2.5 Implement `Issue`, `CheckContext`, `register_check`, the built-in checks and `validate()` (covers: CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC04)

### Phase 3: Command and report

- [x] 3.1 Write failing test with specs A (one error, one warning), B (valid), C (not UTF-8) and argument `NOPE`: issues as listed in the AC, `counts`, exit 1, output satisfies `validate-1.schema.json`; warnings only → exit 0; empty `specs_dir` → `no_specs`, exit 0 (covers: CLI-VALIDATE-AC05, CLI-CORE-AC03)
- [x] 3.2 Write failing test that a check registered with `register_check` adds its issues and that validate works with no registered checks (covers: CLI-VALIDATE-AC05)
- [x] 3.3 Implement `register`, `run`, the text report, and add `validate.register` to `cli.COMMANDS`; add a real-command test for CLI-PROJECT-AC02 (`specone validate` with no config exits 2) (covers: CLI-VALIDATE-AC05)
- [x] 3.4 Run `make check`; then run `plugin/cli/bin/specone validate --root <tmp copy with a config>` over a copy of this repo's `specs/` and compare with `tools/check_specs_interim.py` (report differences to the lead; do not delete the interim tool, that is the lead's call) (covers: CLI-VALIDATE-AC01, CLI-VALIDATE-AC02, CLI-VALIDATE-AC03, CLI-VALIDATE-AC04, CLI-VALIDATE-AC05)

## Risks

- The repo has no `.specone/config.toml` yet (that comes with `specone init`,
  Step 1.3), so `specone validate` cannot run on this repo without `--root`
  to a folder with a config. Open question for the lead: add a minimal
  `.specone/config.toml` now, or wait for Step 1.3.
- The registered-check list is module state. Tests that register checks
  must remove them afterwards (`addCleanup`) so tests stay independent;
  `register_check` must not add the same function twice.
- The spec ID length rule (2 to 40 characters) is applied to the root ID,
  without the `.<n>` suffix.
- Header text matching is case-insensitive and ignores trailing spaces;
  other heading spellings (for example "Acceptance Criteria:") fail as
  `section_missing`, which is intended.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_frontmatter_subset_parses` | unit |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_frontmatter_errors_have_line_numbers` | unit |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_missing_frontmatter` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_missing_required_fields` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_nested_mapping_rejected` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_bad_id_format` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_folder_not_lowercase_id` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_bad_status` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_missing_sections` | integration |
| CLI-VALIDATE-AC01 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC01_one_error_per_problem` | integration |
| CLI-VALIDATE-AC02 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC02_heading_without_ac_id` | integration |
| CLI-VALIDATE-AC02 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC02_wrong_prefix` | integration |
| CLI-VALIDATE-AC02 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC02_duplicate_ids_in_one_spec` | integration |
| CLI-VALIDATE-AC02 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC02_duplicate_ids_across_specs` | integration |
| CLI-VALIDATE-AC03 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC03_missing_keywords_named` | integration |
| CLI-VALIDATE-AC03 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC03_case_markers_bold_and_continuations` | unit |
| CLI-VALIDATE-AC04 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC04_open_question_warning_in_draft` | integration |
| CLI-VALIDATE-AC04 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC04_open_question_error_in_active` | integration |
| CLI-VALIDATE-AC05 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC05_report_for_a_b_c_nope` | integration |
| CLI-VALIDATE-AC05 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC05_output_matches_schema` (also covers CLI-CORE-AC03) | integration |
| CLI-VALIDATE-AC05 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC05_warnings_only_exit_0` | integration |
| CLI-VALIDATE-AC05 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC05_no_specs_warning` | integration |
| CLI-VALIDATE-AC05 | `tests/test_validate.py` | `test_CLI_VALIDATE_AC05_registered_check_adds_issues` | unit |

Edge and failure cases covered beyond the ACs' main path:

- An empty `spec.md`, a `spec.md` with only `---`, and a heading-only spec do
  not crash.
- `### ` headings inside fenced code blocks are not ACs.
- An ID argument in lower case or the folder name selects the spec.
- Text output (no `--json`) lists `file:line: severity code: message`.
