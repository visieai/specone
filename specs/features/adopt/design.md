# Design: Adopt specs from Spec Kit and Superpowers plans (ADOPT)

Scope: the `specone adopt` command (ADOPT-AC01 to AC05), its JSON schema
`specone.adopt/1`, the mapping file `.specone/adopted.json` and the generated
specone specs. The owner accepted the spec's four answered questions (ID
rule, generated specs, JSON mapping, one AC per Superpowers task) on
2026-12-01. This design also builds step-1-4 follow-up item 24 (P14-24,
"Accepted 2026-12-01, text changed"; code to build with ADOPT): `specone
init` warns `speckit_found` naming `specone adopt` when `.specify/` exists
(CLI-INIT Constraints). Nothing here changes approved AC text (D0034).

Sources read on 2026-12-01 (the spec's Constraints name them; a changed
upstream format is a new spec change, not a guess):

- Spec Kit `templates/spec-template.md` (github/spec-kit): H1
  `# Feature Specification: [FEATURE NAME]`; `### User Story N - [Brief
  Title] (Priority: Pn)`; a `**Acceptance Scenarios**:` line followed by
  `1. **Given** [initial state], **When** [action], **Then** [expected
  outcome]`; `### Edge Cases`; `## Requirements` with `**FR-001**` lines;
  `## Success Criteria` with `**SC-001**` lines; stories separated by
  `---`.
- Superpowers `skills/writing-plans/SKILL.md` (obra/superpowers 7.0.2,
  plugin.json on main still 7.0.2): plans in
  `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md`; header
  `# [Feature Name] Implementation Plan`, `**Goal:**`, `**Architecture:**`,
  `**Tech Stack:**`, `**Spec:**`; `### Task N: [Component Name]`, then
  `**Files:**` with `- Create:`, `- Modify: path:123-145`, `- Test:`
  lines, `**Interfaces:**`, and checkbox steps `- [x] **Step N: ...**`
  with `Run:` and `Expected:` lines and fenced code blocks.
