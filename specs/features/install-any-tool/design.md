# Design: Use specone from any AI tool (INSTALL-ANY-TOOL)

Scope: the three approved ACs, plus the two pieces the owner tied to them on
2026-12-01: `make dist` (D0029, the slim branch a submodule tracks) and the
portable launcher ([proposal item 2](../../../docs/proposals/2026-12-01-easy-on-every-platform.md),
approved). Sharing with others is a git submodule on the `dist` branch; no
package install, no new dependency. Host tools first: Spec Kit and
Superpowers, so specone must sit next to them without touching their files.

## Approach

1. **Root launcher (AC01).** The `specone` shell script at the specone root
   already runs `plugin/cli/bin/specone`. It gets two hardening fixes:
   `CDPATH= cd -- "$(dirname -- "$0")"` (a set `CDPATH` makes `cd` print a
   path and corrupts `here`), and a clear message plus exit 2 when
   `python3` is not on PATH, instead of the shell's "not found" (exit 127).
   No other change: `bin/specone` already checks Python 3.11 and uses
   `realpath`, so it works through a symlinked submodule path.
2. **Portable skills (AC02).** Agent Skills require `name` to equal the
   folder name, and D0028 names the portable copies `specone-<skill>` with
   `name` rewritten. So a plain link to `plugin/skills/spec/` would give a
   skill named `spec` in a folder `specone-spec`, which breaks the standard.
   specone therefore ships a generated portable tree at
   `plugin/cli/src/specone/templates/skills/specone-<skill>/` (all 13 skills,
   whole folder copied, only the `name:` line rewritten). It sits in the
   packaged templates like the common knowledge files (D0035), and a unit
   test keeps it equal to `plugin/skills/` (same pattern as the knowledge
   copy test). `make skills` regenerates it. Link targets are these
   folders, so a submodule update reaches every tool without running init
   again (spec Glossary, "Symlink").
3. **Placing skills (AC02, AC03).** New `tools.py` holds the tool table
   (name, project skills folder, source URL, date checked; spec
   Constraints) and plans one item per tool and skill:
   - `claude` → `.claude/skills/`; `codex`, `cursor`, `gemini`, `copilot`
     → `.agents/skills/` (all four read it; `docs/research/plugin-formats.md`
     section 3, read 2026-12-01; re-checked in task 0.1).
   - Target missing: `link` when the source folder is inside the project
     root (a relative symlink, so it works for teammates and after
     `git clone --recursive`); `copy` when `os.symlink` raises `OSError`,
     or when the source is outside the project (plugin cache or a checkout
     elsewhere), because an absolute link would break for everyone else
     and on every plugin update (owner question 1).
   - Target exists: `unchanged` when it is a symlink whose text equals the
     link specone would write, or a folder whose files equal the rendered
     copy byte for byte; otherwise `conflict`, left as is (AC03). A broken
     or foreign symlink, a plain file, or an edited or older copy is a
     conflict. The text report tells how to replace it (remove, run again).
   - Two tools that share a folder (`codex` and `cursor` both on
     `.agents/skills/`) write each path once; every tool still gets its
     own `{tool, path, method}` item with the method of that one write.
   - Only `specone-*` entries are ever looked at. Sibling entries (Spec Kit's
     `speckit-*` skills, a Superpowers link, team skills) are never read,
     changed or reported.
4. **`init --tools` wiring.** `init.py` adds `--tools <list>` and calls
   `tools.parse_tools` first, before detection or planning: an unknown or
   empty name raises `UsageError` (exit 2) naming the bad value and the
   valid names `claude, codex, cursor, gemini, copilot`, so nothing is
   written (AC02). Names are comma-separated, lower case, de-duplicated in
   input order. Without `--tools`, init places no skills (today's
   behaviour). With `--dry-run`, items are planned and reported, nothing
   is written. `specone.init/1` gains a `tools` array (always present,
   empty without `--tools`); the text report lists `linked`, `copied`,
   `unchanged` or `conflict` per path, then one-line tool notes where the
   docs need a setting (Gemini reads `AGENTS.md` only with
   `context.fileName`; VS Code Copilot with `chat.useAgentsMdFile`).
