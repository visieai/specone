# specone CLI JSON output

Every specone command accepts `--json` (before or after the command name).
With `--json`, stdout holds exactly one JSON document and nothing else;
messages for people go to stderr. `--help` prints text even with `--json`;
`specone help [command]` prints the same text as `specone [command] --help`
(E2E-FIXES-AC08).

## Rules for every payload

- `"schema"` names the payload: `specone.<command>/<n>`. A breaking change
  bumps `<n>`; new optional fields do not.
- `"ok"` is `true` exactly when the exit code is 0.
- Failed checks and refusals are listed inside the payload (exit code 1).
- When a command cannot produce its result at all, it prints
  `specone.error/1` instead.
- The text has no indentation. Each top-level field, and each item of a
  top-level list, starts on its own line. Read it with a JSON parser, not by
  line; to see it indented, pipe it into `python3 -m json.tool`
  (LEAN-OUTPUT-AC01).
- Paths are POSIX style and relative to the project root.
- Free text from stdin: give a free-text option as `-` to read its text
  from stdin. These options accept it: `--note` (`state set`, `approve`,
  `amend`, `handoff`), `--question` (`state set`, `metrics add`), `--spec-finding`
  (`metrics add`), `--title` (`new`), `--reason` (`findings waive`,
  `audit waive`, `knowledge record`) and `--summary` (`knowledge record`). One trailing
  newline is removed. The rest is used exactly as given: `$(...)`,
  backticks and quotes are stored unchanged. Empty stdin is a usage error
  (exit 2), and so are two options given as `-` in one command. Skills pass
  free text this way with a quoted heredoc (`<<'EOF'`). Inline or on stdin,
  free text is at most 10,000 characters and a title at most 200; text that
  is not UTF-8 or holds a control character (U+0000 to U+001F or U+007F;
  free text allows tab, line feed and carriage return) is a usage error
  (exit 2) and nothing is written (STATE-SIZE).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success (warnings allowed) |
| 1 | A check failed, a guard refused, or an internal error happened |
| 2 | Usage error: unknown command, invalid arguments, or no project found |

## Schemas

Each schema is a JSON Schema (draft 2020-12) file in `docs/schemas/`. A
spec that adds a command adds its schema file and its row here.

