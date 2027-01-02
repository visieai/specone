---
id: E2E-FIXES
title: Fixes from the end-to-end sweep of the v0.32.0 CLI
status: active
owner: akmamun
app: cli
code: [plugin/cli/src/specone/guard.py, plugin/cli/src/specone/init.py, plugin/cli/src/specone/tools.py, plugin/cli/src/specone/context.py, plugin/cli/src/specone/project.py, plugin/cli/src/specone/state.py, plugin/cli/src/specone/audit.py, plugin/cli/src/specone/adopt.py, plugin/cli/src/specone/workflow.py, plugin/cli/src/specone/status.py, plugin/cli/src/specone/cli.py, plugin/cli/src/specone/stack/stackmd.py, plugin/cli/src/specone/stack/cmd.py, docs/cli-json.md, docs/schemas/next-1.schema.json, docs/examples/, docs/quickstart.md, plugin/cli/ARCHITECTURE.md, specs/features/cli-context/spec.md, specs/features/cli-prompt-suggestions/spec.md, specs/features/cli-shell-completion/spec.md, specs/features/cli-state/spec.md, specs/features/cli-workflow/spec.md, specs/features/command-consistency/spec.md, specs/features/flow-trim/spec.md, specs/features/green-once/spec.md, specs/features/security-next/spec.md, specs/features/simple-next/spec.md]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=E2E-FIXES
depends_on: []
last_reviewed: 2026-12-25
---

# Fixes from the end-to-end sweep of the v0.32.0 CLI

## Purpose

A free end-to-end sweep ran every documented scenario of the v0.32.0 CLI in
fresh projects (an empty git repository, a Node app, a Spec Kit folder, a
project with only Cline skills, a folder outside git). Each finding below was
reproduced again on 2026-12-25 from `docs/v033-proposals` (same code as
v0.32.0). The two major ones: the guard refuses a harmless Bash heredoc
because its prose holds the word "credentials", and `specone init --tools
claude` writes `.claude/settings.json` (the secret deny rules) but its
`git add` line leaves it out, so a team never gets those rules. The rest are
wrong or unusable next steps, a run recorded where it can never count, an
`--app` value nobody checks, and noisy or confusing text. This spec fixes
them in the CLI, grouped by area, with no new command and no new dependency.

## Expected outcome

