# Design: Claude Code plugin: install, bundled CLI, status, next step (PLUGIN-BASE)

## Host plan

None.

## Approach

Most of the plugin already exists as drafts (`plugin/.claude-plugin/plugin.json`,
`.claude-plugin/marketplace.json`, 13 skills, 7 agents, `plugin/cli/`, the
root `./specone` launcher, `evals/install/`). This step turns the drafts into
checked files, adds the missing tests, and builds the two install pieces
the owner approved for sharing specone with others: the slim `dist` branch
(D0029) and the portable launcher (proposal
`docs/proposals/2026-12-01-easy-on-every-platform.md` item 2). Owner
decisions of 2026-12-01: sharing with others is a git submodule on the
`dist` branch (no pip/uv, no new dependency); host tools first are Spec Kit
and Superpowers.

1. **Plugin and marketplace files (AC01).** Keep the D0028 layout:
   marketplace at the repo root with `"source": "./plugin"`, manifest at
   `plugin/.claude-plugin/plugin.json`, components at the plugin root. The
   official docs were re-read on 2026-12-01 (`plugins-reference`, served as
   "Plugin manifest reference", and `plugin-marketplaces`); they match
   `docs/research/plugin-formats.md` and add two facts used here: Claude
   Code fetches only the submodules inside the plugin folder (v2.1.295+),
   and `engines` must be left out to keep Claude Code before v2.1.323
   working, so the manifest gets no `engines`. No `bin/` folder in the
   plugin (claude.ai and Cowork refuse plugins with one), and no `hooks/`
   in Step 1.4. Unit tests check the JSON fields the docs require; the
   authoritative check is `claude plugin validate ./plugin --strict` and
   `claude plugin validate .`, run by a test when `claude` is on PATH and
   by `make plugin-check` (not in CI: CI has no `claude`).
2. **CLI inside the plugin, Python checked first (AC02).** Skills call
   `"${CLAUDE_PLUGIN_ROOT}/cli/bin/specone"` (shared block `find-cli`; the
   variable is substituted in the Markdown body and is not in the Bash
   environment). With Python 3.10 the script already exits non-zero with
   "specone needs Python 3.11 or newer (found 3.10)" (CLI-CORE-AC01). With
   no `python3` at all, `#!/usr/bin/env python3` fails with an `env`
   error that does not name 3.11. Fix: `plugin/cli/bin/specone` becomes a
   POSIX-sh / Python polyglot. Its first lines are shell that checks
   `command -v python3` and, when missing, prints "specone needs Python 3.11
   or newer (found none); get it at https://www.python.org/downloads/" and
   exits 2; otherwise it runs `exec python3 "$0" "$@"`. Python reads the
   same lines as a string literal, so `python3 plugin/cli/bin/specone` (used
   by the project launcher and the mass runner) keeps working. The root
   `./specone` launcher gets the same check. The `python-check` block then
   finds the right message in both cases. The model never writes a file
   before this check (block order in every skill).
3. **Portable skills (AC03).** One test reads every `SKILL.md` with the
   CLI's own `specone.frontmatter` parser and checks the Agent Skills rules:
   `name` is 1-64 chars of `[a-z0-9-]`, no leading, trailing or double
   hyphen, equal to the folder; `description` 1-1024 chars; optional
   `license`, `compatibility` (1-500 chars), `metadata` (string to string),
   `allowed-tools`; Claude Code extras (`argument-hint`, `user-invocable`)
   are allowed because other tools ignore unknown fields. Every skill must
   have the heading `## Without subagents or hooks` (stricter than the AC,
   which asks it only of skills that use them; one rule is simpler to test
   and all 13 drafts already have it).
