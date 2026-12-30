# Implement: when stuck

Read by the implement skill at the point it names. Follow it as if it were
written there.

Ask every question as `${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md` says: with the
AskUserQuestion tool when it is present, else as lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## Test command

When `app.test` is null and the spec's front matter sets no `test`, pick
the test command yourself and say it. Pick one that needs no new
dependency: `node --test` for Node 22 or newer; for
Python `<interpreter> -m pytest` when `<interpreter> -m pytest
--version` exits 0, else `<interpreter> -m unittest`, with
`interpreter` from `specone stack detect --app <app> --json`; when it is
null, propose no Python command. Write it with `specone stack detect
--app <app> --test-command "<cmd>" --json`. The red and green runs
then both use the command in use, `test_command.command`, narrowed by the
CLI to the spec's own tests when it can. When this
step changes `.specone/config.toml` (for example the test command),
tell the user to commit that change on the main branch too (or in a
separate small pull request), so other branches get it.

## Red run problems

- Tests for code that does not exist yet: import inside the test, or
  add a stub module that fails. A file-level import error is a collection
  error, not a valid red run. In Vite/Vitest projects a missing module
  fails at collection even inside a test, so use a stub module there.
- `run.collection_error` true: the tests failed at collection or import,
  so the CLI does not count the run (`matched` is false). Also read
  `run.output_tail`: a `SyntaxError` or failures only in other tests do
  not count either. A missing module that the test loads inside the
  test and turns into an assertion (`assert.fail(...)`, `self.fail(...)`)
  is an assertion failure. Give the output tail to a fresh test-writer
  to fix the tests, then run red again. At most 3 red attempts in
  total; then stop in `implementing`, show the last output tail and ask
  the user.
- A `timed_out` run counts as a failed attempt.
- A new test that passes on red: say "behavior may already exist" with
  the test name and its AC, keep the test and skip the code for that
  AC. Never weaken the test.

## Agent results

- A full-lane implementer `blocked` with `file` (a path outside Files to
  change): apply the Replan guard below; when it passes, ask nothing; stop
  and return status `replan` with `reason` `<file>: <why>`, once per file.
  A second `blocked` for the same file after that replan is asked like any
  other `blocked` below.
- **Replan guard** (before any `replan` for a file). A sensitive file is
  asked like any other `blocked` below, never `replan`: any file under
  `.specone/`, `.github/`, `.claude/` or `.agents/`; any file in the
  spec's own folder; a file named `Makefile`, `AGENTS.md`, `CLAUDE.md`,
  `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements*.txt`,
  `Pipfile`, `package.json`, `go.mod`, `go.sum`, `Cargo.toml`, `Gemfile`,
  `pom.xml`, `build.gradle*`, `*.lock` or `*-lock.*`, matched on the file
  name at any depth; a test file as defined under Tests in `full-lane.md`.
  Compare names without regard to letter case. Also ask instead of
  `replan` when `## Auto-replans` in `design.md` already lists the file or
  already has three entries; a missing list counts as zero. A `file` with
  a line break, or not a plain relative path (absolute, with a `.` or
  `..` part, with a colon, or starting with `owner approved`), is asked
  too, and so is more than one file outside the plan at once. When the owner approves an asked file, return `replan` with
  `reason` `owner approved: <file>: <answer>`.
- `{"status": "blocked", ...}` from any agent (also one without `file`, or
  with `pattern`): show `reason` and `question` (and `test`, `file` or
  `pattern`), ask, then start a fresh agent with
  the answer. If the user cannot answer now, run
  `specone state set <ID> blocked --question - --json` (stdin: <text>) and stop.
  The next run returns with the `--note` move in step 3.
- `{"status": "handoff", ...}` (the agent reached `max_tool_calls`), or
  an agent that ends without a valid envelope (its turn limit): run
  `specone handoff <ID> --note - --json` (stdin: <notes, or 'agent stopped at its turn limit'>),
  then a fresh agent for the same task. A second invalid envelope for
  the same task: stop and ask.

## Lint and typecheck

