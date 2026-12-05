# Design: One-call context and next-step suggestions (CLI-CONTEXT)

## Approach

`context.py` holds three commands built on the Step 1.2 modules (contract
in `specs/features/cli-state/design.md`): `specone context` (read-only bundle
for a skill), `specone next` (one action from a fixed rule order, D0023) and
`specone handoff` (writes `.specone/state/<ID>.handoff.md`, D0027). `context`
and `next` never write files. `next` is registered with
`needs_config=False` so it answers `init` where specone is not set up.

Rejected: letting the model pick the next step (D0023); storing the handoff
in the state JSON (the next agent reads Markdown; the state file stays a
small contract).

## Architecture

- **Components:** `context.py` (AC01 to AC04); schemas `context-1`,
  `next-1`, `handoff-1` (written).
- **Interfaces (`context.py`):**

```python
DEFAULT_MAX_CONTEXT_TOKENS = 40000
def tokens(text: str) -> int                         # (len(text) + 3) // 4  (characters / 4, rounded up)
def file_tokens(project: Project, path: Path) -> dict[str, Any] | None
    # {"path": rel, "tokens"}; None for a secret name, a missing or non-regular file;
    # read with secrets.read_bounded(path, 1_000_000), decoded utf-8 errors="replace"
def knowledge_files(project: Project, app: str | None, spec: Spec | None = None
                    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]
    # every *.md under config knowledge.common_path (default .specone/knowledge/common)
    # plus .specone/knowledge/apps/<app>/ (without its modules/ folder) when app is set;
    # recursive, sorted by path; never another app's folder. In apps mode (D0036)
    # also module_files(...). Returns (rows, warnings).
def knowledge_mode(project: Project) -> str          # "apps" when [knowledge] mode = "apps", else "common"
def module_files(project: Project, app: str, spec: Spec
                 ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]
    # *.md under .specone/knowledge/apps/<app>/modules/ whose front matter `paths`
    # globs overlap a spec `code`/`tests` entry (entry ending in "/" -> "<entry>**"),
    # by trace.globs_overlap; none when the spec has neither field. A file whose
    # `paths` is missing, empty, not a list, absolute or has ".." -> warning
    # {"code": "module_paths_invalid", "file", "message"}, not loaded.
def build_context(project: Project, spec: Spec, task_id: str | None) -> dict[str, Any]
def next_for_spec(project: Project, spec: Spec, state: StateData) -> dict[str, Any]
def next_for_project(project: Project) -> dict[str, Any]
def write_handoff(project: Project, spec: Spec, note: str) -> dict[str, Any]
def register(subparsers: Subparsers) -> None        # "context", "next", "handoff"
```

- **`specone context <id> [--task N]` → `specone.context/1` (AC01, AC04):**
  - `spec`: `{"file", "frontmatter": spec.frontmatter.values (or {}),
    "acs": [{"id", "title", "line"}], "open_questions":
    approve.open_questions(spec)}`.
  - `state`: `{"state", "lane", "approval", "blocked_from", "question",
    "last_run": runs[-1] or null}`.
  - `allowed_next`: `state.allowed_moves(state)` (table only).
  - `trace`: per AC with an id `{"id", "title", "tests": [{"file",
    "line"}]}` from `trace.scan_tests(project, all specs)`.
  - `app`: `workflow.app_for(...)` as `{"name", "path", "test", "lint",
    "typecheck"}` (missing keys null; `path` default `"."`), or null.
  - `knowledge`: `knowledge_files(project, app name, spec)` where app name =
    first `app` field value (even if not in `[[apps]]`), else the
    `app_for` name, else none (common files only). In `apps` knowledge mode
    the app's matching module files are included (AC01, D0036).
  - `warnings`: module files without valid `paths` (always a list).
  - `design`: `{"file", "tasks_done", "tasks_total", "tasks": [Task]}` or
    null.
  - `task` (only with `--task`): the `Task` whose `id == N` plus `files`:
    the backticked paths in the task text and the paths of every `Files to
    change` row that shares an AC with `task.covers`, each through
    `file_tokens` (missing files skipped), deduplicated. Unknown task or no
    `design.md` → `SpeconeError("no task <N> in design.md")` exit 1.
  - `files`: spec.md, design.md (if any), the knowledge files, and (with
    `--task`) the task files, deduplicated by path, each with tokens.
  - `estimated_tokens` = sum of `files` tokens; `max_context_tokens` =
    `workflow.config_int(project, "agents", "max_context_tokens", 40000)`;
    `over_budget = estimated_tokens > max_context_tokens`.
  - Always exit 0. Unknown ID → `find_spec` error listing known IDs (AC02).
