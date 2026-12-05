# Design: Find the project root and never open secret files (CLI-PROJECT)

## Approach

Two small modules, as named in the spec's `code` field and in
`plugin/cli/ARCHITECTURE.md`:

- `project.py` finds the root by walking up from the current folder until
  a folder holds `.specone/config.toml`, loads it with `tomllib`, and merges
  it over `DEFAULT_CONFIG = {"specs_dir": "specs/features"}`. `--root` is
  used as given, with no upward search. `cli.main` calls `load_project`
  once per command, with the command's `needs_config` flag.
- `secrets.py` holds the one denylist and the one file walker. `is_secret`
  matches the file name only (lower-cased, `fnmatch.fnmatchcase`). The
  walker uses `os.walk(followlinks=False)`, prunes ignored folders in
  place, drops secret names, and never opens a file (listing a folder does
  not open its files).

Only `specs_dir` gets a default now: no Step 1.1 AC reads any other key
(D0021). Later specs add their keys to `DEFAULT_CONFIG`.

Rejected: a `Config` dataclass with every brief setting (building ahead);
`pathlib.Path.rglob` (cannot prune ignored folders, so it walks
`node_modules`); matching the denylist against the full path (the spec
says file name only).

## Architecture

- **Components:** `project.py` (AC01, AC02), `secrets.py` (AC03). Both
  import only the standard library and `specone.command`.
- **Flow:** `cli.main` → `load_project(args.root or None, need_config=...)`
  → `find_root(Path.cwd())` when no `--root` → `load_config` → `Project`.
  Commands that walk files call `walk_files(project.root)`.
- **Data:** `Project(root: Path, config: dict[str, Any], has_config:
  bool)`, property `specs_dir`. `DENYLIST`, `IGNORED_DIRS` constants.
- **Interfaces:** exactly as in `plugin/cli/ARCHITECTURE.md`
  (project.py and secrets.py sections).