| Schema | Command | Schema file |
|---|---|---|
| `specone.error/1` | any command that cannot produce its result | [error-1.schema.json](schemas/error-1.schema.json) |
| `specone.guard/1` | `specone guard` (SECRET-GUARD, HUMAN-ONLY: the plugin's PreToolUse hook; without `--json` it reads the hook payload on stdin and prints Claude Code's `deny` decision for a call that names a secret file, runs a human-only command (`approve`, also with `--pr`, `findings waive`, the removed `findings accept` (WAIVE-ONE-AC07), `audit waive`, `owner`, `upgrade`, `--force`, or approving a pull request with `gh pr review --approve`/`-a` or a `gh api` call that sends the review event `APPROVE` or writes a pull request review without an inline `COMMENT` or `REQUEST_CHANGES` event; best effort on the command text: it cannot see existing gh aliases or `gh alias import`) or writes a spec's `state.json` or `review.sarif`, the launcher `.specone/bin/specone` (or `.specone/bin/specone.cmd`) or `.github/hooks/specone.json` (also with `chmod` or a move, GUARD-SELF-AC01), changes the specone hook or its hook event in `.codex/hooks.json` or `.gemini/settings.json` or writes either from a shell (GUARD-SELF-AC02), or restores or patches such a file from git (`git checkout <rev> --`, `git restore --source`, or a readable `git apply`, `git am` or `patch` patch; a patch the guard cannot read is let through, GUARD-SELF-AC03), else nothing; it checks the same way the literal commands a call hands to a shell: `sh`/`bash`/`zsh`/`dash`/`ksh` `-c` strings, `eval` words, `echo`/`printf` text piped into a shell, here-strings and heredocs, PowerShell `Invoke-Expression`/`iex`/`&`/`PowerShell -Command` string pieces, nested up to 3 levels, and it reads `[IO.File]::` writes and raw HTTP approvals (`pulls/<n>/reviews` with the event `APPROVE`, or GraphQL `addPullRequestReview` or `submitPullRequestReview` with `APPROVE`), also in a curl or wget body file inside the project of at most 1 MB (`-d @review.json`, `--post-file`, GUARD-GAPS-THREE-AC04); still not caught: `eval` of a variable, a script file, `python -c` and other interpreters, `tmux` or `screen` command strings, PowerShell `-EncodedCommand`, an HTTP body from another file through standard input, from a file outside the project or over 1 MB, or from a file the guard cannot read, `printf` formats, and other shells such as `fish` and `tcsh`, GUARD-SHELL; the refusal of `approve`, `findings waive`, the removed `findings accept` (and `owner accept`) or `audit waive` names the slash command the owner types (`/specone:approve`; `/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>` for both waive and the removed accept; for `audit waive`, `/specone:waive <advisory ID> <reason>`), OWNER-COMMANDS-AC04, WAIVER-HUMAN-AC04; with `--json` it prints only one document, `{schema, ok: true, decision}`, where `decision` is that deny object or null, GUARD-GAPS-TWO-AC04; `--host codex|copilot|gemini` reads that tool's hook payload (Codex `PreToolUse` `tool_name` `Bash`, or `apply_patch`, whose `*** Add File:`, `*** Update File:`, `*** Delete File:` and `*** Move to:` paths are read as writes; Copilot CLI `preToolUse` `toolName` `bash` with `toolArgs`, or its `PreToolUse` form with `tool_name` `Bash`, `Read`, `Write` or `Edit`; Gemini CLI `BeforeTool` `run_shell_command`, `write_file`, `replace`, `read_file`, `glob` or `grep_search`, read as Bash, Write, Edit, Read, Glob and Grep, HOST-FILE-TOOLS-AC01 to AC03) and writes that tool's deny form (Codex the same `hookSpecificOutput`; Copilot CLI top-level `permissionDecision: "deny"` and `permissionDecisionReason`; Gemini CLI `{decision: "deny", reason}`), naming the owner command as `! .specone/bin/specone <command>` (Codex, Copilot CLI) or `.specone/bin/specone <command>` in a terminal (Gemini CLI), never a slash command, OWNER-INPUT-AC06; always exit 0) | [guard-1.schema.json](schemas/guard-1.schema.json) |
| `specone.validate/1` | `specone validate [ids] [--require-tests [--from-state STATE]]` (with no IDs it also reports `knowledge_source_missing` errors for knowledge lines that cite a missing path or line; `test_invalid` when front matter `test` is not one command; `acs_missing` for a spec (not `deprecated`) with no AC; `pattern_paths_broad` warnings for a pattern entry whose `Paths` glob matches more than 10 files of the project (file, line and count in the message); `plan_source_missing` errors for a design.md `reuse:` citation that does not exist (a `plan_source_stale` warning instead once the spec is `done` or `cancelled`), and while the spec is in `approved`, `planned` or `implementing` the warnings `plan_reuse_missing` and `plan_latest_version`; `--from-state implementing`: untested ACs are errors only for specs in that state or later, a blocked spec by the state it came from; warning `forced_move` per forced move since the last approval, `waived_blocker` per waived blocker in `review.sarif`; warning `spec_test_same_as_app` for a spec in `draft`, `spec_review` or `approved` whose front matter `test` equals its app's `test` while the app sets `check`, AGENT-LOOP-AC05; with no IDs, warning `knowledge_source_moved` for a knowledge line whose cited line, plus or minus 3 lines, holds none of the entry's backticked terms (the message names the nearest line that holds one, or says none does), `patterns_over_budget` when an app's pattern files together hold more tokens than `[knowledge] patterns_token_budget`, and `pattern_heading_bad` for a pattern heading with an odd number of backticks or longer than 80 characters, KNOWLEDGE-FRESH-AC01 and AC04) | [validate-1.schema.json](schemas/validate-1.schema.json) |
| `specone.trace/1` | `specone trace [ids]` | [trace-1.schema.json](schemas/trace-1.schema.json) |
| `specone.map/1` | `specone map <files...>` / `specone map --fill <id>` (adds the branch's changed files to the spec's `code` and `tests`; `fill` in the output) | [map-1.schema.json](schemas/map-1.schema.json) |
| `specone.state/1` | `specone state get <id>` (also `verify_rounds`, AGENT-LOOP-AC06: the stays in `verifying` (from a move into `verifying` to the next move out of it, or now; a run belongs to a stay by its `move_index`) that hold a failed or timed-out `verify` run that is not a `proven_by` copy, or that ended with a move to `implementing` whose note starts `verify failed:`; each stay counts once, however many runs failed in it; only stays that began after the last move into `approved` and whose latest counted event (a failed run's `started_at` or the `verify failed:` move) is after the latest metrics `question` entry with step `verify` count; also `review_fix_rounds`, REVIEW-LOOP-AC02: the `reviewing -> implementing` moves after the last move into `approved` and after the latest metrics `question` entry with step `review`, counted as `verify_rounds` is; the state file holds `last_review {commit, at}` once `specone findings add` ran) | [state-1.schema.json](schemas/state-1.schema.json) |
| `specone.state-list/1` | `specone state list` (each `specs[]` item is the state record of `state get` without `verify_rounds` and `review_fix_rounds`, `last_sync` included after a clean spec sync) | [state-list-1.schema.json](schemas/state-list-1.schema.json) |
| `specone.move/1` | `specone state set <id> <state> [--by NAME] [--note N] [--question Q] [--force] [--no-behavior-change]` (`--force` needs `--note`; `--no-behavior-change` needs `--note`, cannot be combined with `--force`, is only for the move from `implementing` to `reviewing` or `verifying`, waives only `red_green_missing`, needs a passing green run of the configured test command, recorded with every feature file committed (else, or with no test command configured, the non-forceable `green_missing`), and sets `no_behavior_change` true in the output and the history entry) (`state` is the state record of `state get` without `verify_rounds` and `review_fix_rounds`, `last_sync` included after a clean spec sync) (leaving `blocked` needs `--note`; a move to `spec_review` keeps the cleared approval's `ac_hashes` as `previous_ac_hashes` in the state file) (AMEND-PROOF-AC03: `approved` to `verifying` is the amend path, allowed only when the last move into `spec_review` has `amend_source`, the spec was not in `planned` or `implementing` since, and SRC has a proof; it records `amend_source` and the `proven_by` green run as `specone approve` does; otherwise the non-forceable `amend_proof_missing`. AMEND-PROOF-AC04: a move to `done` of a spec on the amend path, not in `implementing` since, is refused with `amend_source_open` while SRC has no proof) | [move-1.schema.json](schemas/move-1.schema.json) |
| `specone.state-merge/1` | `specone state merge <base> <ours> <theirs> <path>` (STATE-MERGE, internal: git runs it as the `specone-state` merge driver with `%O %A %B %P`, set by `specone init`. It joins both sides' runs (equal runs once, in `started_at` order, ours first on equal times; a base run one side dropped is left out; trimmed as `append_run` trims), takes the `history` one side extended (base must be a prefix of both) and each other field changed on one side only; `last_review` and `last_sync` changed on both keep the later `at`. It writes the merged record to the ours file and exits 0. Anything else (different moves or values, a `state` that is not the last move, an empty, unreadable or non-object file, `runs` or `history` not a list, different `id` or `schema_version`, both sides adding runs with one lacking `started_at`) writes `git merge-file`'s line merge into the ours file, prints `state.json merge: <first reason>` to stderr and exits 1. `merged`: true when written; `reasons`: why not) | [state-merge-1.schema.json](schemas/state-merge-1.schema.json) |
| `specone.approve/1` | `specone approve [<id>...] [--by NAME | --pr N] [--note TEXT]` (the `approval` records `hash_version: 2`: its `hash` and `ac_hashes` cover each whole Given/When/Then/And/But clause, wrapped lines included; an approval without `hash_version` is checked with the old keyword-line rule, and any other value is `approval_stale` (AC-HASH-FULL) CLI-APPROVE-AC06: with several IDs each is approved or refused on its own, in order, by the single-ID rules; the text has one line per ID, `<ID>: approved by <name>` or `<ID>: refused` with its reasons; JSON `results` holds the single-ID result of each ID in order, with no top-level `id`; exit 1 when any ID was refused, an unknown ID included (refusal `unknown_spec`, `state` null); a repeated ID, a blank `--by` or `--pr` with several IDs is a usage error, exit 2, before anything is approved) (APPROVE-NO-ID: without an ID it approves the one spec in `spec_review`, `picked_by` `only_waiting`; when several wait, the one whose branch (`feat/`, `fix/` or `specone/` plus the lower-cased ID) is the current git branch, `picked_by` `current_branch`; else exit 1 with the refusal `several_waiting` and `candidates` `[{id, title}]`; with none waiting the refusal `no_spec_waiting`; both have `id` and `state` null; a picked spec adds `title` and `picked_by`; git is read only when several wait; `--pr` without an ID picks the same way, never from the pull request) (AMEND-PROOF-AC02: when the last move into `spec_review` has `amend_source`, the same command moves the approved spec on to `verifying` with the note `amend proof from SRC` and one `green` run with `proven_by` SRC, and adds `amend_proof`, that run; when SRC has no proof the spec stays in `approved` and `amend_proof` is null) (`approval.by` defaults to git `user.name`, `--by` approves under another name; `approval.git` = `{name, email}` from git config; `approval.test_hash` and `approval.test_field_hashes` cover the spec's `test` and `tests` front matter, so changing them makes the approval stale (`approval_stale` names the field); an older approval without them is compared with `spec.md` at the approval commit; renames `review-request.md` to `review-request.done.md`); `specone approve <id> --pr <n>` (SPEC-PR-SYNC, APPROVE-PR, human-only; `--pr` with `--by` is a usage error, exit 2) reads the spec pull request through `gh` and records the approval with `approval.by` the approving reviewer's GitHub login and the history note naming the review URL; every refusal exits 1 with its code in `refusals`, as for `specone approve` (`not_in_spec_review`, `validation_errors`, `open_questions`, `gh_missing`, `gh_not_logged_in`, `gh_bad_output`, `pr_not_for_spec` when the pull request changes no file in the spec's folder, `no_approving_review`, `reviewer_not_allowed`, `head_differs`); `specone approve --baseline [<id>...] [--by NAME]` (LEGACY-BASELINE, human-only: for legacy specs, no `state.json` and not generated, it writes one `state.json` in `draft`, lane `full`, empty `history`, with the approval record of `specone approve` plus `approval.baseline` true, and never moves the spec; with no ID every legacy spec, in folder path order; JSON `baseline` true and `results`, one per spec in order, each with `approved` false, `outcome` `recorded`, `unchanged` (a matching baseline: nothing written) or `refused`, and `acs` (the AC IDs); refusals `not_legacy` (a `state.json` that is not a baseline, a generated spec or one that lost its state), `state_unreadable`, `unknown_spec`, `approval_stale` (a changed baselined spec: use `specone amend`), `validation_errors`, `open_questions`; text one line per spec, `<ID>: baseline recorded for <n> ACs by <name>`, `<ID>: baseline already recorded by <name> on <at>` or `<ID>: refused ...`, `no legacy specs` when there is none; exit 1 when any is refused; `--pr`, `--note`, a repeated ID or no approver name is a usage error, exit 2, before anything is written; a baselined spec stays `legacy` in `specone status` and `specone next` until it moves, `specone validate` reports `approval_stale` when it changes, and `specone amend` takes it from `draft` to `spec_review`) | [approve-1.schema.json](schemas/approve-1.schema.json) |
| `specone.amend/1` | `specone amend <id> --note TEXT [--by NAME] [--source SRC]` (SPEC-AMEND, internal: the skills run it after an approved AC was edited or added; for a spec in `approved` to `done`, one `blocked` from `approved` to `verifying` (SYNC-AMEND-AC01), or a baselined legacy spec still in `draft` (LEGACY-BASELINE-AC06), whose ACs differ from the approval's `ac_hashes`, it adds the History line `- <today>: <AC IDs> amended: <reason>` to `spec.md` and moves the spec to `spec_review` (through `draft` from `done`) with the reason as the note; `from`: the state before; `changed`: the changed and added AC IDs; `approve`: the `cli_command` of `specone next <id>`; no AC changed exits 1 with "no AC changed since approval" and writes nothing; an empty reason exits 2; it never approves) (AMEND-PROOF-AC01: `--source SRC` names the spec that built and proved the amended behavior; the History line is `- <today>: Amended by SRC: <AC IDs> amended: <reason>`, the history entry of the move to `spec_review` has `amend_source`, and the result adds `source` and `proof`, SRC's run that counts: its newest clean passing `green` or `verify` run since it last entered `implementing`, of the app's `test` or `check` in the app folder, with no `proven_by` or `scope` and no failed run of it at its commit in any spec; exit 1 and nothing written when SRC is unknown, `cancelled` or has no such run) (SYNC-AMEND-AC02: SRC may be the spec itself, but only from `verifying` or `blocked` from it, else exit 1 and nothing written; then only its runs since its last move into `spec_review` before the amend count, and a `verify` run copied with `proven_by` counts while the run it copied still does) | [amend-1.schema.json](schemas/amend-1.schema.json) |
| `specone.findings/1` | `specone findings list <id>` (the stored findings); `specone findings add <id> --lens L [--task N]` (an open finding this run does not report is marked fixed only when its file's content (or, for a finding without a file, the feature files) changed since the run that last reported it, compared through `baseline`; otherwise it stays open and is listed in `kept_open` as `{id, reason}` with `file unchanged`, `no feature file changed` or `baseline unknown`; a closed finding has `fixed_by {lens, task, at, commit}` (plus `claim: true` when a fixed claim closed it, FIX-FIRST), every other finding `fixed_by: null`; a finding recorded before this rule is compared through git with the last commit at or before `first_seen`; an input finding may carry `drift_ac` (DRIFT-CHECK-AC02), another spec's AC ID, only with lens `spec-compliance` and severity `minor` or `nit` (else exit 1 with an error on `drift_ac`); it is stored with `drift_ac_sha256`, that AC's hash at the report, and an unreported `drift_ac` finding is also marked fixed when that AC's text changed since (DRIFT-CHECK-AC03); with `--task`, a per-task review: new findings get `task`, only findings of the same lens and task are marked fixed, and `last_review` is kept, with the task's commit added to `last_review.task_reviews` in git, and a `{commit, at}` item added to the list `last_review.task_rounds.<N>` only when HEAD differs from the list's last `commit` (with no HEAD nothing is added; a missing or older `task_rounds` counts as empty); the result then has `task_round {task, fix_rounds, open, limit_reached}` (REVIEW-LOOP-AC01, only with `--task`): `fix_rounds` counts the list's items but its first that were added after the last move into `approved` and after the latest metrics `question` entry with step `implement`, `open` the open blocker and major finding IDs of the task, `limit_reached` true only when `fix_rounds` is 3 or more and `open` is not empty; the text then adds `task <N>: <n> fix rounds and still open: <IDs>; ask the owner`) / `specone findings waive <id> <F>... --type TYPE [--by NAME] --reason TEXT` (WAIVE-ONE-AC01: `--type` is exactly `false-positive`, `accepted-risk` or `wont-fix`, else exit 2 naming the three and nothing is written; each named finding gets status `waived` and `waiver.type` next to `waiver.by`, `waiver.reason` and `waiver.at`, and its SARIF suppression has `properties.type` and the reason as `justification`; an unknown, fixed or already waived finding exits 1 naming it and none is waived; a finding named twice is waived once; the text of `findings list` shows each waived finding's type and reason, WAIVE-ONE-AC02; `--by` missing or blank: the trimmed `git config user.name`; with no usable git name, exit 2 naming `--by`, HUMAN-COMMANDS-AC01; a finding stored as `accepted` by an older specone reads as `waived` with `waiver {by, at, type: accepted-risk, reason: "accepted in review"}` from its `acceptance` and is stored that way on the next write, WAIVE-ONE-AC04; the removed accept action exits 2 and names this waive command with `--type accepted-risk`, WAIVE-ONE-AC03; `add` also stores `last_review {commit, spec_sha256, ac_sha256, at, lenses, dirty_lenses}` (`ac_sha256`: the hash of the Acceptance criteria and test fields; the done guard and `findings scope` compare it, so the done step's own edits keep the review current, HARDENING-AC03) (`lenses`: each lens's last commit; `dirty_lenses`: the lenses whose last end review ran with uncommitted feature files) in `review.sarif` `runs[0].properties`, kept by `waive`) | [findings-1.schema.json](schemas/findings-1.schema.json) |
| `specone.findings-scope/1` | `specone findings scope <id> [--base REF] [--task N [--fixes]] [--full]` (what a review covers; `last_review.task_reviews`, after a per-task review, maps each plan task number to the commit it reviewed, and `last_review.task_rounds` each plan task number to its `{commit, at}` review items (REVIEW-LOOP-AC01); with `--full`, `sync_reuse` is true only when `state.json` `last_sync` has the current `ac_sha256` (or the one taken with the `tests` list at its `commit`, when that list only grew, REVIEW-SKIP-AC04) and no file changed since its `commit` (committed or not) is a kept file of the spec, by the same rule as `reuse` below (a failed `git diff` from that commit: false); without `--full` it is false (EARLY-SYNC); `--full` (FULL-DIFF): the whole branch since it left `main` or `master` (the last review is ignored; with no merge base, or off the spec's branch, the first matched red run; with neither it exits 1; `reuse` is false), without secret files, the spec's own folder or `.specone/` other than `config.toml`, for verify's spec sync, diff in `.specone/state/<id>.full.review.diff`; with `--task N` only plan task N: `base` is the parent of its oldest commit (subject scope `(<id>)` and a `Task: N` line), `end` its newest commit, `base_from` `task:N`, the diff file `.specone/state/<id>.task-N.review.diff`, `reuse` false, and no such commit exits 1; with `--task N --fixes` (REVIEW-COST) only task N's commits after its last task review: `base` is the stored `last_review.task_reviews.N` commit, `end` the newest such task N commit, `base_from` `task:N:fixes`, and the diff file holds each of those commits against its own parent, oldest first (other commits left out; files left out and masked as above); with no stored task review, a stored value that is not a commit or not an ancestor of HEAD, no task N commit after it, a merge commit among them, or a failed git call, the output is the `--task N` output plus `fix_scope_fallback` `{code}` (`no_task_review`, `not_a_commit`, `not_an_ancestor`, `no_fix_commits`, `merge_commit`, `git_failed`; optional, never present without `--fixes`) and the text adds `whole task reviewed: <why>`; `--fixes` without `--task`, or with `--base` or `--full`, exits 2; `task` and `end` (= `head` without `--task`) are always in the output; otherwise `base` from, in order, `--base` (`option`), the last review, `merge_base:main`/`master` on the spec's branch (`merge_base:origin/main`/`origin/master` when the local branch is behind the remote one, STALE-MAIN) (`feat/`, `fix/` or older `specone/<id-lower>`), then the first red run whose result matched (`first_red_run`; a run with `matched` false or exit 127 is skipped), else null; `changed_files` without `review.sarif` and the files `specone init` writes (`.specone/**` except `.specone/config.toml`, `AGENTS.md`, placed `specone-*` skills; secret values in the config's part of the diff are masked); without `--task` and `--full`, `changed_files` and the diff hold only the kept files (REVIEW-SCOPE): under the spec's `code` or `tests` entries or in its folder, changed by a commit whose subject scope names the spec (newest 2,000 from HEAD; scopes like `(A, B)` name each, case ignored), naming one of its AC IDs (files up to 8 MB, never a secret file), changed between `base` and HEAD by a commit with no scope or a scope naming no spec, or by a merge's own conflict fix, uncommitted or untracked, `.specone/config.toml`, or named by an open finding; `left_out` counts the other changed files (0 with `--task` or `--full`, or when a git call of this check fails) and the text adds `<n> file(s) left out: changed only by other specs' commits`; `secret_files` never diffed, and lists every changed secret file, kept or not; `diff_file` `.specone/state/<id>.review.diff` or null; `spec_changed` true when there is no last review or the Acceptance criteria or test fields changed since it (`ac_sha256`; an older review compares the whole `spec.md`); `last_review` the last review record from `review.sarif`, or null (an end review's record has `base_from`, where its diff started, FLOW-TRIM-AC05); `reuse` when a last review exists, the spec hash is the same (or the same when taken with the `tests` list at its commit, when that list only grew, REVIEW-SKIP-AC04; that commit must be a full commit ID), no `--base`, no `code` or `tests` entry empty, absolute or with `..` (empty lists allowed; a bad entry, or an entry removed or rewritten since that commit, never reuses, also when only `spec.md` changed, REVIEW-SKIP-AC04), and either nothing changed since its commit (besides `review.sarif` and the spec's `spec.md`, `pr.md`, `changes/*.md`) or, with entries keeping every entry they had at that commit (order ignored; added entries alone do not block, REVIEW-SKIP-AC04), no file changed since it (committed or not, renames with both paths) is `.specone/config.toml`, a secret file, or a kept file by the rule above with that commit as the base (under an entry: a path, a folder, a glob, a plain entry also covering `<entry>/`; in the spec's folder; changed by a commit naming the spec; naming one of its AC IDs; changed by a commit with no scope or a scope naming no spec, or a merge's own conflict fix; named by an open finding); an uncommitted or untracked file counts only when kept by one of those marks, or, for a spec with no entries, when it is any feature file; a failed `git diff` or a failed git call of the kept-file check never reuses (REVIEW-REUSE, REVIEW-SKIP; the text then says "no change to this spec's files since the last review; reuse its result", or "nothing changed since the last review; reuse its result" when no file changed; the done guard, per lens from its commit to HEAD, and `sync_reuse` use the same function); `open_findings` (each with `task`, the plan task a task-lens finding was recorded with, else null, REVIEW-COST-AC03); `other_specs` (DRIFT-CHECK-AC01): without `--task` and `--full`, one `{id, file, files, acs}` per other spec with approved ACs (an `approval` in its state, or `status: active`; never the spec itself, a `deprecated` spec, or one in `draft`, `spec_review` or `cancelled`) whose `code` or `tests` entries match a kept file (as `specone map`) or whose AC IDs a kept file's content names, sorted by ID; secret files and files in the specs folder never match; `file` is its `spec.md`, `files` the matched kept files, `acs` (`{id, title}`) its ACs named in the matched files' diff hunks (changed and context lines), else named anywhere in those files, else all; otherwise `[]`; the text adds `other specs touched: <IDs>` when it is not empty; outside git exit 1 "specone findings scope needs a git repository; run `git init` first") | [findings-scope-1.schema.json](schemas/findings-scope-1.schema.json) |
| `specone.findings-fixcheck/1` | `specone findings fixcheck <id> --since <commit>` (REVIEW-COST-AC04: checks a small fix's proof order and size and changes no file; see [below](#speconefindings-fixcheck1)) | [findings-fixcheck-1.schema.json](schemas/findings-fixcheck-1.schema.json) |
| `specone.findings-sync/1` | `specone findings synced <id>` (internal, run by the review and verify steps after a clean spec sync: writes `last_sync {commit, ac_sha256, at}` with `commit` = HEAD into `state.json`, says "clean spec sync recorded" and leaves `review.sarif` alone; with no commit, or with uncommitted changes in the spec's own files (the `sync_reuse` rule), it exits 1 naming the reason and writes nothing, EARLY-SYNC-AC02) | [findings-sync-1.schema.json](schemas/findings-sync-1.schema.json) |
| `specone.knowledge/1` | `specone knowledge record <id> --summary TEXT \| --nothing-new --reason TEXT [--by NAME]` (writes `knowledge {at, by, summary, nothing_new, reason, move_index}` to the state file; `done` is refused with `knowledge_missing` until it is recorded since the spec last entered `verifying`, or while a knowledge line cites a missing source; the record itself is refused with exit 1 while a source is missing, or with `patterns_over_budget` while the spec's app pattern files (`patterns.md` and `patterns/*.md`) hold more tokens than `[knowledge] patterns_token_budget`, naming the app folder, the tokens and the budget; secret values are masked) | [knowledge-1.schema.json](schemas/knowledge-1.schema.json) |
| `specone.new/1` | `specone new <ID> --title T [--app A] [--owner O]` | [new-1.schema.json](schemas/new-1.schema.json) |
| `specone.lane/1` | `specone lane <id> quick\|full [--by NAME] [--estimated-files N]` (`exceeded_size` lists exceeded `[size]` limits, never a refusal; for `quick`, N above `quick.max_files` is an `exceeded` entry `quick.max_files` with `max` and `actual`, exit 1, lane not set) / `specone lane <id> quick --check` (no lane or state change; `check: true`; `limits` lists `quick.max_acs`, `quick.max_apps` and `quick.max_files` with `max` and `actual`; files are counted from the diff against the spec's recorded `branch_base`, else the merge base with `main` (else `master`; with `origin/main` instead when the local branch is behind it, STALE-MAIN), plus uncommitted and untracked files on the spec's branch; with another branch checked out, the spec branch's committed changes only (HARDENING-AC04), without the files `specone init` writes (`.specone/**`, `AGENTS.md`, placed `specone-*` skills) and the spec's own folder; `actual` null outside git or with no merge base; `exceeded` lists the limits over their max and the exit code is 1 then) | [lane-1.schema.json](schemas/lane-1.schema.json) |
| `specone.testrun/1` | `specone testrun <id> --phase red\|green\|verify [--cmd C] [--timeout S] [--skip-proven]` (with no `--timeout` the run stops after the app's `[[apps]].timeout_s` seconds, else 900; a `timeout_s` that is not a whole number above 0 is a config error; the command is `--cmd`, else the spec's front matter `test`, else `[[apps]].test`; for `--phase red` and `green` with no `--cmd` and no front matter `test`, when `[[apps]].test` is a known runner (after optional `NAME=value` words: `pytest`, `python -m pytest` or `python3 -m pytest` with only `-` options, `python -m unittest` or `python3 -m unittest` alone, `go test ./...`, `npx jest`, `npx vitest run`, `jest`, `vitest run`) and test files inside the app folder name the spec's AC IDs, it runs that command with those files' paths (relative to the app folder, sorted, quoted; Go package folders replace `./...`; at most 8,000 characters) and the run has `scope: "spec"`, as does a red or green `--cmd` with the same `command_sha256`; when the app sets `[[apps]].test_spec` (a command containing `{id}`) and the spec has no front matter `test`, red and green with no `--cmd` run it instead, with `{id}` replaced by the spec ID, and the run has `scope: "spec"`, as does a red or green `--cmd` with the same `command_sha256`; a red or green run of that resolved command counts as a `scope: "spec"` run by its `command_sha256`, also when recorded with no `scope` (RUN-SCOPE-AC05); verify never narrows and never runs `test_spec`; a red run counts when it used a configured test command or has `scope: "spec"`, a green run also when it has `scope: "spec"` (RUN-SCOPE); `--skip-proven` works with `--phase green` and `verify` (`red` exits 2, a usage error); with `--phase green` (GREEN-ONCE) the command is `--cmd`, else `[[apps]].test`, else the front matter `test`, never narrowed and never `test_spec`, and only a spec in `implementing` may skip: a passing green run of it at HEAD since implementing began (own or `proven_by`, clean tree, same `cwd`, no later failed run) is the `proof` and nothing is recorded; else another spec's clean passing green or verify run of it (no `proven_by`, no `scope`) is copied as one `green` run with `proven_by`, under the same refusal rules as for verify below; `--no-behavior-change` counts such a run as a green run unless a failed run of it at its commit or an unreadable state file spoils it (the `green_missing` message names the spec or file), and the red-green guard never counts it; with `--phase verify`: when the command is the test command (the spec's `test`, else the app's `test`; with or without `check`, FLOW-TRIM-AC04), and a passing green or verify run of it recorded with a clean tree (`dirty` false) is at HEAD (only runtime files changed since) with no later failed green or verify run of it (only green runs since implementing began and verify runs since the spec last entered verifying count), it runs and records nothing and returns `skipped: "proven"` and `proof` (that run); otherwise, when the spec has no own proof: a passing verify run of the same `command_sha256` and `cwd` at HEAD since it last entered verifying (its own or `proven_by`, recorded with a clean tree, no later failed run of it) is the `proof` and nothing is recorded; else, when the spec has no uncommitted feature files and another spec has a clean passing (`dirty` false) green or verify run of the same `command_sha256` and `cwd` at HEAD with no `proven_by`, the command does not run: the spec gets one `verify` run copied from it (command, hash, cwd, exit code, commit, duration, start, output tail, `collection_error`, `ignored_loaders`) with its own `move_index` and `proven_by` (that spec's ID), and the result has `skipped: "proven"`, `proven_by`, `run` and `proof` (the source run; the newest by `started_at`, ties by spec ID); a failed green or verify run (`matched` false or `timed_out`; red runs never count) of that command and `cwd` at HEAD in any spec, or a `specs_dir/*/state.json` that cannot be read (named in a note), refuses the reuse and the command runs; uncommitted feature files refuse it too, with the note `no reuse of another spec's run: <n> uncommitted feature files` (an unknown git state gives no note), and a run whose reuse was refused for one of these three reasons has `reuse_refused`, that note's text without `note: ` (FINISH-TOUCHES-AC04); at done a `proven_by` run counts as the spec's own verify run unless such a failed run at its commit or an unreadable state file exists (VERIFY-ONCE); otherwise it runs as before (DONE-LEAN-AC02); red/green and verify runs of the spec's `test` or the app's `test` count; `run.collection_error` is true for a failing run that stopped at collection or import (pytest exit 2-5, or output with `ERROR collecting`, `errors during collection`, `Failed to import test module`, `Cannot find module`, `ERR_MODULE_NOT_FOUND`, `Test suite failed to run`, the Vitest and Jest load errors `Failed to load url`, `Failed to parse source for import analysis`, `Transform failed` and `No test suite found in file` (FRONTEND-READY-AC04), the Go `[build failed]` and `[setup failed]`, or Go `[no test files]` or `no tests to run` with no `--- FAIL:`, `FAIL` or `panic:` line (GO-STACK-AC02), or a test file that does not compile), and such a red run never matches); `run.command` is the masked command and `run.command_sha256` is the SHA-256 of the stripped raw command (RUN-HASH-AC01); a run lists git-ignored files a test runner loads (`conftest.py`, `pytest.ini`, vitest/jest setup and config, `__init__.py` in a test folder) in `ignored_loaders` and warns, without refusing; ignored folders are looked into, up to 200, except virtual environments, `node_modules`, build output and caches (HARDENING-AC02); when the app sets `[[apps]].clean_run = true`, a verify run, and a green run with `--skip-proven` that reuses nothing, runs in the app folder of a temporary `git worktree add --detach` checkout of HEAD in the system temp folder, with the work tree's git-ignored `node_modules`, `.venv` and `venv` folders linked in, and the checkout is removed after the run; the run has `checkout: "clean"`, `dirty` false (the work tree's `dirty` when a folder was linked in), `commit` HEAD, the work-tree `command`, `command_sha256` and `cwd`, no `ignored_loaders`, and the checkout path masked as `<project>`; outside git, with no HEAD, with `.gitmodules` at HEAD, with the app folder not in HEAD, or when `git worktree add` or a link fails, it runs in the work tree with no `checkout` and the note `clean checkout not used: <reason>`; a `clean_run` that is not `true` or `false` is a config error (CLEAN-RUN) | [testrun-1.schema.json](schemas/testrun-1.schema.json) |
| `specone.status/1` | `specone status [--open]` (`--open` lists only the specs that are not `done`, `cancelled` or `legacy`, every adopted spec, and every spec that waits for the user or has an unfinished build; `counts` then has the number of specs it does not list, per state, LEAN-OUTPUT-AC03; `adopted` true for a generated spec, `generated: specone adopt`, with `waiting_for` `none`; a spec with no `state.json` that is not generated shows state `legacy`, lane `full` and `waiting_for` `none` (`open_blockers` while it has open blocker findings); a spec with no `state.json` whose folder still holds `metrics.json`, `review.sarif`, `pr.md` or a `changes/` folder lost its state and is treated as a draft, not legacy; approved specs have `waiting_for` `build`, matching `specone next`; the text shows `adopted (Spec Kit)` or `adopted (Superpowers)` in place of the state; the text columns are `ID`, `STATE` (the workflow state), `LANE`, `TESTED` and `WAITING FOR`, with no column for the front-matter `status`, which `--json` keeps (E2E-FIXES-AC08); a row has `proven_by` when the spec's last run has one, VERIFY-ONCE-AC04; `warnings` lists one `spec_unreadable` (`file`, message with the cause and `run specone validate`) per spec it cannot show (no `id`, an invalid `id`, unreadable, not UTF-8 or over 1 MB) and one `spec_id_duplicate` (`folders`) per ID two specs share, left out when there is none; the text prints one `warning: <file>: <cause>; run specone validate` line per broken spec, INPUT-ROBUST-AC02) | [status-1.schema.json](schemas/status-1.schema.json) |
| `specone.metrics/1` | `specone metrics add <id> (--question TEXT \| --spec-finding TEXT \| --tokens N) [--step NAME] [--agents K]` (`--tokens`: a whole number of 0 or more; `--step`: the workflow step the entry belongs to; `--agents`: the agent runs of the step, a whole number of 0 or more, only with `--tokens`, stored as `agents` on the tokens entry, null when not given) / `specone metrics record <id>` (also the file `<spec folder>/metrics.json`; the summary also has `lane`, `tokens_by_step`, `agent_runs`, `build_seconds`, `findings.by_status` (`open`, `fixed`, `waived`; an old file may also have `accepted`), `findings.waived_by_type` (`false-positive`, `accepted-risk`, `wont-fix` and `untyped`, the old waivers stored without a type; the four add up to `waived`, WAIVE-ONE-AC02) and `verify_rounds_total` (AGENT-LOOP-AC06: the stays in `verifying` counted as for `verify_rounds` of `specone state get`, over the whole history with no approval or question cut-off); the record output, not the file, adds `review_text`: `Review: no findings.`, else `Review: <n> <finding\|findings>; by severity: blocker <a>, major <b>, minor <c>, nit <d>; by lens: <lens> <count>, ...; open <o>, fixed <f>, waived <w>.`, followed, when `<w>` is above 0, by ` Waived: false-positive <a>, accepted-risk <b>, wont-fix <c>.`, with `, untyped <d>` before the `.` only when `<d>` is above 0 (WAIVE-ONE-AC02), with each lens above 0 sorted by code point, PR-TEXT-FROM-METRICS-AC01; an entry of kind `fill_refused` (value: the refusal message, step null) is added by `specone map --fill <id>` when it refuses because a spec branch is not based on the current base, under the metrics lock taken without waiting; when it cannot be written the refusal is the same and nothing is written; `metrics add` has no flag for it and the summary does not count it, METRICS-SINCE-AC04) | [metrics-1.schema.json](schemas/metrics-1.schema.json) |
| `specone.metrics-summary/1` | `specone metrics summary [--since <ref>]` (reads only; `lanes.quick` and `lanes.full` from each `done` spec's state file, each with `specs`, `with_tokens` and `{median, min, max}` for `tokens`, `agent_runs`, `build_seconds`, `verify_rounds_total` and `findings.by_status.waived` over the specs that have a value, null when none has one; `missing_summary`: sorted IDs of `done` specs with no summary; `unreadable`: `{id, message}` per spec whose state or metrics file cannot be read, exit 1; text: one line per lane; `since` is null without `--since`; with `--since <ref>` (any git revision that resolves to a commit; empty or starting with `-`: exit 2; git missing, no work tree or an unknown ref: exit 1 naming the ref) only the `done` specs with more moves into `done` in their current `state.json` than in the copy at that commit (a missing or unreadable copy counts 0) are summarized, and `since` holds `ref`, `commit` (the full ID), `specs` (sorted IDs of those specs with a summary), `{median, total}` over the specs with a value for `verify_rounds` (`verify_rounds_total`), `review_rounds` (moves from `implementing` to `reviewing`), `questions`, `spec_findings` and `findings_by_severity.<blocker|major|minor|nit>`, and `fill_refused_specs` (specs in `specs` with a `fill_refused` entry); a value that is not a whole number from 0 to 10^15, or a `findings.by_severity` that is not an object, lists the spec in `unreadable`; the text gains one `since <ref>: ...` line (METRICS-SINCE); `flaky_runs`, with or without `--since`, over the same specs: one `{command, commit, specs, failed, passed}` per command (masked, as stored) and commit where a failed `green` or `verify` run that did not time out is followed (by `started_at`, in any of those specs) by a passing `green` or `verify` run with the same `cwd`, both not `dirty: true`; `proven_by` copies are left out; `specs` holds the sorted IDs of the specs whose runs form such a pair, and `failed` and `passed` count the failed and the passing runs of that command and commit (same rules) in all the summarized specs; sorted by commit, then command; the text gains one `flaky: <n> commands` line when there is at least one (AGENT-LOOP-AC03)) | [metrics-summary-1.schema.json](schemas/metrics-summary-1.schema.json) |
| `specone.context/1` | `specone context <id> [--task N] [--role plan\|test\|implement\|review]` (`role`: the `--role` value, null without `--role`; a role keeps in `knowledge` and `files` only its knowledge files (role table below), the other fields equal the output without `--role`, except `estimated_tokens` and `over_budget`, which count the smaller bundle, and the role cuts below the role table; `design.missing_acs`: the AC IDs the plan guard would name, from its own function; `design.files`: the Files to change rows as `{path, acs}`; each task's `covers` lists each AC ID once, in first-mention order; with `--task`, `task.files` holds the task line's backticked paths, the Files to change rows that share an AC, the test files that mention one of the task's ACs, the app's test helpers (`conftest.py`, the helper modules (non-test code files: `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.go`, `.sh`) in its `tests`/`test`/`__tests__` folders, and each data fixture (any other non-test file there) whose file name (exact, case-sensitive) or path relative to its test folder, or a path ending in the name of a folder above it and `/`, is in the task line, a Files to change row that shares an AC, a test file that mentions one of the task's ACs or, when there is such a test file, a listed `conftest.py` or helper module; CONTEXT-TRIM-AC02) and, in `apps` mode, the module files whose `paths` overlap those files; `estimated_tokens` and `over_budget` count them; `patterns`: the matching entries `{title, file, line, text}` of `patterns.md` files and of the `.md` files directly in the `patterns/` folder of the app's knowledge folder (one per finished spec; those files themselves are never in `knowledge` or `files`); `handoff`: `.specone/state/<id>.handoff.md` when it exists (also in `files`), else null; `app.check`: the app's `check` command from `.specone/config.toml`, stripped, or null when it is missing, blank or not a string (null counts as not set); `app.spec_test_in_check`: true when the app sets `check` and the spec's front matter `test` equals the app's `test` after trimming spaces, else false (AGENT-LOOP-AC05); `spec.acs[].amended_by`: the later specs that amend each AC, as in `specone.trace/1` (AMENDED-BY-AC02; the text form adds one `<AC> amended by <sources>` line per amended AC); `state.change_type`: `fix` when a move since the last `done` has a note starting `fix:`, else `feature`, and `state.forced_moves`: each forced history move as `{from, to, by, at, note}`, so the done step needs `state get` only for `runs`, COMMAND-CONSISTENCY-AC05) | [context-1.schema.json](schemas/context-1.schema.json) |
| `specone.context-brief/1` | `specone context <id> --brief [--task N] [--role plan\|test\|implement\|review]` (CONTEXT-TRIM-AC01: only the fields the main session reads: `spec_id`, `state`, `lane`, `question`, `verify_rounds` and `review_fix_rounds` (as `specone state get`), `step` (as `specone next <id>`) and `design` as `{tasks_total, tasks_done, missing_acs}` (null without `design.md`); with `--task` also `task` as `{id, done, covers}` and `estimated_tokens` and `over_budget`, equal to those of the same call without `--brief`; an unknown ID or task exits 1 as without `--brief`; writes no file; the text form prints one `field: value` line per field) | [context-brief-1.schema.json](schemas/context-brief-1.schema.json) |
| `specone.branch/1` | `specone branch <id> [--dry-run]` (switches to the spec's build branch: `fix/<id-lower>` when its history since the last `done` has a `fix:` note, else `feat/<id-lower>`; an existing branch of that kind is reused, else an older `specone/<id-lower>` branch; `action` `stay`, `create`, `switch` or `reset`; `branch_base` is the commit the branch started from, or null; `spec_paths` and `user_paths` are the uncommitted paths, carried along) | [branch-1.schema.json](schemas/branch-1.schema.json) |
| `specone.pr/1` | `specone pr <id>` (FLOW-SHIP-AC02; the spec and fix skills run it only after the user's yes: the spec must be `done` and the current branch the spec's branch from `specone branch <id>`, not the main branch (origin's default branch, else `main` or `master`), else exit 1 and nothing is pushed; it runs `git push -u origin <branch>`, then prints the open pull request of the branch (`gh pr list --head <branch>`) or runs `gh pr create --base <main branch> --title <first line of pr.md> --body-file <a temporary file with the rest>`, all as argument lists, never through a shell and never with `--force`; without `gh`, without `origin`, or when a command fails it prints the error as it is and the commands to run by hand (`commands`) and exits 1; when `pr.md` holds a secret value, those commands name a masked copy, `.specone/state/<id>.pr.md`) | [pr-1.schema.json](schemas/pr-1.schema.json) |
| `specone.owner/1` | `specone owner approve\|waive` (OWNER-COMMANDS-AC01, human-only; the owner's words on stdin, see [specone.next/1](#speconenext1-rule-order-public-contract); with `--json` it prints the payload of the command it runs, unchanged: `specone.approve/1`, `specone.findings/1` or, for `waive <advisory ID> <reason...>`, `specone.audit-waive/1` (WAIVER-HUMAN-AC03); `--exit-zero` adds `exit_code` on a refusal, FLOW-TRIM-AC01) | [owner-1.schema.json](schemas/owner-1.schema.json) |
| `specone.next/1` | `specone next [id]` (works without a config; `owner_command`, OWNER-COMMANDS-AC03; `update`, UPDATE-NOTICE; `skills_outdated`, SKILLS-STALE; project-wide, `warnings` holds the same `spec_unreadable` and `spec_id_duplicate` warnings as `specone status` and the text prints their `warning:` lines above the step, INPUT-ROBUST-AC02; in a git work tree whose `.gitattributes` has the `merge=specone-state` line and whose local git config has no `merge.specone-state.driver`, `warnings` also holds `merge_driver_missing`, "the state.json merge driver is not set in this clone; run `<launcher> init`" (`.specone/bin/specone` when the clone has it, else `specone`); when stdout is a terminal and `command` is a skill that differs from `cli_command`, the text adds one line `  in a terminal: <cli_command>`, E2E-FIXES-AC04) | [next-1.schema.json](schemas/next-1.schema.json) |
| `specone.version/1` | `specone --version --json`, and `specone --json` with no command (`version` and `commands`, the command names in help order; exit 0; INPUT-ROBUST-AC07) | [version-1.schema.json](schemas/version-1.schema.json) |
| `specone.handoff/1` | `specone handoff <id> --note TEXT [--task N]` or `specone handoff <id> --takeover [--by TOOL] [--note TEXT] [--task N]` (`--takeover` takes over a build another worktree or tool claims, `--by` names the tool taking over, default `unknown`; `task`: the named plan task, also a `## Current task` section in the file; null without `--task`) | [handoff-1.schema.json](schemas/handoff-1.schema.json) |
| `specone.stack/1` | `specone stack detect [--app NAME] [--write [--confirmed]] [--test-command CMD [--replace]]` (works without a config; `--write` writes `stack.md` and `stack-deps.md`; each app has `interpreter`, the first of `python3`, `python` (Windows `py`, `python`) that answers `--version` for a Python app, else null; a Python app without pytest whose `tests/` holds `test_*.py` gets `<interpreter> -m unittest`; a Node app with no lockfile and no `packageManager` has `package_manager` `npm` (source `package.json`), a Node app whose own source imports `node:http` or calls `http.createServer` is `backend-api` with framework `node:http`; `test_command` has `command` (the command in use after the run: the old one when `kept`), `requested` (the `--test-command` value), `action` and `previous`); a `frontend-web` app with no UI test runner (no runner package in the app or the workspace root, no runner command in its `test` script) gets `ui_test_runner_missing` after `no_test_command` (FRONTEND-READY-AC01); a Go app with `require` lines and no `go.sum` gets `lock_missing` (versions then come from `go.mod`, GO-AUDIT-AC02); with a config, warning `ignore_apps_invalid` (files: the config) when the top-level `ignore_apps` is not a list of strings (it is then ignored); `--write` without `--app` appends one `[[apps]]` block per folder `specone init` would find as an app that no `[[apps]]` path or `ignore_apps` entry covers (in path order, written as `specone init` writes one, named by the `find_apps` name (the root folder's own name for `.`), else the path with `/` as `-`, else that name with `-2`, `-3`, ..., a candidate counting only when it matches `^[A-Za-z0-9][A-Za-z0-9._-]*$` (an unsafe path name is slugged first); the config is listed in `updated`; when the new config does not parse or does not list every app once, or `.specone/config.toml`'s folder resolves outside the project, nothing is written and the exit code is 1); a new app's stack.md and stack-deps.md are written `status: unconfirmed`, also with `--confirmed`; without `--app` and `--confirmed`, a confirmed app whose `changed` list has no runtime and no `package-manager` entry keeps `status: confirmed <date>` with the old date, else it is written `status: unconfirmed` (STACK-DRIFT-AC05, AC06) | [stack-1.schema.json](schemas/stack-1.schema.json) |
| `specone.init/1` | `specone init [--app NAME=PATH]... [--knowledge common\|apps] [--tools LIST] [--audit-schedule\|--no-audit-schedule] [--pr-check\|--no-pr-check] [--replace-skills] [--dry-run]` (works without a config; `--replace-skills` replaces each `conflict` that is a real `specone-*` folder inside the project with the current skill (always a copy), after moving the old folder whole to `.specone/backup/skills/<UTC YYYYMMDDTHHMMSSZ>[-n]/<tool folder with / as __>/`; that item is `update` with `backup`, the old copy's root-relative path (with `--dry-run`, where it would go; nothing is written); a link, a plain file, a tool folder outside the project or the leftover of a failed update stays a `conflict` named with its reason; a backup folder that is a link, not a folder or outside the project exits 1 before anything is written; with no `--tools` and no recorded tools it writes nothing and prints `no tools to check; pass --tools <list>` (with `--json`: warning `no_tools` with that message, and `dry_run` is true since nothing is written); the `skills_conflict` message names the exact `.specone/bin/specone init [--tools <list>] --replace-skills` command when a conflict can be replaced (INIT-CONFLICT-HELP); `--audit-schedule` plans `.github/workflows/specone-audit.yml`, the weekly dependency check whose first line is `# written by specone <version>`, in `created` (written unless `--dry-run`; an existing file is never changed); `--no-audit-schedule` writes `[audit] schedule = false` into the config and keeps the rest of it (SCHEDULED-AUDIT); `--pr-check` plans `.github/workflows/specone-check.yml` the same way, the pull request check that runs `specone validate --require-tests`, and `--no-pr-check` writes `[ci] pr_check = false`; both flags of one pair together exit 2 (FLOW-SHIP-AC03); `commit` is the `git add ...` command the text prints after `commit: `, naming each setup file this or an earlier run wrote that git lists as new or changed, never a file git ignores or a workflow that is not specone's or is older (FIX-BATCH-SEVEN-AC01), or null with `--dry-run` or outside a git work tree (FLOW-TRIM-AC02); When Codex is selected, `codex_agents` lists seven `{name, path, action}` rows for project roles under `.codex/agents/`, including previews. Actions are `create`, `unchanged`, `update` and `not_added` (warning `codex_agent_not_added`); `update` rewrites a role file whose exact bytes are a role text an older specone release wrote for that role (text "updated", "would update" with `--dry-run`, which writes nothing), and a file edited after init read it is kept (CODEX-ROLE-UPGRADE). `guard_hooks` lists `{tool, file, event, command, action}` for each selected Codex, Copilot CLI or Gemini CLI: the specone guard hook (`<launcher> guard --host <tool>`) merged into `.codex/hooks.json` (`PreToolUse`, matcher `Bash|apply_patch`), `.github/hooks/specone.json` (`"version": 1`, `preToolUse`, matcher `bash`) or `.gemini/settings.json` (`BeforeTool`, matcher `^(run_shell_command|write_file|replace|read_file|glob|grep_search)$`), action `create`, `update` (also when an older specone entry is replaced in place), `unchanged` (already there) or `not_added` (file left alone, warning `guard_hook_not_added`); the command ends with a fallback that prints one stderr line and exits 0 when the launcher is missing or fails (HOST-FILE-TOOLS-AC04); each host's hook fails open: a missing launcher, a hook error or a host timeout lets the call go on; not guarded: Codex `write_stdin`, Copilot CLI `powershell`, `edit`, `create` and `view` (no documented path field), Gemini CLI `read_many_files`, and MCP or extension tools (HOST-FILE-TOOLS-AC06); nothing is written with `--dry-run` (OWNER-INPUT-AC06); `completion_guidance` lists `{tool, command}` for each selected Codex or Copilot CLI, including dry runs, or `[]` for neither. Replace `<shell>` in the command with your shell name. Specone only displays the command. `prompt_guidance` lists `{tool, guidance, docs_url}` once per selected Codex or Copilot tool, including dry runs (explicit tools override recorded tools, otherwise empty if neither is selected). `tools` lists `{tool, path, method}` per placed skill, method `link`, `copy`, `unchanged`, `update`, `conflict` or `remove`; `update` replaces a copy equal to an earlier release's skill (text "updated", "would update" with `--dry-run`, which writes nothing); `remove` deletes the folder of a skill an earlier release shipped and this one does not when it equals that skill in one earlier release (or is empty), or init's own dangling link to it (text "removed <path> (<tools>): no longer shipped by specone", "would remove" with `--dry-run`); an edited one is a `conflict` that `--replace-skills` moves whole to the backup with nothing put in its place (`remove` with `backup`); only the skills folders of this run's tools are checked, after every link, copy and update (SKILL-CLEANUP); `--tools` is recorded in the config's `tools` line and re-checked by a later init; `migrated` lists the spec `state.json` and `metrics.json` files whose names from before 0.6 (`po_review`, `po_finding`) were updated to `spec_review` and `spec_finding`, listed but not written with `--dry-run`; `knowledge_templates` lists knowledge files still equal to their template; `--app` on an existing config appends each app it does not list yet as a new `[[apps]]` block and lists the config under `updated`; warning `symlinks_disabled` (files: the linked skill paths) when git has `core.symlinks=false` and init placed linked skills; warning `lock_missing` when a Go app has `require` lines and no `go.sum` (GO-AUDIT-AC02); warning `app_name_taken` (files: the config) when `--app NAME=PATH` names an app `[[apps]]` already lists with another path (the app is not added; INPUT-ROBUST-AC08); the text report prints one `migrated <path>` line per file in `migrated`; warning `unread_setting` (files: the config), one per key in an existing config that has no effect yet: `autonomy`, `[reviewers] code` (skipped when it holds init's own default), `[dependencies]` or `[agents] max_failed_attempts`; the file is not changed; `rule` is `"off"` when the config has `[init] rule = false` (only the TOML boolean `false`; no value or any other value is `"on"`) and then no rule block is written or listed; with the rule on, a project set up for Claude Code (as for `.claude/settings.json`, or launcher mode `plugin`) gets the `CLAUDE.md` entry: the root `CLAUDE.md` (or `.claude/CLAUDE.md` when only that exists; a new `CLAUDE.md` starts with `@AGENTS.md`) holds one block from `<!-- specone:rule -->` to `<!-- /specone:rule -->` with the rule that sends a new feature or behavior change to the spec skill and a bug to the fix skill (plugin form `/specone:spec`, or `/specone-spec` when the plugin is not enabled and Claude skill copies are in use); the block is appended to a file without it or replaced between the markers, the rest of the file is kept, and the file is listed in `created`, `updated` or `skipped` (skipped when the text is the same) and named in the `git add` next step when created or updated; the text report prints `rule: off ([init] rule = false)` for a Claude Code project with the rule off) (STATE-MERGE-AC04: init adds `<specs_dir>/*/state.json merge=specone-state` to `.gitattributes`, listed as created, updated or skipped, and sets `merge.specone-state.name` and `merge.specone-state.driver` (`.specone/bin/specone state merge %O %A %B %P`) in the local git config; `merge_driver` says what happened) | [init-1.schema.json](schemas/init-1.schema.json) |
| `specone.upgrade/1` | `specone upgrade [--dry-run]` (UPGRADE-CMD; works without a config; human-only: the guard refuses it for agents. Updates specone with the commands of its install type: `claude plugin`, `uv`, `pipx`, `pip` or `git submodule`. `status` is `upgraded`, `newest`, `dry_run`, `refused` (exit 1: nothing was changed, `commands` are the ones to run by hand) or `failed` (exit 1: `reason` holds the command, its exit code and its masked output, `left` the commands that did not run). Otherwise `left` is what to do next) | [upgrade-1](schemas/upgrade-1.schema.json) |
| `specone.audit/1` | `specone audit [--sarif PATH --input FILE] [--issue]` (works without a config; checks every resolved dependency version against OSV; the network is used only here, by `specone approve --pr` and `specone pr` (GitHub, through `git` and `gh`), by `specone next` (GitHub's releases API, at most once a day or 4 hours after a failure, UPDATE-NOTICE) and by `specone upgrade`, which also starts the install tool; no network gives exit 1 with `specone.error/1`; with `--sarif`, invalid input gives exit 1 with `errors` and writes nothing) | [audit-1.schema.json](schemas/audit-1.schema.json) |
| `specone.audit-waive/1` | `specone audit waive <advisory or check ID> --reason <reason> [--by NAME]` (WAIVER-HUMAN-AC01; human-only: the guard refuses it from an agent, the owner runs it or types `/specone:waive <advisory ID> <reason>`; `waive` is the first word after `audit`, an audit option before it exits 2; stores `waiver` `{id, by, at, reason, until}` in `.specone/audit-waivers.toml` as described under [specone.audit/1](#speconeaudit1); no network; an ID that is neither an advisory ID (a `GHSA-`, `CVE-`, `PYSEC-`, `GO-`, `RUSTSEC-`, `MAL-` or `OSV-` prefix and at least one more letter or digit; only letters, digits, `-`, `.`, `_` and `:`) nor a check ID (`<rule>:<file>:<line>` or `secret-file:<file>`, SECURITY-CHECKS-AC05), an empty reason, a `<...>` placeholder or no `--by` and no `git config user.name` exits 2; a broken or unwritable file exits 1 naming it; nothing is written on any refusal; text `Waived <ID> until <until>.`) | [audit-waive-1.schema.json](schemas/audit-waive-1.schema.json) |
| `specone.adopt/1` | `specone adopt [paths...] [--dry-run\|--check] [--app NAME]` (Spec Kit feature specs and Superpowers plans get stable AC IDs in `.specone/adopted.json`, committed; one generated spec per adopted spec in `specs_dir`; source files are never written; ID rule, mapping and warning codes in [specone.adopt/1](#speconeadopt1) below) | [adopt-1.schema.json](schemas/adopt-1.schema.json) |
| `specone.superpowers/1` | `specone superpowers newest` (`plan`: the root-relative newest plan in `docs/superpowers/plans/`: latest `YYYY-MM-DD-` prefix, then mtime, then name; undated after dated; null when none) / `specone superpowers hook` (the plugin's `PostToolUse` hook for `Write\|Edit`: reads the hook input on stdin, adopts a written Superpowers plan in process and prints `hookSpecificOutput.additionalContext` JSON, at most 9,000 characters; prints nothing for any other file; works without a config in the current folder and always exits 0; with `--json`, `plan` is the absolute plan path and `context` the text) | [superpowers-1.schema.json](schemas/superpowers-1.schema.json) |

Roles of `specone.context/1` (`--role`; any other value exits 2). Matching
module files are the `modules/` files whose `paths` overlap the spec
(`apps` mode only). `stack.md`, `architecture.md` and `conventions.md` match
by file name in the common and the app folder; `lessons.md` only in the app
folder. Every other knowledge file is left out.

| Role | Knowledge files kept |
|---|---|
| `plan` | `stack.md`, `architecture.md`, every `conventions.md`, matching module files |
| `test` | `stack.md`, every `conventions.md`, matching module files |
| `implement` | `stack.md`, every `conventions.md`, matching module files, the app's `lessons.md` |
| `review` | `stack.md`, every `conventions.md`, matching module files (CLI-CONTEXT-AC08) |

A role also leaves out what it does not read (CONTEXT-TRIM-AC03): `plan`,
`test` and `review` drop `state.last_run.output_tail` (`implement` keeps a failed run's);
`plan` drops each test's `line` in `trace` (its `file` stays); with
`--task`, `design.tasks` holds only that task (`design.tasks_done` and
`design.tasks_total` still count all tasks). These fields are optional in the
schema. Without `--role` the bundle is unchanged, except for the log of a
passed run.

In `context`, `handoff`, `state get`, `state set` and `state list`, only the
last run has a log in `output_tail`, and only when it did not pass (a run
passed with `exit_code` 0, `matched` true and no timeout). Every other run has
an empty text there. `state.json` stores every log, and `specone testrun`
prints the log of the run it made (LEAN-OUTPUT-AC02).

Eval tools (not CLI commands) print these with `--json`:

| Schema | Tool | File |
|---|---|---|
| `specone.mass-run/1` | fixture matrix `python3 evals/mass/runner.py` | [mass-run-1.schema.json](schemas/mass-run-1.schema.json) |
| `specone.corpus-run/1` | read-only corpus run `python3 evals/corpus/runner.py` | [corpus-run-1.schema.json](schemas/corpus-run-1.schema.json) |
| `specone.fuzz-run/1` | spec parser fuzz `python3 evals/mass/fuzz.py` | [fuzz-run-1.schema.json](schemas/fuzz-run-1.schema.json) |
| `specone.bench-run/1` | speed benchmark `python3 evals/mass/bench.py` | [bench-run-1.schema.json](schemas/bench-run-1.schema.json) |
| `specone.ab-run/2` | A/B benchmark and mass feature test `python3 evals/ab/runner.py` (replaces `specone.ab-run/1`) | [ab-run-2.schema.json](https://github.com/visieai/specone/blob/main/evals/ab/ab-run-2.schema.json) |
| `specone.tool-check/1` | per-tool check `python3 scripts/tool_check.py` (ROADMAP 1.7) | [tool-check-1.schema.json](schemas/tool-check-1.schema.json) |

Schemas use only `type` (a name or a list of names), `const`, `enum`,
`properties`, `required`, `additionalProperties`, `items`, `minimum`,
`minLength`, `pattern` and `oneOf` (plus `description`, `title` and
`$schema`), so specone's own tests check outputs against them with the
standard library. `additionalProperties` is `false` or a schema for the
values of a map (for example `tokens_by_step` and `task_reviews`); the
tests' checker enforces only `false`.

## specone.error/1

```json
{"schema": "specone.error/1", "ok": false, "error": "unknown spec: NOPE"}
```

## specone.validate/1

```json
{
  "schema": "specone.validate/1",
  "ok": false,
  "issues": [
    {
      "severity": "error",
      "code": "gwt_missing",
      "spec_id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "line": 31,
      "message": "LOGIN-AC02 has no Then line",
      "hint": "Add a line starting with Then that states the expected result."
    }
  ],
  "counts": {"errors": 1, "warnings": 0, "specs": 3}
}
```

`line` and `file` may be `null` when there is no single place (for example
`unknown_spec`, `no_specs`). Issue codes:

- Front matter and layout: `read_error` (the spec cannot be read),
  `frontmatter_missing`, `frontmatter_syntax`, `field_missing` (a required
  field is absent or empty), `id_format`, `folder_name` (the folder does not
  match the id), `status_invalid`, `section_missing`.
- Acceptance criteria: `ac_heading` (heading is not `<ID>-AC<nn>: <title>`),
  `ac_prefix` (AC ID does not start with the spec's root ID), `ac_duplicate`
  (an AC ID used twice), `open_question`.
- With `--require-tests`: `untested_ac` (no test mentions the AC),
  `unknown_ac` (a test names an AC no spec defines), `tests_glob_not_tests`
  (a `tests` entry matches only Markdown or spec-folder files),
  `test_file_skipped` (a test file over 1 MB or not readable UTF-8 was not
  scanned).

- Stack drift (with no spec IDs; warnings, `spec_id` and `line` null; the
  exit code does not change; `stack_new_app` and `stack_changed` need at least
  one `[[apps]]` entry, `ignore_apps_invalid` is reported with or without one):
  `stack_new_app` (a folder `specone init` would find as an app is covered by
  no `[[apps]]` path and no `ignore_apps` entry; one per folder in path order,
  `file` its first manifest, hint `specone stack detect --write, or add the
  folder to ignore_apps in .specone/config.toml`), `stack_changed` (an app
  whose stack.md is `status: confirmed` now detects a different runtime version
  or package manager; `file` its stack.md, the message shows each old and new
  value, `-` when one side has none; dependency or test command changes are not
  reported; hint `specone stack detect --app <app> --write`) and
  `ignore_apps_invalid` (`file` `.specone/config.toml`: the top-level
  `ignore_apps` is not a list of strings, so it is ignored). `specone validate`
  and `specone next` never write files for these.

Further codes are listed in `plugin/cli/ARCHITECTURE.md`.

`test_syntax_error` (warning): with `--require-tests`, a Python test file
that mentions an AC ID and does not parse (`ast.parse` only; never
imported, compiled to bytecode or run), with its file and the error line.
The AC still counts as tested and the exit code does not change. Other
languages are not checked. `placeholder_text` (error) marks text left from the `specone new` template (`<short title>`, a
Given/When/Then line that is only `...`, the sample requirement), so an
unfilled spec cannot be approved.

`multi_app_tests` (warning): a spec not in `done` or `cancelled` whose `app` lists
two or more apps and that sets no spec-level (non-blank) `test`; a spec with
no `state.json` counts too. The message names the first listed app that is
configured in `[[apps]]`, whose tests run, and the others, whose tests do
not; when that app has no `test`, it says no app's tests run. The exit code does not change
(FIX-DEPS-INIT-AC06).

`amend_line_no_ac` (warning): a History amend line (see
[spec-format.md](spec-format.md#history)) that names no AC of the spec and
does not say `no AC changed`, when one of its sources has a `state.json`
that is not `done` or `cancelled`; with the line of the item, the message
"History line amended by <sources> names no AC of <ID>" and a hint to name
the ACs or write `no AC changed`. The exit code does not change
(AMENDED-BY-AC04).

`requirement_form` (warning): a requirement in `## Requirements` that does
not read "When/While/If/Where <trigger>, the system shall <response>", with
the line of the requirement's first line. The message quotes that line,
cut to 200 characters followed by `...`, with each control character written
as `\xNN`. Only specs with a `state.json` that
are not `done` or `cancelled` are checked; legacy, generated (`specone adopt`)
and `deprecated` specs are not. The exit code does not change.

## specone.trace/1

```json
{
  "schema": "specone.trace/1",
  "ok": true,
  "specs": [
    {
      "id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "tested": 1,
      "total": 2,
      "acs": [
        {"id": "LOGIN-AC01", "title": "Sign in", "tests": [{"file": "tests/test_login.py", "line": 12}], "amended_by": ["SSO-AC02"]},
        {"id": "LOGIN-AC02", "title": "Wrong password", "tests": [], "amended_by": []}
      ]
    }
  ],
  "skipped": [{"file": "tests/huge_test.py", "reason": "too_large"}],
  "counts": {"tested": 1, "total": 2}
}
```

`skipped` lists test files that were not scanned (over 1 MB, not UTF-8 or
unreadable) and selected `spec.md` files that could not be loaded, each with
its reason.

`amended_by` lists, per AC, the later specs (or their ACs) whose History
amend lines in this spec name that AC, in History order, each once; `[]`
when none does (AMENDED-BY-AC03; the line form is in
[spec-format.md](spec-format.md#history)). The text form ends such an AC's
line with ` (amended by <sources>)`.

## specone.map/1

```json
{
  "schema": "specone.map/1",
  "ok": true,
  "files": [{"file": "src/login.py", "specs": ["LOGIN"]}],
  "specs": [
    {
      "id": "LOGIN",
      "file": "specs/features/login/spec.md",
      "acs": [
        {"id": "LOGIN-AC01", "title": "Sign in"},
        {"id": "LOGIN-AC02", "title": "Wrong password"}
      ]
    }
  ],
  "unmapped": ["README.md"]
}
```

`files` lists the matched files in the order given, each with the sorted IDs
of every spec whose `code` or `tests` entry matches it (trace's glob
matcher; an entry ending in `/` matches every file below that folder).
`specs` lists each matched spec once, sorted by ID, with its ACs in spec
order. `unmapped` lists the files no spec matches, including files that do
not exist. The given files are never opened. A path outside the project
root gives exit 1 with `specone.error/1`.

**Fill**: `specone map --fill <id>` takes the
files changed on the spec's branch (`feat/`, `fix/` or the older `specone/<id-lower>`)
since the spec's recorded `branch_base`, else the merge base with `main`
(else `master`; `origin/main` instead when the local branch is behind it), but only
those that the spec's own commits changed: the non-merge commits whose subject has
the scope `(<id>)`, or, when none has it, the non-merge commits on the branch's
first-parent line, so files that merges brought in stay out (CLI-MAP-AC06); when that branch is checked out, uncommitted changes to
tracked files count too, and deleted files do not. A checked-out branch that is
not a spec branch, `main` or `master` (a build or integration branch) is used
first when it has a commit scoped `(<id>)` or when the spec has no spec branch
(CLI-MAP-AC07). `.specone/**`, the spec's
own folder, secret files and paths with `,`, `[`, `]`, quotes or `#` are
left out. Each remaining file that no `code` or `tests` entry of the spec
matches yet goes to `tests` when trace counts it as a test file (the default
test globs plus every spec's `tests`), else to `code`. Only those two front
matter lists change: an inline list gets `, <path>`, a block list gets
`- <path>` lines, a missing key gets a `key: [...]` line. The output adds
`"fill": {"id", "branch", "added", "code", "tests", "tests_left_out"}`
(`added` sorted, empty when nothing was added). An approved spec's `tests` is
never changed, because the approval covers it: its new test files go to
`tests_left_out` instead (FILL-KEEPS-APPROVAL-AC01). The output also maps
the added paths in `files`, `specs` and `unmapped`. Outside git, without
the branch, or without a recorded `branch_base` or merge base it exits 1
and writes nothing. Files and `--fill` together, or neither, exit 2.


## specone.adopt/1

```json
{
  "schema": "specone.adopt/1",
  "ok": true,
  "dry_run": false,
  "check": false,
  "specs": [
    {
      "id": "SK003-USER-AUTH",
      "tool": "spec-kit",
      "title": "User Auth",
      "source": "specs/003-user-auth/spec.md",
      "source_spec": null,
      "generated": "specs/features/sk003-user-auth/spec.md",
      "app": "api",
      "status": "active",
      "acs": [
        {"id": "SK003-USER-AUTH-AC01", "title": "Sign in with email (story 1, scenario 1)",
         "status": "added", "line": 24,
         "text": "**Given** a registered user, **When** they enter the right password, **Then** they see the dashboard"}
      ]
    }
  ],
  "files": [
    {"path": ".specone/adopted.json", "action": "created"},
    {"path": "specs/features/sk003-user-auth/spec.md", "action": "created"}
  ],
  "warnings": [],
  "counts": {"specs": 1, "acs": 1, "added": 1, "changed": 0, "gone": 0}
}
```

`specone adopt` with no path adopts every source found: Spec Kit
`specs/<name>/spec.md` where `<name>` starts with a sequence number
(`003-`) or a timestamp (`20260319-143022-`), Superpowers
`docs/superpowers/plans/*.md`, and every source already in the mapping.
With paths (a feature folder, its `spec.md`, or a plan), it adopts only
those and reports only them. `specs` lists the reported adopted specs by
ID; `acs[].status` is `added`, `unchanged`, `changed` or `gone` for this
run; `line` is null for a gone AC; `text` is the scenario text (Spec Kit)
or `Task N: <name>` (Superpowers). `files` lists the mapping and each
generated spec with `created`, `updated`, `unchanged` or `removed` (with
`--dry-run`: what would happen; nothing is written and no lock is taken).
The Spec Kit and Superpowers integrations read `specs[].id`, `specs[].acs[].id`,
`title`, `status` and `text`; these fields are a stable contract.

**App**: `app` is the adopted spec's app, written to the
generated spec's front matter as `app:` and kept in the mapping entry, so
`specone testrun` finds the app's `test` command. `--app <name>` sets it
(an unknown name exits 1 listing the known apps). Without `--app`: the
app recorded in the mapping is kept; else with one `[[apps]]` entry that
app is used; with two or more apps a new adopted spec makes adopt exit 1
(`specone.error/1` naming the apps, the spec IDs and `--app`), writing
nothing. With no `[[apps]]`, `app` is null.

**Check**: `specone adopt --check` (for CI) writes nothing and
takes no lock, like `--dry-run`, and sets `check: true`; it exits 1 with
`ok: false` when any `files[].action` is not `unchanged` (a stale
adoption), else 0. `--dry-run` always exits 0.

What is adopted: in Spec Kit, every numbered item after
`**Acceptance Scenarios**` inside a `### User Story N - <title> (Priority:
Pn)` section, split on `**Given**`, `**When**`, `**Then**` (`**And**` and
`**But**` join the clause before them). Edge Cases, `FR-` and `SC-` lines
give no AC. In Superpowers, every `### Task N: <name>` heading, with its
`**Files:**` bullet lines and the checkbox steps whose title names a test
or that have a `Run:` line, with their `Run:` and `Expected:` lines. Fenced code blocks and HTML
comments are skipped.

**ID rule.** Spec ID: `SK` + the feature folder name, or `SP-` + the plan
file name without its `YYYY-MM-DD-` date. The name is folded to ASCII
(NFKD) and upper-cased, every run of other characters becomes one `-`, and
a segment that starts with a digit joins the part before it with no `-`
(`003-user-auth` gives `SK003-USER-AUTH`, `20260319-143022-export` gives
`SK20260319143022-EXPORT`, `2026-12-01-2fa.md` gives `SP2FA`,
`oauth-2-login` gives `OAUTH2-LOGIN`). An empty name gives `SK-FEATURE` or
`SP-PLAN`. The ID is cut at a part boundary to 38 characters. A clash with
any spec ID in `specs_dir` or any ID in the mapping (gone ones included)
adds `-B`, `-C`, ... `-Z`, then `-BB`. AC IDs are `<spec ID>-AC01`,
`-AC02`, ... in file order on the first run.

**Re-runs.** IDs are read from the mapping, never recomputed, so IDs edited
by hand are kept. Items are paired in three passes, each over unpaired
items in file order: same fingerprint (sha256 of the text, whitespace
collapsed, `*` removed: `unchanged`), same anchor (story title and Given
clause, or task name: `changed`), same position (story and scenario
number, or task number: `changed`). Old items left are `gone` and keep
their number; new items get the number after the highest ever used. A
deleted source marks its spec and all its ACs `gone`. A run with no source
change leaves every file byte for byte the same.

**Mapping file** `.specone/adopted.json` (commit it; `.specone/.gitignore`
ignores only `*.lock`): `{"schema_version": 1, "specs": [...]}`, each spec
with `id`, `tool`, `status` (`active`/`gone`), `source`, `source_spec`,
`title`, `generated`, `generated_sha256`, `next_ac`, `adopted_on`,
`gone_on`, `items`, `app` when set (and `goal` for a plan); each item with `id`, `status`,
`adopted_on`, `gone_on`, `line`, `anchor`, `position`, `fingerprint`, plus
`story`, `story_title`, `priority`, `scenario`, `text` (Spec Kit) or
`task`, `title`, `files`, `test_steps` (Superpowers). Keys are sorted, specs
and items sorted by ID.

**Generated spec** `<specs_dir>/<id lower>/spec.md`: front matter `owner`
= the tool name, `generated: specone adopt`, `source`, `app` when set, and for a plan
`source_spec`, `code` and `tests` (Create/Modify and Test paths made only of
`[A-Za-z0-9_./-]`). Gone ACs are listed under `## Retired ACs`, never as AC
headings; a deleted source gives `status: deprecated`. Adopt rewrites only
generated specs it owns (listed in the mapping, bytes equal to
`generated_sha256`); a missing one is recreated.

**Refusals** (exit 1, `specone.error/1`, nothing written): a path outside the
project root (also through a symlink), a missing path the mapping does not
list, a path inside `.specify/`, a path argument that cannot be read or
has no known format (the message, `no recognised format`, names both formats), `specs_dir`
equal to `specs` or the root, above or inside a Spec Kit feature folder,
or inside `.specify/` or `docs/superpowers/`, `mapping_invalid` (bad JSON,
another `schema_version`, an invalid or duplicate ID, an invalid `app`),
an unknown `--app`, a new adopted spec without `--app` when there are two
or more apps, "not written by
specone adopt: <path>", and "generated spec was edited by hand: <path>".

**Warnings:** `scenario_incomplete` (a scenario lacks When or Then; still
an AC), `scenario_not_gwt` (a numbered item with no `**Given**`; no AC),
`spec_without_scenarios`, `plan_without_tasks` (no adopted spec),
`task_without_test_step` (its AC says the deliverable works),
`source_unrecognised` and `source_unreadable` (found by discovery and
skipped: no format, a symlink, over 1 MB or not UTF-8).

## specone.audit/1

```json
{
  "schema": "specone.audit/1",
  "ok": true,
  "checked": 2,
  "advisories": [{
    "id": "GHSA-aaaa-bbbb-cccc", "aliases": ["CVE-2099-0001"],
    "summary": "Prototype pollution", "package": "lodash", "ecosystem": "npm",
    "version": "4.17.20",
    "apps": [{"app": "web", "source": "web/package.json", "line": 1}],
    "severity": {"level": "high", "source": "database", "vectors": []},
    "cwe": ["CWE-1321"], "fixed": ["4.17.21"], "upgrade_to": "4.17.21",
    "upgrade_major": false,
    "url": "https://osv.dev/vulnerability/GHSA-aaaa-bbbb-cccc",
    "transitive": false, "via": []
  }],
  "packages": [{"name": "lodash", "ecosystem": "npm", "version": "4.17.20",
                "advisories": ["GHSA-aaaa-bbbb-cccc"], "upgrade_to": "4.17.21",
                "upgrade_major": false, "transitive": false, "via": []}],
  "go_stdlib": [],
  "not_checkable": [{"app": "api", "name": "fastapi", "ecosystem": "python",
                     "constraint": ">=0.110", "source": "api/requirements.txt",
                     "line": 2, "reason": "no resolved version"}],
  "checks": [{"id": "workflow/unpinned-uses:.github/workflows/ci.yml:12",
              "rule": "workflow/unpinned-uses", "severity": "medium",
              "file": ".github/workflows/ci.yml", "line": 12, "tracked": null,
              "message": "this action is not pinned to a full commit SHA",
              "waiver": null}],
  "warnings": [],
  "errors": [],
  "report": null,
  "next": "/specone:security fixes them with tests, or /specone:fix upgrade lodash to 4.17.21 (GHSA-aaaa-bbbb-cccc) for one"
}
```

`next` (SECURITY-NEXT-AC02) names the security skill and the fix command of
the most severe advisory with a fixed version, with skills named as
`specone next` names them (`/specone:<name>`, `/specone-<name>` or the
skill `specone-<name>`); the text output then ends with `next: <that text>`.
With advisories but none with a fixed version it is `<security command> reviews them; no fixed version yet` (SECURITY-NEXT-AC02); it is null, and the line is left out, only with no advisory. `next` counts only advisories with `waiver: null` (WAIVER-STORE-AC02).

Stored waivers (WAIVER-STORE, WAIVER-HUMAN): `.specone/audit-waivers.toml` (committed;
only `specone audit waive`, which the owner runs, writes it; the owner edits
`until` or deletes entries by hand)
holds one `[[waivers]]` table per advisory with exactly `id`, `by`,
`reason`, `at` and `until` (`YYYY-MM-DD`, UTC), sorted by `id`, after the
first line `# Written by specone audit; edit until or delete entries by
hand.`. Each advisory whose `id` or one of its `aliases` equals the `id` of
an entry whose `until` is today or later has `waiver` `{"by", "at",
"reason", "until"}`; every other advisory has `waiver: null`. The text line
of a waived advisory ends with `waived until <until>`. `specone audit waive
<ID> --reason <reason>` stores one waiver for 30 days under the ID as typed
(`by` and `reason` masked), replacing the entry of that ID; expired entries
are removed and every other entry is kept; a folder or symlink at its path,
or a failed write, exits 1 naming it. With `--sarif`, input waivers go into
that run's report only and the file is never written (WAIVER-HUMAN-AC02). A missing file is no stored waiver. An expired entry
gives the warning `waiver_expired` (`<file>: waiver for <ID> expired on
<until>`); a file that is not valid TOML or cannot be read, or an entry
with an unknown key, a missing or empty `id`, `by` or `reason`, or an `at`
or `until` that is not a date gives `waiver_invalid` (naming the ID, or the
line of the entry's `[[waivers]]` header) and that entry (for a bad file,
every entry) waives nothing; the exit code is unchanged, except that
`--sarif` with a `waiver_invalid` problem exits 1 naming the file, writes no
report and leaves the file as it is.

Deterministic checks (SECURITY-CHECKS): `checks` lists the findings of four
checks written with the standard library only, run on every `specone audit`
(not shown when OSV cannot be reached). Each item is `{id, rule, severity,
file, line, tracked, message, waiver}`, sorted by severity (critical first),
file, line (null first) and rule. `id` is the check ID: `<rule>:<file>` for
`secret-file`, else `<rule>:<file>:<line>` (root-relative path with `/`,
1-based line); it holds no secret value, and a moved line changes it. The
rules: `secret-file` (`high` when git tracks the file, `medium` when it is
untracked and not git-ignored, or outside git) for each listed file
(`git ls-files --cached --others --exclude-standard`; outside git, the
folder walk without hidden and ignored folders) whose path is on the secret
list, read by name only, `line` null and `tracked` true, false or null;
`secret-value/<kind>` (`high`, `medium` for `jwt`) for each line of another
listed text file that holds a known secret-value format, one finding per
kind and line, a private key block at its first line, the value never
shown, with the kinds `private-key`, `aws-access-key`, `github-token`,
`gitlab-token`, `slack-token`, `google-api-key`, `stripe-key`, `ai-api-key`,
`npm-token` and `jwt` (binary files, with a NUL byte in their first 8,192
bytes, files over 1,000,000 bytes and non-UTF-8 files are skipped);
`workflow/unpinned-uses` (`medium`) for each `uses:` in
`.github/workflows/*.yml` or `*.yaml` not pinned to a 40-hex commit SHA
(a local `./` action and a `docker://` image pinned with `@sha256:` are
fine); `workflow/pr-target-checkout` (`high`) for each line of a
`pull_request_target` workflow that checks out the pull request head (a
checkout `ref:` or a `run:` line naming `github.event.pull_request.head.`,
`github.head_ref` or `refs/pull/`, or `gh pr checkout`); and
`workflow/template-injection` (`high`) for each `run:` line (one line or a
`|`/`>` block) with a `${{ ... }}` expression naming an untrusted event
field (`github.head_ref`, or a `github.event.` path ending in `title`,
`body`, `message`, `head.ref`, `label`, `page_name`, `email`,
`author.name`, `committer.name`, `head_branch` or `default_branch`).
Workflow rules read the files as text, line by line, and skip full-line
comments. `tracked` is null for every rule but `secret-file`. `waiver` is
the active stored waiver under the check ID, as for an advisory:
`specone audit waive <check ID> --reason <reason>` and `/specone:waive
<check ID> <reason>` store it, and an input waiver of `--sarif --input` may
name a check ID. The text output prints one line per finding after the
advisories, `<severity> <rule> <file>[:<line>]`, ending `waived until
<until>` when waived. With `--sarif`, each finding is one result with rule
ID `checks/<rule>` and the severity mapped as for advisories; `report`
gains `checks`, the number of such results. `checked` and `next` ignore
check findings, and `--issue` leaves them out. Two warnings come with the
checks: `ecosystem_unchecked` (`app` null, `files` the matching paths
sorted, message `<files>: <ecosystem> dependencies are not checked by
specone audit`), one per ecosystem with a listed `pom.xml`,
`build.gradle` or `build.gradle.kts` (Maven or Gradle), `Cargo.toml` or
`Cargo.lock` (Cargo), `Gemfile` or `Gemfile.lock` (RubyGems),
`composer.json` or `composer.lock` (Composer), or `packages.lock.json` or a
`.csproj` file (NuGet), found by name only; and `secret_scan_capped`, when
the value scan stopped after reading 50,000,000 bytes, naming how many files
were not scanned (the other checks still run in full). An OSV record whose
ID or one of whose aliases starts with `MAL-` (a known malicious package
version) is always listed with `severity` `{"level": "critical", "source":
"malicious"}`, its vectors kept (SECURITY-CHECKS-AC06).

`checked` counts the unique `(ecosystem, name, version)` queries sent to
OSV (`POST https://api.osv.dev/v1/querybatch`, then `GET /v1/vulns/{id}` once
per ID). Only registry versions are sent: a resolved value that is a git
URL, a `file:`/`link:` path or an alias is listed in `not_checkable` with
reason `not a registry version`, and URL user info and known token formats
in its `constraint` are masked. A direct dependency whose lockfile entry is
not a registry entry (a git, path, file, link or URL entry) is listed by
name only, with reason `not a registry entry` and `constraint` null. A
package resolved from a host other than the public registries (or those in
`[audit] public_registries`), or a Go module matching `GOPRIVATE`, is never
sent: a direct one is listed by name only, with reason `private registry`
and `constraint` null (see [Security](security.md)). The same holds
(AUDIT-PRIVATE) for a package whose name matches `[audit] private_packages`
(an entry ending in `*` matches every name that starts with the text before
it, any other entry one exact name; Python names after PEP 503
normalization), in every ecosystem, direct, locked or Go `// indirect`,
whatever its other reason would be; and, when an app's project config names
a private registry or index for an ecosystem, for every package of that app
and ecosystem whose lockfile entry does not record its source (or that is
an exact pin with no lockfile entry). The settings read, in the app's
folder and the folder of its lockfile, are the top-level `registry` and
`registries` keys of `pnpm-workspace.yaml`, `-i` / `--index-url` and
`--extra-index-url` in the requirements files the stack reads, and
`[[tool.uv.index]]` or `[[tool.pdm.source]]` `url` in `pyproject.toml`; a
setting is private when its URL has no `http`/`https` host or the host is
not public, and such a file that cannot be read or parsed counts as
private. A source is recorded only by npm (`package-lock.json` and
`npm-shrinkwrap.json`) and yarn v1 `resolved`, a `bun.lock` entry's
registry item, uv `source.registry`, a Poetry `legacy` `url`, a Pipfile
`index` and a `pylock.toml` entry's `index` (else its `sdist` or `wheels`
URL). A
withheld tree package has no row, and its own dependencies are not walked.
When `GOPRIVATE` is unset or empty and the project has a Go app, the audit
runs `go env GOPRIVATE` once (in the system temp folder, `GOTOOLCHAIN=local`,
`GOFLAGS=`, 10 seconds, 64 KiB) and matches its value the same way; when
that run fails, no Go module is sent. A bad `[audit] public_registries`,
`[audit] private_packages` or `GOPRIVATE` value (from the environment or
`go env`) exits 1 before any OSV call. An unlocked dependency keeps the `no resolved version` row. At most 50 result pages per query; an
endless or repeated page token is an unexpected answer (exit 1). The text
output ends with one line naming what was sent to api.osv.dev. With advisories it also prints one line per package with more than one
advisory and an `upgrade_to` (ending in `(major)` when its `upgrade_major`
is true), and the line "checked direct
dependencies only" (only the direct dependencies that stack detection
lists are checked), unless a Go `// indirect` module was queried or every
npm and Python app has a supported lockfile (below). Withdrawn records are dropped; two IDs that name each other in
`aliases` are listed once (one with a severity, then a `GHSA-` ID, then the
lowest ID). `severity.level` is `critical|high|medium|low|unknown`, from the
database rating (`MODERATE` is `medium`), else a CVSS 3.x base score
computed by the CLI, else `unknown`. `fixed` lists the fix versions of the
package's `ECOSYSTEM`/`SEMVER` ranges; `upgrade_to` is the lowest fix above
the installed version, or null when there is none or the versions cannot
be compared. `upgrade_major` says whether `upgrade_to` is a major-version
jump from `version`: true when the first version number differs, or both
start with `0` and the second differs (`0.4.x` to `0.5.0`; `0.0.x` to `0.0.y`
is not); a missing number counts as 0; null when `upgrade_to` is null or
the versions cannot be compared. `packages` has one row per package version
with advisories: `name`, `ecosystem`, `version`, `advisories` (IDs) and
`upgrade_to`, the lowest listed fixed version that fixes all of them (the
highest of their own `upgrade_to`, by the CLI's version order), or null
when one of them has none, and `upgrade_major`, worked out the same way from
the row's own `version` and `upgrade_to`. A Go module's `upgrade_to` (and
so its fix text) starts with `v`, as `go get` needs; `fixed` keeps OSV's
text and the Go standard library keeps its plain version (AUDIT-INPUTS-AC09).
An npm alias (`"<alias>": "npm:<real>@<version>"`) whose `package-lock.json`
or `npm-shrinkwrap.json` entry records a registry `name` (or whose
`bun.lock` entry's first item names another package) is queried by that
real name, never the alias; its advisory and `packages` row name the real package and carry
the optional key `alias`, and the text output, issue rows and fix text
read `<real> (installed as <alias>)` (AUDIT-INPUTS-AC01). A requirements
line installed from a URL or VCS reference (`name @ <url>`, `#egg=<name>`)
is a `not_checkable` row by name only, reason `not a registry version`,
constraint null; one with no name gives a `requirement_unnamed` warning
(file and line, no URL text); local paths are skipped (AUDIT-INPUTS-AC03).
The text output turns every line break and control character (C0, DEL, C1,
Unicode bidi controls) in a value into a space; JSON keeps the values
(AUDIT-INPUTS-AC08). `--sarif` refuses `-`, a folder, a path under a file
and an existing file that is not a specone SARIF report (exit 2, before
any OSV call; AUDIT-INPUTS-AC04, AC05).

Transitive packages (AUDIT-TRANSITIVE): when an app's versions come from an
npm v2/v3 `package-lock.json` or `npm-shrinkwrap.json`, a `pnpm-lock.yaml`
v6 or later, a `yarn.lock` (v1 or berry), a `bun.lock`, a `uv.lock`, a
`poetry.lock` or a `pdm.lock`, every locked registry package its direct dependencies pull in is queried
too (`checked` counts them). The tree comes from the lockfile's own
dependency lists; the project, workspace members, non-registry entries
(git, path, URL, link, `file:`, `workspace:`, `exec:`) and entries no direct
dependency reaches are never sent, and are not listed in `not_checkable`.
A `Pipfile.lock` records no dependency links: every registry entry of its
`default` and `develop` sections that the `Pipfile` does not name is
queried with `via: []`; so is every registry `[[packages]]` entry of a
`pylock.toml` that the app does not name, each listed version whatever its
markers (MORE-LOCKFILES). In one folder `npm-shrinkwrap.json` wins over
`package-lock.json`, and `uv.lock`, `poetry.lock`, `pdm.lock` and
`Pipfile.lock` win over `pylock.toml`; `npm-shrinkwrap.json`, `bun.lock`
and `pylock.toml` are read, and only `bun.lockb` and `pylock.<name>.toml`
are not read. Each advisory and `packages` row has `transitive`
(`true` for such a package or a Go `// indirect` module) and `via` (the
sorted names of the direct dependencies whose locked tree contains it; `[]`
for a direct dependency). A version that is direct in any app is
`transitive: false`. A transitive package's `apps[].source` is the
lockfile and `apps[].line` is null. The text output adds `(via <names>)` to
its advisory line when `via` is not empty. An npm v1 lock, a pnpm
`lockfileVersion` below 6 and no lockfile keep the direct-only check. For
a Go app with a checked `// indirect` module, `go mod graph` runs once in
its module folder (no shell, `GOPROXY=off`, `GOWORK=off`, `GOFLAGS=`,
`GOTOOLCHAIN=local`, `GOENV=off`, `GOVCS='*:off'`, empty `GOPRIVATE`,
`GONOPROXY`, `GONOSUMDB` and `GOINSECURE`, stderr discarded, 30 seconds); an `// indirect` module's `via` is the
sorted direct modules whose `path@<go.mod version>` node reaches it by
graph edges (`[]` when none does). The modules queried stay the go.mod
`require` lines.

Go standard library (AUDIT-GO-STDLIB): each Go app adds one query for the
package `stdlib` (ecosystem `Go`) with its Go version, read from go.mod as
text (no Go command): the `toolchain go<X>` line when `<X>` is a release
version (`1.22` or `1.22.3`, digits only) not lower than the `go` line,
else the `go` line; `<major>.<minor>` is sent as `<major>.<minor>.0`.
Apps on the same version share one query; `go.work` is not read and
`GOPRIVATE` never applies to it. `go_stdlib` lists one item per such app,
sorted by app: `app`, `version` (as sent), `directive` (`toolchain` or
`go`), `written` (as in go.mod), `source` (the root-relative go.mod) and
`line`; the text output prints "Go standard library <version> for <app>
(from the <directive> line, <source>:<line>)". A stdlib advisory is a
direct row at that line, like any Go row. An app with no usable version
(or a go.mod that cannot be read) gets the `not_checkable` row `stdlib`
with the reason `no released Go version in the go or toolchain line`.
`[audit] go_version` in `.specone/config.toml` (GO-VERSION-OVERRIDE), a
quoted Go release version such as `"1.23.4"`, replaces the go.mod versions:
one stdlib query at that version covers every Go app, each `go_stdlib` item
has `directive` `config`, `written` the value as in the config, `source`
`.specone/config.toml` and `line: null`, the text line is "Go standard
library <version> for <app> (from [audit] go_version, .specone/config.toml)",
the advisory's `apps[]` lists each app's go.mod with `line: null`, and no app
gets a stdlib `not_checkable` row. Any other value exits 1 with
`[audit] go_version must be a Go release version in quotes, such as "1.23.4"
(digits only: <major>.<minor> or <major>.<minor>.<patch>)` before detection
and any OSV call. Advisories are sorted by severity, package and ID; exit 0
whether or not there are any. `warnings` start with one `app_missing`
warning per `[[apps]]` path that is not a folder (`<name>: [[apps]] path
<path> is not a folder; fix the path in .specone/config.toml`, files empty;
AUDIT-INPUTS-AC07), then the stack detection warnings,
then one `lock_tree_unreadable` warning (files: the lockfile; message
`<lockfile>: <reason>; checked direct dependencies only`, the reason cut to
200 characters) per lockfile
above whose tree cannot be read or walked, or needs more than 200,000
dependency edges; that app keeps the direct-only check. Per app and
ecosystem with npm or Python dependencies, one `lock_unsupported` warning
(files: the one unread file) per lockfile `specone audit` does not read,
found by name only from the app folder up to the root and never opened
(`bun.lockb`, `pylock.<name>.toml`): `<file>: this lockfile is not read; only exact
versions in <manifest> are checked`, or `...; versions come from <supported
lockfile> and may differ` when a supported lockfile is used too; and one
`lock_direct_only` warning when the app is checked direct-only: an npm lock
with no v2 `packages` tree (`<lockfile>: npm lockfile has no v2 packages
tree; checked direct dependencies only`), a pnpm lock below v6 (`<lockfile>:
pnpm lockfileVersion <n> (below 6); ...`) or with no `lockfileVersion`
(`<lockfile>: pnpm lockfileVersion unknown; ...`), or no lockfile any
version came from (files: the manifests, in path order; `<manifest>: no
lockfile used; only exact versions in <manifest> are checked`), never next
to a `lock_unsupported` with no supported lockfile, a `lock_tree_unreadable`
or a detection warning on the supported lockfile (AUDIT-SAFE-INSTALL). The
`lock_tree_unreadable`, `lock_unsupported` and `lock_direct_only` warnings
are sorted by app path, ecosystem (node, then python), files and code. Then
one `registry_unrecorded` warning per app and ecosystem with a package
withheld by a private registry or index setting (above), sorted by app
path and ecosystem (files: the config files that named it; message
`<files>: a private registry or index is set and <lockfile or "the pins">
does not record each package's source; <n> packages not sent`, ending
`; <file> could not be read` for a file that could not be read; no URL or
host is shown). Then at most one `goprivate_unread` warning (app: null;
files: each Go app's `go.mod`): `GOPRIVATE could not be read from go env;
no Go module was sent; set GOPRIVATE in the environment` when `go env`
fails, or `go not found; GOPRIVATE set with go env -w was not read` when
`go` is not on `PATH` (then only the environment's `GOPRIVATE` is used).
Then one
`go_graph_unavailable` warning (app: the Go app; files: its `go.mod`) per Go
app whose graph cannot be listed (no `go` tool, a non-zero exit, the time
limit, or more than 200,000 output lines or edges); its `// indirect` modules keep
`via: []`. In a `uv.lock`, an extra (`extra = [...]`) is followed only where
a dependency asks for it; in a `pdm.lock`, a requested extra `[x]` also
follows the entry locked with `x` in its `extras`; `pdm.lock` does not
record the app's own requested extras, so they are read from the app's
`pyproject.toml`.

With `--sarif PATH --input FILE` (`-` reads stdin), the input is
`{"findings": [...], "waivers": [{"id", "by", "reason"}]}` (a bare list is
findings without waivers). Findings use the `specone findings add` format
below with lens `security` and no `ac`, plus an optional `status`: `open`
(the default) or `fixed` (FLOW-SHIP-AC04; any other value is an error with
`field` `status`). A waiver `id` is `F<n>` (the n-th
finding of the input) or an advisory ID or alias of this audit. Invalid
input gives exit 1 with `errors` (`field` `waiver.<name>` for a waiver) and
no file; it is checked before OSV is called. `PATH` must be inside the
project root and not a secret file name. The report holds one result per
code finding (`security/<slug>`) and one per advisory and manifest
(`dependencies/<id>`, severity critical blocker, high major, medium minor,
low nit, unknown major; the full mapping with the SARIF level is in
[Severity levels](security.md#severity-levels)), mapped as in `review.sarif`: a fixed finding (here
or in `review.sarif`) has `kind` `pass`, `level` `none` and
`properties.status` `fixed` (FLOW-SHIP-AC04); a waived item has
`suppressions` and `properties.waiver` `{by, reason, at}` (`at` is the UTC
date; an advisory with an active stored waiver shows that one, with `until`, WAIVER-STORE-AC02; an input waiver stays in this report only, WAIVER-HUMAN-AC02). `report` is then `{"path", "results", "code_findings",
"advisories", "waived"}`. The text output prints the mapping on the line after
`report: ...` as `levels: ...`; the JSON has no such field.

With `--issue` (SCHEDULED-AUDIT-AC03), the text output is Markdown for one
GitHub issue and the JSON payload also has `issue` (that Markdown). Without
`--issue` the payload has no `issue` key. The exit code is the same either
way. The Markdown holds, in order:

| Part | Content |
|---|---|
| Counts | One line: packages checked, and packages that could not be checked. |
| Table | One row per advisory: package, version, advisory ID, fixed version (`none` when OSV gives none). No advisories: the line `No known advisories.` Waived advisories (WAIVER-STORE-AC02) are left out; when N > 0, the line `<N> waived in .specone/audit-waivers.toml until their dates.` follows the table (or `No known advisories.`). |
| Cells | `\|` escaped, line breaks and control characters replaced by spaces; package names and IDs in backticks. |
| Cut | When the whole text would pass 60,000 characters (counts line, table, cut line, "How to fix" and every fix command; AUDIT-INPUTS-AC06), the table ends with `... and <N> more; run specone audit locally`, `<N>` the rows left out. |
| `## How to fix` | Only with advisories (SECURITY-NEXT-AC03): run `/specone:security` in Claude Code (the skill `specone-security` in other tools), then one `/specone:fix upgrade <package> to <upgrade_to> (<ID>)` line per shown row with a fixed version. These lines count toward the 60,000 characters. |

## specone.findings-fixcheck/1

`specone findings fixcheck <id> --since <commit> --json` (REVIEW-COST-AC04)
checks a small fix's proof order and size; it changes no file. `<since>` is
the commit that was HEAD when the small-fix agent started. Schema:
[findings-fixcheck-1.schema.json](schemas/findings-fixcheck-1.schema.json).

```json
{"schema": "specone.findings-fixcheck/1", "ok": true, "id": "DEMO",
 "since": "<commit>", "commit": "<commit>", "proof_ok": true, "fix_ok": true,
 "reasons": []}
```

- `proof_ok` is true only when the spec is in `implementing`; exactly one
  commit follows `<since>`, is not a merge, has `<since>` as its parent and
  a subject starting `test(<id>):`; it changes exactly one test file (as
  `specone trace` counts them) and otherwise only the spec folder's
  `state.json` or `metrics.json`; and the spec's newest red run (of any
  round) has that commit as `commit`, `dirty` false, a command that counts, a
  failing exit code other than 127, and no `collection_error` or
  `timed_out`.
- A command counts when it is the app's `test` (`[[apps]].test`). It also
  counts when the run has scope `spec` and its `command_sha256` is that of the
  command `specone testrun` finds for the spec now: `test_spec` with `{id}`
  replaced, or `test` narrowed to the spec's test files (AUDIT-FIXES-AC01). A
  front matter `test` that differs from the app's `test` does not count.
- No command counts (`run_command`) while `.specone/config.toml` or the
  spec's `spec.md` differs from HEAD. These also count as different: a file
  that is untracked or git-ignored, a file changed while it is marked
  skip-worktree or assume-unchanged, and a failed `git` call.
- `fix_ok` is true only when `proof_ok` is true and the uncommitted changes
  (tracked and untracked, across the whole git repo, also outside a project
  in a subfolder, besides the spec folder's `state.json`, `metrics.json` and
  `review.sarif`, AUDIT-FIXES-AC02) touch no test file, at most 2 other files and at most 40
  added plus deleted lines; a binary file counts as over the limit.
- `reasons` names each failed rule (for example `not_implementing`,
  `commit_count`, `run_command`, `fix_lines`); the schema lists every code.
- An unknown spec ID, or a `<since>` that git does not accept as a commit,
  exits 1 with `specone.error/1`. Every other failure (a failed `git` call,
  an unreadable state file, a spec not in `implementing`) exits 0 with
  `proof_ok` and `fix_ok` false.

## `specone findings add` input

The reviewer output (`--input FILE`, default stdin) is a JSON list of
findings, or an object with a `findings` list. Each finding:

```json
{"severity": "blocker", "slug": "open-redirect", "file": "src/app.ts", "line": 12,
 "ac": "LOGIN-AC01", "summary": "...", "evidence": "...", "verified": false}
```

`severity` is `blocker`, `major`, `minor` or `nit`; `slug` is lower-case
words joined by `-`; `file` and `line` may be left out when `ac` names an AC
of the spec; `verified` is always `false` for now; `lens` defaults to `--lens`;
`cwe` and `fix` are optional. A waiver covers its finding up to the severity
it was waived at (AUDIT-FIXES-AC03). A report with the same lens, slug and
file as a waived finding, any AC and the same or a lower severity changes
nothing. A higher one updates the open finding with the same lens, slug, file
and task and the lowest ID, when that one's severity is not higher and this
run neither reports nor claims it. Else it is a new open finding. An open or
fixed finding with the same lens, slug, file and AC always comes first. No
report changes a waived finding; waiving a finding twice is
refused (exit 1). `summary` and `evidence` (and waiver text) are masked
before anything is written: known token formats, and a quoted value of 8
or more characters assigned to a name containing `key`, `secret`, `token`
or `password` in any case (`API_KEY = "***"`); the
same masking applies to `specone audit --sarif`. `findings add` also notes
the review in the spec's state file (`last_review`); when that note exists
but `review.sarif` is missing, the moves the blocker guard checks are
refused with `review_missing` "review.sarif is missing; run the review
again".

A finding may carry `"same_as": "F8"` (input only, never stored; null counts
as absent) when it reports a stored finding again under other words: `F8`
takes the reported slug, AC and other fields, is reopened if it was fixed,
counts as reported in that run, and no new ID is added (FINDING-SAME-AS).
Once a finding takes a new key with `same_as`, another finding of the same
run without `same_as` under its old key is a new finding.
Every `same_as` is checked before anything is written. Exit 1 (a data
refusal; APPROVE-PR-AC04) with
`specone.error/1` and a message starting `bad_same_as:`, naming the
reported finding and the reason, when a value is not a string `F<number>`,
names no stored finding, names one of another lens, file or task, names a
waived finding, is used twice in the run, or would give the
finding the key (lens, slug, file, AC) of another stored finding. A waived
finding's key is no reason when the lens, slug and file stay the same
(AUDIT-FIXES-AC03).
`specone audit` input does not accept `same_as`.

An end review (no `--task`) of lens `spec-compliance` or `security` may
also send a fixed claim (FIX-FIRST): `{"fixed": true, "same_as": "F4",
"evidence": "<what its file:line shows now>"}` (input only; only `lens`,
`same_as` and `evidence` count; `"fixed": false` or null is a normal
finding). Exit 1 with an error on `fixed`, nothing written, when `fixed` is
any other value, the run has `--task`, `same_as` or `evidence` is missing,
or `same_as` does not name an open end-review finding of the run's lens, or
names one also reported or claimed in that run. Every reported finding
stores `seen_commit`, the HEAD of the run that last reported it (null
outside git; a finding without it uses the last commit at or before
`first_seen`). A claim made at a HEAD newer than `seen_commit` (an
ancestor of HEAD, not HEAD) on a clean tree is stored as `fix_claim
{lens, commit, evidence, at}`; the finding closes, with `fixed_by.claim:
true`, when both end-review lenses are recorded at that commit and neither
is in `dirty_lenses` (at once, or at the other lens's next end review). A
claimed finding whose code changed closes at once as without a claim.
Otherwise it stays open with `kept_open` reason `claim at the reported
commit`, `claim waits for the other lens`, `claim dropped` (the other
lens's next end review is at another commit or dirty, or the claiming run
was dirty; the claim is removed) or `claim needs git`. A later run of the
claim's lens that reports the finding, or neither reports nor claims it,
removes the claim.

`--lens` must be a known lens: `spec-compliance`, `security`, `task`,
`ac-tested`, `ac-implemented`, `unrequested-change`, `spec-drift` or
`correctness`. Any other value is a usage error (exit 2) with a message
starting `unknown_lens:`; nothing is written.

## Refusals (`specone.move/1`, `specone.approve/1`, `specone.lane/1`)

A refused move lists each reason as `{"code", "message", "forceable"}`.
`--force` (with a non-empty `--note`) passes only when every refusal is
forceable. Codes: `not_allowed` (the transition table), `use_approve`,
`approval_stale`, `not_in_spec_review`, `validation_errors`, `open_questions`
(CLI-APPROVE), `no_spec_waiting` and `several_waiting` (APPROVE-NO-ID, `specone approve` without an ID), `unknown_spec`, `state_unreadable` and `approve_failed` (CLI-APPROVE-AC06, one of several IDs names no spec, has a broken state file, or fails another check), `not_legacy` (LEGACY-BASELINE-AC04, `specone approve --baseline` named a spec that is not legacy), `gh_missing`, `gh_not_logged_in`, `gh_bad_output`, `pr_not_for_spec`, `no_approving_review`, `reviewer_not_allowed` and `head_differs` (SPEC-PR-SYNC, APPROVE-PR: `specone approve <id> --pr <n>` could not read or accept the pull request; see `specone.approve/1`), `open_blockers`, `review_missing`, `open_majors` and
`task_review_missing`, `review_round_limit` (REVIEW-LOOP-AC02: a move from `reviewing` to `implementing` after 3 end review fix rounds; ask the owner and record the question with `specone metrics add <id> --question - --step review`, after which the count starts again from 0), `knowledge_missing` and
`plan_unchecked`, `plan_missing`, `red_green_missing`,
`done_validate`, `done_test_missing`, `done_verify_missing`,
`done_review_missing`, `done_uncommitted` and `lane_too_late`
(CLI-WORKFLOW), `amend_proof_missing` (AMEND-PROOF-AC03: the move from
`approved` to `verifying` without the amend source's proof) and
`amend_source_open` (AMEND-PROOF-AC04: at done, the amend source no longer
has its proof), and `green_missing` (NO-BEHAVIOR-CHANGE, with
`--no-behavior-change` only). Only `plan_missing`, `plan_unchecked`,
`red_green_missing`, `task_review_missing`, `done_validate`,
`done_test_missing`, `done_verify_missing`, `done_review_missing`,
`done_uncommitted`, `open_majors`, `knowledge_missing`, `amend_source_open`
and `review_round_limit` are forceable.

The done guard names each missing item:
`done_validate` (errors of `validate --require-tests` for the spec),
`done_test_missing` (no spec `test`, app `test` or app `check`;
then `done_verify_missing` is not added),
`done_verify_missing` (since the spec last entered `verifying`: no matched
`verify` run of the test command at HEAD, with a configured `[[apps]].test`
only a run of that command counts; no matched run of a configured `lint` or
`typecheck`; or the last run of some command failed; when the app sets
`check`, instead: no matched `verify` run of `check` at
HEAD, or the last run of `check` or of the spec's own `test` failed, or no
verify run of the spec's own `test` (not needed when `app.spec_test_in_check`
is true, AGENT-LOOP-AC05); a passing clean green or verify run of
it at HEAD with no later failed run (the `--skip-proven` proof) counts as
that run (DONE-LEAN-AC02; a `proven_by` green run too, with the spoil rules below, GREEN-ONCE); a `proven_by` verify run counts as the
spec's own, unless any spec has a failed run of that command and `cwd` at
its commit or a state file cannot be read, then the message names that
spec or file (VERIFY-ONCE-AC03); other
verify runs are ignored and the hint names `--cmd "<check>"`; runs with
`dirty` true, recorded with uncommitted feature files, never count), `done_review_missing` (no `last_review` in `review.sarif`, one at another
commit than HEAD, or the `spec-compliance` or `security` lens not recorded
at HEAD in `last_review.lenses`, or listed in `last_review.dirty_lenses`;
outside git both lenses recorded) and `done_uncommitted` (feature
files with uncommitted or untracked changes, or tracked files flagged
skip-worktree or assume-unchanged whose content differs from HEAD (a flagged
file missing from the working tree does not count), outside `.specone/**`
(except `.specone/config.toml`, which counts),
caches and the spec's own folder (lock files count); names up to 5, then
"and N more"; when git fails inside a repository, or git resolves another
work tree than the project root (for example through `GIT_DIR` or
`GIT_WORK_TREE`), the state is unknown and the refusal says so). A run or
review counts as at HEAD when only runtime files (`.specone/**` except
`.specone/config.toml`, caches, `review.sarif`) changed since its commit and
`spec.md` did not. For the end review (the done guard), the spec's own
`spec.md` with unchanged AC hashes, `pr.md` and `changes/*.md` do not make it
stale either (DONE-LEAN-AC01). For a run (the done guard, `test_proven` and
`--skip-proven`), the spec's own `spec.md` does not make it stale when its AC
and test-field hashes are unchanged since the run's commit, no `code` or
`tests` entry is empty, absolute or has `..`, and each list keeps every entry
it had then (DONE-LEAN-AC03).
The red/green guard: with a configured `test`, a red
run counts only when it used that command.

## specone.next/1 rule order (public contract)

```json
{"schema": "specone.next/1", "ok": true, "spec_id": "LOGIN", "action": "build",
 "reason": "continue from implementing", "command": "/specone:spec LOGIN",
 "cli_command": "specone context LOGIN", "step": "implement",
 "update": null, "skills_outdated": null}
```

`step` is the build step
`/specone:spec <ID>` starts with, for a spec in `approved` to `verifying`, else null:

| State | step |
|---|---|
| `approved` | `plan` (full lane), `implement` (quick lane) |
| `planned`, `implementing` | `implement` (implement resumes at the first unchecked task, and only makes its move when the green run already passed) |
| `reviewing` | `review` |
| `verifying` | quick lane with no review at HEAD: `review` (the review); a passing `verify` run since entering `verifying` and a review at HEAD (the done guard's own checks): `done`; else `verify` |

"Review at HEAD" is the `last_review` in `review.sarif` at the current HEAD
commit with both end-review lenses recorded at it (outside git, both lenses
recorded).

`cli_command` is the plain CLI form of the same step, for
a terminal or an AI tool without the `/specone:*` commands; it equals
`command` when that is already a CLI command, and is null when there is
nothing to do.

`update` (UPDATE-NOTICE) is null, or `{current, latest, text}` when a newer
specone release is out: `specone next` asks GitHub at most once a day, or 4 hours after a failure (2-second
timeout, no project or user data; off with
`SPECONE_NO_UPDATE_CHECK=1`, in CI, or `[updates] check = false`). A failed
check is silent and tried again after 4 hours. When checks failed on 3 or more
days with no success in between, `update` has `check_failed` (`certificate`,
`network`, `github-limit` or `other`), its `latest` is the running version and
its `text` says so, on one day a week. The text
output shows `text` as one line directly above the next step; no other field
changes.

`skills_outdated` (SKILLS-STALE) is null, or `{count, folders, text}` when
skill copies in the recorded tools' folders are ones `specone init` would
update, add or remove (an earlier release's copy, a retired skill, or a skill
missing from a folder that holds other specone copies). Edited copies, links
that follow the CLI and the `claude` copies when the plugin is enabled never
count. The text output shows `text` directly above the next step, below the
`update` line; no other field changes.

`owner_command` (OWNER-COMMANDS-AC03) is the command for an owner step
in Claude Code:

| Step | `owner_command` |
|---|---|
| `approve`, `developer review` | `/specone:approve`, with the ID (`/specone:approve <ID>`) unless the spec is the only one waiting |
| `fix blockers` | `/specone:waive <ID> <finding> <type> <reason>` for the first open blocker; `<type>` and `<reason>` are placeholders the owner replaces (WAIVE-ONE-AC01) |
| any other step, `re-approve` (a stale approval) included | null |

When the project has copied Claude Code skills (`.claude/skills/specone-*`)
instead of the plugin, those copies have no owner skills, so `owner_command`
is `! ` followed by the step's `cli_command` (NEXT-SUGGEST-AC04): for example
`! .specone/bin/specone approve <ID>` with the launcher, `! specone approve
<ID>` without it, and the waive `cli_command` for a blocker. The owner runs it
from the Claude Code prompt. Copies for other tools (`.agents/skills`) leave
the slash command, since only Claude Code reads it. The `reason` names no CLI
approve command.

`specone owner approve|waive` (OWNER-COMMANDS-AC01; human-only, the
guard refuses it from an agent) runs an owner step with the owner's words on
stdin, the way the `/specone:approve` and `/specone:waive`
skills pass them: `approve [<ID>...] [--pr <N>] [--baseline]` is `specone approve`;
`waive <ID> <finding>... <type> <reason...>` is `specone findings waive <ID> <finding>...
--type <type> --reason <reason>` (WAIVE-ONE-AC01: the findings are the words
before the first word that is exactly a type; no type word, no finding or no
reason exits 2 with the usage
`/specone:waive <ID> <finding>... <false-positive|accepted-risk|wont-fix> <reason>`),
the reason being the rest of the words as typed (line
breaks joined by one space); when the first word is not a spec ID but an
advisory ID, `waive <advisory ID> <reason...>` is `specone audit waive <ID>
--reason <reason>` (WAIVER-HUMAN-AC03; a first word that is neither, or no
reason, exits 2 with both usages); the removed accept action exits 2 and
names `/specone:waive <ID> <finding>... accepted-risk <reason>` (WAIVE-ONE-AC03).
Words are split on whitespace only, never by a shell. Any other
option, a missing word, an empty reason or a `<...>` placeholder exits 2 and
writes nothing; the error shows the slash command's usage. The output is the
command's own (`--json`: its payload, unchanged); on success the text is
followed by the next step as `specone next` gives it. With `--exit-zero` (FLOW-TRIM-AC01; for the
owner skills, scripts read `exit_code`) a refusal (any non-zero result) exits
0: the text is the same error text, then `refused (exit <N>)`, then the next
step as `specone next` gives it; with `--json` the payload is the same plus
`exit_code` N and `ok` false. The flag is applied after any hand-over to the
launcher and never passed to it.

When the project has the launcher `.specone/bin/specone`, commands in `reason`,
`command` and `cli_command` name it instead of bare `specone` (bare `specone` is
not on PATH in a project). Run from a subfolder of the project root, the
launcher is named relative to that folder (`../../.specone/bin/specone` from
`apps/web`), so the command runs as typed there.

Without `.specone/config.toml`, `specone next [id]` returns
`{"spec_id": null, "action": "init", "command": "/specone:spec <idea>",
"cli_command": "specone init"}` with exit 0 (`/specone:spec` sets up on first use).
Any other command without a config exits 2 with an error that says to start
with the spec skill (`/specone:spec <idea>` in its `skill_ref` form), or
`specone init` in a terminal (COMMAND-CONSISTENCY-AC03).
For configured projects, plugin commands below are the fallback when the
portable skill is not placed. A placed `.claude/skills/specone-<name>` uses
`/specone-<name>`; a placed `.agents/skills/specone-<name>` uses
`the skill specone-<name>`. This applies to spec and status recommendations,
including the project's no-spec `specone next` result.
For one spec (`specone next <id>`), the first matching rule wins:

| # | Condition | action | command |
|---|---|---|---|
| 0 | a generated spec (`generated: specone adopt`) | `prove` (its host tool owns the flow) | `/speckit.specone.verify` (Spec Kit) or `/specone:status` (Superpowers); `cli_command`: `specone adopt <source> && specone validate --require-tests <ID>` |
| 1 | state `blocked` | `answer blocked question` (reason = the question) | `/specone:spec <ID>` |
| 2 | open blocker findings and an active state or `done` | `fix blockers` (reason lists IDs) | `/specone:spec <ID>` (`cli_command`: `specone findings waive <ID> <F> --type <type> --reason <text>`, no `--by`, HUMAN-COMMANDS-AC01; `owner_command`: `/specone:waive <ID> <F> <type> <reason>`) |
| 2a | approval stale (ACs changed after approval; not `draft`, `spec_review`, `cancelled`) | `re-approve` (reason names the ACs) | `/specone:spec <ID>` (`cli_command`: `specone state set <ID> spec_review`; the text prints `run:`, COMMAND-CONSISTENCY-AC03); when the spec is `done`: `specone state set <ID> draft`, a human-only step (`you run:`) |
| 3 | `spec_review` and `review-request.md` exists | `developer review` (reason: the spec waits for a developer to review and approve it) | `specone approve <ID>` (`specone approve` without the ID when it is the only spec waiting; it records the git `user.name` as the approver, `--by "<name>"` for another name; `owner_command`: `/specone:approve [<ID>]`) |
| 4 | `spec_review` | `approve` | `/specone:spec <ID>` (`cli_command`: `specone approve <ID>`, or `specone approve` when this is the only spec waiting; `owner_command`: `/specone:approve [<ID>]`) |
| 5 | `draft` | `review spec` | `/specone:spec <ID>` |
| 6 | `planned`, `implementing`, `reviewing`, `verifying` | `build` | `/specone:spec <ID>` |
| 7 | `approved` | `start build` | `/specone:spec <ID>` |
| 8 | `done` | `done` | null |
| 9 | `cancelled` | `cancelled` (reason: start a new spec) | `/specone:spec <idea>` (`cli_command`: `specone new <NEW-ID> --title "<title>"`, literal placeholders; a refused `specone state set` prints `next:` with it, HUMAN-COMMANDS-AC03) |

For the project (`specone next`), generated specs are skipped (rule 0 is
only for `specone next <id>`), legacy specs (no `state.json`, not generated)
are skipped the same way except that their `fix blockers` (2) still shows (a spec without `state.json` that still holds `metrics.json`, `review.sarif`, `pr.md` or a `changes/` folder lost its state and is treated as a draft, not legacy: `review spec` with reason `state.json missing`), and the most urgent group wins: init, then upgrade (a spec's `state.json` or `metrics.json` still uses a name from before 0.6: `{"spec_id": null, "action": "init", "command": <the init skill>, "cli_command": "specone init"}`; the reason names the init skill, or `specone init` in a terminal), blocked
questions (1), open review blockers (2), waiting approvals (2a, 3, 4), specs in
progress (6, then drafts 5), approved specs not started (7); then, when the
project has `.specify/` or `docs/superpowers/plans/`: `{"spec_id": null,
"action": "adopt", "command": "specone adopt"}` when it has no specs at all or
`specone adopt --check` would change something (or refuses), else, when it has
adopted specs, `{"spec_id": null, "action": "prove", "command":
"/speckit.specone.verify"}` (`/specone:status` when the first adopted
spec is from Superpowers) with `cli_command` `specone validate
--require-tests`; otherwise
`{"spec_id": null, "action": "spec", "reason": "nothing to do", "command":
"/specone:spec <idea>"}` (the reason is "no specs yet; write the first one"
when there are none). When no spec is in progress and an app's `stack.md` is not
confirmed, the step is that one step instead (NEXT-ONE-STEP): `{"spec_id": null,
"action": "init", "reason": "review stack.md of <apps>, then confirm it",
"command": <the init skill>, "cli_command": "specone stack detect [--app <app>]
--write --confirmed"}` (`--app` when one app is unconfirmed). After that, when
the project has `[[apps]]` and a folder `specone init` would find as an app is
covered by no `[[apps]]` path and no top-level `ignore_apps` entry
(STACK-DRIFT-AC04): `{"spec_id": null, "action": "init", "reason": "new app
folders without an [[apps]] entry: <folders>; add them, then confirm each
stack.md", "command": <the init skill>, "cli_command": "specone stack detect
--write"}` (folders in path order). Otherwise the step is `spec`. Within a group
the first spec in folder order wins.

## Warning codes

Warnings never change the exit code. Each has `code`, `message` and a `file`
or `files` entry when one file is to blame.

- `specone init` (in `warnings`): `knowledge_mode_invalid` (the config's
  `[knowledge] mode` is not `common` or `apps`; `common` is used),
  `claude_settings_invalid` (`.claude/settings.json` is not a JSON object with
  a permissions list; left as is), `test_command_not_found` (an app's test
  program, after any leading `NAME=value` words, is not on `PATH`),
  `launcher_absolute` (the launcher points outside the project),
  `launcher_kept` (`.specone/bin/specone` differs from the launcher init
  writes and is not one an older specone wrote for the same MODE and TARGET,
  or cannot be read: it is left as is, and owner steps run without it until
  it matches; GUARD-SELF-AC07),
  `merge_driver_kept` (the local git config sets `merge.specone-state.driver`
  to another command; it is kept), `merge_driver_not_set` (outside git, or
  the git config could not be written: the `.gitattributes` line is still
  added, the driver is not set; STATE-MERGE-AC04),
  `codex_agent_not_added` (the target differs and is not an older shipped text
  for that role, the name is taken, or existing definitions cannot be checked
  safely),
  `guard_hook_not_added` (a Codex, Copilot CLI or Gemini CLI hooks file is
  not valid JSON, or its `hooks` or event value has the wrong type: the file
  is left as is and the message holds the hook the owner adds by hand, not
  the agent; OWNER-INPUT-AC06, GUARD-SELF-AC05),
  `init_path_outside` (a planned file or folder is a link out of the project,
  or its real folder is outside it: it is skipped and named; init exits 2
  and writes nothing when `.specone` or its `bin`, `knowledge`, `state` or
  `reports` folder is a link or not a folder; SECRET-MASK-AC04),
  `init_path_link` (a planned file other than `AGENTS.md` and `CLAUDE.md`,
  the launcher included, is itself a link to a file inside the project or
  to nothing: it is skipped and named, and the link and its target stay
  unchanged; MINOR-CLEANUP-AC06),
  `config_not_updated` (`.specone/config.toml` is written in a form init
  cannot change without breaking it or changing another key, such as a
  `tools` list over several lines: the file stays as it is and the message
  holds the lines to set by hand; CLI-INIT-AC03),
  `guard_hook_local` (the launcher is in `absolute` or `plugin` mode and a
  host guard hook was written or kept: the hook works only where
  `specone init` ran, and is off in other clones until init runs there;
  files: the hook files; HOST-FILE-TOOLS-AC05),
  `speckit_found` (a `.specify/` folder exists; run
  `specone adopt`), `tools_ignored` (git ignores a placed skill path),
  `skills_duplicated` (a tool also reads `.claude/skills/`),
  `plugin_provides_skills` (`.claude/settings.json` enables `specone@specone`,
  so no Claude skill copies are written and `claude` is not recorded; the
  settings work still runs),
  `claude_md_skipped` (the target `CLAUDE.md` or `.claude/CLAUDE.md` is a
  symlink, not a regular file, unreadable, not UTF-8, over the bounded read
  limit, outside the project root, or has unpaired, repeated or out-of-order
  rule marker lines, or, when init writes it and checks it again, it
  appeared during the run, is read-only or cannot be written; `files` names
  it and it is left as is and listed as skipped),
  `skills_conflict` (a placed skill folder differs from specone's, or a swap
  left a staging folder), `lock_missing` (a Go app has `require` lines and
  no `go.sum`; versions then come from `go.mod`), `requirements_include_unread`
  and `requirement_unnamed` (stack detection, below) and `record_unreadable` (a
  spec's `state.json` or `metrics.json` is a symlink, not a regular file or
  over 1,000,000 bytes, so the update from names before 0.6 skipped it),
  `audit_workflow_exists` (with `--audit-schedule`,
  `.github/workflows/specone-audit.yml` exists without specone's first line;
  left as is) and `audit_workflow_outdated` (that file was written by
  another specone version; left as is: delete it and run
  `specone init --audit-schedule` again), `pr_check_workflow_exists` and
  `pr_check_workflow_outdated` (the same for `--pr-check` and
  `.github/workflows/specone-check.yml`, FLOW-SHIP-AC03; outdated only for an
  older version), `secret_allow_denied` (an allowed example env file or a
  file a `[secrets] files` `!` entry allows exists, and a deny rule in
  `.claude/settings.json` still refuses it; `files` names it, the message
  names the rule, which is kept, SECRET-LIST-AC08) and
  `secrets_config_invalid` (a bad `[secrets]` value or `files` entry; every
  `!` entry is off until it is fixed, SECRET-LIST-AC05; also in
  `specone findings scope` and `specone audit` `warnings`).
- `specone validate` (in `issues`): `secrets_config_invalid` (error, the
  same message) and `secrets_entry_ignored` (warning: an adding entry
  matches specone's own files, `.specone/` or `spec.md`, `design.md`,
  `state.json` or `review.sarif` under `specs_dir`, and never applies to
  them), SECRET-LIST-AC05.
- `specone context` (in `warnings`): `app_unknown` (the spec's `app` is not in
  `[[apps]]`, so its commands are not loaded; its knowledge files still are), `file_over_budget` (a knowledge file is over
  `file_token_budget`), `module_paths_invalid` (a module file has no valid
  `paths` list), `knowledge_mode_invalid` (as for init).
- `specone audit` (in `warnings`, after the stack detection warnings):
  `lock_tree_unreadable` (a supported lockfile's tree cannot be read),
  `lock_unsupported` (a lockfile the audit does not read: `bun.lockb` or
  `pylock.<name>.toml`), `lock_direct_only` (an npm or Python app checked
  direct-only) and `go_graph_unavailable` (a Go app's module graph cannot
  be listed); see the audit section above.
- Stack detection (`stack detect`, `init`, `audit`; AUDIT-INPUTS-AC02,
  AC03): `requirements_include_unread` (a `-r`/`--requirement` include that
  is missing, outside the project root, a secret name, a URL or unreadable;
  never opened or fetched; the message names the including file and line
  and the include, a URL shown as `<URL>`) and `requirement_unnamed` (a URL
  or VCS requirement line with no package name). Included files are read
  from the including file's folder, once each; their pins keep their own
  file and line and the group of the top-level file.
- Module scan (`init`, `context`): `no_modules` (an app has no modules by its
  layout) and `modules_capped` (only the first modules by path are kept).

## Shared worktree activity

In Git, a successful move to planned or implementing and each executed
`testrun` record local activity. A test run or takeover of a spec that is
done or cancelled in the current folder records none. Use `--by` to identify the tool on a test
run or takeover. The default is `unknown`. The optional `claim` on move,
testrun, next, takeover and each status row contains `folder`, `branch`,
`tool`, UTC time `at`, `stalled` and `history`. Each history entry includes
the previous folder, branch, tool, last activity and `handed_over_at`.
After the owner finishes or cancels the build, the active claim disappears.

When another folder or branch owns the build, `warnings` contains
`{code: "build_elsewhere", message}`. The command keeps its normal exit
status. Wait or use `specone handoff ID --takeover` with an optional note.
Missing Git metadata or unavailable storage leaves normal commands usable.