- **`specone next [id]` → `specone.next/1` `{"spec_id", "action", "reason",
  "command"}` (AC02, AC03):** `needs_config=False`. No config →
  `{"spec_id": null, "action": "init", "reason": "specone is not set up in
  this folder", "command": "/specone:init"}`, exit 0 (with or without an
  id). Per-spec rule (`next_for_spec`), first match:

| # | Condition | action | command |
|---|---|---|---|
| 1 | state `blocked` | `answer blocked question` (reason = the question) | `/specone:build <ID>` |
| 2 | `findings.open_blockers(spec)` and state active | `fix blockers` (reason lists IDs) | `/specone:build <ID>` |
| 3 | `spec_review` and `review-request.md` exists | `developer review` | `specone approve <ID> --by <name>` |
| 4 | `spec_review` | `approve` | `specone approve <ID> --by <name>` |
| 5 | `draft` | `review spec` | `/specone:spec <ID>` |
| 6 | `planned`, `implementing`, `reviewing`, `verifying` | `build` (reason "continue from <state>") | `/specone:build <ID>` |
| 7 | `approved` | `start build` | `/specone:build <ID>` |
| 8 | `done` | `done` | null |
| 9 | `cancelled` | `cancelled` | null |

  Project rule (`next_for_project`), the public order (D0011): init;
  blocked questions (rule 1); open review blockers (2); waiting approvals
  (3, 4); specs in progress (6, then 5); approved not started (7);
  otherwise `{"spec_id": null, "action": "spec", "reason": "nothing to
  do", "command": "/specone:spec <idea>"}`. Within one group the first spec
  in `load_specs` order wins. Specs without an id are ignored. Exit 0.
- **`specone handoff <id> --note TEXT` → `specone.handoff/1` (AC04):** note
  required and non-empty (exit 2). Writes `.specone/state/<ID>.handoff.md`
  with `state.write_text_atomic` (under `state.locked` of that path):