4. **`/specone:status` (AC04).** The skill shows `specone status --json` as a
   table. Ordering is deterministic logic, so it moves into the CLI
   (CLAUDE.md rule 7): `status_rows` returns rows with `waiting_for !=
   "none"` first, then the rest, each group sorted by ID. CLI-WORKFLOW-AC06
   does not fix an order, so this needs no AC change. The skill then says
   "keep the CLI's order" instead of sorting by itself. "No specs yet" and
   the `finish-command` block are already in the draft.
5. **Install eval (AC05).** `evals/install/05-first-spec-budget.toml`
   exists. It installs from a git source (D0028 item 5), so it needs an
   specone commit: the runner clones a scratch copy with one commit. It runs
   only after SKILL-INIT and SKILL-SPEC are built (spec Constraints).
6. **Shared skill blocks (AC06).** Already tested
   (`test_plugin_files.py`, four tests). No change.
7. **Slim `dist` branch, `make dist` (D0029; serves INSTALL-ANY-TOOL-AC01).**
   A stdlib script `scripts/dist.py`, run by `make dist`:
   - **Which files.** Allowlist: `specone`, `LICENSE`, `README.md`,
     `.claude-plugin/marketplace.json`, `plugin/**`; then drop
     `plugin/cli/tests/**`, `plugin/cli/ARCHITECTURE.md`, `__pycache__/`
     and `*.pyc`. One pure function `in_dist(path)` holds the rule.
   - **Source.** With a commit, the files come from `HEAD` (`git ls-tree
     -r -z HEAD`), never from the working tree, so the branch names the
     exact `main` commit it was built from. Without a commit, the tree is
     built from `git ls-files -z --cached --others --exclude-standard`
     (respects `.gitignore`), for preview only.
   - **Tree.** Written to `build/dist/` (already ignored by `/build/`),
     emptied first. With a commit: `git archive <dist tree>` unpacked by
     `tarfile` with `filter="data"`; without: `shutil.copy2`. File modes
     are kept (`specone` and `plugin/cli/bin/specone` stay 0755).
   - **Branch (only with a commit).** Git plumbing with a temporary index
     (`GIT_INDEX_FILE` in a temp folder): `read-tree --empty`,
     `update-index --index-info` with the filtered `mode sha\tpath` lines,
     `write-tree`, `commit-tree -p <old dist tip>` with the message
     `dist: build of main <short sha>` and trailer `Source-Commit: <sha>`,
     then `update-ref refs/heads/dist <new> <old>` (compare-and-swap). The
     working tree, the user's index and `HEAD` are never touched. When the
     new tree equals the tip's tree, no commit is made (`unchanged`). It
     never pushes (D0029: publishing is the owner's action); it prints the
     push command.
   - **Refusals.** No commit: the tree is still built, then exit 1 with
     "make dist: HEAD has no commit yet, so the dist branch was not
     created. The slim tree is in build/dist/. Commit first, then run
     make dist again: git add -A && git commit -m \"chore: first
     commit\"". A `dist` branch whose tip has no `Source-Commit:` trailer
     (made by hand): exit 1, nothing changed (D0029: generated, never
     edited). Not a git repo: exit 2. No git identity: the `commit-tree`
     error is shown, exit 1.
   Rejected: `git worktree` + checkout of an orphan branch (touches the
   file system outside `build/`, slower, leaves state on failure);
   `git subtree split` (keeps only one folder, D0029 needs root files too);
   building from the working tree when a commit exists (dist would not
   match the commit it names).
8. **Portable launcher (proposal item 2, approved; CLI-INIT-AC05).**
   `choose_launcher` already writes a `relative` launcher when the running
   CLI is inside the project, which is the case for
   `tools/specone/specone init`, so the launcher works after `git clone
   --recursive`. Two gaps close:
   - **A submodule is preferred over an outside CLI.** When the running CLI
     is outside the project (a developer's own checkout, or the plugin
     cache) and `.gitmodules` lists a path that holds
     `plugin/cli/bin/specone` and a root `specone`, init writes a `relative`
     launcher to that copy. Order: running CLI inside the project, specone
     submodule, plugin, absolute. `.gitmodules` is read with a small
     regex for `path = <value>` lines (git config syntax; no `git`
     subprocess, so it also works in a plain copy).
   - **An old absolute launcher is upgraded.** A specone-written launcher
     (`# specone-launcher: 1`) in `absolute` mode is rewritten to `relative`
     (reported `updated`) when a relative choice now exists. This is the
     case of both pilot repos. **Needs the owner:** CLI-INIT-AC03 says the
     only files ever rewritten are a broken launcher and the knowledge
     `mode` line, so this item is built only after the AC text change is
     approved (D0034). Until then it is reported as a warning
     (`launcher_absolute`, which exists) with the command to fix it
     (`rm .specone/bin/specone && tools/specone/specone init`).
   The launcher must be committed: `.specone/.gitignore` ignores only
   `*.lock`, and git keeps the 0755 mode.
9. **Host tools first (Spec Kit, Superpowers).** In this spec only
   coexistence matters: plugin skills are namespaced (`/specone:*`), so they
   never clash with Superpowers skills or Spec Kit's `/speckit.*`
   commands. `specone adopt` and the host integrations named in ROADMAP 1.4
   have no spec yet; they are out of scope here (owner question 3).

## Architecture

- **Components:**
  - `plugin/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
    (AC01): fields checked, no change expected beyond what validate asks.
  - `plugin/cli/bin/specone` (AC02): sh / Python polyglot.
  - `specone` (root launcher): same Python check (AC02, INSTALL-ANY-TOOL-AC01).
  - `plugin/skills/status/SKILL.md` (AC04): drop the DRAFT line, keep the
    CLI order.
  - `plugin/cli/src/specone/status.py` (AC04): row order.
  - `plugin/cli/src/specone/init.py` (CLI-INIT-AC05, proposal item 2):
    `submodule_cli`, new order in `choose_launcher`, absolute-to-relative
    upgrade behind the owner's answer.
  - `scripts/dist.py` (D0029): new, dev tooling, not shipped in `dist`.
- **Flow (`make dist`):** `main` → `repo_root` (exit 2 outside git) →
  `head_commit` → `source_entries(repo, commit)` → filter `in_dist` →
  `write_tree(build/dist)` → no commit: refuse (exit 1) → `dist_tip` and
  its trailer check → `commit_dist` → print result and the push command.
- **Interfaces:**
  ```python
  # scripts/dist.py
  DIST_BRANCH = "dist"
  OUT_DIR = Path("build/dist")
  @dataclass(frozen=True)
  class Entry:
      mode: str            # "100644" | "100755" | "120000"
      path: str            # repo-relative POSIX path
      sha: str | None      # blob sha from HEAD, None for a working-tree file
  def in_dist(path: str) -> bool
  def head_commit(repo: Path) -> str | None
  def source_entries(repo: Path, commit: str | None) -> list[Entry]
  def write_tree(repo: Path, entries: Sequence[Entry], out: Path, commit: str | None) -> None
  def commit_dist(repo: Path, commit: str, entries: Sequence[Entry]) -> DistResult
      # DistResult(action: Literal["created", "updated", "unchanged"], tip: str)
  def main(argv: Sequence[str] | None = None) -> int   # 0 ok, 1 refused, 2 setup error

  # plugin/cli/src/specone/init.py
  def submodule_cli(root: Path) -> Path | None
  def choose_launcher(root: Path, cli_bin: Path, env: Mapping[str, str]) -> Launcher  # new order

  # plugin/cli/src/specone/status.py
  def status_rows(project: Project) -> list[dict[str, Any]]   # waiting first, then by ID
  ```
- **Errors and limits:** `scripts/dist.py` runs git with list arguments
  (no shell), `check=True`, and turns `CalledProcessError` into one
  message line. It deletes only inside `build/dist/` (resolved path must
  be under the repo's `build/`). It never pushes, never checks out, never
  writes the user's index.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/.claude-plugin/plugin.json` | Keep; add `repository` only when the GitHub URL exists (D0009) | PLUGIN-BASE-AC01 |
| `.claude-plugin/marketplace.json` | Keep; fix whatever `validate --strict` reports | PLUGIN-BASE-AC01 |
| `plugin/cli/bin/specone` | sh / Python polyglot: missing `python3` message with 3.11 and the link | PLUGIN-BASE-AC02, CLI-CORE-AC01 |
| `specone` | Same missing-Python check before `exec python3` | PLUGIN-BASE-AC02, INSTALL-ANY-TOOL-AC01 |
| `plugin/skills/status/SKILL.md` | Remove DRAFT line; "keep the CLI's order" | PLUGIN-BASE-AC04 |
| `plugin/skills/*/SKILL.md` | Only if the AC03 test finds a field breaking the rules | PLUGIN-BASE-AC03 |
| `plugin/cli/src/specone/status.py` | Rows: waiting first, then by ID | PLUGIN-BASE-AC04 |
| `plugin/cli/src/specone/init.py` | `submodule_cli`, launcher order; absolute-to-relative upgrade after owner OK | CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/tests/test_plugin_files.py` | Add AC01 to AC04 tests | PLUGIN-BASE-AC01, PLUGIN-BASE-AC02, PLUGIN-BASE-AC03, PLUGIN-BASE-AC04 |
| `plugin/cli/tests/test_workflow.py` | Status order test | PLUGIN-BASE-AC04 |
| `plugin/cli/tests/test_init.py` | Submodule launcher tests | CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/tests/test_dist.py` | New: `scripts/dist.py` tests in temp git repos | INSTALL-ANY-TOOL-AC01 |
| `scripts/dist.py` | New: build `build/dist/`, commit `dist` branch | INSTALL-ANY-TOOL-AC01 |
| `Makefile` | `dist` and `plugin-check` targets; `lint`/`format` also cover `scripts/` | INSTALL-ANY-TOOL-AC01, PLUGIN-BASE-AC01 |
| `plugin/cli/pyproject.toml` | mypy `files` and coverage `source` add `../../scripts` | INSTALL-ANY-TOOL-AC01 |
| `evals/install/02-cli-inside-plugin.toml` | Drop the DRAFT line when run; no logic change | PLUGIN-BASE-AC02 |
| `evals/install/05-first-spec-budget.toml` | `{specone_git_url}` = scratch clone with one commit | PLUGIN-BASE-AC05 |
| `evals/install-any-tool/04-dist-submodule-clone.toml` | New: dist branch as submodule, init, `git clone --recursive`, launcher runs | INSTALL-ANY-TOOL-AC01, CLI-INIT-AC05 |
| `README.md`, `plugin/README.md` | Install: plugin path; submodule path `git submodule add -b dist <url> tools/specone`, commit `.gitmodules` and `.specone/`, teammates `git clone --recursive` | PLUGIN-BASE-AC01, INSTALL-ANY-TOOL-AC01 |
| `CHANGELOG.md`, `plugin/cli/ARCHITECTURE.md`, `docs/PROGRESS.md` | Unreleased entry, module notes, step status | all above |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Claude Code plugin manifest (`name` required; `version`, `description`, `author` warned if missing; `./` paths, no `..`; no `bin/` for claude.ai/Cowork; `engines` breaks < v2.1.323) | Claude Code 2.1.326 on this machine | code.claude.com/docs/en/plugins-reference, read 2026-12-01 |
| `marketplace.json` (`name`, `owner.name`, `plugins[].name/source`; relative source from the marketplace root; entry name = manifest name; only submodules inside the plugin are fetched, v2.1.295+) | same | code.claude.com/docs/en/plugin-marketplaces, read 2026-12-01 |
| `${CLAUDE_PLUGIN_ROOT}` substituted in skill Markdown, not in the Bash env | same | plugins-reference "Where each variable resolves", read 2026-12-01 |
| `claude plugin validate <path> [--strict]` | same | plugins-reference, plugin-marketplaces |
| Agent Skills fields | agentskills.io specification | `docs/research/plugin-formats.md` section 2 (2026-12-01) |
| `git ls-tree -r -z`, `ls-files -z --cached --others --exclude-standard`, `read-tree --empty`, `update-index --index-info`, `write-tree`, `commit-tree -p`, `update-ref <ref> <new> <old>`, `archive`, `submodule add -b`, `clone --recursive` | git 2.54.0 here; all exist since git 2.x | git man pages |
| `tarfile.TarFile.extractall(filter="data")` | Python 3.11.4+ / 3.12 | Python docs; fallback without `filter` on older 3.11 patch releases, paths checked by hand |
| `subprocess.run`, `shutil.copy2`, `tempfile`, `os.chmod` | Python 3.11+ stdlib | Python docs |
| `specone.frontmatter`, `specone.secrets.DENYLIST`, `specone.init.choose_launcher` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None. (`claude` is used by a test only when on PATH; skipped otherwise.)

## Tasks

### Phase 1: Plugin files and skills

- [x] 1.1 Write failing tests: marketplace `name`, `owner.name`, one entry `specone` with `source` `./plugin`; manifest `name` `specone` equals the entry, has `version`, `description`, `author.name`, no `..` or absolute paths, no `bin/` folder, no `CLAUDE.md` in `plugin/`; when `claude` is on PATH, `claude plugin validate ./plugin --strict` and `claude plugin validate .` exit 0 (covers: PLUGIN-BASE-AC01)
- [x] 1.2 Fix the manifest or marketplace if 1.1 fails; add `make plugin-check` (covers: PLUGIN-BASE-AC01)
- [x] 1.3 Write failing tests: every `SKILL.md` meets the Agent Skills field rules and has `## Without subagents or hooks` (covers: PLUGIN-BASE-AC03)
- [x] 1.4 Fix any skill front matter 1.3 finds (covers: PLUGIN-BASE-AC03)

### Phase 2: CLI inside the plugin, Python check

- [x] 2.1 Write failing tests: `sh plugin/cli/bin/specone --version` with a PATH that has no `python3` exits 2 and prints "Python 3.11" and https://www.python.org/downloads/, writing no file; `python3 plugin/cli/bin/specone --version` still prints `specone <version>`; the same for the root `./specone`; a copy of `plugin/` in a temp folder (no checkout on PATH) runs `--version` from that copy (covers: PLUGIN-BASE-AC02, CLI-CORE-AC01)
- [x] 2.2 Make `plugin/cli/bin/specone` an sh / Python polyglot and add the check to `./specone` (covers: PLUGIN-BASE-AC02)

### Phase 3: /specone:status

- [x] 3.1 Write failing tests: `status_rows` puts rows with `waiting_for` other than `none` first, then the rest, each by ID; `specone status --json` with no specs gives `specs: []` (covers: PLUGIN-BASE-AC04)
- [x] 3.2 Write failing tests on the status skill text: runs `specone status --json`, shows ID, state, lane, `tested_acs`/`acs`, `waiting_for`, says "No specs yet", keeps the CLI order, ends with `finish-command`, has no DRAFT line (covers: PLUGIN-BASE-AC04)
- [x] 3.3 Order rows in `status.py`; update the status skill (covers: PLUGIN-BASE-AC04)

### Phase 4: Portable launcher

- [x] 4.1 Write failing tests: CLI running from outside the project, project with `.gitmodules` `path = tools/specone` holding `plugin/cli/bin/specone` and `specone` → `relative` launcher with target `../../tools/specone/plugin/cli/bin/specone`; a `.gitmodules` path without specone is ignored; a malformed `.gitmodules` falls back to the old choice; running CLI inside the project still wins (covers: CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01)
- [x] 4.2 Write a failing integration test in a temp folder: specone copy committed as a git repo, project adds it with `git -c protocol.file.allow=always submodule add`, runs `tools/specone/specone init --json`, commits; `git clone --recursive` into a second folder; there `.specone/bin/specone --version` exits 0 and the launcher text holds no absolute path (covers: CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01)
- [x] 4.3 Implement `submodule_cli` and the new order in `choose_launcher` (covers: CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01)
- [ ] 4.4 Only after the owner approves the CLI-INIT-AC03 text change: failing test, then rewrite a specone-written `absolute` launcher to `relative` and report `updated` (covers: CLI-INIT-AC03, CLI-INIT-AC05)

### Phase 5: make dist

- [x] 5.1 Write failing tests for `in_dist`: the allowlist; `plugin/cli/tests/`, `ARCHITECTURE.md`, `__pycache__`, `*.pyc`, `docs/`, `specs/`, `evals/`, `.github/`, `Makefile`, `CLAUDE.md` are out (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.2 Write failing tests in a temp repo with no commit: `main` exits 1, the message names "no commit" and the exact `git add -A && git commit` command, `build/dist/` holds the slim tree, no `dist` ref exists, `git status` output is unchanged (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.3 Write failing tests in a temp repo with a commit: first run creates `refs/heads/dist` whose tree is exactly the filtered `HEAD` tree with modes kept and whose message has `Source-Commit: <HEAD sha>`; a second run is `unchanged` (no new commit); after a new `main` commit the run is `updated` with the old tip as parent; uncommitted edits are not in the branch; `HEAD`, the index and the working tree are unchanged; nothing is pushed (no remote is contacted) (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.4 Write failing tests: a hand-made `dist` branch (no trailer) is refused with exit 1 and left as is; outside git exits 2 (covers: INSTALL-ANY-TOOL-AC01)
- [x] 5.5 Write a failing integration test: the dist branch added as a submodule with `-b dist` at `tools/specone`, `tools/specone/specone init --json` exits 0 and writes a relative launcher (covers: INSTALL-ANY-TOOL-AC01, CLI-INIT-AC05)
- [x] 5.6 Implement `scripts/dist.py`, the `make dist` target and the lint/mypy/coverage paths (covers: INSTALL-ANY-TOOL-AC01)

### Phase 6: Evals, docs, checks

- [x] 6.1 Write `evals/install-any-tool/04-dist-submodule-clone.toml` (no agent) (covers: INSTALL-ANY-TOOL-AC01, CLI-INIT-AC05)
- [x] 6.2 Point `evals/install/05-first-spec-budget.toml` at a scratch clone with one commit; run it only after SKILL-INIT and SKILL-SPEC are built (covers: PLUGIN-BASE-AC05). Done: the scenario points at a scratch bare clone; the live run is pending (manual, needs Claude Code)
- [ ] 6.3 new pattern: a manual end-to-end check, no code to reuse. Manual check in a scratch copy under a temp scratch folder (the specone repo has no commit): copy the repo without `.venv`, commit there with a throwaway identity, `make dist`, add the `dist` branch as a submodule to a copy of a fixture, init, `git clone --recursive`, run the launcher; `claude plugin marketplace add` the scratch clone, `/plugin install specone@specone`, `/specone:status` (covers: PLUGIN-BASE-AC01, PLUGIN-BASE-AC02, PLUGIN-BASE-AC04, INSTALL-ANY-TOOL-AC01). Partly done 2026-12-01: commit, `make dist` (created, unchanged, updated), submodule `-b dist`, init (relative launcher), `git clone --recursive`, launcher runs, `claude plugin validate --strict` passes on the dist plugin and marketplace. Open (manual, changes the user's Claude Code settings): the marketplace add / install / `/specone:status` steps
- [x] 6.4 In the real repo, run `make dist` once and check the refusal text (writes only `build/dist/`) (covers: INSTALL-ANY-TOOL-AC01)
- [x] 6.5 README install section, `plugin/README.md`, CHANGELOG, ARCHITECTURE, PROGRESS (covers: PLUGIN-BASE-AC01, INSTALL-ANY-TOOL-AC01)
- [x] 6.6 Run `make check`, `specone validate PLUGIN-BASE --require-tests`, the mass runner (covers: PLUGIN-BASE-AC01, PLUGIN-BASE-AC02, PLUGIN-BASE-AC03, PLUGIN-BASE-AC04, PLUGIN-BASE-AC06)

### Amend (2026-12-23)

- [x] 7.1 reuse: the existing launcher tests (plugin/cli/tests/test_cli_core.py, test_launcher): the launcher's Python search (python3.x, python, py -3, at least 3.11) and the exit-2 install message, in plugin/cli/bin/specone, its .cmd and the project launcher template (covers: PLUGIN-BASE-AC02)
- [x] 7.2 reuse: USER_COMMANDS (plugin/cli/src/specone/cli.py:112): accept removed and waive owner-only, help lists commands only (covers: PLUGIN-BASE-AC07)

## Risks

- **Polyglot launcher.** An sh / Python file is unusual. Mitigation: a
  comment at the top says why; tests run it both as `sh` and as
  `python3`; ruff and mypy do not check it (no `.py` suffix), as today.
  Rejected alternative: a separate `specone.sh`, which would change the
  frozen `find-cli` block.
- **AC05 needs a commit and a git-source install.** A local-path
  marketplace loads in place and does not prove the CLI is copied
  (D0028). The docs do not say whether a `file://` git URL works as a
  marketplace source; if not, the eval uses a local bare repo served by
  `git daemon` in the scratchpad, or waits for the GitHub URL (D0009).
- **`claude plugin validate` in CI.** CI has no `claude`, so the validate
  test is skipped there; the JSON field tests still run. The owner may
  want a CI step later (new tool on the runner, needs approval).
- **Dist README links.** The root `README.md` links to `docs/`, which is
  not in `dist`. Links break on the branch only; the README should link
  with full URLs once the GitHub URL exists.
- **Status order moves into CLI code owned by CLI-WORKFLOW.** No AC text
  changes (AC06 fixes fields, not order); the test cites PLUGIN-BASE-AC04.
- **`scripts/` is a new top-level folder.** It keeps dev tooling out of
  the shipped CLI (D0029: no dev tooling in `dist`). Alternative: put the
  builder in `evals/` like the mass runner, but then it is outside
  `make check`.
- **Superpowers alongside.** Superpowers skills trigger on descriptions
  such as planning and TDD and may compete with specone descriptions. No AC
  covers this; a later eval belongs to the host-integration spec.
- **No Windows launcher** (INSTALL-ANY-TOOL non-goal; proposal item 1
  still open).

## Test plan (QA)

| AC | Test file | Test name | Kind (unit / integration / e2e) |
|---|---|---|---|
| PLUGIN-BASE-AC01 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC01_marketplace_lists_specone_from_plugin_folder` | unit |
| PLUGIN-BASE-AC01 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC01_manifest_fields_and_paths` | unit |
| PLUGIN-BASE-AC01 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC01_claude_plugin_validate_strict` (skipped without `claude`) | integration |
| PLUGIN-BASE-AC01 | `evals/install/01-plugin-install.toml` | `/specone:status` listed, validate exit 0 | e2e |
| PLUGIN-BASE-AC02 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC02_cli_runs_from_copied_plugin_folder` | integration |
| PLUGIN-BASE-AC02 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC02_missing_python_names_311_and_link` | integration |
| PLUGIN-BASE-AC02 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC02_launcher_still_runs_under_python` | integration |
| PLUGIN-BASE-AC02 | `evals/install/02-cli-inside-plugin.toml`, `03-python-missing.toml`, `04-python-too-old.toml` | CLI from cache path; message and link; no file written | e2e |
| PLUGIN-BASE-AC03 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC03_skill_fields_follow_agent_skills` | unit |
| PLUGIN-BASE-AC03 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC03_every_skill_works_without_subagents_or_hooks` | unit |
| PLUGIN-BASE-AC04 | `plugin/cli/tests/test_workflow.py` | `test_PLUGIN_BASE_AC04_status_rows_waiting_first_then_by_id` | unit |
| PLUGIN-BASE-AC04 | `plugin/cli/tests/test_plugin_files.py` | `test_PLUGIN_BASE_AC04_status_skill_uses_cli_and_finishes` | unit |
| PLUGIN-BASE-AC04 | `evals/status/` (new, when the runner exists) | table, "No specs yet", one next step | e2e |
| PLUGIN-BASE-AC05 | `evals/install/05-first-spec-budget.toml` | 3 commands, 5 minutes, git source | e2e |
| PLUGIN-BASE-AC06 | `plugin/cli/tests/test_plugin_files.py` | four existing `test_PLUGIN_BASE_AC06_*` tests | unit |
| CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_submodule_preferred_over_outside_cli` | unit |
| CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_launcher_works_after_clone_recursive` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_file_rule` | unit |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_refused_without_commit` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_branch_from_head_names_source` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_rerun_unchanged_then_updated` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_never_touches_worktree_index_or_head` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_hand_made_dist_branch_refused` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_submodule_runs_init` | integration |
| INSTALL-ANY-TOOL-AC01, CLI-INIT-AC05 | `evals/install-any-tool/04-dist-submodule-clone.toml` | submodule `-b dist`, init, clone `--recursive`, launcher runs | e2e |

Git tests run in `tempfile` folders with `GIT_AUTHOR_*`/`GIT_COMMITTER_*`,
`GIT_CONFIG_GLOBAL=/dev/null` and `protocol.file.allow=always` set per
command, never in the specone repo. Test files build sample AC IDs from parts
(CLI-TRACE design Risks).

Edge and failure cases covered beyond the ACs' main path:

- `python3` missing; Python 3.10; Python fine but run as `python3 bin/specone`.
- Skill `name` with uppercase, `--`, or not equal to its folder.
- Status with no specs; all specs waiting; none waiting.
- `.gitmodules` with a non-specone submodule, with quotes, malformed.
- `make dist`: no commit; second run unchanged; hand-made `dist` branch;
  outside git; no git identity; dirty working tree (not in the branch).

## Owner questions

Decided 2026-12-01 (owner accepted every recommendation): 1 INSTALL-ANY-TOOL-AC04/AC05 added; 2 CLI-INIT-AC03/AC05 changed; 3 done as ADOPT, HOST-SPECKIT, HOST-SUPERPOWERS (ACs approved); 4 `scripts/` (used).

1. `make dist` and the portable launcher have no AC of their own; tests
   cite INSTALL-ANY-TOOL-AC01 and CLI-INIT-AC05. Recommended: add
   INSTALL-ANY-TOOL-AC04 "Slim dist branch" (refuses without a commit,
   names its source commit, never pushes) and AC05 "Portable launcher"
   (works after `git clone --recursive`).
2. Upgrading an existing absolute launcher to relative changes
   CLI-INIT-AC03 ("only files ever rewritten"). Recommended: yes, for
   specone-written `absolute` launchers only; until then init warns.
3. `specone adopt` and the Spec Kit / Superpowers integrations (ROADMAP 1.4)
   have no spec. Recommended: one new spec, HOST-ADOPT, written and
   approved before Step 1.4 builds them; not part of PLUGIN-BASE.
4. New top-level `scripts/` for `dist.py` (in `make check`), or `evals/`
   like the mass runner (outside it)? Recommended: `scripts/`.