5. **Portable launcher (CLI-INIT-AC05, proposal item 2).** `.specone/bin/specone`
   already uses a path relative to itself when the running CLI is inside
   the project. Two gaps remain:
   - Init run by an specone *outside* the project (for example the owner's
     own checkout) in a project that has specone as a submodule writes an
     absolute launcher. New `find_project_cli(root)` reads `.gitmodules`
     (`path = ...` lines, simple parser, no git call) and returns the first
     `<path>/plugin/cli/bin/specone` that exists inside the root.
     `choose_launcher` order becomes: running CLI inside the project →
     relative; else an specone submodule in the project → relative to it;
     else plugin; else absolute (unchanged warning `launcher_absolute`).
   - An existing absolute launcher that still works is kept (CLI-INIT-AC03
     allows rewriting only a broken one). Init adds a warning
     `launcher_not_portable` with the fix:
     `rm .specone/bin/specone && tools/specone/specone init` (owner question 2).
   Git keeps mode 100755, and the relative `TARGET` resolves after
   `git clone --recursive`; a clone without `--recursive` already gets the
   launcher's "run `git submodule update --init --recursive`" hint. An
   end-to-end test proves this with real git (test plan).
6. **`make dist` (D0029).** New stdlib script `scripts/dist.py`, run by
   `make dist`:
   - **Select:** `specone`, `LICENSE`, `README.md`,
     `.claude-plugin/marketplace.json` and `plugin/**`, minus
     `plugin/cli/tests/**`, `plugin/cli/ARCHITECTURE.md`, `__pycache__/`,
     `*.pyc` and tool caches. `plugin/cli/pyproject.toml` stays (package
     metadata, read by Phase 3). A symlink in the selection is refused.
   - **HEAD has a commit:** read the selection from the commit, not the
     working tree (`git ls-tree -r -z HEAD`), so the dist commit really is
     "built from" it. Write the tree with a temporary index
     (`GIT_INDEX_FILE`, `git update-index --index-info` with the existing
     blob IDs and modes), `git write-tree`, then `git commit-tree` with the
     current `dist` tip as parent and the message
     `dist: build from <branch> <sha12>` plus a `Source-Commit: <sha>`
     trailer, then `git update-ref refs/heads/dist <new> <old>`
     (compare-and-swap). The user's index, working tree and checked-out
     branch are never touched. Same tree as the parent: no commit, "dist
     is up to date". `build/dist/` is also written from the commit's blobs
     for a look. Uncommitted changes under the selected paths are listed
     as "not in dist". It prints the push command for the owner and never
     pushes (D0009, D0029).
   - **HEAD has no commit** (specone today): build `build/dist/` from the
     working tree (same selection; `git ls-files --cached --others
     --exclude-standard` so ignored files stay out), then refuse the branch
     with exit 1 and: `specone dist: the dist branch is built from a commit,
     and HEAD has none yet. The tree is in build/dist/. Commit first, for
     example: git add -A && git commit -m "Initial commit", then run make
     dist again.`
   - Also refused (exit 1, nothing changed): not a git repo for the branch
     step, `dist` checked out in any worktree (`git worktree list
     --porcelain`), git missing, a git command failing (its stderr shown).
   - Tests and the manual check run on scratch repos only (temp folders in
     tests; a copy of specone under the session scratchpad for the real
     run), never on the specone repo.
7. **Host tools first (Spec Kit, Superpowers).** No adapter here (`specone
   adopt` is a later proposal). This feature only guarantees coexistence:
   the `specone-` prefix never clashes with `speckit-*` or Superpowers skill
   names, foreign entries in `.claude/skills/` and `.agents/skills/` are
   untouched, and an existing `AGENTS.md` (Spec Kit may write one) gets
   the "add this section" output, as today. Their exact folders are
   checked in their official docs in task 0.1 before the fixtures are
   written.

