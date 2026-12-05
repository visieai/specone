# Design: Detect the stack (CLI-STACK)

## Approach

A new package `specone.stack` (the spec's `code` folder) adds the command
`specone stack detect`. The command discovery in `cli._commands()` (D0028)
imports `specone.stack` because it is a package in `specone`, and finds
`register` in its `__init__.py`. No shared file is edited.

Detection is a pure function of the project's files: list them once with
the shared walker (`specone.secrets.walk_files`, public API only), find the
apps (shared with CLI-INIT), then for each app read only the known manifest,
runtime and lockfile names that the walker listed. Every read goes through
one helper that refuses denylisted names, so a secret file is never opened
(AC05). TOML is read with `tomllib`, JSON with `json`; `pnpm-lock.yaml` and
`yarn.lock` with small line parsers. Neither TOML nor JSON parsers give line
numbers, so each value's line is found afterwards by a regex search in the
file's lines, starting at the line of its table or object header.

Each app gets one flat record (shape of `evals/mass/fixtures/*/expected.json`
plus a few fields) and `stack.md` is rendered from it as Markdown tables that
specone can read back to compute `changed` (AC04).

Rejected: a YAML library (stdlib only, D0003); parsing lockfiles for
transitive packages (only direct dependencies are listed); keeping a list of
"key" libraries (non-goal); a separate copy of the denylist (spec
constraint).

## Architecture

- **Components** (all in `plugin/cli/src/specone/stack/`):

  | Module | Role | ACs |
  |---|---|---|
  | `__init__.py` | `from specone.stack.cmd import register, run`; `__all__` | AC04 |
  | `model.py` | Dataclasses and `to_dict` (below); no specone imports | all |
  | `files.py` | `list_files`, `read_text`, `find_line`, `find_key_line`, `pep503` | AC02, AC05 |
  | `apps.py` | `AppRef`, `find_apps`, `MARKERS` (shared with CLI-INIT-AC01) | AC01 to AC03 |
  | `locks.py` | Lockfile readers -> `{name: version}` | AC02, AC03 |
  | `python.py` | `detect_python` | AC01, AC02 |
  | `node.py` | `detect_node` | AC03 |
  | `detect.py` | `detect`, `detect_app`, kind rules, commands merge, runtime warnings | AC01, AC03, AC06 |
  | `stackmd.py` | `render_stack_md`, `parse_stack_md`, `diff_stack`, `today` | AC04, AC06 |
  | `cmd.py` | `register`, `run`, text report | AC04 |

  Imports point down: `cmd` -> `stackmd`, `detect` -> `python`, `node` ->
  `locks`, `apps`, `files` -> `model`, `specone.secrets`. `specone.command`
  and `specone.project` are used by `cmd` only.

- **Flow:** `run(args, project)` -> `refs = config apps or None` ->
  `detect(project.root, refs, only=args.app)` -> per app: `changed =
  diff_stack(parse_stack_md(old), new)` when `stack_file` exists -> write
  when `--write` -> `Result("specone.stack/1", data, 0, text)`.

- **Data** (`model.py`; every class `@dataclass(frozen=True)` with
  `to_dict() -> dict[str, Any]` whose keys are exactly the field names):

  ```python
  Ecosystem = Literal["python", "node"]
  Kind = Literal["frontend-web", "backend-api", "docs", "other"]
  WarningCode = Literal["runtime_missing", "runtime_conflict",
                        "manifest_invalid", "no_apps", "no_test_command"]

  class RuntimeValue:   name: Ecosystem; value: str; source: str; line: int | None; exact: bool
  class PackageManager: name: str; version: str | None; source: str; line: int | None
  class Dependency:     name: str; ecosystem: Ecosystem; group: str; constraint: str
                        resolved: str | None; source: str; line: int | None
                        resolved_from: str | None
  class Framework:      name: str; resolved: str | None; source: str; line: int | None
  class Commands:       test: str | None; lint: str | None; typecheck: str | None
  class StackWarning:   code: WarningCode; app: str | None; files: tuple[str, ...]; message: str
                        # to_dict: files as a list
  class Change:         name: str; old: str | None; new: str | None; source: str | None
  class EcosystemResult:            # what python.py / node.py return
      ecosystem: Ecosystem
      present: bool                 # a manifest of this ecosystem is in the app folder
      candidates: tuple[RuntimeValue, ...]     # priority order, first Dockerfile FROM only
      docker_extra: tuple[RuntimeValue, ...]   # later FROM lines of the same image
      dependencies: tuple[Dependency, ...]
      package_manager: PackageManager | None   # Node only
      commands: Commands
      warnings: tuple[StackWarning, ...]       # manifest_invalid only
  class AppStack:
      name: str; path: str                     # path: root-relative POSIX, "." for the root
      languages: tuple[Ecosystem, ...]         # python first, then node
      kind: Kind; frameworks: tuple[Framework, ...]
      runtimes: tuple[RuntimeValue, ...]       # chosen runtime per ecosystem found
      candidates: tuple[RuntimeValue, ...]     # python ones first, then node
      package_manager: PackageManager | None
      dependencies: tuple[Dependency, ...]
      commands: Commands
      warnings: tuple[StackWarning, ...]
      @property language -> Ecosystem          # languages[0]
      @property runtime -> RuntimeValue | None # runtimes[0] or None
      @property stack_file -> str              # ".specone/knowledge/apps/<name>/stack.md"
      def to_dict(changed: list[Change] | None = None) -> dict[str, Any]
          # keys exactly as in docs/schemas/stack-1.schema.json app items;
          # "runtime_candidates" holds candidates
  class Detection: apps: tuple[AppStack, ...]; warnings: tuple[StackWarning, ...]
                   # warnings: no_apps first (if any), then each app's warnings in app order
  ```

- **Interfaces:**

  ```python
  # files.py
  MAX_FILE_BYTES = 5 * 1024 * 1024
  class ReadError(Exception): ...            # message: "not valid UTF-8", "too large", OS text
  def list_files(root: Path) -> frozenset[str]
      # {p.relative_to(root).as_posix() for p in walk_files(root)}
  def read_text(path: Path) -> str
      # refuses is_secret(path.name) with ReadError (never opens it); builtin
      # open(path, "rb"), reads at most MAX_FILE_BYTES + 1, strict UTF-8, BOM
      # stripped. The ONLY function in specone.stack that opens a file.
  def find_line(lines: Sequence[str], pattern: str, start: int = 0) -> int | None
      # first 1-based line number >= start+1 whose text matches re.search(pattern)
  def find_key_line(lines, key: str, header: str | None) -> int | None
      # TOML: line of `key = ` (key bare or quoted) after the `[header]` line;
      # JSON: line of `"key":` after the line holding `"header":`. header None
      # -> search from the top. Used for every TOML/JSON value's line.
  def pep503(name: str) -> str   # re.sub(r"[-_.]+", "-", name).lower()

  # apps.py
  @dataclass(frozen=True)
  class AppRef: name: str; path: str         # root-relative POSIX, "." for the root
  PYTHON_MARKERS = ("pyproject.toml", "setup.py", "Pipfile")   # + requirements*.txt
  NODE_MARKERS = ("package.json",)
  def is_marker(name: str) -> bool
  def find_apps(root: Path, files: frozenset[str]) -> list[AppRef]
      # folders at depth <= 2 holding a marker; skip folders with a part that
      # starts with "." or is node_modules/.venv; skip git submodules (paths in
      # root/.gitmodules `path = x`, or a non-root folder with a `.git` entry,
      # os.path.lexists); name = folder name, root -> root.name; on a name
      # clash every clashing app is named path.replace("/", "-"); sorted by path
      # with "." first.

  # locks.py  (each returns {normalized name: version}; raises ValueError on bad input)
  def read_python_lock(name: str, text: str) -> dict[str, str]
      # uv.lock, pdm.lock, poetry.lock: tomllib [[package]] name/version (pep503 keys)
      # Pipfile.lock: json "default" + "develop", "version" starting "==" -> stripped
  def read_package_lock(text: str, app_rel: str) -> dict[str, str]
      # v2/v3: packages["<app_rel>/node_modules/<n>"] then packages["node_modules/<n>"]
      # v1: dependencies[n]["version"]. app_rel: app folder relative to the lock folder ("" at same folder)
  def read_pnpm_lock(text: str, importer: str) -> dict[str, str]
  def read_yarn_lock(text: str) -> dict[str, str]   # keys "name@range" (see Line parsers)
  def yarn_version(entries: dict[str, str], name: str, constraint: str) -> str | None

  # python.py / node.py
  def detect_python(root: Path, ref: AppRef, files: frozenset[str]) -> EcosystemResult
  def detect_node(root: Path, ref: AppRef, files: frozenset[str]) -> EcosystemResult

  # detect.py
  FRONTEND = ("next", "react", "vue", "nuxt", "svelte", "@angular/core", "astro", "vite")
  BACKEND = ("fastapi", "django", "flask", "starlette", "express", "fastify", "@nestjs/core")
  DOCS = ("mkdocs", "sphinx", "@docusaurus/core")
  def app_kind(deps: Sequence[Dependency]) -> tuple[Kind, tuple[Framework, ...]]
  def detect_app(root: Path, ref: AppRef, files: frozenset[str]) -> AppStack
  def detect(root: Path, refs: Sequence[AppRef] | None = None,
             only: str | None = None) -> Detection
      # refs None -> find_apps; only: keep the app with that name, else
      # UsageError(f"unknown app: {only}") (exit 2). No app -> no_apps warning.
  def apps_from_config(config: dict[str, Any]) -> list[AppRef] | None
      # config["apps"] list of tables with str name and path -> refs; missing or
      # empty -> None; an entry without a str name/path -> SpeconeError (exit 1)

  # stackmd.py
  def today() -> str                                      # date.today().isoformat(); tests patch it
  def render_stack_md(app: AppStack, *, confirmed: bool, date: str) -> str
  def parse_stack_md(text: str) -> dict[str, str | None]  # change key -> value
  def stack_values(app: AppStack) -> dict[str, tuple[str | None, str | None]]
      # change key -> (value, source text)
  def diff_stack(old: dict[str, str | None], app: AppStack) -> list[Change]
  ```

- **Errors and limits:** every manifest or lockfile that cannot be read or
  parsed (`ReadError`, `tomllib.TOMLDecodeError`, `json.JSONDecodeError`,
  `ValueError`, wrong value types) gives one `manifest_invalid` warning
  naming the root-relative file, and detection goes on with the other files
  (AC05). Exit code is always 0 except usage errors (`--confirmed` without
  `--write`, unknown `--app`) = 2 and a bad `[[apps]]` config = 1.

## Detection rules

Paths: an app's files are the walker files whose parent is the app folder
(not recursive). `source` and `resolved_from` are relative to the app folder
(a parent lockfile is `../uv.lock`); warning `files` are root-relative.

**Runtime candidates** (each `RuntimeValue`, `exact` = value matches
`^\d+(\.\d+){0,2}$`):

| Ecosystem | Order | Value |
|---|---|---|
| python | `.python-version` | first non-blank line not starting with `#`, stripped |
| | `runtime.txt` | first non-blank line; `python-3.13.1` -> `3.13.1` |
| | `Dockerfile` | first `FROM` of image `python` (see below) |
| | `pyproject.toml` `[project].requires-python` | as written, line via `find_key_line(.., "requires-python", "project")` |
| | `pyproject.toml` `[tool.poetry.dependencies].python` | as written (str, or table `version`) |
| | `Pipfile` `[requires].python_version` (else `python_full_version`) | as written |
| node | `.nvmrc`, `.node-version` | first non-blank line; leading `v` removed |
| | `Dockerfile` | first `FROM` of image `node` |
| | `package.json` `engines.node` | as written, line via `find_key_line(.., "node", "engines")` |

Dockerfile: only the file named `Dockerfile` in the app folder. Regex
(case-insensitive) per line: `^\s*FROM\s+(?:--\S+\s+)*(?:\S+/)?(python|node):(\S+)`;
version = `re.match(r"v?(\d+(?:\.\d+){0,2})", tag)` (`3.14-slim` -> `3.14`,
`26.13.1-alpine` -> `26.13.1`); no match (`latest`) is ignored. The first
match per image is the candidate; later matches go to `docker_extra`.

`runtime` per ecosystem = first candidate. Warnings, made in `detect_app`:
- `runtime_missing` (files `[]`): an ecosystem that is present has no candidate.
- `runtime_conflict`: let F be the first exact candidate of an ecosystem;
  for each later exact candidate or `docker_extra` entry whose major.minor
  differs from F's, one warning with files `[F.source, other.source]`
  (root-relative, de-duplicated, order kept).

**Python dependencies**, in this order, de-duplicated on (name, group), first wins:
1. `requirements*.txt` in the app folder, `requirements.txt` first, then
   the others sorted. Group: `requirements.txt` -> `main`;
   `requirements[-_.]<x>.txt` -> `<x>`. Lines: strip ` #` comments and
   `;` markers; skip blank lines and lines starting with `-` or containing
   `://`. Regex `^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$`;
   constraint = group 3 with spaces removed; line = file line.
2. `pyproject.toml`: `[project].dependencies` -> `main`;
   `[project.optional-dependencies].<e>` -> `extra:<e>`;
   `[dependency-groups].<g>` -> `<g>` (string items only); same requirement
   regex; line = `find_line(lines, re.escape(quoted string))` after the
   table header line. `[tool.poetry.dependencies]` (not `python`) -> `main`,
   `[tool.poetry.group.<g>.dependencies]` -> `<g>`,
   `[tool.poetry.dev-dependencies]` -> `dev`; constraint = the string, or a
   table's `version`, else `""`; line via `find_key_line`.
3. `Pipfile`: `[packages]` -> `main`, `[dev-packages]` -> `dev`, values as Poetry.

Names are `pep503`. Resolution: lockfile first, else an exact pin, else
`null`. Lockfile = the first of `uv.lock`, `poetry.lock`, `pdm.lock`,
`Pipfile.lock` found in the app folder, then each parent folder up to the
root (one lockfile only). Found -> `resolved_from` = its app-relative path,
`line` stays the declaration line. Exact pin = constraint matching
`^===?([^,*\s]+)$` -> `resolved_from` = the declaring file name. A lockfile
that fails to parse -> `manifest_invalid`, pins still apply.

Commands (python): `pytest` when a dependency named `pytest` exists (any
group), `ruff check .` for `ruff`, `mypy .` for `mypy`.

**Node:** `package.json` groups: `dependencies` -> `main`,
`devDependencies` -> `dev`, `optionalDependencies` -> `optional`; names
as written; constraint = the string; line via `find_key_line(.., name,
group key)`. Package manager: `packageManager` `name@version[+hash]` ->
`PackageManager(name, version, "package.json", line)`; else the nearest
lockfile (app folder, then parents up to the root; per folder
`package-lock.json` -> npm, `pnpm-lock.yaml` -> pnpm, `yarn.lock` -> yarn)
-> `PackageManager(name, None, <app-relative lock path>, None)`; else
`None`. Lockfile for resolution: the one of the package manager, else
none. Resolution: lockfile, else a constraint matching
`^\d+\.\d+\.\d+([-+].*)?$` (`resolved_from` `package.json`), else `null`.
Commands: scripts `test`, `lint`, `typecheck` -> `<pm> run <script>`,
`npm test` for npm's test script; pm = package manager name or `npm`.

**Line parsers.**
- `read_pnpm_lock(text, importer)`: if a line `importers:` exists at indent
  0, the block is the indent-2 key equal to `importer` (quotes stripped,
  `.` for the lock's own folder), else the whole file at indent 0.
  Inside, section keys `dependencies:`, `devDependencies:`,
  `optionalDependencies:` at indent s; package keys at s+2 either
  `name: <version>` (v5) or `name:` with a child `version: <v>` at s+4.
  Quotes stripped; drop from the first `(` (peer suffix) and from `_` in v5
  values; values starting `link:` or `file:` are skipped.
- `read_yarn_lock(text)`: a header is a line at indent 0 that ends with `:`
  and is not a comment; split on `, `; each spec has quotes stripped and
  `@npm:` turned into `@` (berry). The next indented `version "x"` or
  `version: x` line gives the version. `yarn_version(entries, name,
  constraint)`: `entries[f"{name}@{constraint}"]`, else the single
  distinct version among entries whose name part (spec up to its last `@`
  after index 0) equals `name`, else `None`.

**Merging (`detect_app`).** languages = present ecosystems, python first; an
app whose only manifest is invalid is still present (language from the
manifest type). Dependencies: python ones, then node ones. Commands: per key
the python command, else the node one. `no_test_command` (files `[]`) when
the merged `test` is `None`. App warnings order: `manifest_invalid`,
`runtime_missing`, `runtime_conflict`, `no_test_command`.

**Kind (AC06).** `app_kind`: frameworks = direct dependencies whose name is
in FRONTEND + BACKEND + DOCS, in dependency order, de-duplicated by name,
`Framework(name, resolved, source, line)`; kind = first of `frontend-web`,
`backend-api`, `docs` whose list has a match, else `other`.

## stack.md (AC04, AC06)

`render_stack_md` writes exactly (empty value = `-`; `|` in a cell is `\|`):

```text
# Stack: <app>

<!-- source: specone stack detect, updated: <date> -->

Generated by `specone stack detect` from manifests and lockfiles. Refresh it
with `specone stack detect --app <app> --write`.

- App: `<app>` (`<path>`)
- Kind: <kind>
- Frameworks: <name> <resolved or ->, ... | none
- Detected: <date>

## Runtime

| Name | Value | Source |
|---|---|---|
| python | 3.14 | Dockerfile:1 |

## Package manager

| Name | Version | Source |
|---|---|---|
| npm | - | package-lock.json |

## Dependencies

| Name | Group | Constraint | Resolved | Source | Resolved from |
|---|---|---|---|---|---|
| fastapi | main | ==0.135.1 | 0.135.1 | requirements.txt:1 | requirements.txt |

## Commands

| Command | Run |
|---|---|
| test | pytest |

status: unconfirmed
```

Source cell = `file:line`, or `file` when line is null. Runtime rows = the
chosen runtimes only. The last line is `status: unconfirmed`, or
`status: confirmed <date>` with `--confirmed`.

Change keys (`stack_values` / `parse_stack_md`): runtime rows -> key = name
(`python`, `node`), value = Value; package manager -> key
`package-manager`, value `name@version` or `name`; dependencies -> key =
name (first row per name), value = Resolved. `-` reads as `None`.
`diff_stack`: one `Change` per key whose value differs, sorted by key;
added keys have `old: null`, removed keys `new: null`; `source` = the new
source text, or the old row's Source cell when removed. A file that has no
recognised table gives `{}`.

## Command (`cmd.py`)

```text
specone stack detect [--app NAME] [--write [--confirmed]] [--json] [--root PATH]
```

`register`: `p = add_command(subparsers, "stack", "detect the project's
stack", needs_config=False)`; `actions = p.add_subparsers(dest="action",
metavar="<action>", required=True)`; `d = actions.add_parser("detect",
parents=[global_flags()], help=..., description=...)`; arguments `--app`,
`--write`, `--confirmed` (store_true); `d.set_defaults(run=run,
needs_config=False)`. `run`: `--confirmed` without `--write` ->
`UsageError("--confirmed needs --write")`. refs = `apps_from_config` when
`project.has_config`, else `None`. For each app: `old` file exists ->
`changed = diff_stack(parse_stack_md(read_text(old)), app)`, else `None`
(an unreadable old file counts as `{}`). With `--write`: mkdir parents,
write `render_stack_md(app, confirmed=args.confirmed, date=today())`
(UTF-8, `\n`), append to `written`. Data: `{"apps": [app.to_dict(changed)],
"warnings": [...], "written": [...]}`; exit 0. Text: per app one header
line `<name> (<path>): <language> <kind>`, runtime, package manager,
`<n> dependencies`, commands, changes; then `warning: <code>: <message>`
lines.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/stack/__init__.py` | new | AC04 |
| `plugin/cli/src/specone/stack/model.py` | new | AC01 to AC06 |
| `plugin/cli/src/specone/stack/files.py` | new | AC02, AC05 |
| `plugin/cli/src/specone/stack/apps.py` | new | AC01, AC03 |
| `plugin/cli/src/specone/stack/locks.py` | new | AC02, AC03 |
| `plugin/cli/src/specone/stack/python.py` | new | AC01, AC02, AC05 |
| `plugin/cli/src/specone/stack/node.py` | new | AC03, AC05 |
| `plugin/cli/src/specone/stack/detect.py` | new | AC01, AC03, AC06 |
| `plugin/cli/src/specone/stack/stackmd.py` | new | AC04, AC06 |
| `plugin/cli/src/specone/stack/cmd.py` | new | AC04 |
| `plugin/cli/tests/test_stack.py` | new | AC01 to AC06 |
| `docs/schemas/stack-1.schema.json` | new (written by the architect) | AC01 to AC06 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `tomllib.loads`, `TOMLDecodeError` | Python 3.11+ stdlib | Python docs, 3.11 "What's new" |
| `json.loads`, `JSONDecodeError` | stdlib | Python docs |
| `argparse` nested `add_subparsers(required=True)` | stdlib 3.7+ | Python docs |
| `specone.secrets.walk_files`, `is_secret` | this repo | `plugin/cli/ARCHITECTURE.md` (walk_files is being made git-aware by another track; only the public signature is used) |
| `specone.command.add_command`, `global_flags`, `Result`, `UsageError` | this repo | `plugin/cli/src/specone/command.py` |

## New dependencies

None.

## Tasks

### Phase 1: Foundations

- [x] 1.1 Write failing tests for read_text refusing secrets and for pep503 (covers: CLI-STACK-AC05, CLI-STACK-AC02)
- [x] 1.2 `model.py`, `files.py`, `apps.py` (covers: CLI-STACK-AC01, CLI-STACK-AC02, CLI-STACK-AC03, CLI-STACK-AC05)

### Phase 2: Python

- [x] 2.1 Failing tests: runtime order, range kept with exact false, runtime_conflict, runtime_missing, Dockerfile-only pilot shape gives 3.14 (covers: CLI-STACK-AC01)
- [x] 2.2 Failing tests: requirements groups, PEP 621, dependency-groups, extras, Poetry, Pipfile, lock over pin over null, parent lockfile, pilot FastAPI from `==` pin, pytest/ruff/mypy commands (covers: CLI-STACK-AC02)
- [x] 2.3 `locks.py` (Python part) and `python.py` (covers: CLI-STACK-AC01, CLI-STACK-AC02)

### Phase 3: Node

- [x] 3.1 Failing tests: runtime order incl. two-stage Dockerfile, packageManager and lockfile managers, package-lock/pnpm/yarn resolution, scripts to commands (covers: CLI-STACK-AC03)
- [x] 3.2 `locks.py` (Node part) and `node.py` (covers: CLI-STACK-AC03)

### Phase 4: Detect, kind and broken input

- [x] 4.1 Failing tests: kind rule order and frameworks; mixed Python+Node folder; secret files never opened; invalid pyproject warns and keeps other values, exit 0 (covers: CLI-STACK-AC06, CLI-STACK-AC05)
- [x] 4.2 `detect.py` (covers: CLI-STACK-AC01, CLI-STACK-AC03, CLI-STACK-AC05, CLI-STACK-AC06)

### Phase 5: stack.md and command

- [x] 5.1 Failing tests: no write without --write, changed list, write with status unconfirmed / confirmed, --confirmed without --write exits 2, unknown --app exits 2, kind and frameworks in stack.md, JSON matches stack-1 schema (covers: CLI-STACK-AC04, CLI-STACK-AC06)
- [x] 5.2 `stackmd.py`, `cmd.py`, `__init__.py` (covers: CLI-STACK-AC04, CLI-STACK-AC06)
- [x] 5.3 Fixture tests over `evals/mass/fixtures/` (covers: CLI-STACK-AC01, CLI-STACK-AC02, CLI-STACK-AC03, CLI-STACK-AC05, CLI-STACK-AC06)

## Risks

- Line search can pick the wrong line when the same text appears twice;
  searching from the table header line keeps this rare. A value whose line
  is not found gets `line: null`, never a crash.
- The walker is being changed in parallel (CLI-PROJECT-AC04). Only
  `walk_files(root)` is used, so the change does not affect this code; in a
  git repo a git-ignored lockfile is not seen (accepted).
- `python-flask/expected.json` says group `test` for an optional extra, but
  the spec Clarification says `extra:<e>`; the spec wins (follow-up for the
  fixer to update the fixture). `python-pipfile/expected.json` still holds
  the pre-amendment result; its `spec_gap` text is the expected result.
- pnpm and yarn formats change across versions; the parsers cover pnpm v5,
  v6 and v9 and yarn v1 and berry headers, and anything else just leaves
  `resolved` null.

## Test plan (QA)

All tests in `plugin/cli/tests/test_stack.py` (unittest + tempfile; fixtures
copied with `shutil.copytree(src, tmp / name, ignore=ignore_patterns("expected.json"))`,
run through `tests.support.run_cli(["--root", dir, "stack", "detect", "--json"])`).

| AC | Test file | Test name | Kind |
|---|---|---|---|
| CLI-STACK-AC01 | test_stack.py | test_CLI_STACK_AC01_runtime_order_and_sources | unit |
| CLI-STACK-AC01 | test_stack.py | test_CLI_STACK_AC01_range_kept_not_exact | unit |
| CLI-STACK-AC01 | test_stack.py | test_CLI_STACK_AC01_conflict_names_both_files | unit |
| CLI-STACK-AC01 | test_stack.py | test_CLI_STACK_AC01_missing_runtime_warns | unit |
| CLI-STACK-AC01 | test_stack.py | test_CLI_STACK_AC01_pilot_dockerfile_only_314 | integration |
| CLI-STACK-AC02 | test_stack.py | test_CLI_STACK_AC02_groups_constraints_resolution | unit |
| CLI-STACK-AC02 | test_stack.py | test_CLI_STACK_AC02_lock_in_parent_folder | unit |
| CLI-STACK-AC02 | test_stack.py | test_CLI_STACK_AC02_pipfile (python-pipfile, spec_gap result) | integration |
| CLI-STACK-AC02 | test_stack.py | test_CLI_STACK_AC02_commands_only_for_present_tools | unit |
| CLI-STACK-AC03 | test_stack.py | test_CLI_STACK_AC03_node_runtime_order_dockerfile_stage | unit |
| CLI-STACK-AC03 | test_stack.py | test_CLI_STACK_AC03_package_manager_and_locks | unit |
| CLI-STACK-AC03 | test_stack.py | test_CLI_STACK_AC03_scripts_to_commands | unit |
| CLI-STACK-AC04 | test_stack.py | test_CLI_STACK_AC04_changed_without_write | integration |
| CLI-STACK-AC04 | test_stack.py | test_CLI_STACK_AC04_write_unconfirmed_and_confirmed | integration |
| CLI-STACK-AC05 | test_stack.py | test_CLI_STACK_AC05_secret_files_never_opened (spy on builtins.open) | integration |
| CLI-STACK-AC05 | test_stack.py | test_CLI_STACK_AC05_invalid_pyproject_warns_exit_0 | integration |
| CLI-STACK-AC06 | test_stack.py | test_CLI_STACK_AC06_kind_rule_order_and_frameworks | unit |
| CLI-STACK-AC01..06 | test_stack.py | test_CLI_STACK_fixture_matrix (subTest per fixture; compares keys present in expected.json) | integration |

Edge and failure cases covered beyond the ACs' main path:

- `stack` without an action, `--confirmed` without `--write`, unknown
  `--app` (exit 2); a bad `[[apps]]` entry in config (exit 1).
- Non-UTF-8 and over-5-MB manifests, cut-off JSON, a lockfile that fails to
  parse, `.nvmrc` with `v` and `lts/*`, `FROM python:latest`.
- The `secrets` fixture: the marker `NOT-A-REAL-SECRET` never appears in
  stdout or a written `stack.md`.
- Every JSON output checked with `tests.schema_check` against `stack-1`.
