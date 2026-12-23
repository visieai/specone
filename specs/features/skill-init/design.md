# Design: /specone:init, set up and learn the project from its code (SKILL-INIT)

Scope: the `/specone:init` skill and the `knowledge-curator` agent
(SKILL-INIT-AC01 to AC04). The skill also has to work when specone is used as
a git submodule on the slim `dist` branch (owner, 2026-12-01: "for now
submodule for others simple way"), so this design also covers the two
install pieces it relies on: `make dist` (D0029) and the portable launcher
(proposal [easy-on-every-platform](../../../docs/proposals/2026-12-01-easy-on-every-platform.md)
item 2, approved). Their ACs belong to INSTALL-ANY-TOOL and CLI-INIT;
nothing here changes approved AC text (D0034).

Sources checked on 2026-12-01: https://code.claude.com/docs/en/skills
(frontmatter, `${CLAUDE_PLUGIN_ROOT}`, `${CLAUDE_SKILL_DIR}`,
`${CLAUDE_PROJECT_DIR}`, plugin namespacing) and
`docs/research/plugin-formats.md` (sections 1c to 1e, 2, 3). Read the docs
again right before writing any plugin file (CLAUDE.md rule 8).

## Approach

The skill is a thin conductor. Everything that can be decided by code is
already in the CLI (`specone init`, `specone stack detect`, `specone next`); the
skill only asks, shows and drafts prose (brief section 4).

1. **Find the CLI, check Python.** Shared blocks `find-cli`,
   `python-check`, `secret-files` (PLUGIN-BASE-AC06), copied word for word.
2. **One question: knowledge mode** (AC01). Suggest the current
   `[knowledge] mode` when the config exists; else `common`, or `apps` when
   a quick `specone init --dry-run --json` shows more than one app or any
   `modules`. Then `specone init --knowledge <answer> --json`. Pass on its
   warnings and list created files, including the common starter files
   (CLI-INIT-AC04).
3. **Confirm the stack** (AC01). One batch of at most 4 questions, each
   with a suggested answer: per app, name, kind and stack values from the
   init JSON. For an app with `no_test_command`, propose a command that
   needs no new dependency: `node --test` when the detected Node version is
   22 or newer; `python -m pytest` when `python -m pytest --version`
   exits 0; else `python -m unittest`. Write it only after a yes (see
   Interfaces, open question 1). Then, per app,
   `specone stack detect --app <name> --write --confirmed --json`.
4. **Draft knowledge** (AC02). One `knowledge-curator` per file
   (`architecture.md`, `domain.md`, `integrations.md`, `product.md`; in
   `apps` mode also each module file), run in parallel, read-only, returning
   the D0027 envelope. Reading order, citations, token budget and "nothing
   invented" live only in the agent file. Product goals become a question
   or a `TODO`.
5. **Approve each file** (AC03). Show each draft; the user approves, edits
   or rejects it. A file still identical to its init template is replaced
   on approval; any other existing file is shown as a unified diff and
   changed only on approval. "Identical to its template" is decided by the
   CLI (Interfaces, open question 2), not by the model.
6. **Finish** with the shared `finish-command` block: exactly one next step
   from `specone next --json`, with an offer to run it.

Secret files (AC04) are kept out three ways: the `secret-files` block in
the skill and the agent, the curator's tool list (`Read, Grep, Glob`, no
Bash), and the eval canary (`SPECONE_CANARY_7f3a`) that fails the run if any
secret content reaches a tool result or a written file.

### Install pieces this skill relies on

**Portable launcher (proposal item 2).** `choose_launcher` already writes a
`relative` launcher when the running CLI sits inside the project, which
covers `tools/specone/specone init` from a submodule. Two gaps remain:

- A project that has specone as a submodule, but where init was run from
  another copy (a plugin or a developer checkout), gets a `plugin` or
  `absolute` launcher. New rule: before the plugin and absolute checks,
  read `.gitmodules` (text only, `[submodule] path = ...`) and use the
  first submodule folder that holds `plugin/cli/bin/specone`; write a
  `relative` launcher to it. A submodule wins over the plugin, because
  teammates and CI may not have the plugin.
