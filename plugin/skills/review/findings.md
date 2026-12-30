# Review: findings and blocked reviewers

Read by the review skill at the point it names. Follow it as if it were
written there.

Ask every question as `${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md` says: with the
AskUserQuestion tool when it is present, else as lettered text.

Here `${CLAUDE_PLUGIN_ROOT}` is `../..` from this file's folder.

## Full-lane lenses

In a tool with subagents, full lane: start
`specone:reviewer-spec-compliance` and `specone:reviewer-security` in one
message, so they run in parallel, each in a fresh read-only context.
Follow **Lens inputs** below, with the `knowledge[].path` list and
`patterns` from the review context call named in step 2. From
`specone findings scope`, pass each its `open_findings` with `id` for
`same_as`, compliance its `other_specs` and security its `secret_files`
and the stack for `app.name` named in step 2.

## Lens inputs

Give each only:
- the spec path and, in the full lane, `design.md`;
- `diff_file` and `changed_files`;
- the `knowledge[].path` list from the review context call in SKILL.md
  (only `stack.md`, `conventions.md` and the matching module notes);
- for spec-compliance: the `patterns` from the same call (each
  `title`, `file`, `line`), to flag a duplicated helper;
- for spec-compliance: `other_specs` from `specone findings scope`,
  to check those specs' ACs for drift (DRIFT-CHECK);
- the `open_findings` of its lens (`id`, `slug`, `file`, `line`,
  `summary`, from `specone findings scope` or `specone findings list`),
  so a finding still present is reported with the same `slug`; tell it
  to set `same_as` to a finding's `id` when it reports that finding
  again, even under another slug, and in an end review to return
  `{"fixed": true, "same_as": "<id>", "evidence": "..."}` for one whose
  line no longer shows the problem (FIX-FIRST);
- for security only: `secret_files` (never opened; a tracked one is
  reported by path only) and
  `.specone/knowledge/apps/<app>/stack-deps.md` when it exists (`<app>`
  is `app.name` from the same call).

## Scope

- `specone findings scope` exits 1 "... needs a git repository ...": write
  nothing, show the message and ask what to do.
- `base` is `null`: use `main` (or `master` when only that branch exists),
  say so in one line, and run
  `specone findings scope <ID> --base <ref> --json`.

## Unneeded code

The spec-compliance lens also reports each piece of code no AC needs
(its checklist item 3, D0021): the finding names the code and its
summary says "no AC requires it".

## Second pass

The verify-mode reviewer returns the findings it reproduced, complete, with
`"verified": false`. Inline: do the second pass yourself, reading only the
code each finding points at.

## Decide

Show the open findings, blockers first, one line each:
`<id> <severity> <file>:<line> <summary>` (no file when it names only an
AC). Then, without asking:
- fix every open blocker and major, and each minor in a file the change
  already touches, except a `drift_ac` finding (asked below);
- leave every other finding open: minor and nit findings stay open and
  do not block `done`. Only the owner waives one.

A finding with `drift_ac` (another spec's AC that the change makes untrue,
DRIFT-CHECK) is never fixed without asking. Ask "<id>: <drift_ac> no
longer matches. Amend <drift_ac>, or revert the change? Recommended: <one,
with a reason>" (the last line: ${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md).
- "amend": add one line to the History of the other spec A:
  `- <today>: Amended by <ID>: <drift_ac>: <what changed>. AC text unchanged.`
  Leave A's AC text, state and approval as they are; do not run any
  `specone` command on A. `specone context A` then lists this spec under
  that AC.
- "revert": the finding goes to fix mode as any fix (step 5).
A later spec-compliance run that does not report it closes it when its
file or that AC's text changed, or A has that `Amended by` line; otherwise
it stays open.

A fix that would add a behavior a user or caller can see and no AC names
(a new refusal, limit, error or rule) is never fixed silently. Ask once,
in the same question batch as the other Decide questions: "<id>: the fix
adds <behavior>, which no AC names. Fix it and name it in <AC-ID>?
Recommended: yes" (a new AC ID when no AC fits; the last line:
${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md). On yes, return
`stopped` with `next: "spec"` with the finding ID and the behavior; any
other answer goes the "fix it or change the spec" way below. A fix whose
behavior an AC already names is fixed without a question.

