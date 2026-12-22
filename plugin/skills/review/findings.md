# Review: findings and blocked reviewers

Read by the review skill at the point it names. Follow it as if it were
written there.

Ask every question as [questions.md](questions.md) says: with the
AskUserQuestion tool when it is present, else as lettered text.

## Decide

Show the open findings, blockers first, one line each:
`<id> <severity> <file>:<line> <summary>` (no file when it names only an
AC). Then, without asking:
- fix every open blocker and major, and each minor in a file the change
  already touches;
- leave every other finding open: minor and nit findings stay open and
  do not block `done`. Never run `specone findings accept` (the plugin's
  hook refuses it); accepting is the owner's choice.

Ask the owner only about a finding that needs their choice: its fix
would change an approved AC, or it needs a product decision. Ask "<id>:
fix it, change the spec, or waive it? Recommended: <one, with a reason>".
A waiver needs a reason the user typed in this session, and the owner
runs it. Only once the owner chooses to waive, show the plugin's waive
command with `<ID> <id> <their reason>` (the `owner_command` from `specone
next <ID> --json` is it only when `<id>` is the first open blocker; the
name comes from `git config user.name`). If this skill is named `specone-review`, show
instead `specone findings waive <ID> <id> --reason "<their reason>"`, the
`cli_command` from `specone next` when it is this waive command, else built
with the launcher `.specone/bin/specone`, to run in a terminal. Never run `specone
findings waive` yourself (the plugin's hook refuses it). Never write, shorten or improve the reason yourself.
When the owner says it ran, run `specone findings list <ID> --json`;
the finding still open: say so, show the command again and do not go
on. No reason typed: the blocker stays open; the CLI blocks the move
until it is fixed or waived. "Change the spec": return `stopped`
with `next: "spec"`.

## What to ask the user

Only: a finding that needs the owner's choice (step 4), a reason for each
blocker the user does not want fixed, what to do outside git, and what to do after two rejected reviewer
outputs. Each question ends with
a recommended answer, except the waiver reason, which only the user writes.

## Blocked and handoff


- A reviewer that returns `{"status": "blocked", "question": ...}`: ask the
  user, then run a fresh reviewer for that lens with the answer.
- `{"status": "handoff", "notes": ...}`: run `specone handoff <ID> --note - --json`
  (stdin: <its notes>), then a fresh reviewer for the same lens starts from
  `specone context <ID> --json` and `.specone/state/<ID>.handoff.md` only.
- One lens per agent. Keep only its summary and findings.
