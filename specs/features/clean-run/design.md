# Design: Verify runs in a clean checkout of HEAD (CLEAN-RUN)

## Host plan

None.

## Approach

A new module `checkout.py` holds one context manager,
`clean_checkout(project, app_rel)`. It yields a `Checkout` (the checkout
root, the app folder inside it, HEAD) or the reason it cannot be used, and
always cleans up. It finds the git top level and HEAD, refuses a HEAD with
`.gitmodules`, runs `git worktree add --detach <mkdtemp> <head>` from the
project, checks that the app folder exists in the checkout, and links each
git-ignored `node_modules`, `.venv` or `venv` folder (from
`git ls-files --others --ignored --exclude-standard --directory`, not
inside another such folder) at the same path. On exit it unlinks the links
first (so the work tree's folders are never touched), then runs
`git worktree remove --force`; a failure there is a note, never an error.
A project root below the git top level keeps its relative path inside the
checkout.

`run_testrun` uses it only for `verify`, and for `green` with
`--skip-proven` when no run is reused, when the app sets `clean_run = true`.
The command runs in the checkout's app folder; the record keeps the
work-tree `cwd`, `command` and hash, sets `checkout: "clean"`, `dirty`
false and `commit` the checkout's HEAD, and has no `ignored_loaders`. The
checkout root is masked as `<project>` before the usual masking
(`mask_local_paths` gets an optional extra root). Notes: "ran in a clean
checkout of HEAD <short sha>", "<n> uncommitted files were not part of the
run", "clean checkout not used: <reason>", "could not remove the clean
checkout <path>: <reason>". `load_config` refuses a `clean_run` that is not
a boolean. Rejected: a full `git clone` (slower, network-free anyway with
worktree) and copying ignored folders (slow, and secret files must never be
copied).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/checkout.py` | New: make, link and remove the clean checkout | CLEAN-RUN-AC01, CLEAN-RUN-AC02 |
| `plugin/cli/src/specone/workflow.py` | `run_testrun` picks the folder, records `checkout`, notes | CLEAN-RUN-AC01, CLEAN-RUN-AC02, CLEAN-RUN-AC03 |
| `plugin/cli/src/specone/secrets.py` | `mask_local_paths` masks an extra root as `<project>` | CLEAN-RUN-AC01 |
| `plugin/cli/src/specone/project.py` | `clean_run` must be a boolean | CLEAN-RUN-AC03 |
| `.specone/config.toml` | `clean_run = true` for `cli` and `action` | CLEAN-RUN-AC03 |
| `docs/schemas/testrun-1.schema.json`, `context-1`, `handoff-1`, `state-1`, `state-list-1`, `move-1` | optional `checkout` string in run records | CLEAN-RUN-AC03 |
| `docs/cli-json.md`, `docs/guide.md`, `docs/contract.md` | `clean_run` and `checkout` | CLEAN-RUN-AC03 |
| `plugin/cli/ARCHITECTURE.md` | names `checkout.py` (DOCS-GAPS-AC04 lists every module) | CLEAN-RUN-AC01 |
| `specs/features/cli-workflow/spec.md`, `specs/features/hardening/spec.md` | AC04 and AC02 amend text and History | CLEAN-RUN-AC01 |
| `plugin/cli/tests/test_clean_run.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`tempfile`, `os.symlink`, `contextlib`) | 3.11+ | already used by the CLI |
| `git worktree add --detach`, `git worktree remove --force` | git 2.17+ | `git worktree --help` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for CLEAN-RUN-AC01, CLEAN-RUN-AC02 and CLEAN-RUN-AC03 (covers: CLEAN-RUN-AC01, CLEAN-RUN-AC02, CLEAN-RUN-AC03)
- [x] 1.2 `checkout.py` and `run_testrun`: clean checkout, links, fallback, removal, record and notes; `clean_run` config check (covers: CLEAN-RUN-AC01, CLEAN-RUN-AC02, CLEAN-RUN-AC03; reuse: `secrets.git` (plugin/cli/src/specone/secrets.py:921), `mask_local_paths` (plugin/cli/src/specone/secrets.py:259), `dirty_feature_files` (plugin/cli/src/specone/workflow.py:1893))
- [x] 1.3 Schemas, docs, specone's config; CLI-WORKFLOW-AC04 and HARDENING-AC02 amend text (covers: CLEAN-RUN-AC03, CLEAN-RUN-AC01; new pattern: docs and schema fields only)
