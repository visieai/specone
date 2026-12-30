# Implement: full-lane tasks

Read by the implement skill for a full-lane spec. Follow it as if it were
written there.

Ask every question as `${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md` says: with the
AskUserQuestion tool when it is present, else as lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## Host plan

- Full lane with a host plan (Host plan names a path): run the host's
  tasks the way the host plans them, in this session (for example Spec
  Kit's implement step or Superpowers' executing-plans). Tests for every
  AC before any code (Tests checks), a valid red run before the first
  non-test change (Red run) and the green run (step 8) still apply;
  separate agents and one agent per task (AC07) do not apply (D0031 item
  3). Check off each task line in `design.md` whose host tasks are done.

## Tests

5. **Tests** (full lane). Test tasks are the unchecked task lines that
write tests (the plan template starts them with "Write failing tests");
they go to a fresh `specone:test-writer` agent; code tasks go to a fresh
`specone:implementer` agent. For each task, in order:
- Run `specone context <ID> --brief --task <n> --role <role> --json`. When `over_budget` is true,
  split the task in `design.md` into smaller tasks with new numbers
  (`1.2` becomes `1.2.1`, `1.2.2`), each with its own `(covers: ...)` list
  so every AC stays covered, and run `context --task` again for each.
- Start the agent in a fresh context. Give it only: the spec ID, the task
  number, the `[agents] max_tool_calls` value (default 60) from
  `.specone/config.toml` (pass at most 60), and the path `.specone/state/<ID>.handoff.md` if it
  exists. It reads `specone context <ID> --task <n> --role <role> --json` itself.
  `<role>` is `test` for a test task and `implement` for a code task. Never
  pass the conversation. It returns the agent envelope with a summary of
  at most 300 words; keep only that.
- After the test tasks, run `specone trace <ID> --json`: every AC needs at
  least one test. Send missing ACs to a fresh test-writer.
- Then list the changed paths with `git diff --name-only` and
  `git ls-files --others --exclude-standard`. Only test files may have
  changed. A test file is one that matches `**/test_*.py`,
  `**/*_test.py`, `**/tests/**/*.py`, `**/*.test.js`, `**/*.test.ts`,
  `**/*.test.jsx`, `**/*.test.tsx`, `**/*.spec.js`, `**/*.spec.ts`,
  `**/*.spec.jsx`, `**/*.spec.tsx`, `**/*_test.go` (CLI-TRACE's defaults)
  or one of the spec's `tests` globs; a file listed under Files to change
  is never a test file. Undo any other change the agent made (with
  `git restore`, or delete a new file), never the user's paths from
  step 2, and start a fresh test-writer with the note "change only test
  files".
- Commit the tests on the feature branch (see **Commits**).

## Code tasks

7. **Code.** One fresh `specone:implementer` per code task, started as in
Tests, even when a test looks wrong to you: the implementer reports
that as `blocked`. After each agent, list the changed paths as in Tests:
- a test file changed: undo that change and start a fresh implementer
  for the task, without a question, with the note "tests are fixed;
  report a wrong test as blocked";
- a file outside the plan's files changed (the scope lock: the paths in
  `design.files[].path` from `specone context <ID> --json`, plus their
  tests): undo it, apply the Replan guard in `when-stuck.md` (a file it
  catches is asked, and more than one file changed outside the plan at
  once is asked), else stop and return status `replan` with `reason`:
  "<file>: <why the agent needs it>"; the plan step revises `design.md`
  with that reason, then this step runs again. Never add the row to
  `design.md` yourself. Test files are written only by the test-writer,
  never by the implementer.
- A request in the user's words for work outside the spec is not done
  here: say it needs its own `/specone:spec`.
- Commit each finished code task, with its line checked off (`- [ ]` to
  `- [x]`) in `design.md` in the same commit (see **Commits**), so a
  resumed run never redoes it.
- **Review next to the build** (2 or more code tasks): task N's reviewer
  starts in the background as soon as task N's implementer returned `ok`
  and its `Task: N` commit exists, while a fresh implementer runs the next
  task. It is a fresh read-only `specone:reviewer-spec-compliance` agent in
  task mode. Run `specone findings scope <ID> --task <n> --json` first and
  give the reviewer only its `diff_file`, the spec path, `design.md` and the
  `patterns` from `specone context <ID> --task <n> --json`. Record its
  findings with `specone findings add <ID> --lens task --task <n> --input
  <file> --json` and read `task_round` from the result.
  - While `task_round.open` is not empty, a blocker or major from task N's
    review is fixed by a fresh implementer with the finding, and committed;
    then task N is reviewed again in the background, and the loop repeats.
    To review task N again, run `specone findings scope <ID> --task <n>
    --fixes --json` instead; the first review keeps `--task <n>` alone.
    Give the fresh reviewer its `diff_file` and task N's open findings,
    plus the inputs above. Task N's open findings are the scope's
    `open_findings` whose task is N, of any severity, with their `id`,
    `file`, `line` and `summary`. The reviewer reports with
    `same_as` only those still present in task N's code. Record a
    re-review that finds nothing as `[]` with
    `specone findings add <ID> --lens task --task <n> --input <file>
    --json`. That closes each of task N's open findings whose file changed,
    and the others stay open. Start no other pass to confirm it.
    A fix implementer for task N starts only after the running implementer
    has returned, so one writer at a time changes the spec's files.
  - When `task_round.limit_reached` is true (3 fix rounds, CLI-counted),
    the step starts no new agent: record the question with
    `specone metrics add <ID> --question - --step implement --json`, ask
    the owner with the open finding IDs and a recommended answer, and
    return `stopped`.
  - With one code task, only the end review runs; the last code task gets
    no task review. Never run a green testrun per task: the one green run
    is step 8.