- `docs/research/alongside.md` (the adapter idea: stable AC IDs in a
  mapping file, never rewriting the host's files) and
  `docs/research/plugin-formats.md` section 5d (where Spec Kit and
  Superpowers install their own files).

## Host plan

None. This is a CLI spec built by the lite flow; no host plan exists.

## Approach

`adopt.py` is a new command module (picked up by command discovery, no
shared file edited). It works in four pure stages and one write stage, so
everything but the last stage is testable without touching disk.

1. **Find sources** (AC01, AC02, AC05).
   - No path: Spec Kit sources are `specs/<name>/spec.md` where `<name>`
     starts with a sequence number (`^\d{3,}-`) or a timestamp
     (`^\d{8}-\d{6}-`); Superpowers sources are
     `docs/superpowers/plans/*.md` (one level, sorted). The folder that is
     or contains `specs_dir` is never a source.
   - Paths: each argument is joined to the current folder and resolved
     (`Path.resolve(strict=True)`); a path that does not exist, or whose
     resolved form is not under `project.root` (this catches symlinks
     that leave the root), raises `SpeconeError("path outside the project
     root: <arg>")` or `SpeconeError("no such file: <arg>")` (exit 1,
     `specone.error/1`) before anything is read. A folder means its
     `spec.md`. A path inside `.specify/` is refused ("Spec Kit's own
     templates are not features"). A missing path that the mapping lists
     as a source is not an error: that source is marked `gone` (step 3).
   - Every read goes through `secrets.read_text_bounded` (no symlink,
     FIFO or secret name; 1 MB). In discovery, an unreadable or symlinked
     file is a `source_unreadable` warning and is skipped.
   - Refusals before anything else: `specs_dir` equal to `specs` (or to
     any folder above a Spec Kit feature folder), or inside `.specify/` or
     `docs/superpowers/`, exits 1 with "specs_dir `<dir>` mixes generated
     specs with <tool> files; set specs_dir to `specs/features`".
2. **Parse** (AC01, AC02). Line based, stdlib only. Both parsers skip
   fenced blocks (a line starting with three or more backticks or tildes
   opens a fence that closes with the same character and at least the
   same length) and HTML comments (`<!-- ... -->`, the template's guidance
   blocks).
   - Format check: Spec Kit when the first H1 starts with `Feature
     Specification` or a `### User Story` heading exists; Superpowers when
     the first H1 ends with `Implementation Plan` or a `**Goal:**` line
     exists. Neither: for a path argument exit 1 with "<file>: no
     recognised format; supported: Spec Kit feature spec
     (specs/<name>/spec.md), Superpowers plan
     (docs/superpowers/plans/YYYY-MM-DD-<name>.md)"; in discovery a
     `source_unrecognised` warning.
   - Spec Kit: inside each `### User Story N - <title> (Priority: Pn)`
     section, after the `**Acceptance Scenarios**` line, every numbered
     item (`^\s*\d+\.\s+`) is one scenario; indented continuation lines
     join it. The section ends at the next `###`/`##` heading or `---`.
     `### Edge Cases`, `## Requirements` (`FR-`) and `## Success Criteria`
     (`SC-`) give no item. The scenario text is split on the bold markers
     `**Given**`, `**When**`, `**Then**` (and `**And**` / `**But**`, which
     join the clause before them); a scenario that lacks one of the three
     still becomes an item and adds the warning `scenario_incomplete`. A
     numbered item with no `**Given**` at all is the warning
     `scenario_not_gwt` and no item. A spec with no scenario at all is the
     warning `spec_without_scenarios` and no adopted spec.
   - Superpowers: `**Goal:**` and `**Spec:**` values (the Spec value may
     wrap onto the next lines up to a blank line). Each `### Task N:
     <name>` heading is one item (AC02 "per task"); its section ends at
     the next `###`/`##` heading. Recorded as written: the `**Files:**`
     bullet lines, and the test steps, meaning each checkbox step whose
     title matches `(?i)\btests?\b` together with its `Run:` and
     `Expected:` lines (code blocks are not copied). A plan with no
     `### Task` heading is the warning `plan_without_tasks` and no adopted
     spec.
   - Title: Spec Kit H1 after `Feature Specification:`; plan H1 without
     `Implementation Plan`; fallback the folder or file name. Square
     brackets, quotes and line breaks are removed so the front matter
     subset (D0008) never reads a title as a list.
3. **Assign IDs** (AC01, AC02, AC03). Code only, same input same IDs.
   - Spec ID rule (decided 2026-12-01): `SK` + folder name; `SP-` + plan
     name without the `YYYY-MM-DD-` date. Detail rules, all documented in
     `docs/cli-json.md`: the name is NFKD-folded to ASCII, upper-cased,
     every run of other characters becomes one `-`; leading digit-only
     segments are joined to the prefix with no `-` (`003-user-auth` to
     `SK003-USER-AUTH`, `20260319-143022-export` to
     `SK20260319143022-EXPORT`, `2026-12-01-2fa.md` to `SP2FA`); any
     later segment that starts with a digit is joined to the segment
     before it (`oauth-2-login` to `OAUTH2-LOGIN`); an empty name gives
     the bare prefix (`SP-PLAN` for a plan). The root part is cut at a
     segment boundary to 38 characters, leaving room for a suffix. A clash
     with any spec ID in `specs_dir` or any ID in the mapping (gone ones
     included) adds `-B`, `-C`, ... `-Z`, then `-BB` (`SP-LOGIN-B`).
   - AC IDs: `<spec ID>-AC01`, `-AC02`, ... in file order on first adopt.
   - Re-run matching, per adopted spec, in this order (each step only
     pairs items that are still unpaired, in file order):
     1. same fingerprint (sha256 of the item text with whitespace
        collapsed and `*` removed): `unchanged`;
     2. same anchor (Spec Kit: story title + the Given clause; Superpowers:
        the task name): `changed`;
     3. same position (Spec Kit: story number + scenario number;
        Superpowers: task number): `changed`;
     4. old items left are `gone` (kept in the mapping, number never
        reused); new items left get `next_ac`, the number after the
        highest ever used in that spec (gone and hand-edited ones
        included), and are `added`.
   - A source file that no longer exists (full run, or a path the mapping
     lists) marks the adopted spec and all its items `gone`.
   - Hand edits to the mapping are kept (AC03): IDs are read from the
     mapping, never recomputed. A spec ID that is not a valid spec ID, an
     AC ID that does not match `<spec ID>-AC\d{2,3}`, or a duplicate ID
     exits 1 with `mapping_invalid` naming the entry, nothing written. A
     mapping that is not valid JSON or has another `schema_version` exits
     1 the same way; adopt never overwrites a mapping it cannot read.
4. **Render** (AC03, AC04). The mapping and each generated spec are built
   as text in memory. Both are deterministic: no run timestamp, JSON with
   `sort_keys`, `indent=2`, `ensure_ascii=False`, a trailing newline;
   specs and items sorted by ID. The only date is `adopted_on`, set when
   an item first appears and never changed, so a second run with no
   source change gives the same bytes (AC03).
5. **Write** (AC03, AC04, AC05), skipped entirely by `--dry-run`. Inside
   `state.locked(<root>/.specone/adopted.json)` (the HOST-SUPERPOWERS hook
   may run while a user runs adopt; `*.lock` is already ignored by
   `.specone/.gitignore`):
   - Every target is checked before the first write; any refusal means no
     write at all. A target must resolve inside `specs_dir`, which must
     resolve inside the root. A generated spec is owned when the mapping
     lists it and its bytes still hash to the recorded `generated_sha256`;
     a missing file is recreated. A file at the target that the mapping
     does not list (a hand-written spec in that folder) exits 1 "not
     written by specone adopt: <path>". A listed file whose hash differs
     (edited by hand) exits 1 "generated spec was edited by hand: <path>;
     move the change to <source> and delete the file, then run specone
     adopt again".
   - Writes use `state.write_text_atomic` and `write_json_atomic`; a file
     whose new bytes equal its old bytes is not touched (`unchanged`). A
     spec ID edited by hand in the mapping moves the generated spec: the
     old owned file is removed (`removed`), the only delete adopt makes,
     and only of a file it owns.
   - Paths written are exactly `.specone/adopted.json` and
     `<specs_dir>/<id lower>/spec.md` (AC05). No path under
     `specs/<name>/`, `.specify/` or `docs/superpowers/` is ever opened
     for writing; a final guard asserts it.

Generated spec (AC04). It passes `specone validate` as written (required
fields, sections, folder name = ID lower-cased, AC prefix, Given/When/Then
on separate lines, no placeholder text, no open question box):

```markdown
---
id: SK003-USER-AUTH
title: User Auth
status: active
owner: spec-kit
generated: specone adopt
source: specs/003-user-auth/spec.md
---

# User Auth

## Purpose

Generated by `specone adopt` from Spec Kit feature `specs/003-user-auth/spec.md`.
Do not edit: change the source and run `specone adopt` again. Tests prove
these ACs by naming their IDs.

## Acceptance criteria

### SK003-USER-AUTH-AC01: Sign in with email (story 1, scenario 1)

- **Given** a registered user
- **When** they enter the right password
- **Then** they see the dashboard
- Source: `specs/003-user-auth/spec.md` line 30, User Story 1 (Priority: P1), scenario 1.

## Constraints and non-goals

- Owned by Spec Kit; approval and changes happen there (ADOPT non-goals).

## Retired ACs

- SK003-USER-AUTH-AC03 (gone since 2026-12-02): <old text>.

## History

- 2026-12-01: Generated by specone adopt.
```

A Superpowers AC reads `- **Given** the plan goal: <Goal>`, `- **When**
Task N "<name>" is implemented (files: <Files lines>)`, `- **Then** its
test steps pass as written:` followed by one sub-bullet per recorded step
line; a task with no test step says `- **Then** its deliverable works as
the plan describes` and adds the warning `task_without_test_step`. The
plan's front matter also gets `source_spec: <Spec path>` when the plan has
one, `code:` from its Create/Modify paths (line ranges cut) and `tests:`
from its Test paths, only for paths made of `[A-Za-z0-9_./-]` (others stay
in the AC text), so `specone trace` scans a plan's test files even outside
the default test globs. Gone ACs are never AC headings (a gone task needs
no test); they are listed under `## Retired ACs`. A spec whose source is
gone keeps its file with `status: deprecated`, no AC heading and every AC
under Retired ACs. See owner questions 2 to 4.

Rejected: teaching validate and trace to read the mapping (changes approved
CLI-VALIDATE and CLI-TRACE ACs; decided 2026-12-01); a Markdown library
(D0003); matching items only by position (an inserted scenario would shift
every later ID); deleting generated specs of gone sources (a delete is
riskier than a deprecated file, and the IDs stay visible); per-run
timestamps in any written file (breaks byte-identical re-runs).

## Architecture

`adopt.py` sits next to `map.py` in the module map: it imports `command`,
`project`, `secrets`, `spec` (`SPEC_ID_RE`, `SPEC_ID_MAX_LEN`,
`load_specs`, `relative`) and `state` (`locked`, `write_text_atomic`,
`write_json_atomic`). Nothing imports `adopt.py`. `init.py` does not import
it either: the `speckit_found` warning only checks that `.specify/` is a
folder.

## Interfaces

```python
Tool = Literal["spec-kit", "superpowers"]
ItemStatus = Literal["added", "unchanged", "changed", "gone"]

@dataclass(frozen=True)
class SourceItem:            # one scenario or task, as parsed
    number: int              # Spec Kit: running scenario index; Superpowers: task N
    anchor: str              # story title + Given clause / task name
    position: tuple[int, int]  # (story, scenario) / (task N, 0)
    title: str
    text: str                # as written (scenario line, or task block parts)
    clauses: dict[str, str]  # given/when/then (Spec Kit) or goal/files/steps (Superpowers)
    line: int                # 1-based line in the source

@dataclass(frozen=True)
class Source:
    tool: Tool; rel_path: str; name: str; title: str
    source_spec: str | None; items: list[SourceItem]

@dataclass(frozen=True)
class Warning_:  code: str; file: str | None; line: int | None; message: str

def find_sources(project: Project, paths: Sequence[str], cwd: Path,
                 mapping: Mapping_) -> tuple[list[Path], list[str], list[Warning_]]
    # (files to read, mapped sources now missing, warnings); SpeconeError on
    # outside-root, missing or .specify/ paths
def detect_format(text: str) -> Tool | None
def parse_speckit(text: str, rel_path: str) -> tuple[Source | None, list[Warning_]]
def parse_superpowers(text: str, rel_path: str) -> tuple[Source | None, list[Warning_]]
def spec_id_for(tool: Tool, name: str, taken: set[str]) -> str
def match_items(old: list[dict[str, Any]], new: list[SourceItem], next_ac: int, spec_id: str
                ) -> tuple[list[dict[str, Any]], int]   # mapping items with status, new next_ac
def load_mapping(path: Path) -> Mapping_                # SpeconeError(mapping_invalid)
def render_mapping(mapping: Mapping_) -> str
def render_spec(entry: dict[str, Any]) -> str
def plan_adopt(project: Project, paths: Sequence[str], cwd: Path, today: str) -> AdoptPlan
def apply_plan(project: Project, plan: AdoptPlan) -> list[dict[str, str]]  # files with action
def register(subparsers: Subparsers) -> None  # "adopt [paths...] [--dry-run]"
def run(args: argparse.Namespace, project: Project) -> Result
```

Mapping file `.specone/adopted.json` (committed; tests cite its IDs):

```json
{
  "schema_version": 1,
  "specs": [
    {
      "id": "SP-LOGIN", "tool": "superpowers", "status": "active",
      "source": "docs/superpowers/plans/2026-12-01-login.md",
      "source_spec": "docs/superpowers/specs/2026-12-01-login-design.md",
      "generated": "specs/features/sp-login/spec.md",
      "generated_sha256": "<hex>", "next_ac": 5,
      "items": [
        {"id": "SP-LOGIN-AC01", "status": "active", "adopted_on": "2026-12-01",
         "gone_on": null, "line": 40, "title": "Session store",
         "anchor": "Session store", "position": [1, 0], "fingerprint": "<hex>",
         "task": 1, "files": ["- Create: `src/session.py`"],
         "test_steps": ["Step 1: Write the failing test", "Run: `pytest tests/test_session.py -v`"]}
      ]
    }
  ]
}
```

Spec Kit items carry `story`, `story_title`, `priority`, `scenario` and
`text` instead of `task`, `files` and `test_steps` (AC01 "recording its
user story, scenario number and text").

Output `specone.adopt/1` (`docs/schemas/adopt-1.schema.json`, same keyword
subset as the other schemas):

```text
{schema, ok, dry_run,
 specs: [{id, tool, title, source, source_spec|null, generated, status: active|gone,
          acs: [{id, title, status: added|unchanged|changed|gone, line|null}]}],
 files: [{path, action: created|updated|unchanged|removed}],   # dry-run: would-be actions
 warnings: [{code, file|null, line|null, message}],
 counts: {specs, acs, added, changed, gone}}
```

Warning codes: `scenario_incomplete`, `scenario_not_gwt`,
`spec_without_scenarios`, `plan_without_tasks`, `task_without_test_step`,
`source_unrecognised`, `source_unreadable`. Exit codes: 0 done (warnings
allowed), 1 refused (`specone.error/1`: outside root, no such file,
`.specify/` path, unrecognised format for a path argument, `specs_dir`
clash, `mapping_invalid`, not owned, edited by hand), 2 usage. The text
output lists one line per adopted spec (`SK003-USER-AUTH  3 ACs: 1 added,
1 changed, 1 gone  <source>`), then the files, then the warnings; with
`--dry-run` it starts with "Dry run: nothing written."

HOST-SPECKIT and HOST-SUPERPOWERS read `specs[].id`, `specs[].acs[].id`,
`title` and `status`; these fields are the stable contract for them.
Turning the payload into `hookSpecificOutput.additionalContext` belongs to
HOST-SUPERPOWERS, not to adopt.

`speckit_found` (P14-24): `specone init` adds `{"code": "speckit_found",
"app": null, "message": "Spec Kit found (.specify/): run specone adopt so
specone can prove its acceptance scenarios"}` when `<root>/.specify` is a
folder (lstat, never followed); `init-1.schema.json` adds the code to the
`warnings[].code` enum.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/adopt.py` | New: sources, parsers, ID rule, matching, render, plan, apply, command | ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05 |
| `docs/schemas/adopt-1.schema.json` | New: `specone.adopt/1` | ADOPT-AC01 |
| `plugin/cli/tests/test_adopt.py` | New: unit and CLI tests (below) | ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05 |
| `plugin/cli/tests/adopt_support.py` | New: fixture builders (Spec Kit spec, plan) with AC IDs built from parts | ADOPT-AC01, ADOPT-AC02 |
| `plugin/cli/src/specone/init.py` | `speckit_found` warning (P14-24) | CLI-INIT-AC01 |
| `plugin/cli/tests/test_init.py` | `speckit_found` test | CLI-INIT-AC01 |
| `docs/schemas/init-1.schema.json` | `speckit_found` in the warning code enum | CLI-INIT-AC01 |
| `evals/adopt/01-04*.toml` | New no-agent scenarios (`say = []`) | ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05 |
| `evals/seeds/speckit-user-auth/`, `evals/seeds/superpowers-login-plan/` | New seeds (no test file with an AC ID; see Risks) | ADOPT-AC01, ADOPT-AC02 |
| `evals/README.md` | Seed table rows | ADOPT-AC01, ADOPT-AC02 |
| `docs/cli-json.md` | `specone.adopt/1`, mapping file, ID rule details, warning codes | ADOPT-AC01, ADOPT-AC03 |
| `plugin/cli/ARCHITECTURE.md` | Module map row and a short adopt section | ADOPT-AC04 |
| `README.md`, `docs/USE_CASES.md`, `CHANGELOG.md` | `specone adopt` built; drop "Not built yet: specone adopt"; `speckit_found` | ADOPT-AC01 |

`.specone/.gitignore` needs no change (`*.lock` only); a test proves the
mapping is not ignored. Skill text that mentions `specone adopt` (SKILL-HELP
"joins when it ships") is checked in Task 5.3, not edited here unless the
skill lists commands by hand.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `re`, `json`, `hashlib`, `unicodedata`, `dataclasses`, `pathlib`, `argparse` | Python 3.11+ stdlib | Python docs |
| Spec Kit spec template | github/spec-kit main, read 2026-12-01 (spec cites 1.4.x) | `templates/spec-template.md` |
| Superpowers plan format | obra/superpowers 7.0.2 (plugin.json on main) | `skills/writing-plans/SKILL.md` |
| `state.locked`, `write_text_atomic`, `write_json_atomic`, `secrets.read_text_bounded` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None (stdlib only, D0003).

## Tasks

### Phase 1: Parsers and IDs

- [x] 1.1 Write failing tests: Spec Kit parsing of sequential and timestamp folders, numbered Given/When/Then scenarios per story in file order, continuation lines, fenced and commented text ignored, Edge Cases / FR- / SC- lines give no item, `scenario_incomplete`, `scenario_not_gwt`, `spec_without_scenarios` (covers: ADOPT-AC01)
- [x] 1.2 Write failing tests: Superpowers parsing of `**Goal:**`, wrapped `**Spec:**`, `### Task N:` items in task order, Files lines and test steps as written, a `### Task` inside a code fence ignored, `plan_without_tasks`, `task_without_test_step` (covers: ADOPT-AC02)
- [x] 1.3 Write failing tests for `spec_id_for`: `SK003-USER-AUTH`, the timestamp rule, `SP-LOGIN`, inner digit segments, non-ASCII, empty names, 40-character cut, clash suffix `-B` against hand-written specs and mapped IDs; every result matches `SPEC_ID_RE` (covers: ADOPT-AC01, ADOPT-AC02)
- [x] 1.4 Implement `detect_format`, `parse_speckit`, `parse_superpowers`, `spec_id_for` (covers: ADOPT-AC01, ADOPT-AC02)

### Phase 2: Mapping and re-runs

- [x] 2.1 Write failing tests for `match_items`: unchanged by fingerprint; changed by anchor and by position; removed item `gone` and its number never reused; added item gets `next_ac`; the combined AC03 case (edit, remove, add, delete source) in one run (covers: ADOPT-AC03)
- [x] 2.2 Write failing tests for `load_mapping`/`render_mapping`: hand-edited spec and AC IDs kept; invalid IDs, duplicates, bad JSON and another `schema_version` exit 1 `mapping_invalid` with nothing written; same input renders the same bytes (covers: ADOPT-AC03)
- [x] 2.3 Implement matching, mapping load and render (covers: ADOPT-AC03)

### Phase 3: Generated specs, command and schema

- [x] 3.1 Write failing tests: `render_spec` output passes `specone validate` with 0 errors for both tools, folder = ID lower-cased, Given/When/Then on separate lines, gone ACs only under Retired ACs, a gone source gives `status: deprecated`, plan `code`/`tests` from safe paths only (covers: ADOPT-AC04)
- [x] 3.2 Write failing CLI tests: `specone adopt --json` with no path, with a feature folder, with a `spec.md` and with a plan path; payload checked against `adopt-1.schema.json`; `.specone/adopted.json` written and not ignored by `.specone/.gitignore` (covers: ADOPT-AC01, ADOPT-AC02)
- [x] 3.3 Write failing CLI tests: validate `--require-tests <ID>` and `trace <ID>` on an adopted spec report tested ACs with file and line, untested ACs as errors and an unknown adopted AC as an error (test files written by the test with IDs built from parts) (covers: ADOPT-AC04)
- [x] 3.4 Write failing CLI tests: ownership (hand-written spec in the target folder refused, hand-edited generated spec refused, missing generated spec recreated, renamed spec ID removes only the old owned file), all-or-nothing on refusal, second run byte for byte the same for the mapping and every generated spec (covers: ADOPT-AC03, ADOPT-AC04)
- [x] 3.5 Write failing CLI tests: no file under `specs/<name>/`, `.specify/` or `docs/superpowers/` written, created or deleted (bytes, mode and mtime snapshot) with and without `--dry-run`; `--dry-run` leaves the whole tree unchanged and lists would-be actions; outside-root path and a symlink leaving the root exit 1 with `specone.error/1` naming it; a file with no recognised format exits 1 naming it and both formats; `.specify/` path refused; `specs_dir = "specs"` refused (covers: ADOPT-AC05)
- [x] 3.6 Implement `find_sources`, `plan_adopt`, `apply_plan` (lock, checks before writes, atomic writes), `register`/`run`, text output and `docs/schemas/adopt-1.schema.json`; run `make check` (covers: ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05)

### Phase 4: `speckit_found` (P14-24)

- [x] 4.1 Write a failing test: `specone init --json` in a project with a `.specify/` folder warns `speckit_found` naming `specone adopt` and still exits 0; a `.specify` file or symlink to a folder outside gives no warning; payload matches `init-1.schema.json` (covers: CLI-INIT-AC01)
- [x] 4.2 Implement the warning and the schema enum; mark P14-24 "Accepted 2026-12-01, built" in `docs/proposals/2026-12-01-step-1-4-review-followups.md` (covers: CLI-INIT-AC01)

### Phase 5: Evals and docs

- [x] 5.1 Add seeds `speckit-user-auth` (`.specify/memory/constitution.md`, `specs/003-user-auth/spec.md` with two stories and three scenarios plus Edge Cases, FR- and SC- lines, `specs/20260319-143022-export/spec.md`) and `superpowers-login-plan` (a four-task plan with `**Spec:**`, and an empty plan) (covers: ADOPT-AC01, ADOPT-AC02)
- [x] 5.2 Add `evals/adopt/01` to `04` (below) and run them with `python3 evals/agent/runner.py evals/adopt` (no agent needed) (covers: ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05)
- [x] 5.3 Update `docs/cli-json.md`, ARCHITECTURE, README, USE_CASES, CHANGELOG; check whether `/specone:help` lists `specone adopt` from the CLI or by hand and report it (covers: ADOPT-AC01, ADOPT-AC04)
- [x] 5.4 `make check` (branch coverage >= 90%), `specone validate ADOPT --require-tests` and `specone validate CLI-INIT --require-tests` with 0 errors, mass matrix 0 failures; read-only dry run on a scratch copy of a public Spec Kit sample if one is at hand (covers: ADOPT-AC01, ADOPT-AC02, ADOPT-AC03, ADOPT-AC04, ADOPT-AC05)

## Test plan (QA)

Deterministic tests (`make check`). Every test name cites its AC. Example
adopted AC IDs (`SK003-USER-AUTH-AC01`) never appear literally in a test
file: `adopt_support.ac_id(prefix, n)` builds them, otherwise specone's own
`specone trace` reports them as `unknown_ac`.

| AC | Test file | Test name | Kind |
|---|---|---|---|
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_scenarios_in_file_order_per_story` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_edge_cases_fr_sc_give_no_ac` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_fences_comments_continuations` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_incomplete_and_non_gwt_scenarios_warn` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_id_rule_sequential_and_timestamp` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_id_rule_edge_names_match_spec_id_re` | unit |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_cli_no_path_folder_and_file_schema` | integration |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_mapping_records_story_scenario_text` | integration |
| ADOPT-AC01 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC01_mapping_not_gitignored` | integration (temp git repo; skipped without git) |
| ADOPT-AC02 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC02_tasks_in_order_with_files_and_test_steps` | unit |
| ADOPT-AC02 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC02_spec_path_recorded_as_source_spec` | unit |
| ADOPT-AC02 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC02_task_heading_in_code_fence_ignored` | unit |
| ADOPT-AC02 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC02_plan_without_tasks_warns_no_ac` | integration |
| ADOPT-AC02 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC02_id_rule_and_clash_suffix` | unit |
| ADOPT-AC03 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC03_edit_remove_add_delete_in_one_run` | integration |
| ADOPT-AC03 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC03_gone_number_never_reused` | unit |
| ADOPT-AC03 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC03_hand_edited_ids_kept` | integration |
| ADOPT-AC03 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC03_invalid_mapping_refused_nothing_written` | integration |
| ADOPT-AC03 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC03_second_run_byte_identical` | integration |
| ADOPT-AC04 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC04_generated_spec_passes_validate` | integration |
| ADOPT-AC04 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC04_require_tests_and_trace_report_adopted_acs` | integration |
| ADOPT-AC04 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC04_unknown_adopted_ac_is_error` | integration |
| ADOPT-AC04 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC04_only_owned_generated_specs_rewritten` | integration |
| ADOPT-AC04 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC04_gone_source_deprecated_retired_acs` | integration |
| ADOPT-AC05 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC05_source_files_untouched_with_and_without_dry_run` | integration |
| ADOPT-AC05 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC05_dry_run_writes_nothing_lists_changes` | integration |
| ADOPT-AC05 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC05_outside_root_and_escaping_symlink_exit_1` | integration |
| ADOPT-AC05 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC05_unrecognised_format_names_file_and_formats` | integration |
| ADOPT-AC05 | `plugin/cli/tests/test_adopt.py` | `test_ADOPT_AC05_specify_path_and_specs_dir_clash_refused` | integration |
| CLI-INIT-AC01 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC01_speckit_found_names_specone_adopt` | integration |

Scenario evals (`evals/adopt/`, `say = []`, so no agent runs; `[setup]
init = true` on fixture `python-flask`; `runs = 1`, `pass_rate = 1.0`,
since nothing in them is random):

| AC | Scenario | What it proves |
|---|---|---|
| ADOPT-AC01, ADOPT-AC05 | `01-speckit-first-run` | seed `speckit-user-auth`; `command` check `{cli} adopt --json` gives `SK003-USER-AUTH` with 3 ACs and the timestamp spec; generated specs exist; `unchanged` on `specs/0*/**`, `specs/2*/**`, `.specify/**` |
| ADOPT-AC02 | `02-superpowers-plan` | seed `superpowers-login-plan`; `SP-LOGIN` with 4 ACs and `source_spec`; the empty plan is a `plan_without_tasks` warning; `docs/superpowers/**` unchanged |
| ADOPT-AC03 | `03-rerun-stable` | setup: adopt, then edit / remove / add / delete with shell commands, adopt again; checks: statuses, then a third adopt and `unchanged` on `.specone/adopted.json` and `specs/features/**` |
| ADOPT-AC04 | `04-validate-and-trace` | setup writes a test file naming two of three IDs (built in the shell command, never stored in the seed); `{cli} validate --require-tests <ID> --json` exits 1 naming the untested AC; `{cli} trace <ID> --json` lists file and line for the two |

## Risks

- **Upstream format drift.** Both formats are Markdown conventions, not
  schemas. A changed template (new heading words) makes adopt find no
  item. Mitigation: warnings (`spec_without_scenarios`,
  `plan_without_tasks`) instead of silent zero, and the format check names
  what it looks for. A real change is a spec change (Constraints).
- **Matching is a heuristic.** Editing a task's name and moving it in the
  same change can pair it with the wrong old item (reported `changed`, ID
  kept by position). The order (fingerprint, anchor, position) is
  documented, and the owner can fix any ID by hand in the mapping (AC03).
- **Generated specs in the specone flow.** A generated spec has no state
  file, so `specone next` and `specone status` treat it like any specone draft
  and may suggest `/specone:spec SK003-USER-AUTH` (owner question 1).
- **CI with `--from-state implementing`.** Generated specs have no state,
  so that README CI line (P14-17) keeps their untested ACs as warnings.
  Hosts check one ID with plain `--require-tests` (HOST-SPECKIT-AC02,
  HOST-SUPERPOWERS-AC03), which is the AC04 path.
- **Fixture IDs in specone's own repo.** Test files and seeds that hold
  adopted AC IDs would be scanned by specone's own trace (`unknown_ac`).
  Tests build IDs from parts; eval test files are written by setup
  commands.
- **The existing seed `export-csv-host-plan`** has Spec Kit `plan.md` and
  `tasks.md` but no `spec.md`, so adopt ignores it; scenarios that use it
  are unaffected.
- **Hook frequency.** HOST-SUPERPOWERS runs `specone adopt <plan>` after
  each plan write; with a path, adopt reads only that source, the mapping
  and `specs_dir`, and the lock serialises concurrent runs.
- **Large or odd sources.** Files over 1 MB or not UTF-8 are skipped with
  `source_unreadable` in discovery and exit 1 for a path argument.

## Open questions for the owner

All four decided 2026-12-01: the owner accepted every recommendation
("accept recommendations and continue with workflow"). Question 1 became
`docs/proposals/2026-12-01-step-1-6-followups.md` item 21 (adopt writes no
state file); questions 2 to 4 are built as recommended.

1. Generated specs appear in `specone next` and `specone status` like specone
   drafts (no state file). Recommended: a proposal for CLI-CONTEXT and
   CLI-WORKFLOW so specs with `generated: specone adopt` are listed as
   `adopted` with no next step of their own (their host owns the flow);
   until then adopt writes no state file and the Risks note stands.
2. Front matter `owner` of a generated spec (required field; neither tool
   records an owner). Recommended: the tool name (`spec-kit`,
   `superpowers`), the same on every machine, so re-runs stay byte for
   byte equal; not `git config user.name`.
3. Gone ACs (AC03): never AC headings, listed under `## Retired ACs`; a
   test that still names one is reported `unknown_ac`. Recommended: yes
   (a removed scenario needs no test, and a stale test reference is what
   CLI-TRACE already reports).
4. A deleted source (AC03): its generated spec stays with `status:
   deprecated` and every AC retired, rather than being deleted.
   Recommended: keep it (adopt deletes only files it moved after a hand
   ID edit; deleting is left to the owner).

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_adopt.py` (41 tests) and
  `adopt_support.py` failed first (module missing), then
  `plugin/cli/src/specone/adopt.py` and `docs/schemas/adopt-1.schema.json`;
  `test_CLI_INIT_AC01_speckit_found_names_specone_adopt` failed first, then
  `init.py`. `make check` green (branch coverage 96% total, adopt.py 97%).
- Additions to the Interfaces above: `acs[].text` in `specone.adopt/1`
  (scenario text or `Task N: <name>`; HOST-SPECKIT needs the scenario
  text); `match_items` also returns the per-AC run status (not stored in
  the mapping, so re-runs stay byte for byte equal) and takes the date;
  `adopt(project, paths, cwd=, dry_run=, day=)` is the function the hook
  calls (HOST-SUPERPOWERS); `check_write_target` is the final guard.
  An empty name gives `SK-FEATURE` / `SP-PLAN`. `specs_dir` inside a
  feature folder is refused too. The Spec Kit fingerprint covers the story
  title and the scenario text.
- The lock is taken only when a file would change, after every refusal
  check has passed (plan, then lock and plan again, then write), so a
  refused run, a dry run and a no-change run write nothing, not even
  `.specone/adopted.json.lock`.
- Task 5.3: `/specone:help` lists commands by hand, and SKILL-HELP-AC02 says
  `specone adopt` joins the list when it ships, so the line "Prove Spec Kit
  or Superpowers output: `specone adopt`, then `specone validate
  --require-tests <ID>`" was added (test first in `test_skill_help.py`,
  `evals/help/03` now forbids only `specone verify`; portable skills
  regenerated). `/specone:plan` already names adopted sources; no change.
- Task 5.4: no public Spec Kit sample was at hand; the dry run used the
  seeds in a scratch folder instead. Evals `evals/adopt/01-04`: 4 of 4
  pass (`python3 evals/agent/runner.py evals/adopt`, no agent).
