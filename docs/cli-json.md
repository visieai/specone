# specone CLI JSON output

Every specone command accepts `--json` (before or after the command name).
With `--json`, stdout holds exactly one JSON document and nothing else;
messages for people go to stderr.

## Rules for every payload

- `"schema"` names the payload: `specone.<command>/<n>`. A breaking change
  bumps `<n>`; new optional fields do not.
- `"ok"` is `true` exactly when the exit code is 0.
- Failed checks and refusals are listed inside the payload (exit code 1).
- When a command cannot produce its result at all, it prints
  `specone.error/1` instead.
- Paths are POSIX style and relative to the project root.
- Free text from stdin: give a free-text option as `-` to read its text
  from stdin. These options accept it: `--note` (`state set`, `approve`,
  `handoff`), `--question` (`state set`, `metrics add`), `--spec-finding`
  (`metrics add`), `--title` (`new`), `--reason` (`findings waive`,
  `knowledge record`) and `--summary` (`knowledge record`). One trailing
  newline is removed. The rest is used exactly as given: `$(...)`,
  backticks and quotes are stored unchanged. Empty stdin is a usage error
  (exit 2), and so are two options given as `-` in one command. Skills pass
  free text this way with a quoted heredoc (`<<'EOF'`).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success (warnings allowed) |
| 1 | A check failed, a guard refused, or an internal error happened |
| 2 | Usage error: unknown command, invalid arguments, or no project found |

## Schemas

Each schema is a JSON Schema (draft 2020-12) file in `docs/schemas/`. A
spec that adds a command adds its schema file and its row here.

