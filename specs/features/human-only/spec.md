---
id: HUMAN-ONLY
title: Only the owner approves, waives, accepts or forces
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, plugin/cli/src/specone/findings.py, plugin/cli/src/specone/cli.py, plugin/cli/src/specone/command.py, plugin/cli/src/specone/approve.py, plugin/skills/spec/review-and-approval.md, plugin/skills/fix/SKILL.md, plugin/skills/review/SKILL.md, plugin/cli/src/specone/templates/skills/, docs/cli-json.md]
tests: [plugin/cli/tests/]
depends_on: [SECRET-GUARD, CLI-APPROVE, CLI-FINDINGS, SKILL-SPEC-REVIEW, SKILL-FIX, SKILL-REVIEW, NO-BEHAVIOR-CHANGE]
last_reviewed: 2026-12-24
---

# Only the owner approves, waives, accepts or forces

## Purpose

specone's proof rests on four human acts: approving the ACs, waiving a
finding, accepting a finding, and forcing a move past a guard. Today any
caller can run them, so an agent could approve or waive for itself. With
this spec, the plugin's hook in Claude Code refuses these commands when an
agent runs them; the owner runs them with `! <command>`, which the hook
does not see. The skills ask the owner to run them instead of running
them. `specone validate` also warns about every waived blocker, as it does
for forced moves (decision D0051, item 5).

## Users and scenarios

- The owner says "yes, approve". The agent shows
  `! specone approve CHECKOUT --by "Ann"`; the owner runs it and the build
  goes on.
- An agent tries `specone findings waive` to get past a blocker. The hook
  refuses it and says the owner must run it.
- A reviewer runs `specone validate` before merging and sees each waived
  blocker with who waived it and why.

## Requirements

- When an agent's Bash call runs a human-only command, the system shall
  refuse the call and say the owner must run it.
- The skills shall ask the owner to run these commands and never run them.
- `specone validate` shall warn about each waived blocker.

## Acceptance criteria

### HUMAN-ONLY-AC01: The hook refuses human-only commands