Before the green run (step 8, and after a fix in **Fix mode**): for each
of `app.lint` and `app.typecheck` from `specone context <ID> --json`
that is set, run it once from the app folder with the shell tool, not
through `specone testrun` (no run is recorded). On a failure, a fresh
implementer fixes a non-test file and a fresh test-writer fixes a test
file without changing what a test checks; then both run again (one round
is one run of each set command; a command that cannot start fails the
round); after 3 failed rounds, stop in `implementing`, show the output
tail and ask the user, as for green failures. An unset command is
skipped without a message.

## Green run failures

- Fail: give the output tail to a fresh implementer, then run green
  again. After 3 failed green runs, stop in `implementing`, show the
  failing output tail and ask the user. Never force.

## Fix mode

- In a new session, read the open findings from `open_findings` of
  `specone findings scope <ID> --json`, and why the spec was sent back from
  the `note` of its last `history` item (`specone state get <ID> --json`).
- After each fix, run **Lint and typecheck** above before the green run.
- A fix that changes behavior: a test that fails without it, red run, fix,
  green run, as in the skill's steps 6 to 8.
- **Small-fix route** (a tool with subagents). Use it when the round has
  exactly one finding to fix: a blocker or major with `file` and `ac` set,
  whose fix changes behavior, and the branch step reported no user's paths.
  Record HEAD as `<since>`. Start one fresh implementer in small-fix mode
  with only the spec ID, the finding (`id`, `ac`, `file`, `line`,
  `summary`) and `<since>`. Then run
  `specone findings fixcheck <ID> --since <since> --json`.
  - With `fix_ok` true, commit the fix (`fix(<ID>): ...`). Lint, typecheck
    and the green run follow as today.
  - With `fix_ok` true but no uncommitted fix (for example, the agent
    stopped after a valid red run and wrote no fix), commit nothing. Keep the test
    commit and its red run. A fresh implementer writes the fix, as with
    `fix_ok` false.
  - With `proof_ok` true and `fix_ok` false, undo the uncommitted fix
    (never the user's paths). Keep the test commit and its red run. A fresh
    implementer writes the fix, as today.
  - With `proof_ok` false, undo the agent's commit and changes (never the
    user's paths). Run today's fix: a fresh test-writer, the red run, then
    a fresh implementer.
  - Every undo keeps the spec folder's `state.json`, `metrics.json` and
    `review.sarif`, so recorded runs and findings stay. For example, run `git reset --soft <since>`, then
    restore only the agent's other paths. Never touch the user's paths.
  - When the small-fix implementer returns `blocked`, still run fixcheck
    and act on its result as above. Ask no question for it. A test that
    passed on red then shows up in today's fix as "behavior may already
    exist".
- Any other round runs fix mode as today: user's paths present, more than
  one finding, a minor or nit, no `ac`, a fix with no behavior change, a
  verify fix or a task review fix. The fresh re-reviewer runs after every
  fix.
- A fix that changes no behavior (lint, types, a nit, removing unneeded
  code): commit the fix (a green run with uncommitted files does not
  count), then the green run
  `specone testrun <ID> --phase green --json` with no `--cmd`, never
  with one (the spec's own tests when the app has a spec-scoped command,
  else the app's `test`), then leave with
  `specone state set <ID> <next> --by specone --no-behavior-change --note - --json`
  (stdin: `<review|verify> fix <name>, no behavior change`). It waives only
  the red/green check; a missing task review or an open major still stops
  the move. Never use `--force`.

## Without subagents or hooks

Do each task yourself, in order, one at a time, following the agent files
as instructions: `${CLAUDE_PLUGIN_ROOT}/agents/test-writer.md` and
`${CLAUDE_PLUGIN_ROOT}/agents/implementer.md` (in other tools,
`references/test-writer.md` and `references/implementer.md` in this
skill's folder). Finish all test tasks and a valid red run before you open
any non-test file for editing. Run `specone handoff <ID> --note - --json`
(stdin: <done, next>) after each task so a new session can resume.

## While agents are still running

When only your own agents are still running and the owner has nothing to
run, approve or answer, end the reply with one plain line saying you are
waiting for them and will go on by yourself, and no `Next:` line. Add a
`Next:` line again only with a real step for the owner.