```markdown
# Handoff: <ID>

- Written: <now_iso>
- Lane: <lane>
- State: <state>

## Tasks
- Done: <tasks_done> of <tasks_total> (<done ids>)     | "no design.md"
- Next: <id> <text>                                    | "none"

## Files changed since the last green run
- <path>                                              | "none" | "not a git repository"

## Last test run
- <phase>, exit <code|timed out>, <matched|not matched>, <started_at>, `<command>`   | "none"

## Open questions
- <question>                                          | "none"

## Note
<note>
```

  Changed files: `base` = `commit` of the last run with phase `green` and
  `matched`; files = `git diff --name-only <base>` (when `base`) ∪ paths
  from `git status --porcelain` (two-letter status and space stripped;
  `a -> b` keeps `b`), sorted, deduplicated; `null` in JSON outside git
  (`workflow.git` returns None). Payload: `{"id", "file", "lane", "state",
  "tasks_done", "tasks_total", "next_task", "changed_files", "last_run",
  "open_questions", "note"}`, exit 0.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/context.py` | New: context, next, handoff | CLI-CONTEXT-AC01, CLI-CONTEXT-AC02, CLI-CONTEXT-AC03, CLI-CONTEXT-AC04 |
| `plugin/cli/tests/test_context.py` | New tests | CLI-CONTEXT-AC01, CLI-CONTEXT-AC02, CLI-CONTEXT-AC03, CLI-CONTEXT-AC04 |
| `docs/schemas/context-1`, `next-1`, `handoff-1` `.schema.json` | Written by the architect; keep in sync | CLI-CONTEXT-AC01, CLI-CONTEXT-AC02, CLI-CONTEXT-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `pathlib.Path.rglob`, `Path.is_file` | Python 3.11+ stdlib | Python docs |
| `git diff --name-only <commit>`, `git status --porcelain` | git 2.x | git docs (porcelain v1 format `XY path`, renames `old -> new`) |
| `specone.workflow.load_design`, `app_for`, `config_int`, `git`; `specone.approve.open_questions`; `specone.findings.open_blockers`; `specone.state.allowed_moves` | this repo | sibling designs |
| `specone.secrets.is_secret`, `read_bounded` | this repo | `secrets.py` |

## New dependencies

None.

## Tasks

### Phase 1: Context bundle

- [x] 1.1 Write failing tests: project with common knowledge, apps `api` and `web` knowledge, spec with `app: api`; output matches `context-1`, has front matter, ACs, open questions, state and lane, trace per AC, the `api` commands, `allowed_next`, common + `api` knowledge paths with tokens = ceil(chars/4), and no `web` path; context and next with an unknown ID exit 1 listing known IDs (covers: CLI-CONTEXT-AC01, CLI-CONTEXT-AC02)
- [x] 1.2 Implement `tokens`, `file_tokens`, `knowledge_files`, `build_context`, `context` command (covers: CLI-CONTEXT-AC01)
- [x] 1.3 Write failing tests, then implement module files in `apps` mode (D0036): overlap by `trace.globs_overlap`, no modules without `code`/`tests`, none in `common` mode, never another app's, invalid `paths` warned (covers: CLI-CONTEXT-AC01)

### Phase 2: Next step

- [x] 2.1 Write failing tests: one spec per state gives the action, reason and command from the table (covers: CLI-CONTEXT-AC02)
- [x] 2.2 Write failing tests: no config gives `init`, exit 0; then each group wins over the later ones (blocked > open blockers > approval > in progress > approved > nothing to do); empty project gives `spec` (covers: CLI-CONTEXT-AC03)
- [x] 2.3 Implement `next_for_spec`, `next_for_project`, `next` command (covers: CLI-CONTEXT-AC02, CLI-CONTEXT-AC03)

### Phase 3: Handoff and budget

- [x] 3.1 Write failing tests (skip when `git` is missing): temp git repo, spec in `implementing`, design with tasks 1.1 and 1.2 checked and 1.3 open, one green run at the first commit, two changed files; `handoff --note "stopped at task 1.3"` writes the file with lane, state, tasks done, next task 1.3, both files, the run, open questions and the note; `context --task 1.3` has `estimated_tokens` and `over_budget` true with `[agents] max_context_tokens = 10` and false with the default (covers: CLI-CONTEXT-AC04)
- [x] 3.2 Implement `write_handoff`, `handoff` command, `--task` (covers: CLI-CONTEXT-AC04)
- [x] 3.3 Run own tests, ruff and mypy (covers: CLI-CONTEXT-AC01, CLI-CONTEXT-AC02, CLI-CONTEXT-AC03, CLI-CONTEXT-AC04)

## Risks

- Test fixtures that build a git repo must set `user.name`/`user.email`
  with `-c` flags inside the temp folder only; never touch the real repo.
- The rule order must also be written into `docs/cli-json.md` (public
  contract); that file is not owned by this track, so it is a fixer
  follow-up. The table above is the text to copy.
- `context` reads every knowledge file; files over 1 MB are counted from
  their first 1 MB (`read_bounded`).

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-CONTEXT-AC01 | `tests/test_context.py` | `test_CLI_CONTEXT_AC01_bundle_fields_and_schema` | integration |
| CLI-CONTEXT-AC01 | `tests/test_context.py` | `test_CLI_CONTEXT_AC01_only_own_app_knowledge` | integration |
| CLI-CONTEXT-AC02 | `tests/test_context.py` | `test_CLI_CONTEXT_AC02_action_per_state` | integration |
| CLI-CONTEXT-AC02 | `tests/test_context.py` | `test_CLI_CONTEXT_AC02_unknown_id_lists_known` | integration |
| CLI-CONTEXT-AC03 | `tests/test_context.py` | `test_CLI_CONTEXT_AC03_not_initialized_gives_init` | integration |
| CLI-CONTEXT-AC03 | `tests/test_context.py` | `test_CLI_CONTEXT_AC03_rule_order` | integration |
| CLI-CONTEXT-AC04 | `tests/test_context.py` | `test_CLI_CONTEXT_AC04_handoff_note_contents` | integration |
| CLI-CONTEXT-AC04 | `tests/test_context.py` | `test_CLI_CONTEXT_AC04_task_budget` | integration |

Edge and failure cases covered beyond the ACs' main path:

- `context` and `next` leave every file's mtime unchanged.
- `--task 9.9` exits 1.
- `handoff` outside git writes "not a git repository" and `changed_files: null`.
