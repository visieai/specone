# Spec-driven development with AI agents

One page on the specone way: what to do, what the agent does, and why it
works. Install first: [README](https://github.com/visieai/specone/blob/main/README.md#quick-start).

## The idea

An AI agent writes code fast, but "done" from an agent is a claim, not a
proof. Spec-driven development puts a short, approved spec in front of the
code, and specone's CLI checks by code (not by prompt) that the code meets
it:

1. every acceptance criterion (AC) has a test;
2. each test was seen failing before the code, and passes now;
3. nothing ships with an open blocker.

The flow has four stages. The boxes inside each stage are the checkpoints
the CLI enforces:

```mermaid
flowchart LR
  subgraph Spec
    s1[questions] --> s2[spec review]
  end
  subgraph Approve
    a1[you approve the ACs]
  end
  subgraph Build
    b1[plan] --> b2[failing tests] --> b3[code]
  end
  subgraph Ship
    v0[review and fixes] --> v1[verify] --> v2[done]
  end
  Spec --> Approve --> Build --> Ship
```

The quick lane skips the separate spec review and plan. You still approve
the criteria. Code review runs in the `verifying` state before verification.

A spec moves through the states `draft`, `spec_review`, `approved`,
`planned`, `implementing`, `reviewing`, `verifying` and `done`, or stops in
`blocked` or `cancelled`. The full lane reviews code in `reviewing`; the
quick lane skips `planned` and `reviewing`. A spec whose AC was only amended
to match behavior another spec already built and proved goes from
`approved` straight to `verifying` after your approval (the amend path).

## What you do

```text
/specone:spec Users can reset their password by email
```

specone asks only the questions the code cannot answer. Each question comes
with a recommended answer. In Claude Code you pick in a picker, the
recommended option first. Elsewhere the questions are lettered `A.`, `B.`,
...; reply `yes` to accept every recommendation, or answer each by letter
(`A: F1`, `B: no`). Then you approve the ACs. That is your main job:
the ACs are the contract. You run the approval yourself. In Claude Code,
type the command the agent shows: `/specone:approve CHECKOUT`. Only a
person can start it. The approver name comes from git `user.name`. You can
leave out the ID when only one spec waits, or when your branch names it.
In other tools, run `specone approve CHECKOUT` in a terminal; `--by
"<name>"` approves under another name. Legacy specs (no `state.json`,
for example written before specone was set up): run `specone approve
--baseline [<ID>...]` once to record
your approval of their current ACs without moving them, so a later change
shows as `approval_stale`. `/specone:waive <ID> <finding>... <type> <reason>` closes review findings
the same way, with one reason type: `false-positive` (the finding is
wrong), `accepted-risk` (it is real, and you accept the risk) or `wont-fix`
(it is real, and you will not fix it). In
Claude Code, a hook stops the agent from approving or waiving a
finding, or forcing a move, on its own.

You approve once: the agent shows the ACs and the approve command as its
`Next:` line, with no separate "Approve?" question. In Claude Code the build
goes on right after `/specone:approve`; in other tools, say so in your next
message.

The next step is often one key away: setup turns on prompt suggestions in
Claude Code, so the `Next:` step often shows as grey text you accept with
the right arrow or Tab. Claude Code makes these suggestions on a
best-effort basis and skips them in some turns; the `Next:` line always
has the command. Turn it off in `/config`.

A spec has one AC per behaviour. Variants and edge cases go under that AC
or into Constraints, so specs stay short. Bugs go to `/specone:fix <bug>`.

When lost, run `/specone:status` (your specs and what waits for you) or
`/specone:help` (the commands; `/specone:status` shows the next step). In other AI tools the
same commands are the skills `specone-<name>`. The `specone <command>`
lines you may see are terminal commands the agent runs for you
([where you type what](https://github.com/visieai/specone/blob/main/README.md#where-you-type-what)).

## In a team: someone else approves the spec, engineers build

The standard split: whoever owns the requirement approves **what** (the
ACs), and the engineering team builds **how** (plan, tests, code). The
approver can be any other person on the team: a tech lead or any engineer,
as with design docs and RFCs, or a product owner, as in Scrum and BDD.
specone makes the split checkable: approved ACs are
frozen by hash, and code cannot reach done until each AC has a test seen
red, then green.

A second approver is optional. The default, `[reviewers] spec =
"self"`, lets the person who runs `/specone:spec` approve the ACs, after
specone's spec-reviewer agent has reviewed the draft. That fits a solo
developer or a small team where the engineer decides what to build. Use
the setup below when another person should confirm the ACs: the
requirements come from someone else (a client, a PM), the team wants peer
review of specs, as with code, or the feature is high risk (billing,
security, customer data).

**One-time setup**

- In `.specone/config.toml`, set `[reviewers] spec = "developer"`. The spec
  then waits for someone other than its author to approve it (the name
  means "another person", not only a developer).
- Add the [review Action](https://github.com/visieai/specone/blob/main/review/README.md) to pull requests.

**Per feature: two pull requests**

1. **Spec PR.** Someone (an engineer, or the person who owns the
   requirement) runs `/specone:spec <idea>`. The spec-reviewer agent
   reviews the draft first. The spec stops in `spec_review` with a
   `review-request.md` next to it. Commit the spec folder on a branch such
   as `spec/<id>` and open a pull request.
2. **Spec review.** A teammate who is not the author reviews the ACs in
   the pull request, like any code review, and comments until they are
   right. To approve, a reviewer with write access approves the spec's
   pull request on GitHub. Then the owner runs `/specone:approve <ID> --pr <n>`
   in Claude Code, or `specone approve <ID> --pr <n>` in a terminal. The
   reviewer's GitHub login is recorded. The reviewer may also run
   `specone approve <ID>` themselves. Commit the changed `state.json`. Then the spec PR is merged.
3. **Code PR.** On the updated `main`, an engineer runs `/specone:spec
   <ID>`. It builds on branch `feat/<id>` (`fix/<id>` for a fix), with the
   spec ID in lower case: plan, failing tests, code, review, verify,
   knowledge, done. The engineer pushes and opens the pull
   request with `pr.md` as its description.
4. **Code review.** Engineers review the code. The review Action checks
   that every AC is tested and that no approved AC changed. An AC changed
   in the code PR is a `spec-drift` blocker until it is approved again.

`--by` is not an identity check: anyone can type a name. The protection is
the pull request review your team already uses, and the review Action,
which never counts an approval made in a pull request from a fork.

## What the agent does

After you approve, the run goes on by itself. It never asks "continue?".
It stops only for:

- questions the code cannot answer (asked once, in one batch);
- your AC approval;
- a finding that needs your choice;
- tests still failing after 3 verify rounds, or another retry limit (3 red
  attempts, 3 green failures);
- anything that would install a package, push or touch secrets.

When the spec is done, the agent asks "Push `<branch>` and open a PR?
Recommended: yes" and runs `specone pr <ID>` only on your yes.

Resume with `$specone-spec <ID>` in Codex or `/specone:spec <ID>` in Claude Code.
Use `specone next <ID>` in a terminal to see the current step.

The agent reads `specone context <ID>` before building. In the full lane
it writes the plan first. In both lanes it runs `specone branch <ID>`
and enters `implementing` before recording the failing tests.

| Step | What happens |
|---|---|
| Plan | Tasks, each with "reuse: ..." (an existing helper) or "new pattern: <why>" |
| Tests | Tests for each AC; `specone testrun <ID> --phase red` records them failing |
| Code | Implement the change, then run `specone testrun <ID> --phase green` with the same configured test command as red. A fix that changes no behavior runs it with `--skip-proven`: when another spec already passed the app's full `test` cleanly at this commit, that run is reused (`proven_by`) instead of running the suite again |
| Review | Two reviewers check the whole diff, one for spec compliance and one for security (in the quick lane, one reviewer checks both) |
| Verify | Record the app check with `specone testrun <ID> --phase verify --cmd "<check>"` or run the configured test, lint and type checks separately. Then run `specone validate <ID> --require-tests` and compare the change with the spec |
| Knowledge | New facts and patterns, each citing a real `file:line` (or "nothing new" with a reason) |
| Done | Change note and PR description; every commit is a Conventional Commit |

In Claude Code, the simple jobs (the spec review and the knowledge step)
run on the faster model `[models] light` in `.specone/config.toml`
(default `sonnet`; set it to `inherit` to use your main model everywhere).
Other AI tools ignore this setting. Reviewers get only
the knowledge they need (`specone context <ID> --role review`).

A step that grows long writes a handoff note (`specone handoff`) and a
new agent continues, so no agent works from a full, stale context.

## Rules that keep agents honest

- **The ACs are frozen once approved.** A change is a new approval, and
  the spec's History says why.
- **Tests name their AC**, for example `test_PWRESET_AC01_link_sent` or a
  `covers: PWRESET-AC01` comment. That is how `specone validate
  --require-tests` traces them.
- **Red first.** A test run that failed at collection or import (a missing
  module, a syntax error) never counts as red.
- **No invented facts.** Versions come from the project's own files
  (`.specone/knowledge/apps/<app>/stack.md`). Every knowledge line cites
  a real source, and `specone validate` reports one that does not exist.
- **Same problem, same solution.** A pattern says "how we do X here", with
  one canonical `file:line`. New patterns go to
  `.specone/knowledge/apps/<app>/patterns/<spec-id-lower>.md`, written by the
  done step of each finished spec, so parallel specs never edit the same
  file. Existing `patterns.md` files (such as
  `.specone/knowledge/common/patterns.md`, created by `specone init`) are
  still read. The agent gets the patterns that match its files, and review
  flags a duplicated helper or a second way of doing a known thing.
- **The CLI decides, the prompt reasons.** State, traces, test results
  and the done guard live in the CLI and in each spec's `state.json`, so any AI
  tool gets the same answer.

## The files

```text
specs/features/<id-lower>/spec.md     # the spec: front matter, ACs, History
specs/features/<id-lower>/state.json  # state, approvals, red/green runs (commit it)
.specone/config.toml                  # settings
.specone/knowledge/                   # stack, patterns and notes, with sources
.specone/state/                       # local working files (never committed)
.specone/reports/                     # generated reports (never committed)
```

`.specone/state/` holds local working files: review diffs, handoff notes
and lock files. It is never committed: `specone init` lists it in
`.specone/.gitignore`. Deleting it loses no proof: the approvals and the red and
green runs live in each spec's `state.json`.

When two branches or worktrees record runs for the same spec, git merges its
`state.json` with specone's merge driver: `specone init` adds
`specs/features/*/state.json merge=specone-state` to `.gitattributes` and sets
the driver in the local git config. The driver joins both sides' runs and
keeps a move made on one side; two different moves or approvals stay a normal
git conflict. A fresh clone or CI without the driver uses git's line merge;
run `specone init` to set it.

`.specone/reports/` holds generated reports. It is ignored through
`.specone/.gitignore`, which `specone init` writes.

The spec format (version 1) is described in [spec-format.md](spec-format.md).

## Optional settings

**One check command.** Give an app the command your CI runs, and verify
runs exactly that:

```toml
[[apps]]
name = "web"
path = "apps/web"
check = "npm run ci"      # runs from apps/web; must include the tests
```

Verify then runs `check` once (plus the spec's own `test`, when set) and
`specone validate --require-tests`, and a spec reaches done only when
`check` passed at the current commit with no uncommitted feature files.
Red and green runs still use the test command. Without `check`, verify runs
the app's `test`, `lint` and `typecheck` commands.

**Ticket link.** Add an optional `ticket:` to a spec's front matter, an ID
such as `PROJ-123` or a URL. The done step copies it, exactly and as plain
text, into the change note (`- Ticket: PROJ-123`) and the PR text.


**All settings.** `specone init` writes `.specone/config.toml` with these
defaults. The CLI reads `[[apps]]`, `[quick]` `max_acs`, `max_apps` and
`max_files`, `[size]`, `specs_dir`, `ignore_apps`, `[knowledge]`, `[init] rule`,
`[secrets] files`, `[audit] public_registries`, `private_packages` and
`go_version`, `[updates] check`, `tools` and `[agents]`
`max_context_tokens` and `stall_hours`; the skills read the rest (`[quick]`
`allow_new_dependencies`, `[reviewers] spec`, `[models]`, `[audit] schedule`,
`[ci] pr_check` and `[agents]` `max_tool_calls`).

| Setting | Default | What it does |
|---|---|---|
| `[[apps]]` `test`, `lint`, `typecheck`, `check` | from `specone stack detect` | The commands red, green and verify run, from the app's folder |
| `[[apps]]` `test_spec` | not written | A command that runs one spec's tests, with `{id}` for the spec ID, for example `"make test-spec SPEC={id}"`: red and green run it when the spec sets no `test`; verify never does |
| `[[apps]]` `clean_run` | not written (`false`) | `true` runs verify runs, and green runs with `--skip-proven`, in a temporary `git worktree` checkout of HEAD that is removed after the run; the work tree's git-ignored `node_modules`, `.venv` and `venv` folders are linked in, nothing else; the run records `checkout: "clean"`. Falls back to the work tree, with a note, outside git, with submodules, or when the checkout or a link cannot be made. Off by default: build output is not in the checkout, so compiled projects rebuild every run |
| `[quick]` `max_acs`, `max_apps`, `max_files` | 2, 1, 3 | Limits for the quick lane |
| `[size]` `max_acs`, `max_apps`, `max_estimated_files` | 7, 1, 15 | Above these, specone suggests splitting the spec (a warning only) |
| `[quick]` `allow_new_dependencies` | `false` | The agent keeps a change that needs a new package out of the quick lane |
| `[reviewers]` `spec` | `"self"` | Who approves a spec: `self` or `developer` |
| `[models]` `default` | `"inherit"` | Claude Code only: not read by any step yet; agents use the main model (`inherit` uses your main model) |
| `[models]` `light` | `"sonnet"` | Claude Code only: the model for the spec review and the knowledge step (done and init) (`inherit` uses your main model) |
| `specs_dir` | `"specs/features"` | Where spec folders live |
| `ignore_apps` | none (not written) | Folders that are not apps, for example `["examples/demo"]`: `specone validate` does not warn `stack_new_app` for them, `specone next` does not suggest adding them and `specone stack detect --write` does not add them to `[[apps]]` |
| `[audit]` `public_registries` | `[]` | Extra hosts `specone audit` treats as public registries, such as a company proxy: `["npm.acme.example"]`; packages from any other non-public host are never sent to OSV |
| `[audit]` `schedule` | not written | `false` records the answer no to the weekly dependency check workflow (`specone init --no-audit-schedule`), so `/specone:init` does not ask again |
| `[ci]` `pr_check` | not written | `false` records the answer no to the pull request check workflow (`specone init --no-pr-check`), so `/specone:init` does not ask again |
| `[updates]` `check` | on (not written) | `false` stops the daily new-release notice in `specone next` (also off with `SPECONE_NO_UPDATE_CHECK=1` and in CI) |
| `tools` | written by `specone init --tools` | The AI tools that got skill copies, for example `["claude", "codex"]`; a later `specone init` re-checks their copies |
| `[secrets]` `files` | `[]` (the built-in list only) | Your own secret files, added to the built-in list: gitignore-style patterns such as `"certs/"` (a folder), `"*.secret.txt"`, `"/config/prod.yaml"` (a leading or inner `/` starts at the project root) or `"**/deploy/*.yaml"` (`**` reaches any folder). `!` allows one exact file, such as `"!pip.conf"`; never a pattern, never a key file. A bad entry is `secrets_config_invalid`: every `!` entry is off until it is fixed, while the other entries still apply. Agents never change this setting |
| `[audit]` `go_version` | not written | The Go version that really builds your Go apps, in quotes: `"1.23.4"`; `specone audit` checks the Go standard library of every Go app at it instead of the go.mod version (written by hand) |
| `[audit]` `private_packages` | `[]` | Package names `specone audit` never sends to OSV, in every ecosystem: `["@acme/*", "acme-core"]` (`*` only at the end) |
| `[knowledge]` `mode`, `common_path`, `file_token_budget` | `common` (or `--knowledge`), `.specone/knowledge/common`, 1500 | Knowledge layout (`common` or `apps`), where common knowledge lives, and the size limit per knowledge file |
| `[agents]` `stall_hours` | 6 (not written) | Hours of inactivity before a build is marked stalled. Use a positive number. |
| `[agents]` `max_context_tokens`, `max_tool_calls` | 40000, 60 | The context budget per task and the tool-call limit per agent |
| `[init]` `rule` | on (not written) | Claude Code only: `false` stops `specone init` from writing the rule block in `CLAUDE.md` (or `.claude/CLAUDE.md`) that points feature work to `/specone:spec` and bugs to `/specone:fix` (`/specone-spec`, `/specone-fix` with skill copies) |

New configs no longer get `autonomy`, the `[dependencies]` table or
`[agents] max_failed_attempts`, since specone does not read them yet.
`[reviewers] code` is still written (`"self"`) but not read yet. If an
existing config has any of these keys, `specone init` warns
`unread_setting` once per key, except for `[reviewers] code` when it still
holds init's own `"self"`. The file is not changed and keeps working.

## In CI

```yaml
- run: specone validate --require-tests --from-state implementing
```

This fails a pull request when a spec is broken, or when a spec in progress
has an AC without a test. The free [review Action](https://github.com/visieai/specone/blob/main/review/README.md) adds a spec-aware
review of each pull request.

### Weekly dependency check

`specone init --audit-schedule` (or yes when setup asks) writes
`.github/workflows/specone-audit.yml`. Every Monday, and from the "Run
workflow" button, it runs `specone audit` and keeps one open issue labelled
`specone-audit` with the advisories; with none, it closes that issue. It
needs only the job's `GITHUB_TOKEN` (`contents: read`, `issues: write`).
Setup asks once in a GitHub project; a no is saved as
`[audit] schedule = false` (`specone init --no-audit-schedule`). It is free
in public repositories and uses Actions minutes in private ones. GitHub
pauses scheduled workflows in a public repository after 60 days without
activity; re-enable it on the repository's Actions tab. To update the
workflow after upgrading specone, delete the file and run
`specone init --audit-schedule` again. A Go project with private modules
must add `GOPRIVATE: <patterns>` to the `env` of the workflow's "Check
dependencies" step; else the private module paths are sent to OSV.

### Pull request check

`specone init --pr-check` (or yes when setup asks, in the same batch as the
weekly check) writes `.github/workflows/specone-check.yml`. On each pull
request, and from the "Run workflow" button, it runs
`specone validate --require-tests` and fails the job when that fails. It
needs only `contents: read`. A no is saved as `[ci] pr_check = false`
(`specone init --no-pr-check`). An existing file is never changed; to
update it, delete it and run `specone init --pr-check` again.

Setup prints the `git add ...` command for the files it wrote (its `commit`
field); specone commits nothing itself. After a spec is done, the spec and
fix skills ask "Push `<branch>` and open a PR?". Only on your yes they run
`specone pr <ID>`. It pushes the spec's branch and opens the PR with `gh`.
Without `gh` it prints the commands to run by hand.

## Already using another spec tool?

Keep it. `specone adopt` gives Spec Kit scenarios and Superpowers plan
tasks stable AC IDs, and `specone validate --require-tests` shows which
have no test. See [install.md](install.md#spec-kit-and-superpowers).

## Working across Git worktrees

Use `specone next ID` or `specone status` to see the build folder, branch,
tool and last activity. A stalled build may still be running. Check with
the owner before using `specone handoff ID --takeover --by Codex`.
This records the previous owner in local history and writes a handoff note.
Warnings allow work to continue. Separate clones do not share this history.