- **Errors and limits:**
  - No config and `need_config`: `UsageError` (exit 2), message `no
    .specone/config.toml found in <start> or any parent folder; run `specone
    init` first`.
  - `--root` that is not a folder: `UsageError`.
  - Invalid TOML: `SpeconeError` (exit 1) naming the file and tomllib's
    line/column message.
  - `specs_dir` not a string, or resolving outside the root: `SpeconeError`
    (exit 1).
  - The walker swallows `os.walk` errors (unreadable folders are skipped,
    default `onerror=None`).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/project.py` | New: `find_root`, `load_config`, `load_project`, `Project` | CLI-PROJECT-AC01, CLI-PROJECT-AC02 |
| `plugin/cli/src/specone/secrets.py` | New: `DENYLIST`, `IGNORED_DIRS`, `is_secret`, `walk_files` | CLI-PROJECT-AC03 |
| `plugin/cli/src/specone/cli.py` | Call `load_project` before `args.run` (if CLI-CORE did not already) | CLI-PROJECT-AC01, CLI-PROJECT-AC02 |
| `plugin/cli/tests/test_project.py` | New tests | CLI-PROJECT-AC01, CLI-PROJECT-AC02, CLI-PROJECT-AC03 |
| `plugin/cli/src/specone/secrets.py` | Git-aware `walk_files`: `git ls-files --cached --others --exclude-standard` (run with `cwd=root`), fallback walk skips hidden folders and `IGNORED_DIRS` (adds `out`, `coverage`, `.next`) | CLI-PROJECT-AC04 |
| `plugin/cli/tests/test_project.py` | `GitAwareWalkerAC04Test` | CLI-PROJECT-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `tomllib.load` / `TOMLDecodeError` | Python 3.11+ stdlib | Python docs (added in 3.11) |
| `os.walk(top, followlinks=False)` with in-place `dirnames` pruning | Python 3.11+ stdlib | Python docs |
| `fnmatch.fnmatchcase` | Python 3.11+ stdlib | Python docs |
| `contextlib.chdir` (tests only) | Python 3.11+ stdlib | Python docs (added in 3.11) |

## New dependencies

None.

## Tasks

### Phase 1: Project root

- [x] 1.1 Write failing tests: from `apps/web/src` the root is the folder with `.specone/config.toml`; `--root` wins; with no config and `need_config=False` the current folder is used with default config (covers: CLI-PROJECT-AC01)
- [x] 1.2 Write failing tests: no config anywhere → `load_project` raises exit 2 and `main` running a command that needs config exits 2 with `specone init` in the message, as JSON and as text (covers: CLI-PROJECT-AC02)
- [x] 1.3 Implement `project.py` and wire it into `cli.main` (covers: CLI-PROJECT-AC01, CLI-PROJECT-AC02)

### Phase 2: Secret denylist and walker

- [x] 2.1 Write failing tests: `DENYLIST` equals the exact 12 patterns; `is_secret` is true for every file in the AC and false for `config.py`; the walker never returns them, also inside `tests/`; patch `builtins.open` / `Path.open` to fail the test if any file is opened during the walk (covers: CLI-PROJECT-AC03)
- [x] 2.2 Implement `secrets.py` (covers: CLI-PROJECT-AC03)
- [x] 2.3 Run `make check` (covers: CLI-PROJECT-AC01, CLI-PROJECT-AC02, CLI-PROJECT-AC03)

### Phase 3: Git-aware walker

- [x] 3.1 Write failing tests: in a real git repo the walker returns exactly git's tracked plus untracked-not-ignored files, skips `.next/`, `dist/` and a nested worktree, follows `.gitignore` instead of the fixed list, lists only a subfolder root's own files, and still drops secrets and symlinks; outside git (or with no `git` on `PATH`) hidden folders and the fixed list are skipped (covers: CLI-PROJECT-AC04)
- [x] 3.2 Implement the git listing and the fallback walk in `secrets.py`. Git runs through raw `os.pipe` fds read with `os.read`, so no `open` call happens even for pipes or `os.devnull` (covers: CLI-PROJECT-AC04, CLI-PROJECT-AC03)

## Risks

- The module name `secrets` matches a stdlib module. It is only ever
  imported as `specone.secrets` (absolute imports), so nothing is shadowed;
  never run a file from inside `src/specone/` directly.
- Case-insensitive file systems (macOS): `is_secret` lower-cases names so
  `.ENV` is also denied (deny more, never less).
- Before CLI-VALIDATE exists, the AC02 end-to-end test needs a command that
  needs config; use the fake command pattern from `test_cli_core.py`
  (patch `cli.COMMANDS`) and add a real `validate` check in CLI-VALIDATE.

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| CLI-PROJECT-AC01 | `tests/test_project.py` | `test_CLI_PROJECT_AC01_root_found_from_subfolder` | unit |
| CLI-PROJECT-AC01 | `tests/test_project.py` | `test_CLI_PROJECT_AC01_root_flag_used_as_given` | unit |
| CLI-PROJECT-AC01 | `tests/test_project.py` | `test_CLI_PROJECT_AC01_no_config_needed_uses_current_folder` | unit |
| CLI-PROJECT-AC01 | `tests/test_project.py` | `test_CLI_PROJECT_AC01_defaults_and_file_values_merged` | unit |
| CLI-PROJECT-AC02 | `tests/test_project.py` | `test_CLI_PROJECT_AC02_no_config_exits_2_with_init_hint` | integration |
| CLI-PROJECT-AC02 | `tests/test_project.py` | `test_CLI_PROJECT_AC02_no_config_json_error_payload` | integration |
| CLI-PROJECT-AC03 | `tests/test_project.py` | `test_CLI_PROJECT_AC03_denylist_is_exact` | unit |
| CLI-PROJECT-AC03 | `tests/test_project.py` | `test_CLI_PROJECT_AC03_is_secret_names` | unit |
| CLI-PROJECT-AC03 | `tests/test_project.py` | `test_CLI_PROJECT_AC03_walker_skips_and_never_opens_secrets` | unit |
| CLI-PROJECT-AC03 | `tests/test_project.py` | `test_CLI_PROJECT_AC03_walker_skips_ignored_folders` | unit |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_repo_returns_tracked_and_untracked_not_ignored` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_repo_skips_ignored_and_nested_worktree` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_repo_follows_gitignore_not_fixed_list` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_repo_never_returns_secrets` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_walk_never_opens_files` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_git_subfolder_root_lists_only_its_files` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_non_git_folder_skips_hidden_and_build_folders` | unit |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_falls_back_when_git_not_installed` | integration |
| CLI-PROJECT-AC04 | `tests/test_project.py` | `test_CLI_PROJECT_AC04_fallback_returns_gitignored_folder_not_in_list` | integration |

Edge and failure cases covered beyond the ACs' main path:

- Invalid TOML exits 1 with the file name in the error.
- `specs_dir = "../outside"` exits 1.
- `--root` pointing at a missing folder exits 2.
- A symlinked folder is not followed.