Ask the owner only about a finding that needs their choice: its fix
would change an approved AC, or it needs a product decision. Ask "<id>:
fix it or change the spec? Recommended: <one, with a reason>". Waiving is
human-only, never an option (`${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md`): the
owner may still say they want to waive it.
A waiver needs a reason type and a reason the user typed in this session
(asked in one question, `${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md`), and the owner
runs it. Only once the owner chooses to waive, show the plugin's waive
command with `<ID> <id> <type> <their reason>`, the type they chose, as the one `Next:` line (the `owner_command` from `specone
next <ID> --json` is it only when `<id>` is the first open blocker; the
name comes from `git config user.name`). If this skill is named `specone-review`, show
instead `! ` followed by `specone findings waive <ID> <id> --type <type> --reason "<their reason>"`, the
`cli_command` from `specone next` when it is this waive command, else built
with the launcher `.specone/bin/specone`, to run in a terminal (without the
`!`) or from the prompt of a tool with shell mode, with the line about `!` above it
(`${CLAUDE_PLUGIN_ROOT}/skills/spec/questions.md` **Owner steps**). Fill in the finding, type
and reason: the shown line is never with `<` or `>` in it. For an open
blocker the owner has not chosen to waive, the `Next:` line stays the build
command. Never run `specone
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

## Spec sync

Step 1 runs it in both lanes, right after the green run (EARLY-SYNC).

- Run `specone findings scope <ID> --full --json`. With `sync_reuse` true,
  start no sync agent and say "spec sync reused (no change since the clean
  sync)" in one line. `reuse` true never skips the sync.
- Exit 1 (no base): start no sync agent, say "spec sync deferred to verify:
  <error>" in one line and go on; verify handles the error.
- A null `diff_file` is the mismatch "no code change found for the ACs", as
  in verify.
- Else start a fresh read-only `specone:reviewer-spec-compliance` agent in
  sync mode with only the spec path, the ACs and the full `diff_file`, in
  the same message as the reviewers when they run, else alone. Without
  subagents, do the sync inline after the two lenses, by its sync mode.
- Only a returned empty `mismatches` list is clean: run
  `specone findings synced <ID> --json` right away, before any review fix
  is written. When it exits 1, show the reason in one line,
  record nothing and go on; the sync is not repeated in this round, so the
  next review round or verify runs it again. A sync agent that returns
  blocked, handoff or no `mismatches` list records nothing: follow
  **Blocked and handoff** above.
- Each mismatch is the owner's choice, as in **Mismatches** of the verify
  step's `failures.md`: ask it together with the review's own questions
  (**Decide**), recording each with `specone metrics add <ID> --question -
  --step review --json` (stdin: <text>). The choices:
  - change the code: rework to `implementing`, then the implement step's
    "Fix mode" (a failing test first);
  - change the spec: the current state (`reviewing` or `verifying`) moves
    to `spec_review` through `/specone:spec <ID>`; never edit `spec.md`
    yourself;
  - no answer: `blocked`, as in **Blocked and handoff**.
- A mismatch at the same file and line as a blocker or major being fixed is
  not asked; the next round's sync checks it again.
- A round with both review fixes and mismatches: a "change the spec" answer
  wins; the spec reopens and the pending review fixes stay open findings.
  Otherwise one move to `implementing` carries both, with the note
  `review fixes <ids>; spec sync: <refs>` (on stdin).

## Rejected

`specone findings add` exits 1 with `errors[]`: run that lens's verify-mode
reviewer once more with each `field: message` from `errors[]`, then record
again. Rejected again: stop. Show both error lists and ask the user what to
do. Do not change the state. Inline: redo the list once yourself, then ask.

## Round limit

The move to `implementing` is refused with `review_round_limit` (3 end
review fix rounds, counted by the CLI): record the question with
`specone metrics add <ID> --question - --step review --json`, ask the owner
with the open finding IDs and a recommended answer, and return `stopped`.
Never force past `review_round_limit`.

## Without subagents or hooks

Run both lenses yourself, inline, spec-compliance first, then security, as
in step 2, as a stranger to the code. Do the second pass the same way.

## While agents are still running

When only your own agents are still running and the owner has nothing to
run, approve or answer, end the reply with one plain line saying you are
waiting for them and will go on by yourself, and no `Next:` line. Add a
`Next:` line again only with a real step for the owner.
