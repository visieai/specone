# Verify: failures

Read by the verify skill at the point it names. Follow it as if it were
written there.

Ask every question as `${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md` says: with the
AskUserQuestion tool when it is present, else as lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## No test command

Neither the spec's front matter `test` nor the app's `test` is set (and
`app.check` is not set): verify fails at once. Say
  that the app has no test command (`[[apps]].test` in `.specone/config.toml`) and name the fix:
  `specone stack detect --app <app> --test-command "<cmd>" --json`, with
  the command the user confirms. Suggest one that needs no new
  dependency: `node --test` for Node 22 or newer; for Python
  `<interpreter> -m pytest` when `<interpreter> -m pytest --version`
  exits 0, else `<interpreter> -m unittest`, with `interpreter` from
  `specone stack detect --app <app> --json`; when it is null, propose no
  Python command. If that output has `test_command.action` `kept` (a
  `test` line already existed and `--replace` was not given), tell the
  user the command was kept and which one is in use
  (`test_command.command`). When this step changes `.specone/config.toml`
  (for example the test command), tell the user to commit that change on
  the main branch too (or in a separate small pull request), so other
  branches get it. Run no other check, record nothing, do not move the
  spec, and finish with status `stopped`.

## Mismatches

- A mismatch is the owner's choice. For each, ask: change the code or change the spec? Each
  question ends with `Recommended: <answer>` (the last line: ${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md). Ask up to 4 per message
  (independent questions in one batch). When the same code was already a
  review finding the owner waived (read
  `review.sarif` in the spec's folder), suggest that earlier
  decision; still ask. Record each question with `specone metrics add <ID>
  --question - --step verify --json` (stdin: <text>).
- Change the code: `specone state set <ID> implementing --by specone --note -
  --json` (stdin: spec sync: <AC ID or file:line>) (rework), then the implement
  step's "Fix mode": a behavior change, so a failing test first.
- Change the spec: hand over to `/specone:spec <ID>` as a spec-sync change,
  also for a spec that is `blocked` after "No answer now". Its reopen route
  amends the spec with itself as the source, so after approval it comes
  back to `verifying` without a rebuild. Never edit `spec.md` yourself.
- No answer now: `specone state set <ID> blocked --question -
  --json` (stdin: <text>) and stop. Leaving `blocked` later needs the user's answer:
  `specone state set <ID> <state> --by specone --note -
  --json` (stdin: <the user's answer>) (the CLI refuses it without `--note`).
- There is no third choice: every mismatch ends in a code change, a spec
  change or `blocked`.

## When a check fails

1. **Print** each failed check from its recorded run (the `specone testrun`
   JSON): `command`, `exit_code` and the last lines of `output_tail`. Never
   run a command again to get its output. A command that cannot start (exit
   code 127, or an error from the CLI) is a failed check, with the reason
   from `output_tail`. A run over the 900 s timeout fails as `timed_out`.
2. **Round count.** After the move in step 3, read once `verify_rounds`
   from `specone context <ID> --brief --json`; never count rounds yourself. The CLI counts the
   stays in `verifying` (from a move into `verifying` to the next move out
   of it) that hold a failed or timed-out `verify` run (not a `proven_by`
   copy), or that ended with a move to `implementing` whose note starts
   `verify failed:`. One stay counts once, however many runs failed in it.
   It counts only stays after the last move into `approved` and after the
   latest verify question recorded with `specone metrics add ... --step
   verify` (the user's last decision). Spec sync questions are not rounds,
   and other moves (review, fixes with no behavior change) do not reset the
   count.
3. **Move:** `specone state set <ID> implementing --by specone --note -
   --json` (stdin: verify failed: <check>[, <check>]) (rework; `<check>` is `check`,
   `test`, `lint`, `typecheck` or `validate`). With `app.check`, a failed
   run is named `check` or `test`. This move is counted too.
4. **At 3** (3 failed rounds: `verify_rounds` of step 2), **stop** and ask, recording the question with `specone metrics add
   <ID> --question - --step verify --json` (stdin: <text>) (this resets the count):
   "Verify failed 3 rounds in a row. Keep fixing, change the AC, or cancel?
   Recommended: <one, with a reason>" (the last line: ${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md).
   - keep fixing: go on with step 5;
   - change the AC: hand over to `/specone:spec <ID>` (back to `spec_review`);
   - cancel: `specone state set <ID> cancelled --by specone --json`.
5. **Fix** in the implement step's "Fix mode", with the failed checks:
   - A fix that changes behavior (a failing test, a wrong result): first a
     test that fails without the fix, then the fix; red and green runs are
     recorded as usual, and the implement step makes its normal move.
   - A fix that changes no behavior (lint, typecheck): change the code and
     commit it (a green run with uncommitted files does not count), run
     `specone testrun <ID> --phase green --json` with no `--cmd` (the
     spec's own tests when the app has a spec-scoped command, else the
     app's `test`; verify's full check still runs after), then `specone state set <ID> <next> --by specone
     --no-behavior-change --note - --json` (stdin: verify fix <check>, no
     behavior change). `<next>` is `reviewing` in the full lane and `verifying` in the
     quick lane (the CLI allows no other move out of `implementing`).
     `<check>` is one word: `lint` or `typecheck`. Never use `--force`.
   - If that green run fails, the fix changed behavior: go the
     behavior-fix way.
6. **Again.** When the spec is back in `verifying`, run this step again from
   step 1. In the full lane it reaches `verifying` through the review step,
   which `/specone:spec` runs.

## Blocked and handoff

Verify runs one helper agent, the sync reviewer; a `blocked` or `handoff`
result gets one fresh agent. Fixes go to the implement step, which handles
its own `blocked` and `handoff` results. If the user cannot answer now, run
`specone state set <ID> blocked --question - --json` (stdin: <text>) and stop.

## Without subagents or hooks

Run the three checks one after the other, and do the spec sync yourself
by the sync mode of `${CLAUDE_PLUGIN_ROOT}/agents/reviewer-spec-compliance.md`
(in other tools, `references/reviewer-spec-compliance.md` in this skill's
folder). Everything else is the same.

## While agents are still running

When only your own agents are still running and the owner has nothing to
run, approve or answer, end the reply with one plain line saying you are
waiting for them and will go on by yourself, and no `Next:` line. Add a
`Next:` line again only with a real step for the owner.
