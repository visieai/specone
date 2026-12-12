# Implement: when stuck

Read by the implement skill at the point it names. Follow it as if it were
written there.

## Test command

When `app.test` is null and the spec's front matter sets no `test`, pick
the test command yourself and say it. Pick one that needs no new
dependency: `node --test` for Node 22 or newer; for
Python `<interpreter> -m pytest` when `<interpreter> -m pytest
--version` exits 0, else `<interpreter> -m unittest`, with
`interpreter` from `specone stack detect --app <app> --json`; when it is
null, propose no Python command. Write it with `specone stack detect
--app <app> --test-command "<cmd>" --json`. The red and green runs
then both use the command in use, `test_command.command`. When this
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

- `{"status": "blocked", ...}` from any agent: show `reason` and
  `question` (and `test` or `file`), ask, then start a fresh agent with
  the answer. If the user cannot answer now, run
  `specone state set <ID> blocked --question - --json` (stdin: <text>) and stop.
  The next run returns with the `--note` move in step 3.
- `{"status": "handoff", ...}` (the agent reached `max_tool_calls`), or
  an agent that ends without a valid envelope (its turn limit): run
  `specone handoff <ID> --note - --json` (stdin: <notes, or 'agent stopped at its turn limit'>),
  then a fresh agent for the same task. A second invalid envelope for
  the same task: stop and ask.

## Green run failures

- Fail: give the output tail to a fresh implementer, then run green
  again. After 3 failed green runs, stop in `implementing`, show the
  failing output tail and ask the user. Never force.