| Schema | Command | Schema file |
|---|---|---|
| `specone.error/1` | any command that cannot produce its result | [error-1.schema.json](schemas/error-1.schema.json) |
| `specone.guard/1` | `specone guard` (SECRET-GUARD, HUMAN-ONLY: the plugin's PreToolUse hook; without `--json` it reads the hook payload on stdin and prints Claude Code's `deny` decision for a call that names a secret file, runs a human-only command (`approve`, also with `--pr`, `findings waive`, `findings accept`, `--force`, or approving a pull request with `gh pr review --approve`/`-a` or a `gh api` call that sends the review event `APPROVE` or writes a pull request review without an inline `COMMENT` or `REQUEST_CHANGES` event; best effort on the command text: it cannot see existing gh aliases or `gh alias import`) or writes a spec's `state.json` or `review.sarif`, else nothing; always exit 0) | [guard-1.schema.json](schemas/guard-1.schema.json) |
| `specone.validate/1` | `specone validate [ids] [--require-tests [--from-state STATE]]` (with no IDs it also reports `knowledge_source_missing` errors for knowledge lines that cite a missing path or line; `test_invalid` when front matter `test` is not one command; `acs_missing` for a spec (not `deprecated`) with no AC; `pattern_paths_broad` warnings for a pattern entry whose `Paths` glob matches more than 10 files of the project (file, line and count in the message); `plan_source_missing` errors for a design.md `reuse:` citation that does not exist, and while the spec is in `approved`, `planned` or `implementing` the warnings `plan_reuse_missing` and `plan_latest_version`; `--from-state implementing`: untested ACs are errors only for specs in that state or later, a blocked spec by the state it came from; warning `forced_move` per forced move since the last approval, `waived_blocker` per waived blocker in `review.sarif`) | [validate-1.schema.json](schemas/validate-1.schema.json) |
| `specone.trace/1` | `specone trace [ids]` | [trace-1.schema.json](schemas/trace-1.schema.json) |
| `specone.map/1` | `specone map <files...>` / `specone map --fill <id>` (adds the branch's changed files to the spec's `code` and `tests`; `fill` in the output) | [map-1.schema.json](schemas/map-1.schema.json) |
| `specone.state/1` | `specone state get <id>` (also `verify_rounds`: the `verifying -> implementing` moves whose note starts `verify failed:` after the last move into `approved` and after the latest metrics `question` entry with step `verify`; the state file holds `last_review {commit, at}` once `specone findings add` ran) | [state-1.schema.json](schemas/state-1.schema.json) |
| `specone.state-list/1` | `specone state list` | [state-list-1.schema.json](schemas/state-list-1.schema.json) |
| `specone.move/1` | `specone state set <id> <state> [--by NAME] [--note N] [--question Q] [--force] [--no-behavior-change]` (`--force` needs `--note`; `--no-behavior-change` needs `--note`, cannot be combined with `--force`, is only for the move from `implementing` to `reviewing` or `verifying`, waives only `red_green_missing`, needs a passing green run (else the non-forceable `green_missing`), and sets `no_behavior_change` true in the output and the history entry) (leaving `blocked` needs `--note`; a move to `spec_review` keeps the cleared approval's `ac_hashes` as `previous_ac_hashes` in the state file) | [move-1.schema.json](schemas/move-1.schema.json) |
| `specone.approve/1` | `specone approve [<id>] [--by NAME | --pr N] [--note TEXT]` (APPROVE-NO-ID: without an ID it approves the one spec in `spec_review`, `picked_by` `only_waiting`; when several wait, the one whose branch (`feat/`, `fix/` or `specone/` plus the lower-cased ID) is the current git branch, `picked_by` `current_branch`; else exit 1 with the refusal `several_waiting` and `candidates` `[{id, title}]`; with none waiting the refusal `no_spec_waiting`; both have `id` and `state` null; a picked spec adds `title` and `picked_by`; git is read only when several wait; `--pr` without an ID picks the same way, never from the pull request; the `/specone:approve [ID]` skill runs it only when the user types it) (`approval.by` defaults to git `user.name`, `--by` approves under another name; `approval.git` = `{name, email}` from git config; `approval.test_hash` and `approval.test_field_hashes` cover the spec's `test` and `tests` front matter, so changing them makes the approval stale (`approval_stale` names the field); an older approval without them is compared with `spec.md` at the approval commit; renames `review-request.md` to `review-request.done.md`); `specone approve <id> --pr <n>` (SPEC-PR-SYNC, APPROVE-PR, human-only; `--pr` with `--by` is a usage error, exit 2) reads the spec pull request through `gh` and records the approval with `approval.by` the approving reviewer's GitHub login and the history note naming the review URL; every refusal exits 1 with its code in `refusals`, as for `specone approve` (`not_in_spec_review`, `validation_errors`, `open_questions`, `gh_missing`, `gh_not_logged_in`, `gh_bad_output`, `pr_not_for_spec` when the pull request changes no file in the spec's folder, `no_approving_review`, `reviewer_not_allowed`, `head_differs`) | [approve-1.schema.json](schemas/approve-1.schema.json) |
| `specone.findings/1` | `specone findings list <id>` (the stored findings); `specone findings add <id> --lens L [--task N]` (an open finding this run does not report is marked fixed only when its file's content (or, for a finding without a file, the feature files) changed since the run that last reported it, compared through `baseline`; otherwise it stays open and is listed in `kept_open` as `{id, reason}` with `file unchanged`, `no feature file changed` or `baseline unknown`; a closed finding has `fixed_by {lens, task, at, commit}`, every other finding `fixed_by: null`; a finding recorded before this rule is compared through git with the last commit at or before `first_seen`; with `--task`, a per-task review: new findings get `task`, only findings of the same lens and task are marked fixed, and `last_review` is kept, with the task's commit added to `last_review.task_reviews` in git) / `specone findings waive <id> <F> --by NAME --reason TEXT` / `specone findings accept <id> <F>... --by NAME` (`accept`: status `accepted` with `acceptance {by, at}` and a SARIF suppression; a blocker, an unknown, fixed, waived or accepted finding is refused and nothing changes; `accepted` lists the IDs of this call; `add` also stores `last_review {commit, spec_sha256, ac_sha256, at, lenses, dirty_lenses}` (`ac_sha256`: the hash of the Acceptance criteria and test fields; the done guard and `findings scope` compare it, so the done step's own edits keep the review current, HARDENING-AC03) (`lenses`: each lens's last commit; `dirty_lenses`: the lenses whose last end review ran with uncommitted feature files) in `review.sarif` `runs[0].properties`, kept by `waive` and `accept`) | [findings-1.schema.json](schemas/findings-1.schema.json) |
| `specone.findings-scope/1` | `specone findings scope <id> [--base REF] [--task N] [--full]` (what a review covers; `--full` (FULL-DIFF): the whole branch since it left `main` or `master` (the last review is ignored; with no merge base, or off the spec's branch, the first matched red run; with neither it exits 1; `reuse` is false), without secret files, the spec's own folder or `.specone/` other than `config.toml`, for verify's spec sync, diff in `.specone/state/<id>.full.review.diff`; with `--task N` only plan task N: `base` is the parent of its oldest commit (subject scope `(<id>)` and a `Task: N` line), `end` its newest commit, `base_from` `task:N`, the diff file `.specone/state/<id>.task-N.review.diff`, `reuse` false, and no such commit exits 1; `task` and `end` (= `head` without `--task`) are always in the output; otherwise `base` from, in order, `--base` (`option`), the last review, `merge_base:main`/`master` on the spec's branch (`merge_base:origin/main`/`origin/master` when the local branch is behind the remote one, STALE-MAIN) (`feat/`, `fix/` or older `specone/<id-lower>`), then the first red run whose result matched (`first_red_run`; a run with `matched` false or exit 127 is skipped), else null; `changed_files` without `review.sarif` and the files `specone init` writes (`.specone/**` except `.specone/config.toml`, `AGENTS.md`, placed `specone-*` skills; secret values in the config's part of the diff are masked); `secret_files` never diffed; `diff_file` `.specone/state/<id>.review.diff` or null; `spec_changed` true when there is no last review or the Acceptance criteria or test fields changed since it (`ac_sha256`; an older review compares the whole `spec.md`); `last_review` the last review record from `review.sarif`, or null; `reuse` when a last review exists, nothing changed and the spec hash is the same; `open_findings`; outside git exit 1 "specone findings scope needs a git repository; run `git init` first") | [findings-scope-1.schema.json](schemas/findings-scope-1.schema.json) |
| `specone.knowledge/1` | `specone knowledge record <id> --summary TEXT \| --nothing-new --reason TEXT [--by NAME]` (writes `knowledge {at, by, summary, nothing_new, reason, move_index}` to the state file; `done` is refused with `knowledge_missing` until it is recorded since the spec last entered `verifying`, or while a knowledge line cites a missing source; the record itself is refused with exit 1 while a source is missing; secret values are masked) | [knowledge-1.schema.json](schemas/knowledge-1.schema.json) |
| `specone.new/1` | `specone new <ID> --title T [--app A] [--owner O]` | [new-1.schema.json](schemas/new-1.schema.json) |
| `specone.lane/1` | `specone lane <id> quick\|full [--by NAME] [--estimated-files N]` (`exceeded_size` lists exceeded `[size]` limits, never a refusal; for `quick`, N above `quick.max_files` is an `exceeded` entry `quick.max_files` with `max` and `actual`, exit 1, lane not set) / `specone lane <id> quick --check` (no lane or state change; `check: true`; `limits` lists `quick.max_acs`, `quick.max_apps` and `quick.max_files` with `max` and `actual`; files are counted from the diff against the spec's recorded `branch_base`, else the merge base with `main` (else `master`; with `origin/main` instead when the local branch is behind it, STALE-MAIN), plus uncommitted and untracked files on the spec's branch; with another branch checked out, the spec branch's committed changes only (HARDENING-AC04), without the files `specone init` writes (`.specone/**`, `AGENTS.md`, placed `specone-*` skills) and the spec's own folder; `actual` null outside git or with no merge base; `exceeded` lists the limits over their max and the exit code is 1 then) | [lane-1.schema.json](schemas/lane-1.schema.json) |
| `specone.testrun/1` | `specone testrun <id> --phase red\|green\|verify [--cmd C] [--timeout S]` (the command is `--cmd`, else the spec's front matter `test`, else `[[apps]].test`; red/green and verify runs of the spec's `test` or the app's `test` count; `run.collection_error` is true for a failing run that stopped at collection or import (pytest exit 2-5, or output with `ERROR collecting`, `errors during collection`, `Failed to import test module`, `Cannot find module`, `ERR_MODULE_NOT_FOUND`, `Test suite failed to run`, or a test file that does not compile), and such a red run never matches); a run lists git-ignored files a test runner loads (`conftest.py`, `pytest.ini`, vitest/jest setup and config, `__init__.py` in a test folder) in `ignored_loaders` and warns, without refusing; ignored folders are looked into, up to 200, except virtual environments, `node_modules`, build output and caches (HARDENING-AC02) | [testrun-1.schema.json](schemas/testrun-1.schema.json) |
| `specone.status/1` | `specone status` (`adopted` true for a generated spec, `generated: specone adopt`, with `waiting_for` `none`; approved specs have `waiting_for` `build`, matching `specone next`; the text shows `adopted (Spec Kit)` or `adopted (Superpowers)` in place of the state; the text has a `SPEC STATUS` column, the front-matter `status`, next to `STATE`, the workflow state) | [status-1.schema.json](schemas/status-1.schema.json) |
| `specone.metrics/1` | `specone metrics add <id> (--question TEXT \| --spec-finding TEXT \| --tokens N) [--step NAME]` (`--tokens`: a whole number of 0 or more; `--step`: the workflow step the entry belongs to) / `specone metrics record <id>` (also the file `<spec folder>/metrics.json`) | [metrics-1.schema.json](schemas/metrics-1.schema.json) |
| `specone.context/1` | `specone context <id> [--task N] [--role review]` (`role`: `review` keeps in `knowledge` and `files` only the `stack.md` and `conventions.md` files and the matching module files, null without `--role`; `design.missing_acs`: the AC IDs the plan guard would name, from its own function; `design.files`: the Files to change rows as `{path, acs}`; each task's `covers` lists each AC ID once, in first-mention order; with `--task`, `task.files` holds the task line's backticked paths, the Files to change rows that share an AC, the test files that mention one of the task's ACs, the app's test helpers (`conftest.py` and the non-test files in its `tests`/`test`/`__tests__` folders) and, in `apps` mode, the module files whose `paths` overlap those files; `estimated_tokens` and `over_budget` count them; `patterns`: the matching entries `{title, file, line, text}` of `patterns.md` files and of the `.md` files directly in the `patterns/` folder of the app's knowledge folder (one per finished spec; those files themselves are never in `knowledge` or `files`); `handoff`: `.specone/state/<id>.handoff.md` when it exists (also in `files`), else null; `app.check`: the app's `check` command from `.specone/config.toml`, stripped, or null when it is missing, blank or not a string (null counts as not set)) | [context-1.schema.json](schemas/context-1.schema.json) |
| `specone.branch/1` | `specone branch <id> [--dry-run]` (switches to the spec's build branch: `fix/<id-lower>` when its history since the last `done` has a `fix:` note, else `feat/<id-lower>`; an existing branch of that kind is reused, else an older `specone/<id-lower>` branch; `action` `stay`, `create`, `switch` or `reset`; `branch_base` is the commit the branch started from, or null; `spec_paths` and `user_paths` are the uncommitted paths, carried along) | [branch-1.schema.json](schemas/branch-1.schema.json) |
| `specone.next/1` | `specone next [id]` (works without a config) | [next-1.schema.json](schemas/next-1.schema.json) |
| `specone.handoff/1` | `specone handoff <id> --note TEXT [--task N]` (`task`: the named plan task, also a `## Current task` section in the file; null without `--task`) | [handoff-1.schema.json](schemas/handoff-1.schema.json) |
| `specone.stack/1` | `specone stack detect [--app NAME] [--write [--confirmed]] [--test-command CMD [--replace]]` (works without a config; `--write` writes `stack.md` and `stack-deps.md`; each app has `interpreter`, the first of `python3`, `python` (Windows `py`, `python`) that answers `--version` for a Python app, else null; a Python app without pytest whose `tests/` holds `test_*.py` gets `<interpreter> -m unittest`; a Node app with no lockfile and no `packageManager` has `package_manager` `npm` (source `package.json`), a Node app whose own source imports `node:http` or calls `http.createServer` is `backend-api` with framework `node:http`; `test_command` has `command` (the command in use after the run: the old one when `kept`), `requested` (the `--test-command` value), `action` and `previous`); a `frontend-web` app with no UI test runner (no runner package in the app or the workspace root, no runner command in its `test` script) gets `ui_test_runner_missing` after `no_test_command` (FRONTEND-READY-AC01) | [stack-1.schema.json](schemas/stack-1.schema.json) |
| `specone.init/1` | `specone init [--app NAME=PATH]... [--knowledge common\|apps] [--tools LIST] [--dry-run]` (works without a config; `tools` lists `{tool, path, method}` per placed skill, method `link`, `copy`, `unchanged`, `update` or `conflict`; `update` replaces a copy equal to an earlier release's skill (text "updated", "would update" with `--dry-run`, which writes nothing); `--tools` is recorded in the config's `tools` line and re-checked by a later init; `migrated` lists the spec `state.json` and `metrics.json` files whose names from before 0.6 (`po_review`, `po_finding`) were updated to `spec_review` and `spec_finding`, listed but not written with `--dry-run`; `knowledge_templates` lists knowledge files still equal to their template; `--app` on an existing config appends each app it does not list yet as a new `[[apps]]` block and lists the config under `updated`; warning `symlinks_disabled` (files: the linked skill paths) when git has `core.symlinks=false` and init placed linked skills; warning `unread_setting` (files: the config), one per key in an existing config that has no effect yet: `autonomy`, `[reviewers] code` (skipped when it holds init's own default), `[dependencies]` or `[agents] max_failed_attempts`; the file is not changed) | [init-1.schema.json](schemas/init-1.schema.json) |
| `specone.audit/1` | `specone audit [--sarif PATH --input FILE]` (works without a config; checks every resolved dependency version against OSV, the only network call in specone; no network gives exit 1 with `specone.error/1`; with `--sarif`, invalid input gives exit 1 with `errors` and writes nothing) | [audit-1.schema.json](schemas/audit-1.schema.json) |
| `specone.adopt/1` | `specone adopt [paths...] [--dry-run\|--check] [--app NAME]` (Spec Kit feature specs and Superpowers plans get stable AC IDs in `.specone/adopted.json`, committed; one generated spec per adopted spec in `specs_dir`; source files are never written; ID rule, mapping and warning codes in [specone.adopt/1](#speconeadopt1) below) | [adopt-1.schema.json](schemas/adopt-1.schema.json) |
| `specone.superpowers/1` | `specone superpowers newest` (`plan`: the root-relative newest plan in `docs/superpowers/plans/`: latest `YYYY-MM-DD-` prefix, then mtime, then name; undated after dated; null when none) / `specone superpowers hook` (the plugin's `PostToolUse` hook for `Write\|Edit`: reads the hook input on stdin, adopts a written Superpowers plan in process and prints `hookSpecificOutput.additionalContext` JSON, at most 9,000 characters; prints nothing for any other file; works without a config in the current folder and always exits 0; with `--json`, `plan` is the absolute plan path and `context` the text) | [superpowers-1.schema.json](schemas/superpowers-1.schema.json) |

Eval tools (not CLI commands) print these with `--json`:

| Schema | Tool | File |
|---|---|---|
| `specone.mass-run/1` | fixture matrix `python3 evals/mass/runner.py` | [mass-run-1.schema.json](schemas/mass-run-1.schema.json) |
| `specone.corpus-run/1` | read-only corpus run `python3 evals/corpus/runner.py` | [corpus-run-1.schema.json](schemas/corpus-run-1.schema.json) |
| `specone.fuzz-run/1` | spec parser fuzz `python3 evals/mass/fuzz.py` | [fuzz-run-1.schema.json](schemas/fuzz-run-1.schema.json) |
| `specone.bench-run/1` | speed benchmark `python3 evals/mass/bench.py` | [bench-run-1.schema.json](schemas/bench-run-1.schema.json) |
| `specone.ab-run/2` | A/B benchmark and mass feature test `python3 evals/ab/runner.py` (replaces `specone.ab-run/1`) | [ab-run-2.schema.json](../evals/ab/ab-run-2.schema.json) |
| `specone.tool-check/1` | per-tool check `python3 scripts/tool_check.py` (ROADMAP 1.7) | [tool-check-1.schema.json](schemas/tool-check-1.schema.json) |

Schemas use only `type` (a name or a list of names), `const`, `enum`,
`properties`, `required`, `additionalProperties`, `items` and `minimum`, so
specone's own tests check outputs against them with the standard library.

## specone.error/1

```json
{"schema": "specone.error/1", "ok": false, "error": "unknown spec: NOPE"}
```

## specone.validate/1

```json
{
  "schema": "specone.validate/1",
  "ok": false,
  "issues": [
    {
      "severity": "error",
      "code": "gwt_missing",
      "spec_id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "line": 31,
      "message": "LOGIN-AC02 has no Then line",
      "hint": "Add a line starting with Then that states the expected result."
    }
  ],
  "counts": {"errors": 1, "warnings": 0, "specs": 3}
}
```

`line` and `file` may be `null` when there is no single place (for example
`unknown_spec`, `no_specs`). Issue codes:

- Front matter and layout: `read_error` (the spec cannot be read),
  `frontmatter_missing`, `frontmatter_syntax`, `field_missing` (a required
  field is absent or empty), `id_format`, `folder_name` (the folder does not
  match the id), `status_invalid`, `section_missing`.
- Acceptance criteria: `ac_heading` (heading is not `<ID>-AC<nn>: <title>`),
  `ac_prefix` (AC ID does not start with the spec's root ID), `ac_duplicate`
  (an AC ID used twice), `open_question`.
- With `--require-tests`: `untested_ac` (no test mentions the AC),
  `unknown_ac` (a test names an AC no spec defines), `tests_glob_not_tests`
  (a `tests` entry matches only Markdown or spec-folder files),
  `test_file_skipped` (a test file over 1 MB or not readable UTF-8 was not
  scanned).

Further codes are listed in `plugin/cli/ARCHITECTURE.md`.

`test_syntax_error` (warning): with `--require-tests`, a Python test file
that mentions an AC ID and does not parse (`ast.parse` only; never
imported, compiled to bytecode or run), with its file and the error line.
The AC still counts as tested and the exit code does not change. Other
languages are not checked. `placeholder_text` (error) marks text left from the `specone new` template (`<short title>`, a
Given/When/Then line that is only `...`, the sample requirement), so an
unfilled spec cannot be approved.

## specone.trace/1

```json
{
  "schema": "specone.trace/1",
  "ok": true,
  "specs": [
    {
      "id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "tested": 1,
      "total": 2,
      "acs": [
        {"id": "LOGIN-AC01", "title": "Sign in", "tests": [{"file": "tests/test_login.py", "line": 12}]},
        {"id": "LOGIN-AC02", "title": "Wrong password", "tests": []}
      ]
    }
  ],
  "skipped": [{"file": "tests/huge_test.py", "reason": "too_large"}],
  "counts": {"tested": 1, "total": 2}
}
```

`skipped` lists test files that were not scanned (over 1 MB, not UTF-8 or
unreadable) and selected `spec.md` files that could not be loaded, each with
its reason.

## specone.map/1

```json
{
  "schema": "specone.map/1",
  "ok": true,
  "files": [{"file": "src/login.py", "specs": ["LOGIN"]}],
  "specs": [
    {
      "id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "acs": [
        {"id": "LOGIN-AC01", "title": "Sign in"},
        {"id": "LOGIN-AC02", "title": "Wrong password"}
      ]
    }
  ],
  "unmapped": ["README.md"]
}
```

`files` lists the matched files in the order given, each with the sorted IDs
of every spec whose `code` or `tests` entry matches it (trace's glob
matcher; an entry ending in `/` matches every file below that folder).
`specs` lists each matched spec once, sorted by ID, with its ACs in spec
order. `unmapped` lists the files no spec matches, including files that do
not exist. The given files are never opened. A path outside the project
root gives exit 1 with `specone.error/1`.

**Fill**: `specone map --fill <id>` takes the
files changed on the spec's branch (`feat/`, `fix/` or the older `specone/<id-lower>`)
since the spec's recorded `branch_base`, else the merge base with `main`
(else `master`; `origin/main` instead when the local branch is behind it); when that branch is checked out, uncommitted changes to
tracked files count too, and deleted files do not. `.specone/**`, the spec's
own folder, secret files and paths with `,`, `[`, `]`, quotes or `#` are
left out. Each remaining file that no `code` or `tests` entry of the spec
matches yet goes to `tests` when trace counts it as a test file (the default
test globs plus every spec's `tests`), else to `code`. Only those two front
matter lists change: an inline list gets `, <path>`, a block list gets
`- <path>` lines, a missing key gets a `key: [...]` line. The output adds
`"fill": {"id", "branch", "added", "code", "tests", "tests_left_out"}`
(`added` sorted, empty when nothing was added). An approved spec's `tests` is
never changed, because the approval covers it: its new test files go to
`tests_left_out` instead (FILL-KEEPS-APPROVAL-AC01). The output also maps
the added paths in `files`, `specs` and `unmapped`. Outside git, without
the branch, or without a recorded `branch_base` or merge base it exits 1
and writes nothing. Files and `--fill` together, or neither, exit 2.


## specone.adopt/1

```json
{
  "schema": "specone.adopt/1",
  "ok": true,
  "dry_run": false,
  "check": false,
  "specs": [
    {
      "id": "SK003-USER-AUTH",
      "tool": "spec-kit",
      "title": "User Auth",
      "source": "specs/003-user-auth/spec.md",
      "source_spec": null,
      "generated": "specs/features/sk003-user-auth/spec.md",
      "app": "api",
      "status": "active",
      "acs": [
        {"id": "SK003-USER-AUTH-AC01", "title": "Sign in with email (story 1, scenario 1)",
         "status": "added", "line": 24,
         "text": "**Given** a registered user, **When** they enter the right password, **Then** they see the dashboard"}
      ]
    }
  ],
  "files": [
    {"path": ".specone/adopted.json", "action": "created"},
    {"path": "specs/features/sk003-user-auth/spec.md", "action": "created"}
  ],
  "warnings": [],
  "counts": {"specs": 1, "acs": 1, "added": 1, "changed": 0, "gone": 0}
}
```

`specone adopt` with no path adopts every source found: Spec Kit
`specs/<name>/spec.md` where `<name>` starts with a sequence number
(`003-`) or a timestamp (`20260319-143022-`), Superpowers
`docs/superpowers/plans/*.md`, and every source already in the mapping.
With paths (a feature folder, its `spec.md`, or a plan), it adopts only
those and reports only them. `specs` lists the reported adopted specs by
ID; `acs[].status` is `added`, `unchanged`, `changed` or `gone` for this
run; `line` is null for a gone AC; `text` is the scenario text (Spec Kit)
or `Task N: <name>` (Superpowers). `files` lists the mapping and each
generated spec with `created`, `updated`, `unchanged` or `removed` (with
`--dry-run`: what would happen; nothing is written and no lock is taken).
The Spec Kit and Superpowers integrations read `specs[].id`, `specs[].acs[].id`,
`title`, `status` and `text`; these fields are a stable contract.

**App**: `app` is the adopted spec's app, written to the
generated spec's front matter as `app:` and kept in the mapping entry, so
`specone testrun` finds the app's `test` command. `--app <name>` sets it
(an unknown name exits 1 listing the known apps). Without `--app`: the
app recorded in the mapping is kept; else with one `[[apps]]` entry that
app is used; with two or more apps a new adopted spec makes adopt exit 1
(`specone.error/1` naming the apps, the spec IDs and `--app`), writing
nothing. With no `[[apps]]`, `app` is null.

**Check**: `specone adopt --check` (for CI) writes nothing and
takes no lock, like `--dry-run`, and sets `check: true`; it exits 1 with
`ok: false` when any `files[].action` is not `unchanged` (a stale
adoption), else 0. `--dry-run` always exits 0.

What is adopted: in Spec Kit, every numbered item after
`**Acceptance Scenarios**` inside a `### User Story N - <title> (Priority:
Pn)` section, split on `**Given**`, `**When**`, `**Then**` (`**And**` and
`**But**` join the clause before them). Edge Cases, `FR-` and `SC-` lines
give no AC. In Superpowers, every `### Task N: <name>` heading, with its
`**Files:**` bullet lines and the checkbox steps whose title names a test
or that have a `Run:` line, with their `Run:` and `Expected:` lines. Fenced code blocks and HTML
comments are skipped.

**ID rule.** Spec ID: `SK` + the feature folder name, or `SP-` + the plan
file name without its `YYYY-MM-DD-` date. The name is folded to ASCII
(NFKD) and upper-cased, every run of other characters becomes one `-`, and
a segment that starts with a digit joins the part before it with no `-`
(`003-user-auth` gives `SK003-USER-AUTH`, `20260319-143022-export` gives
`SK20260319143022-EXPORT`, `2026-12-01-2fa.md` gives `SP2FA`,
`oauth-2-login` gives `OAUTH2-LOGIN`). An empty name gives `SK-FEATURE` or
`SP-PLAN`. The ID is cut at a part boundary to 38 characters. A clash with
any spec ID in `specs_dir` or any ID in the mapping (gone ones included)
adds `-B`, `-C`, ... `-Z`, then `-BB`. AC IDs are `<spec ID>-AC01`,
`-AC02`, ... in file order on the first run.

**Re-runs.** IDs are read from the mapping, never recomputed, so IDs edited
by hand are kept. Items are paired in three passes, each over unpaired
items in file order: same fingerprint (sha256 of the text, whitespace
collapsed, `*` removed: `unchanged`), same anchor (story title and Given
clause, or task name: `changed`), same position (story and scenario
number, or task number: `changed`). Old items left are `gone` and keep
their number; new items get the number after the highest ever used. A
deleted source marks its spec and all its ACs `gone`. A run with no source
change leaves every file byte for byte the same.

**Mapping file** `.specone/adopted.json` (commit it; `.specone/.gitignore`
ignores only `*.lock`): `{"schema_version": 1, "specs": [...]}`, each spec
with `id`, `tool`, `status` (`active`/`gone`), `source`, `source_spec`,
`title`, `generated`, `generated_sha256`, `next_ac`, `adopted_on`,
`gone_on`, `items`, `app` when set (and `goal` for a plan); each item with `id`, `status`,
`adopted_on`, `gone_on`, `line`, `anchor`, `position`, `fingerprint`, plus
`story`, `story_title`, `priority`, `scenario`, `text` (Spec Kit) or
`task`, `title`, `files`, `test_steps` (Superpowers). Keys are sorted, specs
and items sorted by ID.

**Generated spec** `<specs_dir>/<id lower>/spec.md`: front matter `owner`
= the tool name, `generated: specone adopt`, `source`, `app` when set, and for a plan
`source_spec`, `code` and `tests` (Create/Modify and Test paths made only of
`[A-Za-z0-9_./-]`). Gone ACs are listed under `## Retired ACs`, never as AC
headings; a deleted source gives `status: deprecated`. Adopt rewrites only
generated specs it owns (listed in the mapping, bytes equal to
`generated_sha256`); a missing one is recreated.

**Refusals** (exit 1, `specone.error/1`, nothing written): a path outside the
project root (also through a symlink), a missing path the mapping does not
list, a path inside `.specify/`, a path argument that cannot be read or
has no recognised format (the message names both formats), `specs_dir`
equal to `specs` or the root, above or inside a Spec Kit feature folder,
or inside `.specify/` or `docs/superpowers/`, `mapping_invalid` (bad JSON,
another `schema_version`, an invalid or duplicate ID, an invalid `app`),
an unknown `--app`, a new adopted spec without `--app` when there are two
or more apps, "not written by
specone adopt: <path>", and "generated spec was edited by hand: <path>".

**Warnings:** `scenario_incomplete` (a scenario lacks When or Then; still
an AC), `scenario_not_gwt` (a numbered item with no `**Given**`; no AC),
`spec_without_scenarios`, `plan_without_tasks` (no adopted spec),
`task_without_test_step` (its AC says the deliverable works),
`source_unrecognised` and `source_unreadable` (found by discovery and
skipped: no format, a symlink, over 1 MB or not UTF-8).

## specone.audit/1

```json
{
  "schema": "specone.audit/1",
  "ok": true,
  "checked": 2,
  "advisories": [{
    "id": "GHSA-aaaa-bbbb-cccc", "aliases": ["CVE-2099-0001"],
    "summary": "Prototype pollution", "package": "lodash", "ecosystem": "npm",
    "version": "4.17.20",
    "apps": [{"app": "web", "source": "web/package.json", "line": 1}],
    "severity": {"level": "high", "source": "database", "vectors": []},
    "cwe": ["CWE-1321"], "fixed": ["4.17.21"], "upgrade_to": "4.17.21",
    "url": "https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc"
  }],
  "packages": [{"name": "lodash", "ecosystem": "npm", "version": "4.17.20",
                "advisories": ["GHSA-aaaa-bbbb-cccc"], "upgrade_to": "4.17.21"}],
  "not_checkable": [{"app": "api", "name": "fastapi", "ecosystem": "python",
                     "constraint": ">=0.110", "source": "api/requirements.txt",
                     "line": 2, "reason": "no resolved version"}],
  "warnings": [],
  "errors": [],
  "report": null
}
```

`checked` counts the unique `(ecosystem, name, version)` queries sent to
OSV (`POST https://api.osv.dev/v1/querybatch`, then `GET /v1/vulns/{id}` once
per ID). Only registry versions are sent: a resolved value that is a git
URL, a `file:`/`link:` path or an alias is listed in `not_checkable` with
reason `not a registry version`, and URL user info and known token formats
in its `constraint` are masked. At most 50 result pages per query; an
endless or repeated page token is an unexpected answer (exit 1). The text
output ends with one line naming what was sent to api.osv.dev. With advisories it also prints one line per package with more than one
advisory and an `upgrade_to`, and always the line "checked direct
dependencies only" (only the direct dependencies that stack detection
lists are checked). Withdrawn records are dropped; two IDs that name each other in
`aliases` are listed once (one with a severity, then a `GHSA-` ID, then the
lowest ID). `severity.level` is `critical|high|medium|low|unknown`, from the
database rating (`MODERATE` is `medium`), else a CVSS 3.x base score
computed by the CLI, else `unknown`. `fixed` lists the fix versions of the
package's `ECOSYSTEM`/`SEMVER` ranges; `upgrade_to` is the lowest fix above
the installed version, or null when there is none or the versions cannot
be compared. `packages` has one row per package version
with advisories: `name`, `ecosystem`, `version`, `advisories` (IDs) and
`upgrade_to`, the lowest listed fixed version that fixes all of them (the
highest of their own `upgrade_to`, by the CLI's version order), or null
when one of them has none. Advisories are sorted by severity, package and ID; exit 0
whether or not there are any. `warnings` are the stack detection warnings.

With `--sarif PATH --input FILE` (`-` reads stdin), the input is
`{"findings": [...], "waivers": [{"id", "by", "reason"}]}` (a bare list is
findings without waivers). Findings use the `specone findings add` format
below with lens `security` and no `ac`. A waiver `id` is `F<n>` (the n-th
finding of the input) or an advisory ID or alias of this audit. Invalid
input gives exit 1 with `errors` (`field` `waiver.<name>` for a waiver) and
no file; it is checked before OSV is called. `PATH` must be inside the
project root and not a secret file name. The report holds one result per
code finding (`security/<slug>`) and one per advisory and manifest
(`dependencies/<id>`, severity critical blocker, high major, medium minor,
low nit, unknown major), mapped as in `review.sarif`; a waived item has
`suppressions` and `properties.waiver` `{by, reason, at}` (`at` is the UTC
date). `report` is then `{"path", "results", "code_findings",
"advisories", "waived"}`.

## `specone findings add` input

The reviewer output (`--input FILE`, default stdin) is a JSON list of
findings, or an object with a `findings` list. Each finding:

```json
{"severity": "blocker", "slug": "open-redirect", "file": "src/app.ts", "line": 12,
 "ac": "LOGIN-AC01", "summary": "...", "evidence": "...", "verified": false}
```

`severity` is `blocker`, `major`, `minor` or `nit`; `slug` is lower-case
words joined by `-`; `file` and `line` may be left out when `ac` names an AC
of the spec; `verified` is always `false` for now; `lens` defaults to `--lens`;
`cwe` and `fix` are optional. A finding reported again with the same lens,
slug and file as a waived one keeps its waiver; waiving a finding twice is
refused (exit 1). `summary` and `evidence` (and waiver text) are masked
before anything is written: known token formats, and a quoted value of 8
or more characters assigned to a name containing `key`, `secret`, `token`
or `password` in any case (`API_KEY = "***"`); the
same masking applies to `specone audit --sarif`. `findings add` also notes
the review in the spec's state file (`last_review`); when that note exists
but `review.sarif` is missing, the moves the blocker guard checks are
refused with `review_missing` "review.sarif is missing; run the review
again".

A finding may carry `"same_as": "F8"` (input only, never stored; null counts
as absent) when it reports a stored finding again under other words: `F8`
takes the reported slug, AC and other fields, is reopened if it was fixed,
counts as reported in that run, and no new ID is added (FINDING-SAME-AS).
Once a finding takes a new key with `same_as`, another finding of the same
run without `same_as` under its old key is a new finding.
Every `same_as` is checked before anything is written. Exit 1 (a data
refusal; APPROVE-PR-AC04) with
`specone.error/1` and a message starting `bad_same_as:`, naming the
reported finding and the reason, when a value is not a string `F<number>`,
names no stored finding, names one of another lens, file or task, names a
waived or accepted finding, is used twice in the run, or would give the
finding the key (lens, slug, file, AC) of another stored finding.
`specone audit` input does not accept `same_as`.

## Refusals (`specone.move/1`, `specone.approve/1`, `specone.lane/1`)

A refused move lists each reason as `{"code", "message", "forceable"}`.
`--force` (with a non-empty `--note`) passes only when every refusal is
forceable. Codes: `not_allowed` (the transition table), `use_approve`,
`approval_stale`, `not_in_spec_review`, `validation_errors`, `open_questions`
(CLI-APPROVE), `no_spec_waiting` and `several_waiting` (APPROVE-NO-ID, `specone approve` without an ID), `open_blockers`, `review_missing`, `open_majors` and
`task_review_missing`, `knowledge_missing` and
`plan_unchecked`, `plan_missing`, `red_green_missing`,
`done_validate`, `done_test_missing`, `done_verify_missing`,
`done_review_missing`, `done_uncommitted` and `lane_too_late`
(CLI-WORKFLOW), and `green_missing` (NO-BEHAVIOR-CHANGE, with
`--no-behavior-change` only). Only `plan_missing`, `plan_unchecked`,
`red_green_missing`, `task_review_missing`, `done_validate`,
`done_test_missing`, `done_verify_missing`, `done_review_missing`,
`done_uncommitted`, `open_majors` and `knowledge_missing` are forceable.

The done guard names each missing item:
`done_validate` (errors of `validate --require-tests` for the spec),
`done_test_missing` (no spec `test`, app `test` or app `check`;
then `done_verify_missing` is not added),
`done_verify_missing` (since the spec last entered `verifying`: no matched
`verify` run of the test command at HEAD, with a configured `[[apps]].test`
only a run of that command counts; no matched run of a configured `lint` or
`typecheck`; or the last run of some command failed; when the app sets
`check`, instead: no matched `verify` run of `check` at
HEAD, or the last run of `check` or of the spec's own `test` failed; other
verify runs are ignored and the hint names `--cmd "<check>"`; runs with
`dirty` true, recorded with uncommitted feature files, never count), `done_review_missing` (no `last_review` in `review.sarif`, one at another
commit than HEAD, or the `spec-compliance` or `security` lens not recorded
at HEAD in `last_review.lenses`, or listed in `last_review.dirty_lenses`;
outside git both lenses recorded) and `done_uncommitted` (feature
files with uncommitted or untracked changes, or tracked files flagged
skip-worktree or assume-unchanged whose content differs from HEAD (a flagged
file missing from the working tree does not count), outside `.specone/**`
(except `.specone/config.toml`, which counts),
caches and the spec's own folder (lock files count); names up to 5, then
"and N more"; when git fails inside a repository, or git resolves another
work tree than the project root (for example through `GIT_DIR` or
`GIT_WORK_TREE`), the state is unknown and the refusal says so). A run or
review counts as at HEAD when only runtime files (`.specone/**` except
`.specone/config.toml`, caches, `review.sarif`) changed since its commit and
`spec.md` did not.
The red/green guard: with a configured `test`, a red
run counts only when it used that command.

## specone.next/1 rule order (public contract)

```json
{"schema": "specone.next/1", "ok": true, "spec_id": "LOGIN", "action": "build",
 "reason": "continue from implementing", "command": "/specone:spec LOGIN",
 "cli_command": "specone context LOGIN", "step": "implement"}
```

`step` is the build step
`/specone:spec <ID>` starts with, for a spec in `approved` to `verifying`, else null:

| State | step |
|---|---|
| `approved` | `plan` (full lane), `implement` (quick lane) |
| `planned`, `implementing` | `implement` (implement resumes at the first unchecked task, and only makes its move when the green run already passed) |
| `reviewing` | `review` |
| `verifying` | quick lane with no review at HEAD: `review` (the review); a passing `verify` run since entering `verifying` and a review at HEAD (the done guard's own checks): `done`; else `verify` |

"Review at HEAD" is the `last_review` in `review.sarif` at the current HEAD
commit with both end-review lenses recorded at it (outside git, both lenses
recorded).

`cli_command` is the plain CLI form of the same step, for
a terminal or an AI tool without the `/specone:*` commands; it equals
`command` when that is already a CLI command, and is null when there is
nothing to do.

When the project has the launcher `.specone/bin/specone`, commands in `reason`,
`command` and `cli_command` name it instead of bare `specone` (bare `specone` is
not on PATH in a project).

Without `.specone/config.toml`, `specone next [id]` returns
`{"spec_id": null, "action": "init", "command": "/specone:spec <idea>",
"cli_command": "specone init"}` with exit 0 (`/specone:spec` sets up on first use).
For configured projects, plugin commands below are the fallback when the
portable skill is not placed. A placed `.claude/skills/specone-<name>` uses
`/specone-<name>`; a placed `.agents/skills/specone-<name>` uses
`the skill specone-<name>`. This applies to spec and status recommendations,
including the project's no-spec `specone next` result.
For one spec (`specone next <id>`), the first matching rule wins:

| # | Condition | action | command |
|---|---|---|---|
| 0 | a generated spec (`generated: specone adopt`) | `prove` (its host tool owns the flow) | `/speckit.specone.verify` (Spec Kit) or `/specone:status` (Superpowers); `cli_command`: `specone adopt <source> && specone validate --require-tests <ID>` |
| 1 | state `blocked` | `answer blocked question` (reason = the question) | `/specone:spec <ID>` |
| 2 | open blocker findings and an active state or `done` | `fix blockers` (reason lists IDs) | `/specone:spec <ID>` |
| 2a | approval stale (ACs changed after approval; not `draft`, `spec_review`, `cancelled`) | `re-approve` (reason names the ACs) | `specone state set <ID> spec_review --by <name>` (`draft` instead of `spec_review` when the spec is `done`) |
| 3 | `spec_review` and `review-request.md` exists | `developer review` (reason: the spec waits for a developer to review and approve it with `specone approve <ID>`, which records the git `user.name` as the approver; `--by "<name>"` for another name; `specone approve` without the ID when it is the only spec waiting) | `specone approve <ID>` |
| 4 | `spec_review` | `approve` | `/specone:spec <ID>` (`cli_command`: `specone approve <ID>`, or `specone approve` when this is the only spec waiting) |
| 5 | `draft` | `review spec` | `/specone:spec <ID>` |
| 6 | `planned`, `implementing`, `reviewing`, `verifying` | `build` | `/specone:spec <ID>` |
| 7 | `approved` | `start build` | `/specone:spec <ID>` |
| 8 | `done` | `done` | null |
| 9 | `cancelled` | `cancelled` | null |

For the project (`specone next`), generated specs are skipped (rule 0 is
only for `specone next <id>`), and the most urgent group wins: init, then upgrade (a spec's `state.json` or `metrics.json` still uses a name from before 0.6: `{"spec_id": null, "action": "init", "command": <the init skill>, "cli_command": "specone init"}`), blocked
questions (1), open review blockers (2), waiting approvals (2a, 3, 4), specs in
progress (6, then drafts 5), approved specs not started (7); then, when the
project has `.specify/` or `docs/superpowers/plans/`: `{"spec_id": null,
"action": "adopt", "command": "specone adopt"}` when it has no specs at all or
`specone adopt --check` would change something (or refuses), else, when it has
adopted specs, `{"spec_id": null, "action": "prove", "command":
"/speckit.specone.verify"}` (`/specone:status` when the first adopted
spec is from Superpowers) with `cli_command` `specone validate
--require-tests`; otherwise
`{"spec_id": null, "action": "spec", "reason": "nothing to do", "command":
"/specone:spec <idea>"}` (the reason is "no specs yet; write the first one"
when there are none). When no spec is in progress and an app's `stack.md` is not
confirmed, the step is that one step instead (NEXT-ONE-STEP): `{"spec_id": null,
"action": "init", "reason": "review stack.md of <apps>, then confirm it",
"command": <the init skill>, "cli_command": "specone stack detect [--app <app>]
--write --confirmed"}` (`--app` when one app is unconfirmed); once confirmed, the
step is `spec`. Within a group the first spec in folder order wins.

## Warning codes

Warnings never change the exit code. Each has `code`, `message` and a `file`
or `files` entry when one file is to blame.

- `specone init` (in `warnings`): `knowledge_mode_invalid` (the config's
  `[knowledge] mode` is not `common` or `apps`; `common` is used),
  `claude_settings_invalid` (`.claude/settings.json` is not a JSON object with
  a permissions list; left as is), `test_command_not_found` (an app's test
  program is not on `PATH`), `launcher_absolute` (the launcher points outside
  the project), `speckit_found` (a `.specify/` folder exists; run
  `specone adopt`), `tools_ignored` (git ignores a placed skill path),
  `skills_duplicated` (a tool also reads `.claude/skills/`) and
  `skills_conflict` (a placed skill folder differs from specone's, or a swap
  left a staging folder).
- `specone context` (in `warnings`): `app_unknown` (the spec's `app` is not in
  `[[apps]]`), `file_over_budget` (a knowledge file is over
  `file_token_budget`), `module_paths_invalid` (a module file has no valid
  `paths` list), `knowledge_mode_invalid` (as for init).
- Module scan (`init`, `context`): `no_modules` (an app has no modules by its
  layout) and `modules_capped` (only the first modules by path are kept).
