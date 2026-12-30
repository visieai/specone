# Spec: blocked and outgrown

Read by the spec skill at the point it names. Follow it as if it were
written there.

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## Step status

A step returned a `status` other than `ok`:

- `fixes` (review) or `failed` (verify): run implement (it works in fix
  mode), then continue from the new state (start table).
- `blocked`: ask its question (see **Blocked** below).
- `stopped` with `next: "spec"` (the owner chose to change the spec or the
  AC): reopen it (**Reopen**, step 3) in the spec skill.
- `stopped`: a retry limit was reached; stop and finish.
- `refused` (done): show the refusals and stop; the spec stays in
  `verifying` and the next run verifies again.
- `outgrown`: see **Quick lane outgrown** below.
- `replan` (implement needs a file outside the plan): load the plan step
  with implement's `reason` as the reason for change, then run implement
  again.
- `handoff`: see **Handoff** below.

## Blocked

- State `blocked`: show `state.question` and ask it. Run
  `specone next <ID> --json`; its `cli_command` names the target state.
  Then run
  `specone state set <ID> <target> --by specone --note - --json` (stdin: <the user's answer, word for word>).
  Target `spec_review`: the spec needs approval again; run **Review and
  approval**. Else continue from the new state.
- A step returns `blocked`: ask its question and give the answer back to
  the same step.
- The user cannot answer now: run
  `specone state set <ID> blocked --by specone --question - --json` (stdin: <text>) and
  stop (Finish).

## Quick lane outgrown

If implement returns `outgrown`, name only its `exceeded` rows, each with
its `limit`, `max` and `actual`, for example "quick.max_files: 5 files,
the limit is 3". Then run `specone lane <ID> full --json` (from
`implementing` or `verifying` the CLI moves the spec back to `approved`, as
rework with the note `lane switch`) and continue with plan.

## Handoff

A step returned `handoff`: run
`specone handoff <ID> --note - --json` (stdin: <its notes>), then run the step again;
a fresh agent starts from `specone context <ID> --json` and the handoff
note only.

Never paste a subagent's transcript or a step's tool output into this
session; keep only the four-field results. A new session resumes from
`specone context` and `.specone/state/<ID>.handoff.md` alone.

## Without subagents or hooks

Do the spec review yourself, in a separate pass: read the agent file
(`${CLAUDE_PLUGIN_ROOT}/agents/spec-reviewer.md`, or
`${CLAUDE_SKILL_DIR}/references/spec-reviewer.md`; in other tools:
`references/spec-reviewer.md` in this skill's folder), reread only the
files it lists as input, play a strict spec reviewer, and use its
checklist and its return format. Record and show the findings exactly as
in step 1 and step 2 of **Review and approval**. Run every build step yourself, in this
session, in the same order, and write the handoff note after each step.
Reviews run inline, one lens after the other.