- **Given** a Claude Code session with the specone plugin
- **When** an agent's or subagent's Bash call runs the specone CLI (a word
  whose last path part is `specone`, a word whose last path part starts
  with `python` followed by `-m specone` or `-m specone.<module>`, or the
  package's `specone/__main__.py`) with `approve`, `findings waive`,
  `findings accept` or `audit waive` (WAIVER-HUMAN-AC04), `state merge`
  (git's merge driver, STATE-MERGE), or with `--force` (or `--force=...`) on any
  specone command; also when global flags come before the command word
  (`specone --root . approve A --by me`), inside a longer command
  (`cd x && specone approve A --by me`), or when the command cannot be
  split into words (unbalanced quotes) but has `specone` followed by
  `approve`, `waive`, `accept` or `--force`
- **Then** `specone guard` denies it with `permissionDecision: "deny"` and a
  reason that names the command and tells the agent to ask the owner to
  type the matching slash command (such as `/specone:approve <ID>`,
  OWNER-COMMANDS-AC04), or for `--force` and a `gh` approval to run the
  command as typed themselves in a terminal (for `state merge`: that git
  runs it during a merge); a `-h` or `--help` after `--` is a value, not
  help; the command never runs

### HUMAN-ONLY-AC02: Other commands are still allowed

- **Given** the same session
- **When** a Bash call runs any other specone command (for example
  `specone findings add`, `specone state set X reviewing
  --no-behavior-change --note -`), a human-only command with `-h` or
  `--help` (`specone approve --help`, `specone findings waive -h`), or a
  non-specone command with these words (`git push --force`,
  `grep -rn "findings waive" plugin`)
- **Then** the hook prints nothing and the call goes on; the secret-file
  refusals of SECRET-GUARD are unchanged

### HUMAN-ONLY-AC03: The CLI takes no shortened options

- **Given** any specone command
- **When** an option is given shortened (`--forc`, `--fo`, `--no-beh`)
- **Then** it exits 2 with argparse's "unrecognized arguments" usage error
  and writes nothing; full option names work as before

### HUMAN-ONLY-AC04: validate warns on waived blockers

- **Given** a spec whose `review.sarif` has a blocker finding with status
  `waived`
- **When** `specone validate` runs
- **Then** it reports one warning `waived_blocker` per such finding,
  whatever the spec's state, with a message naming the finding ID, who
  waived it, when and the reason, and the hint "A blocker was waived; check
  the reason before merging."; the warning does not change the exit code;
  a spec with no waived blocker, or with a missing or unreadable
  `review.sarif`, gets no such warning and no crash

### HUMAN-ONLY-AC05: The skills ask the owner

- **Given** the spec, fix and review skills and their portable copies
- **When** the approval or a waiver is needed, or a move is refused
- **Then** for the approval or a waiver, the Claude Code skill shows the
  owner the exact command to run (approval: `/specone:approve <ID>`; waiver:
  `/specone:waive <ID> <finding> <type> <their reason>`) and the portable copy
  shows `<cli> approve <ID>` or `<cli> findings waive <ID> <finding> --type
  <type> --reason "<their reason>"`, with no `--by` (the git user.name), to
  run in a terminal; the skill waits, then checks the
  result with `specone state get` or `specone findings list`; when the spec
  is still not approved or the finding still open, it says so, shows the
  command again and does not go on; for a refused move it shows the
  refusals and never suggests `--force`; no skill text tells the agent to
  run `specone approve`, `findings waive`, `findings accept` or `--force`
  itself (a sentence forbidding it, or a command shown with `!` for the
  owner, is allowed); and the review skill leaves minor and nit findings
  it does not fix open instead of waiving them

### HUMAN-ONLY-AC06: Agents cannot write the proof files

- **Given** the same session
- **When** an agent or subagent calls Edit, Write, MultiEdit or
  NotebookEdit on a file named `state.json` or `review.sarif` (in any
  letter case) under the specs folder, or on `.specone/audit-waivers.toml`
  (WAIVER-STORE-AC05), or a Bash call writes one (a redirect target `>` or
  `>>`, a `tee` argument, the target of `cp`, `mv`, `install`, `ln`,
  `rsync` or `git mv`, `dd of=`, a file argument of `truncate`, `sed -i`,
  `perl -i` or `rm`)
- **Then** the hook denies it with a reason saying only the specone CLI
  writes these files (the owner edits the waiver file by hand); reading them (Read, Grep, `cat`, `jq`) and git
  commands (`git add`, `git diff`, `git commit`) are allowed

## Constraints and non-goals

- This spec amends SKILL-SPEC-REVIEW-AC02 (the self route: the owner runs
  `specone approve`), SKILL-FIX-AC02 (the same for its AC approval),
  SKILL-REVIEW-AC04 (other findings stay open, not accepted `--by
  specone`), SKILL-REVIEW-AC05 (the owner runs `findings waive` with their
  own reason) and the CLI-APPROVE scenario where the skill uses `--force`.
  Each amended spec gets a History line.
- One hook: the existing PreToolUse entry that runs `specone guard` for Bash
  (SECRET-GUARD-AC05) does both checks; `hooks/hooks.json` does not change.
- `! <command>` in Claude Code runs in the user's shell, not as an agent
  tool call; the docs do not say whether hooks see it, so the build checks
  it in a live session before done.
- Best effort, like SECRET-GUARD: a command that hides the CLI (a script
  that calls it, a renamed copy, `eval`) is not caught. Claude Code's
  permission rules and sandbox are the hard boundary. The docs say so.
- A command whose quoted text only mentions these words next to `specone`
  (`echo "specone approve"`) may be refused; the agent can reword it.
- Other AI tools have no hook; their skills carry the same "ask the owner"
  steps.
- Open minor and nit findings do not block `done` (CLI-FINDINGS), so
  leaving them open changes no guard.
- A git command that restores an old `state.json` (`git checkout`,
  `git restore`) is not refused; the CLI's approval hash and history
  checks still apply.
- Non-goal: a token, TTY or approver list check in the CLI itself.
- No new dependency.

## Glossary

- **Human-only command:** `specone approve`, `specone findings waive`,
  `specone findings accept`, or any `specone` command with `--force`.
- **`! <command>`:** Claude Code's way for the user to run a shell command
  themselves from the prompt.
- **PreToolUse hook:** a command Claude Code runs before each matching tool
  call; it can refuse the call.
- **Owner:** the person who approves the spec.
- **Blocker:** the most serious finding level; an open blocker stops the
  spec (CLI-FINDINGS-AC03).
- **Waived blocker:** a blocker finding the owner closed with `findings
  waive` and a reason.
- **Forced move:** a `specone state set ... --force --note` that overrides a
  forceable refusal (CLI-APPROVE-AC04).
- **Portable copies:** the copies of the skills for AI tools other than
  Claude Code, in `plugin/cli/src/specone/templates/skills/`.

## Open questions

## History

- 2026-12-07: Created (owner: "do", D0051 item 5).
- 2026-12-07: Spec review findings applied: matching covers global flags,
  `python3 -m`, subagents and unsplittable commands; `-h` allowed; no
  shortened options (new AC03); waived_blocker scope and hint exact;
  portable copies without `!`; owner declines covered; SKILL-REVIEW-AC05
  amended; glossary.
- 2026-12-07: Owner answers: agents cannot write state.json or
  review.sarif (new AC06, open question closed); the CLI takes no
  shortened options (AC03).
- 2026-12-20: HUMAN-ONLY-AC01 amended by FIX-BATCH-FOUR-AC07 for `--force` (owner approval of FIX-BATCH-FOUR, D0034).
- 2026-12-21: The `eval` non-goal narrowed by GUARD-GAPS-AC01 to `eval` of a variable or built text, such as `eval "$cmd"` (owner approval of GUARD-GAPS, D0057).
- 2026-12-21: HUMAN-ONLY-AC05 amended by HUMAN-COMMANDS-AC01 and AC02 (D0056 item 1): the shown waive command has no `--by` and uses the launcher or the `cli_command` from `specone next`, not the full CLI path.
- 2026-12-21: The CLI word of HUMAN-ONLY-AC01 widened by FIX-BATCH-FIVE-AC02 (owner approval of FIX-BATCH-FIVE): `specone` in any case, and `specone.cmd`, `.exe`, `.bat`, `.py`; brace lists and `$'...'` escapes are read as bash does (FIX-BATCH-FIVE-AC01). It only refuses more. AC text unchanged.
- 2026-12-22: HUMAN-ONLY-AC01's refusal text amended by OWNER-COMMANDS (owner approval): it names the matching slash command (`/specone:approve`, `/specone:waive`, `/specone:accept`) instead of `! <command>`, and the guard also refuses `specone owner`. Only a person approves, waives or accepts. AC text unchanged.
- 2026-12-23: SECRET-LIST (draft) extends the secret list (token files, `.ssh/`, `.aws/` and `secrets/` folders, path rules), allows `.env.example`, `.env.sample` and `.env.template`, and adds `[secrets] files` in `.specone/config.toml`; the AC text here changes only through `specone amend` and the owner's approval once SECRET-LIST is approved.
- 2026-12-23: GUARD-GAPS-TWO (draft) widens HUMAN-ONLY-AC01's module form to `python -m specone.<anything>` and the package's `__main__.py`, and HUMAN-ONLY-AC06 to proof-file names in any letter case and to `dd of=`, `truncate`, `ln`, `rsync` and `git mv`; the AC text here changes only through `specone amend` and the owner's approval once GUARD-GAPS-TWO is approved.
- 2026-12-23: GUARD-GAPS-TWO built: the guard now also refuses `python -m specone.<anything>` and `specone/__main__.py` (HUMAN-ONLY-AC01), proof-file names in any letter case and writes by `dd of=`, `truncate`, `ln`, `rsync` and `git mv` (HUMAN-ONLY-AC06). `specone amend` cannot run here (this approval has no per-AC hashes), so the AC text is unchanged until the owner amends and re-approves it.
- 2026-12-23: WAIVER-STORE (draft) adds `.specone/audit-waivers.toml` to the files only the CLI writes (HUMAN-ONLY-AC06); the AC text here changes only through `specone amend` and the owner's approval once WAIVER-STORE is approved.
- 2026-12-23: HUMAN-ONLY-AC06 amended by WAIVER-STORE (built): advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days; the guard denies agent writes to that file too.
- 2026-12-23: HUMAN-ONLY-AC01 and AC06 amended by GUARD-GAPS-TWO-AC01 to AC03 (module forms; any letter case; `ln`, `rsync`, `git mv`, `dd of=`, `truncate`) and AC06 by WAIVER-STORE-AC05; the old approval did not see the earlier wrapped-line edit (the AC-HASH-FULL gap), so the owner re-approves.
- 2026-12-23: To be amended by WAIVER-HUMAN (draft): HUMAN-ONLY-AC01's list of human-only commands gains `audit waive`. AC text unchanged until `specone amend` and the owner's approval.
- 2026-12-23: HUMAN-ONLY-AC01 amended: WAIVER-HUMAN: audit waive joins the human-only commands in AC01
- 2026-12-23: HUMAN-ONLY-AC01 amended: v0.32 final audit: `state merge` (git's merge driver) is refused, since an agent running it writes any state.json; a help word after `--` no longer exempts a command.
- 2026-12-23: HUMAN-ONLY-AC01 amended: v0.32 final audit fix (2026-12-23): AC text or test command aligned with the code
- 2026-12-23: HUMAN-ONLY-AC05 amended: WAIVE-ONE: findings accept removed; waive takes a reason type
- 2026-12-23: HUMAN-ONLY-AC05 amended: WAIVE-ONE (2026-12-23): accept removed; waive takes --type and several findings; help lists commands only
- 2026-12-23: HUMAN-ONLY-AC05 amended: the skills show the owner slash commands (OWNER-NEXT) and no `--by` (HUMAN-COMMANDS) (v0.32 consistency pass).
- 2026-12-23: HUMAN-ONLY-AC05 amended: v0.32 consistency pass (2026-12-23): AC text matches WAIVE-ONE and today's skills; owner re-approval
- 2026-12-23: HUMAN-ONLY-AC01 amended: v0.32 final audit: the refusal names the owner's slash command (OWNER-COMMANDS-AC04), or a terminal run for `--force` and a `gh` approval, not `! <command>`; AC text now matches the guard and its tests.
- 2026-12-23: HUMAN-ONLY-AC01 amended: v0.32 final audit (2026-12-23): AC text follows the audit fixes and owner decisions; owner re-approval
- 2026-12-24: Done (full lane); change note changes/2026-12-24-human-only.md.
