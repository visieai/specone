# Design: Initialize specone in a project (CLI-INIT)

## Approach

A new module `specone/init.py` adds `specone init` (found by the command
discovery, D0028; `cli.py` is not edited). Init is a plan-then-apply
command: it builds the list of files it would write, marks each one
`created`, `skipped` (exists) or `updated` (broken launcher only), and
writes nothing when `--dry-run` is set. Apps and their profile come from
CLI-STACK (`specone.stack.apps.find_apps`, `specone.stack.detect.detect`), so
init never opens a manifest itself and never touches a secret file. All
text written comes from template files in `plugin/cli/src/specone/templates/`
(shipped inside the plugin, because the repo-root `templates/` is not part
of the plugin) with `{{APP}}`, `{{DATE}}` and `{{PATH}}` placeholders
replaced with `str.replace`.

The launcher is a small Python script (specone needs Python anyway; a shell
script would need a second implementation for finding the plugin). It holds
a marker line and its mode and target, so a later init can tell whether it
is broken.

Rejected: a TOML writer library (stdlib has none; config is rendered as
text and checked with `tomllib` in tests); merging into an existing
`AGENTS.md` (never overwrite; the section is printed instead); a fixed path
into the plugin cache (breaks on plugin update, AC05).

## Architecture

- **Components:**
  - `plugin/cli/src/specone/init.py`: `register`, `run`, `parse_app_args`,
    `render_config`, `plan_init`, `apply_plan`, launcher functions (AC01 to
    AC05).
  - `plugin/cli/src/specone/modules.py`: `scan_modules`, `render_module`,
    the per-layout finders (`django_modules`, `python_modules`,
    `node_modules`) (AC06, D0036). Works on the walker's file list only.
  - `plugin/cli/src/specone/templates/` (data, no `__init__.py`):
    `AGENTS.md` (copy of the repo's `templates/AGENTS.md`), `launcher.tmpl`,
    `knowledge/{product,workflow,architecture,domain,integrations,lessons}.md`
    (AC02, AC05), and `knowledge/common/` with the six common knowledge
    starter files (copy of `plugin/templates/knowledge/common/`, AC04, D0035).
- **Flow:** `run` -> refs = `parse_app_args(args.app, root)` or `None` ->
  `detection = detect(root, refs)` -> `plan = plan_init(root, detection,
  date, cli_bin=default_cli_bin(), env=os.environ)` -> unless `--dry-run`,
  `apply_plan(root, plan)` -> `Result("specone.init/1", data, 0, text)`.
- **Data:**

  ```python
  Action = Literal["create", "skip", "update"]
  @dataclass(frozen=True)
  class PlannedFile:
      path: str              # root-relative POSIX; folders end with "/"
      action: Action
      content: str | None    # None for folders and skipped files
      mode: int | None       # 0o755 for the launcher, else None
  @dataclass(frozen=True)
  class InitPlan:
      files: tuple[PlannedFile, ...]   # in the write order below
      warnings: tuple[StackWarning, ...]
      agents_section: str | None        # set when AGENTS.md exists
      launcher: Launcher
  @dataclass(frozen=True)
  class Launcher: mode: Literal["relative", "plugin", "absolute", "module"]; target: str
  ```

- **Interfaces:**

  ```python
  TEMPLATES = Path(__file__).parent / "templates"
  KNOWLEDGE_FILES = ("product.md", "workflow.md", "stack.md", "architecture.md",
                     "domain.md", "integrations.md", "lessons.md")
  STATE_DIRS = (".specone/state/", ".specone/reports/")  # D0045: no metrics folder
  LAUNCHER_PATH = ".specone/bin/specone"
  COMMON_PATH = ".specone/knowledge/common"
  COMMON_FILES = ("README.md", "conventions.md", "security.md",
                  "dependency-policy.md", "review-checklist.md", "lessons.md")
  APP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

  def register(subparsers: Subparsers) -> None
      # add_command(subparsers, "init", ..., needs_config=False);
      # --app NAME=PATH (action="append", default=[]), --dry-run (store_true)
  def run(args: argparse.Namespace, project: Project) -> Result
  def parse_app_args(values: Sequence[str], root: Path) -> list[AppRef] | None
      # [] -> None (detect). "name=path": bad form, bad name, duplicate name,
      # or root/path not an existing folder -> UsageError (exit 2). Path stored
      # root-relative POSIX ("." for the root); a path outside root -> UsageError.
  def render_config(apps: Sequence[AppStack]) -> str
  def agents_section(template: str) -> str
  def default_cli_bin() -> Path      # Path(specone.__file__).resolve().parents[2] / "bin" / "specone"
  def choose_launcher(root: Path, cli_bin: Path, env: Mapping[str, str]) -> Launcher
  def render_launcher(launcher: Launcher) -> str
  def launcher_is_broken(text: str, launcher_dir: Path) -> bool
  def plan_init(root: Path, detection: Detection, date: str, *,
                cli_bin: Path, env: Mapping[str, str]) -> InitPlan
  def apply_plan(root: Path, plan: InitPlan) -> None
  ```

- **Errors and limits:** usage errors exit 2 (`--app` problems). A write
  failure (`OSError`) raises `SpeconeError(f"cannot write <path>: <err>")`
  (exit 1). Otherwise exit 0, warnings included (`no_apps` too).

## Behaviour per AC

**AC01 apps.** Without `--app`, `detect(root)` uses `find_apps` (CLI-STACK
design: depth <= 2, markers `pyproject.toml`, `setup.py`, `Pipfile`,
`requirements*.txt`, `package.json`; hidden folders, `node_modules`, `.venv`
and git submodules skipped; root app named after the root folder). With
`--app`, `detect(root, refs)`. No app -> `no_apps` warning from `detect`,
config written without `[[apps]]`, exit 0. A folder whose only manifest is
invalid is still an app (kind `other`, `manifest_invalid`), from CLI-STACK.

**AC02 files.** Planned in this order (each `create`, or `skip` when the path
exists, `os.path.lexists`):
1. `.specone/config.toml` = `render_config(apps)`.
2. Per app, `.specone/knowledge/apps/<app>/<file>` for `KNOWLEDGE_FILES`;
   `stack.md` = `render_stack_md(app, confirmed=False, date=date)`; the
   others = `templates/knowledge/<file>` with placeholders replaced. Each
   template's first line after the title is
   `<!-- source: specone init, updated: {{DATE}} -->`.
3. `.specone/knowledge/common/<file>` for `COMMON_FILES` =
   `templates/knowledge/common/<file>` verbatim (AC04).
4. Folders `STATE_DIRS` and `specs/features/` (`create` when missing; a
   folder action never skips into "skipped" output, existing folders are
   simply left out of every list).
5. `AGENTS.md` = `templates/AGENTS.md` verbatim.
6. `.specone/bin/specone` (AC05).

`render_config` output (TOML text; strings rendered with `json.dumps`,
which is a valid TOML basic string; keys of a missing command are left out):

```toml
# specone configuration (brief section 10). Written by `specone init`.
autonomy = "balanced"
specs_dir = "specs/features"

[[apps]]
name = "api"
path = "apps/api"
kind = "backend-api"
test = "pytest"
lint = "ruff check ."

[quick]
max_acs = 2
max_apps = 1
max_files = 3
allow_new_dependencies = false

[reviewers]
spec = "self"
code = "self"

[split]
max_acs = 7
max_estimated_files = 15
split_when_multiple_apps = true

[parallel]
max_workers = 3

[dependencies]
require_approval = true
min_release_age_days = 14
allowed_licenses = ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"]

[knowledge]
common_path = ".specone/knowledge/common"
file_token_budget = 1500

[agents]
max_context_tokens = 40000
max_tool_calls = 60
max_failed_attempts = 3

[models]
default = "inherit"
reviewer = "inherit"
```

`no_test_command` comes from the detection warnings (CLI-STACK), so it is
reported once per app without a test command.

**AC03 never overwrite.** Existing files are `skip` and listed in `skipped`;
their content is never read except `AGENTS.md`'s existence and the
launcher. When `AGENTS.md` exists, `agents_section = agents_section(template)`:
the template without its first line (`# ...`), with each `## ` heading
turned into `### `, prefixed by `## specone\n\n`, stripped, ending in `\n`.
Otherwise `null`. `--dry-run`: `apply_plan` is not called; the lists are the
same (`created` = what would be created).

**AC04 common knowledge (D0035).** The six starter files ship inside specone
(`plugin/templates/knowledge/common/`, packaged as
`plugin/cli/src/specone/templates/knowledge/common/`; a test keeps the two
byte-identical). Each `.specone/knowledge/common/<file>` for `COMMON_FILES` is
planned like any other file (step 3 of AC02): `create` when the path does
not exist, else `skip`; other files in the folder are never touched. Dry
run, JSON lists and the second run behave as for every other file. There
is no `common_missing` warning any more.

**AC05 launcher.** `choose_launcher(root, cli_bin, env)`:
1. `cli_bin` not a file -> `Launcher("module", "specone")` (installed package: uv, pipx or pip). At run time the launcher runs `SPECONE_CLI` if set, else the `specone` command on PATH (not itself; `SPECONE_LAUNCHER=1` stops a loop between two launchers), else `python -m specone` when that Python can import it, else exits 2 with the `uv tool install` line (2026-12-02 fix: uv and pipx keep specone in their own venv, so `python3 -m specone` alone failed).
2. `cli_bin.resolve()` inside `root.resolve()` -> `("relative",
   os.path.relpath(cli_bin, root / ".specone/bin"))` as POSIX.
3. `"/.claude/plugins/"` in the POSIX path of `cli_bin`, or
   `env.get("CLAUDE_PLUGIN_ROOT")` is set and `cli_bin` is inside it ->
   `("plugin", "specone")`.
4. Else `("absolute", str(cli_bin.resolve()))`.

`templates/launcher.tmpl` (rendered by replacing `{{MODE}}` and
`{{TARGET}}`, both written with `json.dumps`):

```python
#!/usr/bin/env python3
# specone-launcher: 1
"""Runs the specone CLI for this project. Written by `specone init`; do not edit."""
import glob, json, os, sys
MODE = {{MODE}}
TARGET = {{TARGET}}
def plugin_cli():
    # 1. $SPECONE_CLI (a path to cli/bin/specone)  2. $CLAUDE_PLUGIN_ROOT/cli/bin/specone
    # 3. <config>/plugins/installed_plugins.json, config = $CLAUDE_CONFIG_DIR or
    #    ~/.claude: every key "specone@*" whose value (a dict, or a list of dicts)
    #    has installPath with cli/bin/specone present; newest mtime wins
    # 4. glob <config>/plugins/cache/*/specone/*/cli/bin/specone, newest mtime
    # returns None when nothing is found
def main():
    here = os.path.dirname(os.path.abspath(__file__))
    if MODE == "module": installed_cli(here, args); missing(None, args)  # PATH `specone`, then `-m specone`
    cli = (os.path.normpath(os.path.join(here, TARGET)) if MODE == "relative"
           else TARGET if MODE == "absolute" else plugin_cli())
    if not cli or not os.path.isfile(cli):
        sys.exit("specone launcher: cannot find the specone CLI; run `specone init` again")
    os.execv(sys.executable, [sys.executable, cli, *sys.argv[1:]])
main()
```

The file is written with mode `0o755` (`os.chmod` after writing). When
`.specone/bin/specone` exists: read it with `specone.stack.files.read_text`;
`launcher_is_broken` is true only when the text has the line
`# specone-launcher: 1`, `MODE` is `"relative"` or `"absolute"` (parsed with
`^MODE = (".*")$` / `^TARGET = (".*")$` and `json.loads`) and the target
file does not exist. Broken -> `update` (listed in `updated`); otherwise
`skip`. Plugin and module launchers are never broken.

**AC06 knowledge mode (D0036).** `--knowledge common|apps` (argparse
choices; another value exits 2). `knowledge_mode(flag, project.config)`:
the flag, else a valid existing `[knowledge] mode`, else `common`.
`render_config(apps, mode)` writes `mode` as the first key of
`[knowledge]`. With the flag and an existing config, `_config_file` reads
it and `set_knowledge_mode(text, mode)` replaces the `mode` line of the
`[knowledge]` table, inserts it after the header, or appends a
`[knowledge]` table; when the text does not change the config is `skip`,
else `update` (the only change). In `apps` mode
`modules.scan_modules(apps, list_files(root))` finds each app's modules on
the walker's file list (a nested app's files belong to that app; folders
that are hidden, start with `_`, or are `tests`, `test`, `migrations`,
`alembic`, `scripts`, `venv`, `node_modules`, `__pycache__` are skipped):
- Django (`django` among the app's frameworks): every folder with
  `apps.py`; source = that file.
- Other Python: the main package is the top-level package holding
  `main.py` or `app.py` (first by name), else the only top-level package;
  modules are its child folders with `__init__.py`; source = that file.
- Node: child folders of `app/`, else `src/app/` (when that folder has any
  file), else of `src/features/`, else of `src/`; source = the shallowest
  `page`/`layout`/`route` file below, else the shallowest file.
Names drop route-group parentheses and unsafe characters; plain folders are
named first and clashes get `-2`, `-3`. More than 50 per app: the first 50
by path plus `modules_capped`; none: `no_modules`. Each module is planned as
`.specone/knowledge/apps/<app>/modules/<name>.md` (`_file`, so create-only)
after the app's knowledge files, rendered by `render_module`: front matter
`paths: [<folder>/**]` and `source: <file>`, a title, a source/date
comment and the empty headings Purpose, Key files, Rules, Lessons.

**Payload `specone.init/1`** (`docs/schemas/init-1.schema.json`):
`{"dry_run", "apps": [{"name", "path", "language", "kind", "commands"}],
"knowledge_mode", "modules": [{"app", "name", "path", "source"}],
"created", "skipped", "updated", "warnings", "agents_section", "launcher":
{"path": ".specone/bin/specone", "mode", "target"}}`. Text output: one line per
path (`created <p>`, `skipped <p>`, `updated <p>`, prefixed `would create`
with `--dry-run`), then warnings, then the AGENTS.md section when set.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/init.py` | new; knowledge mode | AC01 to AC06 |
| `plugin/cli/src/specone/modules.py` | new: module detection | AC06 |
| `plugin/cli/src/specone/templates/AGENTS.md` | new (copy of `templates/AGENTS.md`) | AC02, AC03 |
| `plugin/cli/src/specone/templates/knowledge/*.md` | new, 6 files | AC02 |
| `plugin/cli/src/specone/templates/launcher.tmpl` | new | AC05 |
| `plugin/cli/tests/test_init.py` | new | AC01 to AC06 |
| `docs/schemas/init-1.schema.json` | new (written by the architect); `knowledge_mode`, `modules` | AC01 to AC06 |
| `plugin/cli/src/specone/stack/apps.py` | `find_apps`: a stdlib package folder inside a Python manifest app is not an app | AC08 |
| `plugin/cli/tests/test_init_django_apps.py` | new | AC08 |
| `plugin/cli/tests/test_init_root_name.py` | new | AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `tomllib.loads` (tests read the written config) | stdlib 3.11+ | Python docs |
| `os.path.relpath`, `os.chmod`, `os.execv`, `os.path.lexists` | stdlib | Python docs |
| `specone.stack.detect.detect`, `specone.stack.apps.AppRef`, `specone.stack.stackmd.render_stack_md`, `specone.stack.files.read_text`, `specone.stack.model.*` | this repo | `specs/features/cli-stack/design.md` |
| Claude Code plugin cache `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/` | Claude Code plugins | `docs/research/plugin-formats.md` lines 11 and 98 |
| `installed_plugins.json` (`plugins` map of `name@marketplace` to install records with `installPath`) | Claude Code plugins | Not in the research notes: unverified, so the launcher reads it defensively (dict or list) and falls back to the cache glob |

## New dependencies

None.

## Tasks

Starts after CLI-STACK Phase 5 (init imports `specone.stack`).

### Phase 1: Apps and config

- [x] 1.1 Failing tests: depth-2 discovery, root app name, hidden/node_modules/.venv/submodule skipped, Pipfile marker, `--app` replaces detection, missing path exits 2, no apps warns `no_apps` and still writes config (covers: CLI-INIT-AC01)
- [x] 1.2 `register`, `run`, `parse_app_args` (covers: CLI-INIT-AC01)
- [x] 1.3 Failing tests: config parses with tomllib, defaults and `[quick]`, `[[apps]]` with kind and only detected commands, `no_test_command`, knowledge files with source/date comment, folders, AGENTS.md from template (covers: CLI-INIT-AC02)
- [x] 1.4 Templates, `render_config`, `plan_init`, `apply_plan` (covers: CLI-INIT-AC02)

### Phase 2: Safety

- [x] 2.1 Failing tests: existing files byte-identical and listed as skipped (AGENTS.md, stack.md), AGENTS section shown, `--dry-run` writes nothing and lists would-create (covers: CLI-INIT-AC03)
- [x] 2.2 `agents_section`, skip logic, dry run (covers: CLI-INIT-AC03)
- [x] 2.3 Failing test and code: `common_missing` warning text, nothing created under common (covers: CLI-INIT-AC04); replaced by 2.4 (D0035)
- [x] 2.4 Failing tests and code: missing common starter files copied, existing ones skipped, dry run and second run change nothing, packaged copy equals `plugin/templates/knowledge/common/` (covers: CLI-INIT-AC04)

### Phase 3: Launcher

- [x] 3.1 Failing tests: mode 0755; in-project copy runs `--version` after the project folder is moved; plugin mode finds the plugin through a fake `installed_plugins.json` (CLAUDE_CONFIG_DIR in a temp folder) and still runs after the install path changes; broken launcher rewritten and listed in updated; a foreign file at the launcher path is skipped (covers: CLI-INIT-AC05)
- [x] 3.2 `choose_launcher`, `render_launcher`, `launcher_is_broken`, `launcher.tmpl` (covers: CLI-INIT-AC05)

### Phase 4: Knowledge mode (D0036)

- [x] 4.1 Failing tests: default `common` and no module files; Django, Python and Node layouts; nested apps; `no_modules`; cap at 50; create-only, dry run and second run; `--knowledge` sets only the mode line of an existing config; bad value exits 2 (covers: CLI-INIT-AC06)
- [x] 4.2 `modules.py`, `knowledge_mode`, `set_knowledge_mode`, module files in `plan_init`, payload fields (covers: CLI-INIT-AC06)

- [x] 4.3 Old names migrated after an upgrade, tests in `plugin/cli/tests/test_upgrade.py` (covers: CLI-INIT-AC07). reuse: plugin/cli/src/specone/upgrade.py:85 (migrate)

### Phase 5: Package folders inside a Python app (fix)

- [x] 5.1 Failing tests: Django layout under a root `requirements.txt` gives one app; a nested folder with its own manifest stays an app; a stdlib package with no holding Python app stays an app (covers: CLI-INIT-AC08). new pattern: a fix test file per AC
- [x] 5.2 `find_apps` drops stdlib-only folders that a Python manifest folder holds (covers: CLI-INIT-AC08). reuse: plugin/cli/src/specone/stack/apps.py:150 (stdlib_packages)

- [x] 5.3 Failing tests: a root package.json `name` does not name the root app; a sub-folder package.json `name` still does (covers: CLI-INIT-AC01). new pattern: a fix test file per AC
- [x] 5.4 `find_apps` names the root app after the project folder (covers: CLI-INIT-AC01). reuse: plugin/cli/src/specone/stack/apps.py:221 (package_name)

## Risks

- The plugin cache layout and `installed_plugins.json` can change between
  Claude Code versions; the launcher tries four ways in order and prints a
  clear error, and `SPECONE_CLI` is an escape hatch.
- `templates/AGENTS.md` and the common knowledge starter files exist twice
  (`plugin/templates/` and the CLI templates); tests keep them equal
  (AC02, AC04).
- Writing TOML by hand: covered by a test that parses every rendered config
  with `tomllib`, including names with quotes.
- Launcher tests copy `plugin/cli/src` and `plugin/cli/bin` into temp
  folders and run them with `sys.executable` in a subprocess (no network,
  no install).

## Test plan (QA)

| AC | Test file | Test name | Kind |
|---|---|---|---|
| CLI-INIT-AC01 | test_init.py | test_CLI_INIT_AC01_detects_apps_up_to_depth_2 | integration |
| CLI-INIT-AC01 | test_init.py | test_CLI_INIT_AC01_skips_hidden_vendor_and_submodules | integration |
| CLI-INIT-AC01 | test_init.py | test_CLI_INIT_AC01_app_flag_replaces_detection | integration |
| CLI-INIT-AC01 | test_init.py | test_CLI_INIT_AC01_app_flag_missing_path_exit_2 | integration |
| CLI-INIT-AC01 | test_init.py | test_CLI_INIT_AC01_no_apps_warns_and_writes_config (empty fixture) | integration |
| CLI-INIT-AC02 | test_init.py | test_CLI_INIT_AC02_config_defaults_and_apps | integration |
| CLI-INIT-AC02 | test_init.py | test_CLI_INIT_AC02_no_test_command_warning | integration |
| CLI-INIT-AC02 | test_init.py | test_CLI_INIT_AC02_knowledge_files_folders_agents | integration |
| CLI-INIT-AC03 | test_init.py | test_CLI_INIT_AC03_existing_files_unchanged_and_skipped | integration |
| CLI-INIT-AC03 | test_init.py | test_CLI_INIT_AC03_agents_section_shown | integration |
| CLI-INIT-AC03 | test_init.py | test_CLI_INIT_AC03_dry_run_writes_nothing | integration |
| CLI-INIT-AC04 | test_init.py | test_CLI_INIT_AC04_packaged_starter_files_match_repo | unit |
| CLI-INIT-AC04 | test_init.py | test_CLI_INIT_AC04_copies_missing_starter_files | integration |
| CLI-INIT-AC04 | test_init.py | test_CLI_INIT_AC04_existing_files_kept | integration |
| CLI-INIT-AC04 | test_init.py | test_CLI_INIT_AC04_dry_run_and_second_run | integration |
| CLI-INIT-AC05 | test_init.py | test_CLI_INIT_AC05_launcher_mode_0755 | integration |
| CLI-INIT-AC05 | test_init.py | test_CLI_INIT_AC05_relative_launcher_survives_move | e2e |
| CLI-INIT-AC05 | test_init.py | test_CLI_INIT_AC05_plugin_launcher_survives_update | e2e |
| CLI-INIT-AC05 | test_init.py | test_CLI_INIT_AC05_broken_launcher_updated | integration |

Edge and failure cases covered beyond the ACs' main path:

- Running init twice: the second run creates nothing and skips everything.
- `--app` with a bad name, a duplicate name, a path outside the root (exit 2).
- The `secrets` fixture: the secret marker never shows in output or in any
  written file; `broken-manifests`: exit 0 with `manifest_invalid`.
- Every JSON output checked with `tests.schema_check` against `init-1`.

### Amend (2026-12-24)

- [ ] 9.1 The AGENTS.md test follows amended CLI-INIT-AC03: an existing AGENTS.md gets the section appended (covers: CLI-INIT-AC03; reuse: `test_CLI_INIT_AC03_agents_section_shown` (plugin/cli/tests/test_init.py:771); code in INIT-AGENTS task 1.3)