Rejected: linking `plugin/skills/<x>` directly (breaks the `name` rule);
rendering copies only at init time (every specone update would then turn
copies into conflicts, and links could not be used); building dist with
`git checkout --orphan` or `git worktree` (touches the user's checkout);
building dist from the working tree when a commit exists (the commit
message would lie); `git archive | tar` (needs safe extraction and loses
nothing over `ls-tree` + blobs); a `--force` flag for conflicts (AC03 says
no file is modified).

## Architecture

- **Components:** new `tools.py` (AC02, AC03); `init.py` gains `--tools`,
  `find_project_cli`, the `launcher_not_portable` warning and the `tools`
  payload key (AC01, AC02, CLI-INIT-AC05); generated
  `templates/skills/specone-*/` (AC02); root `specone` hardening (AC01); new
  `scripts/dist.py` and Makefile targets `dist` and `skills` (D0029, AC01).
  `tools.py` defines no `register`, so it is not a command; `init.py`
  imports it. It sits below `init.py` in the module map and imports only
  `command`.
- **Flow (`init --tools`):** `run` → `tools.parse_tools(args.tools)`
  (UsageError before anything) → `parse_app_args` → `detect` →
  `plan_init` (launcher via `find_project_cli`) → `tools.plan_tools(root,
  names, skills_dir)` → unless dry run: `apply_plan`, then
  `tools.apply_tools` (link falls back to copy per item on `OSError`) →
  `Result("specone.init/1", data, 0)`.
- **Flow (`make dist`):** `skills --check` (stale portable tree → exit 1)
  → select → HEAD commit? → tree from commit + branch update : tree from
  working tree + refusal.
- **Data:** `specone.init/1` adds
  `"tools": [{"tool": "codex", "path": ".agents/skills/specone-spec",
  "method": "link"}]` in tool order, then skill order (sorted);
  warning code enum adds `launcher_not_portable`.
- **Interfaces:**
  ```python
  # tools.py
  Method = Literal["link", "copy", "unchanged", "conflict"]

  @dataclass(frozen=True)
  class ToolTarget:
      name: str          # "codex"
      folder: str        # ".agents/skills"
      source: str        # docs URL
      checked: str       # "2026-12-01"

  TOOLS: tuple[ToolTarget, ...]
  def parse_tools(value: str) -> tuple[str, ...]        # UsageError, exit 2
  def portable_skills_dir() -> Path                     # templates/skills
  def render_portable(skill_dir: Path) -> dict[str, bytes]  # rel path -> bytes
  def plan_tools(root: Path, names: Sequence[str], skills_dir: Path) -> tuple[ToolItem, ...]
  def apply_tools(root: Path, items: Sequence[ToolItem],
                  symlink: Callable[..., None] = os.symlink) -> tuple[ToolItem, ...]

  # init.py
  def find_project_cli(root: Path) -> Path | None

  # scripts/dist.py
  def select(paths: Iterable[str]) -> list[str]         # pure
  def head_commit(repo: Path) -> str | None
  def build_tree(repo: Path, commit: str | None, out: Path) -> list[Entry]
  def update_branch(repo: Path, entries: Sequence[Entry], commit: str) -> str
  def main(argv: Sequence[str] | None = None) -> int     # "build" | "skills [--check]"
  ```
  `ToolItem` holds `tool`, `path`, `method` and the source folder.
  `render_portable` and `select` are pure, so tests call them directly.
- **Errors and limits:** unknown tool → exit 2, `specone.error/1`, nothing
  written; a write error → `SpeconeError` exit 1 (as init today); conflicts
  are not errors (exit 0, AC03). `dist.py` exits 0 on success or "up to
  date", 1 on refusal, 2 on bad arguments.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/tools.py` | New: tool table, parse, render, plan, apply | INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03 |
| `plugin/cli/src/specone/templates/skills/specone-*/` | New, generated portable skills (13 folders) | INSTALL-ANY-TOOL-AC02 |
| `plugin/cli/src/specone/init.py` | `--tools`, `tools` payload and text, `find_project_cli`, `launcher_not_portable` | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03, CLI-INIT-AC05 |
| `specone` (root launcher) | `CDPATH`-safe `cd`, missing `python3` message, exit 2 | INSTALL-ANY-TOOL-AC01 |
| `scripts/dist.py` | New: dist tree, dist branch, portable skill sync | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02 |
| `Makefile` | `dist`, `skills`; `lint`/`typecheck` also cover `scripts/` | INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/pyproject.toml` | mypy `files` and coverage `source` add `../../scripts` | INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/tests/test_tools.py` | New tests | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03 |
| `plugin/cli/tests/test_dist.py` | New tests for `scripts/dist.py` (owner question 4) | INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/tests/test_init.py` | Launcher tests for the submodule choice and warning | CLI-INIT-AC05 |
| `docs/schemas/init-1.schema.json` | `tools` array, `launcher_not_portable`; description names `--tools` | INSTALL-ANY-TOOL-AC02 |
| `docs/cli-json.md` | `specone.init/1` example with `tools` | INSTALL-ANY-TOOL-AC02 |
| `evals/install-any-tool/01..03-*.toml` | Setup uses `submodule add -b dist`; drop DRAFT note when run | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03 |
| `evals/install-any-tool/04-clone-recursive.toml` | New: commit, clone `--recursive`, launcher and links work | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02 |
| `evals/install-any-tool/05-alongside-host-tools.toml` | New: Spec Kit and Superpowers entries present, untouched | INSTALL-ANY-TOOL-AC03 |
| `plugin/cli/ARCHITECTURE.md` | Module map row for `tools.py`; init imports it | INSTALL-ANY-TOOL-AC02 |
| `README.md` | Install section: submodule on `dist`, `--tools`, per-tool folder, Gemini/Copilot setting | INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02 |
| `docs/research/plugin-formats.md` | Re-check date for section 3, Spec Kit and Superpowers folders | INSTALL-ANY-TOOL-AC02 |
| `CHANGELOG.md`, `docs/PROGRESS.md` | Entries | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `os.symlink(..., target_is_directory=True)`, `os.readlink`, `os.path.relpath`, `shutil.copytree`, `filecmp` | Python 3.11+ stdlib | Python docs |
| `subprocess.run` (git plumbing in `scripts/dist.py` and tests) | Python 3.11+ stdlib | Python docs |
| git `ls-tree -r -z`, `update-index --index-info`, `write-tree`, `commit-tree`, `update-ref <new> <old>`, `worktree list --porcelain`, `submodule add -b`, `clone --recursive`, `protocol.file.allow` | git 2.38+ (file protocol default changed in 2.38.1) | git docs; checked again in task 0.1 |
| Project skills folders per tool | docs read 2026-12-01 | `docs/research/plugin-formats.md` section 3; re-read in task 0.1 |
| Agent Skills `name` rule | agentskills.io specification | `docs/research/plugin-formats.md` section 2 |
| `specone.init.choose_launcher`, `launcher.tmpl`, `UsageError`, `error_payload` | this repo | `plugin/cli/src/specone/init.py`, `command.py` |

## New dependencies

None. git is already required for the submodule path; tests that need git
skip with a reason when it is missing.

## Tasks

### Phase 0: Facts

- [x] 0.1 Read the current official docs (CLAUDE.md rule 8) for Agent Skills, Claude Code skills, Codex, Cursor, Gemini CLI and Copilot skills folders, plus Spec Kit and Superpowers install layouts; record URLs and the date in `tools.TOOLS` and `docs/research/plugin-formats.md` (covers: INSTALL-ANY-TOOL-AC02)

### Phase 1: Portable skills

- [x] 1.1 Write failing tests: rendered copy rewrites only the `name:` line to `specone-<skill>`, keeps every other byte and every file of the folder; every rendered `name` meets the Agent Skills rule and equals its folder; the committed `templates/skills/` equals the render of `plugin/skills/` (covers: INSTALL-ANY-TOOL-AC02)
- [x] 1.2 Implement `render_portable`, `scripts/dist.py skills [--check]`, `make skills`; generate `templates/skills/` (covers: INSTALL-ANY-TOOL-AC02)

### Phase 2: Placing skills

- [x] 2.1 Write failing tests for `parse_tools`: valid list, duplicates, unknown and empty names raise `UsageError` listing all five names (covers: INSTALL-ANY-TOOL-AC02)
- [x] 2.2 Write failing tests for `plan_tools`/`apply_tools`: relative link per tool folder; `os.symlink` raising `OSError` gives `copy` with equal files; source outside the project gives `copy`; shared `.agents/skills` written once, one item per tool (covers: INSTALL-ANY-TOOL-AC02)
- [x] 2.3 Write failing tests for re-runs: link and copy report `unchanged`; changed file, plain file, foreign or broken symlink and edited copy report `conflict`; a tree snapshot (paths, bytes, mtimes, link texts) is unchanged; non-`specone-` siblings are never reported or touched (covers: INSTALL-ANY-TOOL-AC03)
- [x] 2.4 Implement `tools.py` (covers: INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)

### Phase 3: `init --tools`

- [x] 3.1 Update `init-1.schema.json` (`tools`, `launcher_not_portable`) (covers: INSTALL-ANY-TOOL-AC02)
- [x] 3.2 Write failing tests through `main(["init", "--tools", ..., "--json"])`: items `{tool, path, method}`, schema valid; `--tools vim` exits 2 with `specone.error/1` naming the five tools and writes no file at all (snapshot); `--dry-run` reports items and writes nothing; text report lines and Gemini/Copilot notes (covers: INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)
- [x] 3.3 Wire `--tools` into `init.register`/`run` (covers: INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)

### Phase 4: Launchers

- [x] 4.1 Write failing tests: root `specone` runs `--version` from another cwd, through a symlinked path and with `CDPATH` set; without `python3` on PATH it exits 2 with a message (covers: INSTALL-ANY-TOOL-AC01)
- [x] 4.2 Write failing tests: init run by a CLI outside the project with `.gitmodules` naming an specone submodule writes a relative launcher to it; `.gitmodules` naming a missing or non-specone path is ignored; a working absolute launcher is kept and gives `launcher_not_portable` with the fix command (covers: CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01)
- [x] 4.3 Implement the root launcher fixes, `find_project_cli`, the new `choose_launcher` order and the warning (covers: INSTALL-ANY-TOOL-AC01, CLI-INIT-AC05)

### Phase 5: `make dist`

- [x] 5.1 Write failing tests for `select`: includes the D0029 list, excludes tests, caches, `ARCHITECTURE.md`, docs, specs, evals, CI and dev files; a symlink is refused (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.2 Write failing tests on temp git repos: no commit → `build/dist/` built, exit 1, message names `git commit` and `make dist`, no `dist` ref; with a commit → `dist` created, tree equals the selection with modes (`specone` 100755), message names the source sha; second run → "up to date", no new commit; new main commit → `dist` gains one child commit; user's index, working tree and HEAD unchanged; `dist` checked out → refused; stale portable skills → refused (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.3 Implement `scripts/dist.py build` and `make dist`; add `scripts/` to lint, mypy and coverage (covers: INSTALL-ANY-TOOL-AC01)

### Phase 6: End to end

- [x] 6.1 Write the end-to-end test: temp specone repo with a commit → `make dist` equivalent → project `git -c protocol.file.allow=always submodule add -b dist <file url> tools/specone` → `tools/specone/specone init --tools claude,codex --json` exits 0 → commit → `git clone --recursive` to a second folder → `.specone/bin/specone --version` exits 0 there and every `specone-*` link resolves; clone without `--recursive` → launcher exit 2 with the submodule hint (covers: INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02)
- [x] 6.2 Update evals 01-03 (`-b dist`), add evals 04 and 05 (covers: INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)
- [x] 6.3 Manual check on a copy of specone in the session scratchpad: `git init`, commit, `make dist`, submodule into a copy of a fixture, `--tools claude,codex,cursor,gemini,copilot`, clone `--recursive` (covers: INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)
- [x] 6.4 Docs: README install section, `cli-json.md`, ARCHITECTURE, research note, CHANGELOG, PROGRESS (covers: INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02)
- [x] 6.5 Run `make check` and `specone validate INSTALL-ANY-TOOL --require-tests` (covers: INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02, INSTALL-ANY-TOOL-AC03)

## Build notes (2026-12-01)

- Built test-first: `tests/test_tools.py` (21 tests), 3 new tests in
  `tests/test_dist.py`, 1 in `tests/test_init.py`; red confirmed before code.
- `submodule_cli` (built in PLUGIN-BASE) is the `find_project_cli` of item 5.
  `skills_source` makes `--tools` link to the same specone the launcher runs,
  so an outside CLI with an specone submodule still gives relative links.
- `scripts/dist.py` keeps `--repo`; the action is a positional `build`
  (default) or `skills [--check]`. The stale check reads the committed
  blobs (one `git cat-file --batch`), or the working tree before the first
  commit.
- The root launcher also follows a symlink to itself (`readlink` loop).
- Eval file names: `04-dist-submodule-clone.toml` already existed from
  PLUGIN-BASE, so the new ones are `05-clone-recursive-links.toml` and
  `06-alongside-host-tools.toml`.
- Manual check 6.3 (scratch copy with one commit): `make dist` refused
  before the commit, then created `dist`; submodule `-b dist` in a copy of
  `python-flask`; `--tools` with all five tools gave 26 links (65 items),
  re-run 65 `unchanged`; `git clone --recursive` launcher and links work;
  a clone without `--recursive` exits 2 with the submodule hint;
  `claude plugin validate --strict` passes on the dist branch's `plugin/`.
- Not checked live: whether each AI tool lists the linked skills (needs
  Codex, Cursor, Antigravity and Copilot installed); steps in the
  PROGRESS open items.

## Review fixes (2026-12-01)

Fixer pass on the Step 1.4 reviews (plugin-docs, install, ux); no AC text
changed, tests cite INSTALL-ANY-TOOL-AC01 to AC03:

- `_plan_one` resolves the tool folder first: a symlinked `.agents` or
  `.claude` that leads outside the project gives `conflict` (and `_write`
  refuses it); a link with specone's text that no longer resolves is
  `conflict`; `relpath` across Windows drives is `conflict`, not a crash.
- `--tools "codex, cursor"` ignores spaces around names.
- `folder_files` never follows a symlink; `render_portable` refuses one,
  `copytree` keeps links as links; `make skills` and `make dist` refuse
  symlinks (`worktree_files`, mode `120000` entries), one line, no
  traceback.
- Portable skills ship each `${CLAUDE_PLUGIN_ROOT}/agents|templates/<f>`
  they name as `references/<f>` (Agent Skills `references/`), and the skill
  text names that path as the fallback; a missing file is refused.
- Warning `skills_duplicated` (init-1 schema) when `claude` is placed with
  `cursor` or `copilot`.
- `make dist`: message `dist: build from <branch> <sha12>`, `unchanged`
  names the tip's `Source-Commit`, uncommitted changes to shipped files are
  listed; README files on dist drop links to files that do not ship and
  `<!-- dist:skip -->` blocks.
- `bin/specone` sets `sys.dont_write_bytecode`, so a dist submodule stays
  clean; `.specone/bin/specone` is a sh / Python file with the Python 3.11
  message; the plugin launcher also reads `CLAUDE_CODE_PLUGIN_CACHE_DIR`.

## Risks

- **Copies go stale.** A `copy` item is never refreshed (AC03), so after an
  specone update a copied skill turns into `conflict`. Links do not have this
  problem, which is why links are preferred when specone is inside the
  project. Follow-up proposal: mark copies with a content hash in
  `metadata` and refresh unedited ones (owner question 3).
- **Tools that do not follow symlinked skill folders.** If task 0.1 finds a
  tool that ignores linked folders, that tool needs `copy`; AC02 has no
  `--copy` flag, so that would need a proposal.
- **Claude Code with the plugin and `--tools claude`.** Both
  `/specone:spec` (plugin) and `/specone-spec` (project skill) show up. The
  README says: plugin users skip `claude` in `--tools`.
- **Mentions of `/specone:<x>` inside skill text** read oddly in other tools.
  D0028 rewrites only `name`; each plugin skill now says (outside the
  shared blocks) that its `specone-<skill>` copy writes `/specone:<name>` as the
  skill `specone-<name>`, as `/specone:help` already did.
- **Cursor and Copilot also read `.claude/skills/`.** With `claude` plus
  `cursor` or `copilot` each skill shows twice; init warns
  `skills_duplicated`.
- **Symlinks on Windows clones** (`core.symlinks=false`) become text files.
  Windows is a non-goal in Phase 1; the copy fallback covers init on
  Windows, not a clone of links made elsewhere.
- **dist from a dirty tree.** Only committed content goes in; uncommitted
  changes to shipped files are listed (`note: uncommitted changes are not
  in dist: ...`) so nobody is surprised.
- **`make dist` needs git user identity** for `commit-tree`; git's error is
  shown as is.
- **Generated tree in `main`.** 13 extra folders; the sync test and `make
  dist` fail when they drift, so they cannot silently differ.
- Test files must not write sample AC IDs as literals in fixtures (CLI-TRACE
  design Risks).

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| INSTALL-ANY-TOOL-AC01 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_root_launcher_runs_cli_from_any_cwd` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_root_launcher_ignores_cdpath_and_symlinked_path` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_root_launcher_without_python_exits_2` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_submodule_init_clone_recursive` | e2e |
| INSTALL-ANY-TOOL-AC01 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_clone_without_recursive_gives_hint` | e2e |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_selection_matches_d0029` | unit |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_refused_without_commit` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_branch_created_from_head` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_rerun_up_to_date_then_child_commit` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_leaves_checkout_untouched` | integration |
| INSTALL-ANY-TOOL-AC01 | `tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_refused_when_checked_out_or_stale_skills` | integration |
| CLI-INIT-AC05 | `tests/test_init.py` | `test_CLI_INIT_AC05_outside_cli_prefers_project_submodule` | integration |
| CLI-INIT-AC05 | `tests/test_init.py` | `test_CLI_INIT_AC05_gitmodules_without_specone_ignored` | unit |
| CLI-INIT-AC05 | `tests/test_init.py` | `test_CLI_INIT_AC05_working_absolute_launcher_kept_with_warning` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_portable_name_rewritten_only` | unit |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_portable_tree_matches_plugin_skills` | unit |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_parse_tools_names_and_duplicates` | unit |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_each_tool_gets_documented_folder` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_symlink_failure_copies` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_source_outside_project_copies` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_shared_folder_written_once` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_json_items_match_schema` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_unknown_tool_exits_2_writes_nothing` | integration |
| INSTALL-ANY-TOOL-AC02 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC02_dry_run_writes_nothing` | integration |
| INSTALL-ANY-TOOL-AC03 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC03_rerun_reports_unchanged` | integration |
| INSTALL-ANY-TOOL-AC03 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC03_changed_target_is_conflict_and_untouched` | integration |
| INSTALL-ANY-TOOL-AC03 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC03_foreign_or_broken_link_is_conflict` | integration |
| INSTALL-ANY-TOOL-AC03 | `tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC03_host_tool_siblings_untouched` | integration |
| INSTALL-ANY-TOOL-AC01 | `evals/install-any-tool/01-submodule-launcher.toml` | `01-submodule-launcher` | e2e (eval, no agent) |
| INSTALL-ANY-TOOL-AC02 | `evals/install-any-tool/02-skills-per-tool.toml` | `02-skills-per-tool` | e2e (eval, no agent) |
| INSTALL-ANY-TOOL-AC03 | `evals/install-any-tool/03-safe-rerun.toml` | `03-safe-rerun` | e2e (eval, no agent) |
| INSTALL-ANY-TOOL-AC01, INSTALL-ANY-TOOL-AC02 | `evals/install-any-tool/04-clone-recursive.toml` | `04-clone-recursive` | e2e (eval, no agent) |
| INSTALL-ANY-TOOL-AC03 | `evals/install-any-tool/05-alongside-host-tools.toml` | `05-alongside-host-tools` | e2e (eval, no agent) |

Git tests set `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM` to an empty file,
author and committer through environment variables, and
`-c protocol.file.allow=always`; they run only in temp folders and skip
with a reason when git is missing. The evals run in Step 1.7 (runner);
until then they stay drafts.

Edge and failure cases covered beyond the ACs' main path:

- `--tools ""`, `--tools claude,,codex`, `--tools Claude` → exit 2.
- `--tools codex,codex` → one set of items.
- Target is a plain file named `specone-spec` → conflict.
- Link that points into a different specone location → conflict.
- `.claude/skills/` missing → created; existing folder with team skills → untouched.
- `.gitmodules` with quoted or indented `path` lines; a submodule path outside the root → ignored.
- Clone without `--recursive` → launcher exit 2 with the submodule hint.
- `make dist` with no commit, with `dist` checked out, with stale portable skills, with uncommitted changes, run twice.

## Open questions for the owner

Decided 2026-12-01 (owner accepted every recommendation): 1 copy; 2 keep and warn now, and the later upgrade is accepted too (PLUGIN-BASE design question 2, CLI-INIT-AC05); 3 `conflict` now, refresh-by-hash later; 4 front matter changed.

1. **Link or copy when specone is outside the project.** AC02 says "copied
   when a symlink fails". Recommended: also copy when the source is
   outside the project (plugin cache, a checkout elsewhere), since an
   absolute link fails for every teammate and after plugin updates. Yes?
2. **Working absolute launcher next to a new submodule.** CLI-INIT-AC03
   allows rewriting only a broken launcher. Recommended now: keep it and
   warn `launcher_not_portable` with the fix command; later, if wanted, a
   proposal to let init rewrite an specone-written absolute launcher.
3. **Stale copies.** Recommended now: `conflict` as AC03 says; later a
   proposal to refresh unedited copies (hash in `metadata`).
4. **Spec front matter.** Add `scripts/dist.py` to `code:` and
   `plugin/cli/tests/test_dist.py` to `tests:` of INSTALL-ANY-TOOL
   (no AC text change) so trace sees the dist tests. Recommended: yes.
