# Spec: blocked and outgrown

Read by the spec skill at the point it names. Follow it as if it were
written there.

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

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