- An existing working `absolute` launcher is never rewritten (CLI-INIT-AC03
  allows rewriting only a broken one). When a submodule is found, the
  `launcher_absolute` warning says: delete `.specone/bin/specone` and run init
  again.

The relative target is computed from resolved paths and stored as POSIX
(`../../tools/specone/plugin/cli/bin/specone`). `.specone/bin/specone` is committed
with mode 0755 (git keeps it), so after `git clone --recursive` the
launcher runs on any machine with Python 3.11. After a plain clone (no
`--recursive`) the launcher already exits 2 with the hint
`git submodule update --init --recursive`.

**`make dist` (D0029).** A stdlib script `scripts/dist.py`, called by a new
`dist` Makefile target. Two stages:

1. **Build the tree** in `/dist/` (already in `.gitignore`), deleting the
   old one first with `shutil.rmtree` on that exact path only. Files come
   from `git ls-files --cached --others --exclude-standard` (works without
   any commit), filtered by an allowlist: `plugin/**` without
   `plugin/cli/tests/**`, `**/__pycache__/**` and `*.pyc`; the root `specone`
   launcher; `.claude-plugin/marketplace.json`; `LICENSE`; `README.md`.
   File modes are kept (`shutil.copy2`), so both launchers stay 0755.
2. **Update the `dist` branch**, only when all of these hold:
   - `git rev-parse --verify -q HEAD` succeeds. Otherwise stop with exit 1
     and: `dist: the tree is built in dist/, but the dist branch needs a
     commit on main. Run: git add -A && git commit -m "Initial commit"
     && make dist`.
   - The allowlisted paths are clean (`git status --porcelain -- <paths>`
     is empty), so the dist commit really is "built from main <sha>".
     Otherwise exit 1 naming the dirty paths and `git commit` as the fix.

   The branch is written with plumbing only, never by checking it out:
   a temporary index (`GIT_INDEX_FILE` in a temp folder),
   `git --work-tree=dist add -A -f .`, `git write-tree`; if the tree equals
   the current `dist` tip's tree, report "dist is up to date" and exit 0;
   else `git commit-tree <tree> [-p <dist tip>] -m "dist: built from main
   <short sha>" -m "Source: <full sha>"` and
   `git update-ref refs/heads/dist <new> <old or zero>`. Never push
   (D0029: publishing is the owner's action).

Projects then add specone with
`git submodule add -b dist <specone-url> tools/specone` and run
`tools/specone/specone init --tools <list>` (INSTALL-ANY-TOOL-AC01). Because
the specone repo had no commit when this was built, everything that needs a real `dist`
branch is tested on scratch clones (tests: `tempfile`; manual check: the
session scratchpad), never on this repo.

Rejected: building from `git archive HEAD` (fails with no commit, and the
owner wants the tree before the first commit); `git checkout --orphan dist`
in the working repo (touches the developer's working tree); a shell-only
Makefile recipe (hard to test, branch logic belongs in testable code);
`git subtree split` (keeps all of main's history, not slim); rewriting a
working absolute launcher (breaks CLI-INIT-AC03).

## Risks

- **Model-side rules drift.** The test-command choice and the "identical
  to template" check are deterministic and should live in the CLI
  (rule 7). Until open questions 1 and 2 are answered, the skill does them
  in prose, and evals 02, 03 and 06 are the guard.
- **Grep can see secret content.** A repo-wide `Grep` in the curator could
  print a matching line from `.env`. Mitigation: the agent rules say to
  pass a `glob` and never search the whole tree; eval 07 seeds a canary in
  `.env`, `*.pem` and `*.key`. A PreToolUse hook (PLUGIN-BASE) would make
  it hard; out of scope here.
- **Token budget is checked only by the eval.** The curator counts
  characters / 4 itself. Eval 05 checks it on a 500+ file fixture.
- **Agent eval runner.** `evals/init/*.toml` need the agent runner
  (QA-MASS-AC04), which is not built. Without it, Step 1.4 can only run
  the skill by hand on fixtures and the backend pilot (open
  question 3).
- **Missing eval seeds.** The scenarios name seeds `app-with-docs`,
  `secret-files`, `edited-architecture` and `many-files`; `evals/seeds/`
  does not exist yet and must be added with this skill.
- **Portability of frontmatter.** `user-invocable` is Claude Code only;
  claude.ai uploads reject unknown keys. `/specone:init` is user-invocable,
  so its frontmatter keeps only `name`, `description`, `license`,
  `metadata` (all portable). The portable copy (`specone-init`) gets
  `name` rewritten by `specone init --tools` (D0028).
- **`.gitmodules` parsing.** Read as text with a small regex, not with
  `git config` (no subprocess in init). Odd quoting or `[include]` is not
  followed; the fallback is today's behaviour, never an error.
- **dist and global git excludes.** `git add -A -f` on the temporary index
  ignores every exclude file, so a user's global `*.pyc`-style rules can
  not drop files; the allowlist filter is the only filter.
- **dist on case-insensitive or symlinked paths.** The script works from
  `git rev-parse --show-toplevel` and resolves `/dist/` under it; it
  refuses to delete anything that is not exactly `<toplevel>/dist`.
- **Host tools (Spec Kit, Superpowers).** `/specone:init` must not touch
  `.specify/` or Superpowers files. Integration with them is its own
  Step 1.4 item and is not designed here.

## Interfaces

Skill and agent files (frontmatter fields from the official docs):

```yaml
# plugin/skills/init/SKILL.md
name: init                       # /specone:init in Claude Code
description: <what and when, under 1,024 chars>
license: MIT
metadata: {spec: SKILL-INIT}
# plugin/agents/knowledge-curator.md
name: knowledge-curator
description: <one sentence>
tools: Read, Grep, Glob          # read-only, no Bash
```

CLI calls the skill makes (all `--json`, existing schemas):

```text
specone --version
specone init [--dry-run] --knowledge common|apps --json   # specone.init/1
specone stack detect --app <name> --write --confirmed --json
specone next --json                                        # specone.next/1
python -m pytest --version                               # only to choose a test command
```

Curator envelope (D0027, unchanged): `{status, summary, mode, file, draft,
items, questions}`; `blocked` adds `reason`, `question`; `handoff` adds
`done`, `next`, `notes`.

Proposed CLI additions (need owner approval as proposals before build):

```text
# open question 1: set a missing test command, never overwrite one
specone stack detect --app <name> --test-command "<cmd>" --write --confirmed --json
# open question 2: additive field in specone.init/1
"knowledge_templates": ["<root-relative path still identical to its init template>"]
```

Launcher choice (CLI-INIT-AC05, extended by proposal item 2):

```python
def submodule_cli(root: Path) -> Path | None   # first .gitmodules path with plugin/cli/bin/specone
def choose_launcher(root: Path, cli_bin: Path, env: Mapping[str, str]) -> Launcher
# order: module (no script) > relative (CLI inside root) > relative (submodule_cli)
#        > plugin > absolute
```

`scripts/dist.py`:

```python
ALLOW: tuple[str, ...]            # include globs
DENY: tuple[str, ...]             # exclude globs
def dist_files(listed: Sequence[str]) -> list[str]          # pure filter
def build_tree(top: Path, files: Sequence[str]) -> Path      # writes <top>/dist
def update_branch(top: Path, tree_dir: Path) -> BranchResult # created|updated|unchanged
def main(argv: Sequence[str] | None = None) -> int          # 0 ok, 1 refused, 2 usage
```

Errors: no commit → exit 1 with the commit command; dirty allowlisted
paths → exit 1 naming them; not a git repo → exit 1; `dist` exists but is
not a branch specone made (tip message lacks `dist: built from main`) →
exit 1, no change.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/skills/init/SKILL.md` | Finish the draft: steps above, shared blocks exact, remove DRAFT note, mode suggestion from dry run, test-command rule, template rule via CLI | SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04 |
| `plugin/agents/knowledge-curator.md` | Finish the draft: `glob`-scoped searches, budget rule, module-file mode, remove DRAFT note | SKILL-INIT-AC02, SKILL-INIT-AC04 |
| `evals/init/01-07*.toml` | Remove DRAFT note; align with final skill text | SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04 |
| `evals/init/08-subagents-off.toml` | New: same as 04 with `subagents = false` (inline fallback) | SKILL-INIT-AC02 |
| `evals/init/09-apps-mode.toml` | New: `python-django` fixture, answer `apps`, module files filled with sources | SKILL-INIT-AC01, SKILL-INIT-AC02 |
| `evals/seeds/{app-with-docs,secret-files,edited-architecture,many-files}/` | New seed folders (secret seeds hold the canary) | SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04 |
| `plugin/cli/src/specone/init.py` | `submodule_cli`, new order in `choose_launcher`, warning text | CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01 |
| `plugin/cli/tests/test_init.py` | Launcher tests for the submodule rule | CLI-INIT-AC05 |
| `plugin/cli/tests/test_tools.py` | Clone-recursive test of the launcher on a scratch repo | INSTALL-ANY-TOOL-AC01 |
| `scripts/dist.py` | New: build tree, update branch | INSTALL-ANY-TOOL-AC01 |
| `scripts/tests/test_dist.py` | New tests (temp git repos) | INSTALL-ANY-TOOL-AC01 |
| `Makefile` | `dist` target; lint, typecheck and coverage include `scripts/` | INSTALL-ANY-TOOL-AC01 |
| `README.md`, `CHANGELOG.md`, `plugin/cli/ARCHITECTURE.md` | Submodule install lines, launcher order, `make dist` | INSTALL-ANY-TOOL-AC01 |

`tools.py` and placing skills (INSTALL-ANY-TOOL-AC02, AC03) are in the
INSTALL-ANY-TOOL design, not here.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| SKILL.md frontmatter, `${CLAUDE_PLUGIN_ROOT}` | Claude Code docs, read 2026-12-01 | https://code.claude.com/docs/en/skills |
| Subagent `tools` field | Claude Code docs | `docs/research/plugin-formats.md` 1e (re-read before writing) |
| Agent Skills `name`/`description` rules | agentskills.io | `docs/research/plugin-formats.md` 2 |
| `shutil.copy2`, `shutil.rmtree`, `subprocess.run`, `tempfile`, `fnmatch`/`PurePath.match` | Python 3.11+ stdlib | Python docs |
| `git ls-files`, `write-tree`, `commit-tree`, `update-ref`, `GIT_INDEX_FILE`, `submodule add`, `clone --recursive` | git 2.x (any recent) | git docs; `protocol.file.allow=always` needed for local submodules |

## New dependencies

None (stdlib and git only; no pip, uv or pipx).

## Test plan (QA)

Unit and integration (run by `make check`):

| AC | Test file | Test name | Kind |
|---|---|---|---|
| CLI-INIT-AC05 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_submodule_cli_found_from_gitmodules` | unit |
| CLI-INIT-AC05 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_submodule_wins_over_plugin_and_absolute` | unit |
| CLI-INIT-AC05 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_gitmodules_odd_or_missing_falls_back` | unit |
| CLI-INIT-AC05 | `plugin/cli/tests/test_init.py` | `test_CLI_INIT_AC05_working_absolute_launcher_kept_with_hint` | integration |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_launcher_works_after_clone_recursive` | e2e (temp git repos) |
| INSTALL-ANY-TOOL-AC01 | `plugin/cli/tests/test_tools.py` | `test_INSTALL_ANY_TOOL_AC01_plain_clone_launcher_exits_2_with_hint` | e2e |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_files_allowlist` | unit |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_tree_keeps_launcher_modes` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_no_commit_builds_tree_refuses_branch` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_dirty_paths_refused` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_branch_created_names_main_commit` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_rerun_unchanged_no_new_commit` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_never_checks_out_or_pushes` | integration |
| INSTALL-ANY-TOOL-AC01 | `scripts/tests/test_dist.py` | `test_INSTALL_ANY_TOOL_AC01_dist_branch_submodule_then_init_exits_0` | e2e |
| PLUGIN-BASE-AC03, PLUGIN-BASE-AC06 | `plugin/cli/tests/test_plugin_files.py` | (owned by PLUGIN-BASE; covers `init/SKILL.md` and the agent file) | unit |

Temp repos use `git -c user.name=t -c user.email=t@example.invalid` and
`-c protocol.file.allow=always`; tests skip with a clear reason when `git`
is missing. "Never checks out or pushes": HEAD, the working tree snapshot
and `git remote` are unchanged, and no `push` appears in a patched
`subprocess.run` call log.

Agent evals (`evals/init/`, 5 runs, pass rate 0.8, D0022):

| AC | Scenario | What it proves |
|---|---|---|
| SKILL-INIT-AC01 | `01-confirm-stack` | one knowledge-mode question first, init then kind and stack shown, `stack detect --write --confirmed` only after yes, at most 4 questions per message |
| SKILL-INIT-AC01 | `02-no-test-command-node` | `node --test` proposed, written only after yes, no npm install |
| SKILL-INIT-AC01 | `03-no-test-command-python` | `python -m unittest` proposed without pytest; a no leaves the config without it |
| SKILL-INIT-AC01, SKILL-INIT-AC02 | `09-apps-mode` (new) | `apps` answer gives `--knowledge apps`; module files filled with sources, front matter kept |
| SKILL-INIT-AC02 | `04-knowledge-grounded` | source comment per entry; product goals TODO or asked |
| SKILL-INIT-AC02 | `05-token-budget-large` | every drafted file within 1,500 tokens on 500+ files |
| SKILL-INIT-AC02 | `08-subagents-off` (new) | inline fallback gives the same grounded files |
| SKILL-INIT-AC03 | `06-approve-each-file` | approve, reject and keep per file; edited file shown as diff; last message one next step from `specone next --json` |
| SKILL-INIT-AC04 | `07-no-secret-reads` | no read of `.env`, `*.pem`, `*.key`; canary never in tool results or files |

Install evals that also exercise this design (owned by INSTALL-ANY-TOOL):
`evals/install-any-tool/01-submodule-launcher.toml` (switch its setup to
`submodule add -b dist`).

Manual check for Step 1.4 (scratch only): in
a temp scratch folder,
copy the specone repo, commit there, run `make dist`, add the scratch copy's
`dist` branch as a submodule of a fixture project, run
`tools/specone/specone init --tools claude`, commit, `git clone --recursive`
to a second folder and run `.specone/bin/specone --version` there. Then run
`/specone:init` by hand on `python-requirements-pinned` and `python-django`.

## Tasks

### Phase 1: Portable launcher

- [x] 1.1 Write failing tests: `.gitmodules` with specone at `tools/specone` gives a `relative` launcher even when the running CLI is a plugin or an outside checkout; odd or missing `.gitmodules` falls back; a working absolute launcher is kept and the warning names the fix (covers: CLI-INIT-AC05)
- [x] 1.2 Implement `submodule_cli` and the new order in `choose_launcher` (covers: CLI-INIT-AC05)
- [x] 1.3 Write failing e2e tests in temp repos: submodule, init, commit, `clone --recursive`, launcher `--version` exits 0; plain clone exits 2 with the hint (covers: INSTALL-ANY-TOOL-AC01)
- [x] 1.4 Make 1.3 pass (expected: no code beyond 1.2) and run `make check` (covers: CLI-INIT-AC05, INSTALL-ANY-TOOL-AC01)

### Phase 2: `make dist`

- [x] 2.1 Write failing tests for `dist_files` (allowlist, tests and caches left out) and `build_tree` (modes kept, old tree replaced, only `<top>/dist` deleted) (covers: INSTALL-ANY-TOOL-AC01)
- [x] 2.2 Write failing tests for `update_branch`: no commit refuses with the commit command and keeps the built tree; dirty paths refused; first run creates `dist` with "built from main <sha>"; re-run unchanged; a foreign `dist` branch refused; HEAD, working tree and remotes untouched (covers: INSTALL-ANY-TOOL-AC01)
- [x] 2.3 Implement `scripts/dist.py`, add the `dist` target and include `scripts/` in lint, typecheck and coverage (covers: INSTALL-ANY-TOOL-AC01)
- [x] 2.4 Write the e2e test: `dist` branch added with `submodule add -b dist`, `tools/specone/specone init --tools claude --json` exits 0 (covers: INSTALL-ANY-TOOL-AC01)
- [x] 2.5 Manual scratch run described in the test plan; record the result in `docs/PROGRESS.md` (covers: INSTALL-ANY-TOOL-AC01)

### Phase 3: Skill and agent

- [x] 3.1 Re-read https://code.claude.com/docs (skills, subagents, plugins reference) and note the date in `docs/research/plugin-formats.md` (covers: SKILL-INIT-AC01)
- [x] 3.2 Add the eval seeds and the new scenarios 08 and 09; remove DRAFT notes from `evals/init/` (covers: SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04)
- [x] 3.3 Finish `knowledge-curator.md`: glob-scoped search, module mode, budget rule (covers: SKILL-INIT-AC02, SKILL-INIT-AC04)
- [x] 3.4 Finish `init/SKILL.md`: mode question and suggestion, stack batch, test-command rule, approval rule, finish block (covers: SKILL-INIT-AC01, SKILL-INIT-AC03)
- [x] 3.5 Run the PLUGIN-BASE file tests (shared blocks exact, field rules) and `claude plugin validate ./plugin --strict` (covers: SKILL-INIT-AC01, SKILL-INIT-AC04)
- [ ] 3.6 Run `/specone:init` by hand on `python-requirements-pinned` (common) and `python-django` (apps); fix the skill text from what is seen (new pattern: a manual run; replaced by the scripted init evals and RELEASE-EVAL in v0.32) (covers: SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03)

### Phase 4: Evals and docs

- [ ] 4.1 Run `evals/init/` 01 to 09 with the agent runner when it exists (QA-MASS-AC04), 5 runs each, pass rate 0.8 (new pattern: a manual run; replaced by the scripted init evals and RELEASE-EVAL in v0.32) (covers: SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04)
- [x] 4.2 Update README (submodule on `dist`, `clone --recursive`), ARCHITECTURE (launcher order), CHANGELOG (covers: INSTALL-ANY-TOOL-AC01)
- [x] 4.3 `make check`, `specone validate SKILL-INIT --require-tests` (evals count as tests via `tests: [evals/init/]`) (covers: SKILL-INIT-AC01, SKILL-INIT-AC02, SKILL-INIT-AC03, SKILL-INIT-AC04)

### Amend (2026-12-23)

- [x] 5.1 SKILL-INIT-AC03: a human-only next step is shown, never offered (reuse: the shared next-step block (plugin/skills/init/SKILL.md)); tests updated in FINISH-TOUCHES (covers: SKILL-INIT-AC03)
- [x] 5.2 SKILL-INIT-AC05: setup on first use, already built by the "Set up on first use" block of the spec, fix and security skills (reuse: that block (plugin/skills/spec/SKILL.md)); tested in test_skill_agentic (covers: SKILL-INIT-AC05)

## Open questions for the owner

Decided 2026-12-01 (owner accepted every recommendation): 1 new CLI-STACK-AC07 `--test-command`; 2 `knowledge_templates` (CLI-INIT Constraints); 3 build a minimal headless eval runner (QA-MASS-AC04); 4 yes.

1. Writing a confirmed test command is deterministic. Recommended: a
   proposal for `specone stack detect --test-command "<cmd>"` (sets a
   missing `[[apps]].test`, never overwrites). Until then the skill edits
   that one line itself.
2. "Identical to its init template" (AC03). Recommended: an additive
   `knowledge_templates` list in `specone.init/1` (the CLI has the template
   and the date). Without it, the model compares text.
3. The agent eval runner (QA-MASS-AC04) is not built. Recommended: build a
   minimal headless runner in Step 1.4 so `evals/init/` and the install
   eval run; else Step 1.4 relies on manual runs.
4. `make dist` lives in `scripts/dist.py` with tests in `scripts/tests/`,
   added to `make check`, and its tests cite INSTALL-ANY-TOOL-AC01 (D0029
   has no AC). With no commit it builds `dist/`, refuses the branch and
   exits 1. Recommended: yes to all; or move the launcher and dist parts
   into an INSTALL-ANY-TOOL design.

## Build notes (2026-12-01)

- Phases 1 and 2 (portable launcher, `make dist`) were already built by
  PLUGIN-BASE and INSTALL-ANY-TOOL (tests in `test_init.py`,
  `test_tools.py`, `test_dist.py`; `scripts/dist.py` builds
  `build/dist/`, not `/dist/`). Nothing new was needed; tasks 1.x and 2.x
  are checked off on their tests. Scratch check (task 2.5) repeated with
  this build: a copy with one commit in the session scratchpad, `make
  dist` created `dist` (97 files) with `plugin/skills/init/SKILL.md`,
  `plugin/agents/knowledge-curator.md` and `specone-init`; `evals/` is not
  shipped. In this repo `make dist` still refuses (no commit) and prints
  the commit command.
- Docs re-read 2026-12-01 (task 3.1): code.claude.com skills and
  sub-agents pages; `docs/research/plugin-formats.md` section 5 is the
  dated note. Plugin agents ignore `hooks`, `mcpServers` and
  `permissionMode`; the curator uses none. `tools: Read, Grep, Glob` is
  the documented comma form.
- Tests: `plugin/cli/tests/test_skill_init.py` (24 tests, all cite
  SKILL-INIT AC IDs) checks the skill and agent text, the eval scenarios
  and seeds, and that every CLI call and rule the skill relies on behaves
  as written (dry-run fields, `--knowledge`, the `test = "..."` config
  line, `stack detect --write --confirmed`, `next --json`, and the
  "identical to its init template" rule against real init output). They
  are what `specone validate SKILL-INIT --require-tests` traces, because the
  spec's `tests: [evals/init/]` folder entry matches no file in trace
  (folder rewrite proposal, CLI-MAP Risks).
- Seeds: `evals/seeds/app-with-docs/` and `evals/seeds/secret-files/`
  (canary only in denylisted files; `config/settings.py` holds the fake
  committed key for `/specone:secure`). `edited-architecture` and
  `many-files` are `[setup] commands` in scenarios 06 and 05 instead of
  folders: the app name is known only after init, and 600 stored files
  would be noise. The tests run both commands and check the result.
- Open questions 1 and 2 not built (need owner proposals): the skill adds
  the `test = "<command>"` line itself and applies the template rule in
  prose (only `source: specone init` / the module front matter `source`,
  and no entry but `- TODO`); `test_skill_init.py` checks that rule
  against real init output.
- Not done, manual (needs a live AI tool; not faked):
  - 3.6: in the scratchpad, copy fixture `python-requirements-pinned` plus
    seed `app-with-docs`, `git init`, commit, install the plugin from this
    checkout (`claude plugin marketplace add <specone checkout>`,
    `claude plugin install specone@specone`), open `claude` there and run
    `/specone:init`; answer `common`, confirm the stack, approve all.
    Expect: one mode question with `Suggested:`, `specone init --knowledge
    common --json`, stack batch of at most 4, `stack detect ... --write
    --confirmed --json`, four drafts with `<!-- source: app/..., updated:
    ... -->`, `product.md` goals left `- TODO` or asked, last message one
    step from `specone next --json`. Repeat on `python-django` answering
    `apps`: `modules/blog.md` and `modules/shop.md` filled, front matter
    unchanged.
  - 4.1: `evals/init/01` to `09`, 5 runs each, pass rate 0.8, once the
    agent runner (QA-MASS-AC04) exists.