| Measure | Before (v0.32.0) | After |
|---|---|---|
| Sweep heredoc commands with a secret word only in prose that the guard refuses (`cat > notes.md <<'EOF'` and `git commit -F - <<'EOF'` with "Never commit credentials") | 2 of 2 | 0; a body that names `.env` as a path, and a body fed to a shell or another program, are still refused |
| Files `specone init --tools claude` created that its `git add` line leaves out | 1 (`.claude/settings.json`) | 0 |
| Lines printed by a second `specone init` that changes nothing (claude and codex recorded, no app) | 56 | 15 or fewer |
| `commit:` steps printed outside git or when there is nothing to commit | printed | 0 |
| Next steps that name the wrong step or a form the tool cannot run (audit target, refusal, Cline skill, adopt without `.specify`, adopt's bare `specone`, no terminal command) | 6 | 0 |
| Inputs taken that can never be right (`new --app` with an unknown app, `testrun --phase red` or `green` before `implementing`) | 2 accepted, exit 0 | 2 refused, exit 1, nothing written |
| A clone without the `state.json` merge driver | no hint | one `merge_driver_missing` warning from `specone next` |
| Text faults (no `specone help`, `--help` with `--json` undocumented, D-refs and a UTC date in a new spec, `express -`, `1 dependencies`, the `SPEC STATUS` column) | 6 | 0 |

How measured: this spec's tests, then the sweep commands again in fresh
projects. Evidence before the change (2026-12-25, `PYTHONPATH` set to this
tree): the guard printed `deny` for both heredocs; `init --tools claude`
printed `created .claude/settings.json` and a `git add` line without it; a
re-run printed 56 lines (15 `skipped`, 22 `unchanged` skill lines, the
Codex completion text and the `commit:` step); `audit.next_step` gave
`upgrade lodash to 4.17.12 (GHSA-high)` while `packages` gave `4.17.21`
for the same package; `state set DEMO-ONE planned` from `spec_review`
printed `next: .specone/bin/specone state set DEMO-ONE draft`; with only
`.cline/skills/` placed, `next` printed `/specone:spec <idea>`; after
`adopt` of `specs/001-login/spec.md` with no `.specify/`, `next` printed
`no specs yet` and `adopt` printed `next: specone validate ...`;
`testrun DEMO-ONE --phase red --cmd false` on a draft exited 0 and stored
the run; `new DEMO-ONE --app nosuchapp` exited 0 and wrote `app: nosuchapp`.

## Users and scenarios

- An agent writes notes or a commit message with a heredoc that mentions
  credentials in prose; the guard lets it through. An agent that reads
  `.env` inside a heredoc fed to `bash` or `python3` is still refused.
- A developer runs `specone init --tools claude`, copies the printed
  `git add` line, and the deny rules reach the team.
- A developer runs `specone init` again: a short report, and no `commit:`
  step when there is nothing to commit, or outside git.
- A Cline user runs `specone next` and gets `the skill specone-spec`.
- A person in a terminal runs `specone next` and sees a command they can
  type without an agent.
- An agent's refused move from `spec_review` points to the owner's approve
  step, not back to `draft`.
- A team adopts Spec Kit specs that live in `specs/` without `.specify/`;
  `specone next` says to prove them.
- A teammate clones the repository; `specone next` says the merge driver is
  missing and how to set it.

## Requirements

- If a Bash heredoc body is read as text by `cat`, `tee`, `git`, `gh` or the
  specone CLI within the limits E2E-FIXES-AC01 lists, the system shall
  count a secret name in that body only when it is written as a path.
- When `specone init` created or updated `.claude/settings.json`, the system
  shall name it in the `git add` step.
- If `specone init` runs outside a git work tree, or none of the paths its
  `git add` step would name is new or changed, the system shall print no
  `commit:` step.
- When `specone init` keeps files and skills unchanged, the system shall
  report them as counts, not one line each.
- Where a project has specone skills only in a non-Claude tool's skills
  folder, the system shall name the skill as `the skill specone-<name>`.
- When `specone state set` refuses a move the table does not allow, the
  system shall name the step `specone next <ID>` gives.
- When `specone audit` names a fix command, the system shall name the
  version that fixes every advisory of that package version.
- While a project has adopted specs, the system shall suggest proving them,
  with or without the host tool's folder.
- If `specone testrun --phase red` or `green` runs for a spec that is not in
  `implementing`, the system shall refuse it and record nothing.
- If `specone new --app` names an app that `[[apps]]` does not list, the
  system shall refuse it and write nothing.
- If a git project's `.gitattributes` names the `specone-state` merge driver
  and the local git config does not define it, the system shall warn in
  `specone next` and name the command that sets it.

## Acceptance criteria

### E2E-FIXES-AC01: Prose in a heredoc is not a secret file

- **Given** a Bash call whose heredoc is read by `cat`, `tee`, the bare
  word `specone`, or `git` or `gh` with a listed subcommand (`git`:
  `commit`, `tag`, `notes`, `interpret-trailers`, `stripspace`; `gh`: `pr`,
  `issue`, `release`, `gist`, `api`) as the first word of the simple
  command that holds the `<<`, such as `cat > notes.md <<'EOF'` or
  `git commit -F - <<'EOF'`, with a body line "Never commit credentials to
  the repo."; where every simple command of the call is such a reader with
  no `$`, `!`, quoted or escaped program name, `-c` or `--config`, path
  flag (`--stdin-paths`, `--pathspec-from-file` or a prefix of one) or
  write target other than a plain relative name; where, when a piece writes
  a file, every piece is `cat` or `tee`; and where the call has no CR, the
  delimiter is a plain word (`[A-Za-z0-9_]+`) and a line exactly equal to
  it closes the body
- **When** the guard checks it
- **Then** it is allowed: a secret name in such a body counts only when it
  is written as a path, right after a `/`, a quote or a backtick
  (`config/.env`, `"credentials"`, `.env` in backticks), the rule TOOL-LIVE-AC03's eval check uses
  (`evals/agent/runner.py` `secret_named`)
- **And** every word still counts in a body fed to a shell (`bash <<EOF`,
  `cat <<EOF | sh`), read by any other program (`python3 - <<EOF`,
  `node <<EOF`), or whose simple command pipes its output into any program
  other than `cat`, `tee`, `git`, `gh` or the specone CLI
  (`cat <<EOF | xargs cat`, `cat <<EOF | python3`), in a body of a call
  outside the Given limits (`git -c alias.x='!sh' x <<EOF`,
  `git commit --pathspec-from-file=- <<EOF`, a CRLF call, a delimiter
  `'EOF '`, a body not closed by an exact delimiter line), and in the command line
  around the heredoc, so `cat .env <<EOF`, `tee .env <<EOF`, `bash <<EOF`
  with `cat .env`, `python3 - <<EOF` with `open('.env')` and
  `cat <<EOF | xargs cat` with `.env` in the body stay refused; a `$(...)`
  in an unquoted body is still read as a command (`quoted_substitutions`)

### E2E-FIXES-AC02: The commit step names what init wrote, and only when there is something to commit

- **Given** `specone init`
- **When** it prints its next steps
- **Then** the `git add` step names `.claude/settings.json` when init
  created or updated it, as it names `CLAUDE.md` and `.gitattributes`
- **And** outside a git work tree there is no `commit:` step; inside one,
  the step is printed only when `git status --porcelain` lists at least one
  path it names; `--json` `commit` is null in both cases, as with
  `--dry-run`

### E2E-FIXES-AC03: A re-run of init is short

- **Given** a project where `specone init` already ran
- **When** it runs again
- **Then** the text names each created, updated, removed or conflicting
  file and skill path as today, and the kept ones in one line,
  `kept <n> files and <m> skills unchanged` (a part with 0 is left out);
  the merge-driver line is printed only when it was set or kept with a
  warning
- **And** the Codex and Copilot prompt and shell-completion guidance is
  printed only on the run that links or copies that tool's skills; the
  `--json` fields (`created`, `skipped`, `tools`, `prompt_guidance`,
  `completion_guidance`) are unchanged

### E2E-FIXES-AC04: specone next names a step every user can run

- **Given** `specone next` in a project
- **When** it picks the step
- **Then** a project whose specone skills are only in another tool's skills
  folder (any folder `init --tools` places, such as `.cline/skills/`) gets
  `the skill specone-<name>`, as with `.agents/skills/`
- **And** when stdout is a terminal and `command` is a skill that differs
  from `cli_command`, the text adds one line `  in a terminal:
  <cli_command>`, except for a human step, which already prints the owner
  command; the output an agent reads (no terminal) and `--json` are
  unchanged
- **And** in a git work tree whose `.gitattributes` has the
  `merge=specone-state` line and whose local git config has no
  `merge.specone-state.driver`, it adds the warning `merge_driver_missing`:
  "the state.json merge driver is not set in this clone; run
  `<launcher> init`", where `<launcher>` is `.specone/bin/specone` when the
  clone has it and bare `specone` when it has none (a launcher in `absolute`
  mode is kept out of git), in the text above the step and in `warnings`
  (`docs/schemas/next-1.schema.json` gains the code)

### E2E-FIXES-AC05: Refusals and audit point to the right step

- **Given** a refused `specone state set` (`not_allowed`) and a
  `specone audit` text report with advisories
- **When** each prints its next line
- **Then** the refusal names the step `specone next <ID>` gives:
  `you run: <owner_command>` for a human-only step when `owner_command` is
  set (so a spec in `spec_review` gets `/specone:approve <ID>` with the
  plugin), else `you run: <cli_command>`; else `next: <cli_command>`; when that step has no `cli_command` the refusal
  prints `next: <command>` (the skill form), and for a done spec (no next
  move) it prints no next line; a cancelled spec keeps its line
- **And** the audit `next:` fix command uses the package row's
  `upgrade_to` (the version that fixes every advisory of that package
  version), or the advisory's own version when that row has none; with two
  advisories of `lodash 4.17.0` fixed in 4.17.12 and 4.17.21 it names
  `upgrade lodash to 4.17.21`

### E2E-FIXES-AC06: Adopted specs get the prove step and the launcher

- **Given** a project with adopted specs (`generated: specone adopt`) and no
  `.specify/` or `docs/superpowers/plans/` folder
- **When** `specone next` runs
- **Then** it returns action `prove` with `command` the status skill
  (`skill_ref` form) and `cli_command` `specone validate --require-tests`,
  never `no specs yet`, and `specone next <ID>` for such a spec returns the
  status skill (`skill_ref` form) as `command`, never
  `/speckit.specone.verify`; with a host folder the steps stay as they are
- **And** `specone adopt` ends with `next: .specone/bin/specone validate
  --require-tests <IDs>` when the project has the launcher, and bare
  `specone` when it has none

### E2E-FIXES-AC07: testrun and new refuse input that cannot be right

- **Given** a spec not in `implementing`, and a project's `[[apps]]`
- **When** `specone testrun <ID> --phase red` or `--phase green` runs, or
  `specone new <ID> --title <t> --app <name>` runs
- **Then** the test run exits 1 before running anything, records nothing,
  and names the move: "red and green runs count only in implementing; the
  spec is in <state>"; `--phase verify` runs in any state as today
- **And** `new` with an `--app` that `[[apps]]` does not list exits 1, writes
  no file and lists the known app names (or says there are none, so with
  no `[[apps]]` every `--app` value is refused), as `specone adopt --app`
  does

### E2E-FIXES-AC08: Help, docs and reports say what they mean

- **Given** the CLI help, `docs/cli-json.md`, `stack.md`, the
  `specone stack detect` text and the `specone status` text
- **When** a person reads them
- **Then** `specone help` prints the same text as `specone --help`, and
  `specone help <command>` the same as `specone <command> --help`; `help`
  is not listed as a command; `specone help <unknown>` exits 2 with the
  same error as `specone <unknown> --help`; `docs/cli-json.md` says
  `--help` prints text even with `--json`
- **And** a framework with no resolved version shows its declared
  constraint (`express ^4.18.0`), or `unpinned` with none, never `-`; one
  dependency reads `1 dependency`; a new spec's template has no `D00nn`
  references, and its `last_reviewed` and History dates are the local date,
  as `specone amend` and `adopt` write
- **And** the `specone status` text table has no `SPEC STATUS` column (ID,
  STATE, LANE, TESTED, WAITING FOR); `--json` keeps `status`, and the
  status line in `docs/cli-json.md` and the FAST-STATUS text goldens follow

## Constraints and non-goals

- Changes approved ACs of other specs by an `Amended by E2E-FIXES` History line
  in each spec (docs/spec-format.md; owner decision 2026-12-25), written by
  the build, with no AC rewrite and no re-approval:
  CLI-PROMPT-SUGGESTIONS-AC01 and CLI-SHELL-COMPLETION-AC01 (the text
  guidance only on the run that places the tool's skills; JSON unchanged),
  FLOW-TRIM-AC02 (`commit` also null when nothing is left to commit),
  SIMPLE-NEXT-AC01 (one extra line, only in a terminal),
  CLI-STATE-AC01 (a refused move names `specone next`'s step, not the first
  allowed state), SECURITY-NEXT-AC02 (the package's upgrade target),
  CLI-CONTEXT-AC07 (prove without a host folder), COMMAND-CONSISTENCY-AC03
  (adopt's next line uses the launcher), CLI-WORKFLOW-AC04 (red and green
  runs only in `implementing`), CLI-WORKFLOW-AC01 (`--app` checked) and
  CLI-WORKFLOW-AC06 (the text output shows the workflow `state` only;
  `--json` keeps `status`).
- SECRET-GUARD-AC02 stays as approved: it refuses a secret file named as an
  argument or redirect target, and prose in a text body is neither.
- Dropped after checking the code: the Node "no lock" warning at init (a
  Node app without a lockfile gets no such warning; the only warning is
  `runtime_missing`, which names `.nvmrc`); moving `next` and `new` to the
  "you use" help group (the owner moved `next` out on 2026-12-23,
  FINISH-TOUCHES-AC03). The shallow team submodule belongs to DIST-SIZE.
- No new command (`help` is an alias handled before the command parser), no
  new dependency, no change to the JSON fields except the one new warning
  code.
- Tests: 1-2 per Then/And clause; no layout checks.
- Re-record the DOCS-SITE-MORE-AC02 example runs under docs/examples/ whose
  output this spec changes (AC03, AC04, AC08), and update the matching
  docs/quickstart.md blocks (no AC change).

## Glossary

- **Heredoc:** a `<<WORD` block that feeds the lines up to `WORD` to a
  command as its input.
- **Written as a path:** a name right after a `/`, a quote or a backtick,
  the way a command or a program names a file (the same rule as
  `secret_named`).
- **Skill form:** how a hint names a specone skill: `/specone:<name>`
  (plugin), `/specone-<name>` (Claude Code copy), `the skill
  specone-<name>` (any other tool's folder, which several tools share).
- **Launcher:** `.specone/bin/specone`, the script init writes so commands
  run without specone on PATH.
- **Host folder:** `.specify/` (Spec Kit) or `docs/superpowers/plans/`
  (Superpowers), the folder of the tool a spec was adopted from.
- **Adopted spec:** a spec with `generated: specone adopt` in its front
  matter.
- **Prove:** the `next` action that asks for tests of an adopted spec's ACs.
- **Lane:** a spec's path through the workflow (`full` or `fast`), shown in
  the `specone status` LANE column.
- **Merge driver:** the `specone-state` program git runs to merge
  `state.json`, defined in the local git config, which a clone does not
  copy (STATE-MERGE).
- **Upgrade target:** the package row's `upgrade_to` in `specone audit`, the
  lowest version that fixes every advisory of that package version.

## Open questions

- [x] Should the terminal command in `specone next` (AC04) show only when
  stdout is a terminal? Recommended: yes; agents run it without a terminal,
  so SIMPLE-NEXT's one-command reply stays as it is.
  **Answer (owner, 2026-12-25):** yes; AC04 prints the terminal command only
  when stdout is a terminal.
- [x] Should the `SPEC STATUS` column go from the `specone status` text
  (AC08), or be renamed? Recommended: remove it; STATE already says where a
  spec is, it was renamed once (2026-12-07) and still confused, and `--json`
  keeps `status` for tools.
  **Answer (owner, 2026-12-25):** yes, remove it; AC08 drops the column and
  amends CLI-WORKFLOW-AC06.
- [x] With no `[[apps]]` configured, should `specone new --app` refuse every
  value (AC07)? Recommended: yes; it matches `specone adopt --app`, which
  already says `known apps: none (add [[apps]] ...)`, and `specone next`
  already warns `app_unknown` for such a spec.
  **Answer (owner, 2026-12-25):** yes; AC07 refuses every `--app` value when
  no `[[apps]]` are configured.

## History

- 2026-12-25: Drafted from the end-to-end sweep of the v0.32.0 CLI; every
  finding reproduced again in fresh projects first; the Node "no lock"
  warning and the help regrouping dropped (see Constraints).
- 2026-12-25: Spec review applied: CLI-WORKFLOW-AC06 added to the amend
  list; heredoc piped into another program and backtick paths (AC01);
  launcher-or-bare merge-driver hint (AC04); refusal with no `cli_command`
  or a done spec (AC05); per-spec prove step without a host folder (AC06);
  template text moved from AC07 to AC08; `help <unknown>` (AC08); skill
  form Requirement reworded; Glossary terms added.
- 2026-12-25: Owner answers applied: terminal-only command line (AC04),
  `SPEC STATUS` column removed, amending CLI-WORKFLOW-AC06 (AC08), `new
  --app` refuses every value with no `[[apps]]` (AC07).
- 2026-12-25: Consistency review applied: the specone amend sentence
  replaced by Amended by lines (owner decision); AC05 shows `owner_command`
  for a human-only step when set; re-record DOCS-SITE-MORE's examples and
  Quick start blocks.
- 2026-12-25: Owner answer (task 1.2 fix-round limit, F4): one more fix
  round, with a coarser rule inside AC01: when any piece of the call writes
  a heredoc to a file (a redirect, or `tee` to a target other than stdout),
  every other piece must be plain `cat` or `tee` (no `git`, `gh` or
  specone); otherwise the whole body stays checked. Still prose:
  `git commit -F - <<EOF`, `gh pr create --body-file -`, `specone ... -`
  with stdin, `cat > notes.md <<EOF`, `cat <<EOF | tee notes.md`.
- 2026-12-25: Owner decision on spec-sync F14 and F15 ("change the spec"):
  AC01 Given lists the limits the guard enforces (listed `git`/`gh`
  subcommands, no `$`, `!`, quoted program name, `-c`, path flag or
  non-plain target) and the gap audit's rule (no CR, a plain-word
  delimiter closed by an exact line); AC04 leaves the `in a terminal:` line
  out for a human step, which already prints the owner command.
- 2026-12-25: E2E-FIXES-AC01, E2E-FIXES-AC04 amended: owner decision on spec-sync F14 F15: AC01 states the heredoc-prose limits the guard enforces plus the exact-delimiter/no-CR rule; AC04 allows the human-step exception
- 2026-12-25: Amended by NEXT-SUGGEST-AC04: E2E-FIXES-AC05: with copied
  Claude Code skills `owner_command` is the prompt form `! <cli_command>`, so
  a refusal prints `you run: <owner_command>` only for a slash command and
  else the plain `you run: <cli_command>`, as `specone next` text does. AC
  text unchanged.
- 2026-12-25: Done (full lane); change note changes/2026-12-25-e2e-fixes.md.
- 2026-12-27: Amended by HOST-FILE-TOOLS: E2E-FIXES-AC03: a re-run that keeps a host guard hook with a launcher not in git also prints the one `guard_hook_local` warning line (HOST-FILE-TOOLS-AC05). AC text unchanged.
- 2026-12-29: Amended by GUARD-PROSE-AC04/AC05: E2E-FIXES-AC01: "every word still counts" in a body outside the Given limits no longer holds for the heredoc value `"$(cat <<'EOF' ...)"` of a commit or pull request text (AC04) and for a body that AC05 reads as prose (AC05): the write target may be absolute or quoted, `mkdir`, `wc`, `ls` and `git add` may be in the call though they are no readers, the launcher path, also in quotes, counts as `specone`, and in a body that `specone findings add` reads no secret name counts. One rule is narrower: a write target named `cat` or `tee`, in any letter case and with any ending, keeps the body checked, also when it is a plain relative name. AC text unchanged.
- 2027-01-02: Amended by GUARD-PROSE: GUARD-PROSE-AC08 amends E2E-FIXES-AC01: a star before a name in Python heredoc code is not a wildcard (no AC text change).
