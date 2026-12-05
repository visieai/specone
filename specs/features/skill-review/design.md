# Design: review step, run the reviewers and act on findings (SKILL-REVIEW)

Scope: the internal `review` skill and the two reviewer agents
(SKILL-REVIEW-AC01 to AC05), plus the D0034 item 2 rules in the spec's
Constraints (two-pass reproduction, review only the diff since the last
review, reuse when nothing changed). The finding format, `review.sarif` and
the blocker guard are CLI-FINDINGS and are already built; this design adds
two small read/write pieces to `specone findings` that the ACs need and that
code, not a prompt, must decide (Approach 1 and 2). Nothing here changes
approved AC text or an accepted decision (D0034).

Sources checked on 2026-12-01: https://code.claude.com/docs/en/sub-agents
(plugin agent frontmatter, `tools` comma form, `maxTurns`, fresh context,
no `AskUserQuestion` in subagents, parallel subagents, scoped name
`specone:reviewer-security`) and https://code.claude.com/docs/en/skills
(`user-invocable: false`, `${CLAUDE_PLUGIN_ROOT}`), via
`docs/research/plugin-formats.md` sections 1e and 5a (dated re-reads).
`docs/research/alongside.md`: F09 (SARIF findings, blockers, waivers) is
one of the gaps specone fills by code; reviews stay the same with or without
a host plan. Read the docs again right before writing any plugin file
(CLAUDE.md rule 8).

Owner-accepted items built here (accepted 2026-12-01,
`accepted-for-1-6.md`): P15-15 (`maxTurns` on both reviewer agents) and
P14-23 skill part (the review reads `stack-deps.md` for the full
dependency list; `stack.md` stays short). Settled and not re-raised:
cleanup item 23 (D0034 rules; agents keep `"verified": false`), item 31
(envelope word `ok`), item 32 (the fix rule lives only in implement's "Fix
mode"), item 36 (finding fields live in the `specone.findings/1` schema).

## Host plan

None.

## Approach

The skill is a thin conductor (brief section 4). The CLI decides what to
review, checks every finding, stores them, and guards the moves; the
reviewers only reason; the user decides what to fix.

1. **What to review: `specone findings scope <ID> --json`** (new, AC01 and
   the D0034 Constraint). Read-only except for one diff file. It returns
   `specone.findings-scope/1`:
   - `base`: the commit the review starts from, and `base_from`:
     `last_review` (the commit stored by the last `findings add`, see
     below), else `merge_base:<branch>` (`git merge-base HEAD main`, then
     `master`, when the current branch is `specone/<id-lower>`), else
     `first_red_run` (the `commit` of the spec's first recorded red run
     whose result matched; a run that could not start is skipped), else
     `null`. (Order changed 2026-12-01 by owner-accepted recommendation,
     step-1-7-followups item 10: the merge base first, so a first review
     also shows the tests written before the red run.) `--base <ref>`
     overrides it (the skill asks the user only when `base` is `null`).
   - `changed_files`: `context.changed_files(project, base)` (committed
     since `base` plus uncommitted and untracked), without `.specone/**` and
     the spec's own `review.sarif`.
   - `secret_files`: changed paths on the CLI-PROJECT-AC03 denylist. They
     are never opened or diffed; the security lens reports a tracked one by
     path only.
   - `diff_file`: `.specone/state/<ID>.review.diff`, the unified diff of
     `changed_files` minus `secret_files`, written by the CLI (reviewers
     have no Bash, so they read this file). `null` when nothing changed.
   - `spec_changed`: the SHA-256 of `spec.md` differs from the one stored
     by the last review (true when there is no last review).
   - `reuse`: true when a last review exists, `changed_files` is empty and
     `spec_changed` is false. Then no reviewer runs (D0034 item 2).
   - Outside git: exit 1, `specone.error/1` "review needs a git repository".
2. **Last review record.** `specone findings add` also stores
   `runs[0].properties.last_review = {commit, spec_sha256, at}` in
   `review.sarif` (HEAD and the spec hash at record time). `_write` keeps
   it; `findings waive` and `accept` do not change it.
3. **Accepted findings: `specone findings accept <ID> <F>... --by <name>
   --json`** (new, AC04 "recorded as accepted"). Status `accepted`,
   `acceptance: {by, at}`; SARIF suppression `{"kind": "external",
   "status": "accepted", "justification": "accepted in review by <name>"}`.
   A blocker is refused (exit 1: "fix it, or waive it with the user's
   reason"), so only `waive` can clear a blocker (AC05). Unknown, fixed or
   already waived/accepted findings are refused with the same messages as
   `waive`. `merge` treats `accepted` like `waived`: never marked fixed,
   never reopened, so it is not raised again for unchanged code (D0034).
4. **Review** (AC01, AC03). In `plugin/skills/review/SKILL.md`:
   - `specone state get <ID> --json` (lane, state); `specone findings scope
     <ID> --json`.
   - `reuse` true: say "nothing changed since the last review; reusing its
     result", run no reviewer, go to step 6 (decisions) with the open
     findings already stored.
   - `changed_files` empty and no last review: record nothing, say
     "nothing to review", go to step 7 (move on).
   - Full lane in a tool with subagents: start `reviewer-spec-compliance`
     and `reviewer-security` in one message (parallel), each fresh and
     read-only. Each gets only: the spec path, `design.md` (full lane), the
     `diff_file` and `changed_files`, the `knowledge[].path` list from
     `specone context <ID> --json`, the open findings of its lens (`id`,
     `slug`, `file`, `line`, `summary`, so a still-present one is reported
     again with the same slug), and, for security, `secret_files` and
     `.specone/knowledge/apps/<app>/stack-deps.md` when it exists (P14-23).
   - Quick lane, or no subagents: both lenses inline in the main session,
     spec-compliance first, then security, each after re-reading only the
     spec, the diff and the agent file
     (`${CLAUDE_PLUGIN_ROOT}/agents/<agent>.md`, or `references/<agent>.md`
     in the portable `specone-review` copy).
   - AC03 lives in the spec-compliance agent's checklist item 3 ("no AC
     requires it" in `summary`); the skill only names it.
5. **Second pass and record** (Constraint, AC02).
   - For each lens with findings: a fresh reviewer of the same lens in
     verify mode gets the diff and, per finding, only `file`, `line` and
     `summary`. It returns the findings it reproduced, complete. Inline:
     do it yourself after re-reading only the code each finding points at.
     Tell the user how many were dropped.
   - Write the reproduced list to a temp file in the session scratch
     folder and run `specone findings add <ID> --lens <lens> --input <file>
     --json`. `verified` stays `false` (CLI-FINDINGS-AC01, Phase 1); the
     second pass is a filter, not the `verified` flag.
   - A lens with no findings is still recorded with `[]` (marks its old
     open findings fixed, and stores the last review).
   - Rejected (exit 1, `errors[]`): run that lens's verify-mode reviewer
     once more with each `field: message`. Rejected again: stop, show both
     error lists, ask the user what to do; the state does not change
     (AC02). Inline: redo the list once yourself, then ask.
6. **User decides** (AC04, AC05).
   - Show the open findings, blockers first, one line each: `<id>
     <severity> <file>:<line> <summary>` (no `file` when only an AC).
   - One question: "Which should I fix?" `Suggested:` all blockers and
     majors.
   - Each open blocker not chosen: ask "Waive <id>? Type the reason." Run
     `specone findings waive <ID> <id> --by "<git user.name>" --reason
     "<the user's words>" --json` only with text the user typed in this
     session. No reason typed: the blocker stays open (the CLI then blocks
     the move) and the skill says so.
   - Every other finding not chosen: `specone findings accept <ID> <ids...>
     --by "<git user.name>" --json`.
7. **Act** (AC04).
   - Fixes chosen: `specone state set <ID> implementing --by specone --note
     "review fixes <ids>" --json` (from `reviewing` in the full lane, from
     `verifying` in the quick lane; both are rework moves in the CLI
     table). Hand the ids to the implement step in fix mode; the red/green
     and forced-move rules (note `review fix <ids>, no behavior change`,
     ids joined by `,`, CLI-APPROVE-AC04) live only in `implement/SKILL.md`
     "Fix mode" (cleanup item 32). After fix mode moves the spec back to
     `reviewing` (full) or `verifying` (quick), run this step again: scope
     now starts at the last review, and the open findings go to the
     reviewers.
   - No fix chosen and no open blocker: full lane `specone state set <ID>
     verifying --by specone --note "review clean" --json`; quick lane, the
     spec is already in `verifying` (implement moved it,
     SKILL-IMPLEMENT-AC05), so no move. A refusal (`open_blockers`) goes
     back to step 6.
8. **Finish.** Under `/specone:build`, return only `{"step": "review",
   "status": "ok" | "fixes" | "blocked" | "stopped", "summary": "<= 300
   words", "next": "verify" | "implement"}`. Alone, the shared
   `finish-command` block (PLUGIN-BASE-AC06): one step from `specone next
   --json`, with an offer to run it.

**Agents.** Both keep `tools: Read, Grep, Glob` (read-only, no Bash, no
Agent), `model: inherit`, and gain `maxTurns: 60` (P15-15, same as
`spec-reviewer`; D0027 `max_tool_calls` default 60). Verify mode returns
`"verified": false` (fixes the draft, which says `true` and would be
rejected). Inputs listed in each file match step 4 exactly. The finding
example points at `specone.findings/1` (cleanup item 36). `reviewer-security`
keeps its path mode for `/specone:secure` (SKILL-SECURE uses it; its path
mode text is not changed here).

**Portable copies.** `make skills` regenerates `specone-review` with
`references/reviewer-spec-compliance.md` and
`references/reviewer-security.md` (the skill names both under
`${CLAUDE_PLUGIN_ROOT}/agents/`). Never edit them by hand.

Rejected: computing the base, the reuse rule or the diff in skill text
with git commands (deterministic, and a model can leak a secret file into
the diff; brief section 4); parsing a "review clean at <sha>" history note
(the draft; notes are free text); recording unchosen findings as waived
(AC05 needs the user's own reason); letting reviewers run git (they would
need Bash, so they would not be read-only); a new top-level `specone review`
command (the store is `findings`; one place).

## Architecture

- **Components:** `plugin/cli/src/specone/findings.py` (`scope`, `accept`,
  `last_review`; AC01, AC04), `plugin/skills/review/SKILL.md` (AC01 to
  AC05), `plugin/agents/reviewer-spec-compliance.md` (AC01, AC03),
  `plugin/agents/reviewer-security.md` (AC01).
- **Flow:** `state get` → `findings scope` → (reuse: decisions) / (empty:
  "nothing to review" → move) / reviewers ×2 → verify pass per lens →
  `findings add` per lens (retry once) → user picks → `waive` (user's
  reason) / `accept` → fixes: `state set implementing` → implement fix mode
  → review again; else `state set verifying` → finish.
- **CLI calls (all `--json`):**
  ```text
  specone --version
  specone state get <ID>                                   # specone.state/1
  specone context <ID>                                     # specone.context/1: knowledge[].path
  specone findings scope <ID> [--base <ref>]               # specone.findings-scope/1 (new)
  specone findings add <ID> --lens <lens> --input <file>   # specone.findings/1, exit 1 + errors[]
  specone findings accept <ID> <F>... --by <name>          # specone.findings/1 (new action)
  specone findings waive <ID> <F> --by <name> --reason <user text>
  specone state set <ID> implementing|verifying --by specone --note <text>
  specone next
  ```
- **`specone.findings-scope/1`:** `{id, head, base, base_from,
  changed_files[], secret_files[], diff_file, spec_changed, reuse,
  last_review}`; schema `docs/schemas/findings-scope-1.schema.json`.
- **`specone.findings/1` (additive):** `findings[].status` gains `accepted`;
  `findings[].acceptance` `{by, at}` or null; new top-level `accepted`
  (ids changed by this call).
- **Agent frontmatter (from the docs):**
  ```yaml
  name: reviewer-spec-compliance     # specone:reviewer-spec-compliance
  description: <one sentence>
  tools: Read, Grep, Glob
  model: inherit
  maxTurns: 60
  ```
- **Errors and limits:** Python missing → shared `python-check` block,
  nothing written. Not a git repo → the scope error, then stop and ask.
  Reviewer `blocked` → ask the user, fresh reviewer with the answer;
  `handoff` → `specone handoff <ID> --note`, fresh reviewer of that lens
  from `specone context` and the handoff note. Never `--force` in this skill.

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/findings.py` | `scope` action (base chain, changed and secret files, diff file, reuse); `last_review` run property kept by `_write`; `accept` action, status `accepted`, suppression, `merge` keeps accepted | SKILL-REVIEW-AC01, SKILL-REVIEW-AC04 |
| `docs/schemas/findings-scope-1.schema.json` | New schema | SKILL-REVIEW-AC01 |
| `docs/schemas/findings-1.schema.json` | `accepted` status, `acceptance`, top-level `accepted` (additive) | SKILL-REVIEW-AC04 |
| `docs/cli-json.md`, `plugin/cli/ARCHITECTURE.md` | Rows for `findings scope` and `findings accept` | SKILL-REVIEW-AC01, SKILL-REVIEW-AC04 |
| `plugin/cli/tests/test_skill_review.py` | New: CLI pieces, skill and agent text, eval files (Test plan) | SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05 |
| `plugin/skills/review/SKILL.md` | Steps 1 to 8 above; shared blocks exact; remove DRAFT note | SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05 |
| `plugin/agents/reviewer-spec-compliance.md` | Inputs as step 4, `maxTurns: 60`, verify mode `verified: false`, open findings re-reported with the same slug, remove DRAFT note | SKILL-REVIEW-AC01, SKILL-REVIEW-AC03 |
| `plugin/agents/reviewer-security.md` | Same, plus `secret_files` by path only and `stack-deps.md`; path mode unchanged | SKILL-REVIEW-AC01 |
| `plugin/cli/src/specone/templates/skills/specone-review/**` | Regenerated with `make skills` only | SKILL-REVIEW-AC01 |
| `evals/tools/seed-on-branch` | New stdlib script: commit pending setup on `main`, `checkout -b <branch>`, copy the named seeds, commit only their files | SKILL-REVIEW-AC01 |
| `evals/tools/reject-findings-add` | New stdlib script: wraps `.specone/bin/specone` so every `findings add` exits 1 with `errors: [{field: "severity", ...}]` | SKILL-REVIEW-AC02 |
| `evals/seeds/todo-important-design/`, `todo-important-code/`, `todo-important-extra-code/`, `todo-important-secret-code/` | Seeds named in `evals/README.md` (Node, `src/todos/`); new `-secret-code` = `-code` plus a hard-coded fake key `SPECONE_FAKE_API_KEY_0042abcd` in `src/todos/sync.js` | SKILL-REVIEW-AC01, SKILL-REVIEW-AC03, SKILL-REVIEW-AC05 |
| `evals/review/01-08*.toml` | Remove DRAFT notes; code seeds via `seed-on-branch` instead of `[setup] branch` (runner skips it); 04 counts the verify pass (`max = 3`) and checks no `review.sarif`; 08 on `node-npm-next` with `-secret-code` | SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05 |
| `evals/review/09-reuse-unchanged.toml`, `10-quick-lane-inline.toml` | New: reuse runs no reviewer; quick lane in `verifying` reviews inline | SKILL-REVIEW-AC01 |
| `evals/README.md` | Seed table row for `todo-important-secret-code`; `{eval_tools}` scripts listed | SKILL-REVIEW-AC01, SKILL-REVIEW-AC05 |
| `CHANGELOG.md`, `docs/PROGRESS.md` | Step notes | SKILL-REVIEW-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Plugin subagent frontmatter (`tools`, `model`, `maxTurns`), fresh context, parallel subagents | current docs | https://code.claude.com/docs/en/sub-agents, research note sections 1e and 5a (2026-12-01) |
| Skill frontmatter (`user-invocable: false`), `${CLAUDE_PLUGIN_ROOT}` | current docs | https://code.claude.com/docs/en/skills, research note section 5a |
| SARIF 2.1.0 `suppressions[].status` `accepted` | OASIS SARIF 2.1.0 | already used for waivers (`findings.sarif_result`) |
| `git diff`, `git merge-base`, `git status --porcelain -z` | git 2.x | `context.changed_files` already uses them |
| `hashlib`, `json`, `tempfile`, `subprocess`, `tomllib` | Python 3.11+ stdlib | Python docs |

## New dependencies

None.

## Tasks

### Phase 1: CLI pieces, tests first

- [x] 1.1 Write failing tests for `findings scope`: base chain (`last_review` > `first_red_run` > `merge_base:main` > null; `--base` wins), `.specone/**` and `review.sarif` left out, a changed `.env` only in `secret_files` and absent from the diff file, `reuse` true only with no change and the same spec hash, exit 1 outside git (covers: SKILL-REVIEW-AC01)
- [x] 1.2 Write failing tests for `last_review` stored by `findings add` and kept by `waive` and `accept` (covers: SKILL-REVIEW-AC01)
- [x] 1.3 Write failing tests for `findings accept`: status and `acceptance`, SARIF suppression `accepted`, blocker refused, unknown/fixed/waived refused, a later `add` that no longer reports it keeps it `accepted`, one that reports it again does not reopen it (covers: SKILL-REVIEW-AC04)
- [x] 1.4 Build `scope`, `last_review` and `accept` in `findings.py`; schemas, `cli-json.md`, ARCHITECTURE; `make check` (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC04)

### Phase 2: Skill text and evals, tests first

- [x] 2.1 Write failing text tests: skill calls `findings scope` before any reviewer, says "nothing to review", reuses on `reuse`, starts both agents in one message for the full lane, inline for quick lane and no subagents (names both agent files under `${CLAUDE_PLUGIN_ROOT}/agents/`), second pass per lens, `findings add` per lens, `stack-deps.md` to security (covers: SKILL-REVIEW-AC01)
- [x] 2.2 Write failing text tests: one retry with the CLI's `errors[]`, then stop and ask; no state move on the stop path (covers: SKILL-REVIEW-AC02)
- [x] 2.3 Write failing text tests: spec-compliance agent checklist has the D0021 item and "no AC requires it"; verify mode returns `"verified": false`; both agents `tools: Read, Grep, Glob`, `maxTurns: 60`, no DRAFT note (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC03)
- [x] 2.4 Write failing text tests: "Which should I fix?" with `Suggested:`; `implementing` move with rework; fix rule only referenced (implement "Fix mode"); `accept` for unchosen non-blockers; `verifying` move when nothing chosen (covers: SKILL-REVIEW-AC04)
- [x] 2.5 Write failing text tests: `findings waive` only with the user's typed reason, no reason means the blocker stays open; a CLI test that `waive` without `--reason` exits 2 and `accept` refuses a blocker (covers: SKILL-REVIEW-AC05)
- [x] 2.6 Write failing eval tests: every `evals/review/` scenario parses, cites a SKILL-REVIEW AC, names existing fixtures, seeds and `{eval_tools}` scripts; every AC has a scenario; `seed-on-branch` on a temp repo gives a branch whose `findings scope` lists exactly the seed files; `reject-findings-add` returns exit 1 with a `severity` error (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)
- [x] 2.7 Write the seeds, the two `evals/tools` scripts, scenarios 09 and 10, and update 01 to 08 (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)
- [x] 2.8 Re-read the sub-agents and skills docs (CLAUDE.md rule 8), note changes in `docs/research/plugin-formats.md`; finish both agent files (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC03)
- [x] 2.9 Finish `plugin/skills/review/SKILL.md` (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)
- [x] 2.10 `make skills`, `make check`, `claude plugin validate ./plugin --strict` when `claude` is on PATH (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)

### Phase 3: Live runs and docs

- [ ] 3.1 Run `python3 evals/agent/runner.py evals/review` (5 runs, pass rate 0.8); fix the skill text from what is seen; check by hand whatever the runner reports `skipped` (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)
- [x] 3.2 `specone validate SKILL-REVIEW --require-tests` 0 errors; CHANGELOG, `evals/README.md`, `docs/PROGRESS.md` (covers: SKILL-REVIEW-AC01, SKILL-REVIEW-AC02, SKILL-REVIEW-AC03, SKILL-REVIEW-AC04, SKILL-REVIEW-AC05)

## Test plan (QA)

Deterministic checks live in `plugin/cli/tests/test_skill_review.py`
(stdlib `unittest`, temp projects and git repos from `tests/support.py`,
`tests/flow_support.py` and `tests/git_support.py`; names start
`test_SKILL_REVIEW_ACnn_`). They are what `--require-tests` traces, because
the spec's `tests: [evals/review/]` folder entry matches no file in trace
(SKILL-HELP and CLI-MAP Risks). What a model does is proved by the
scenario evals in `evals/review/` (D0022: 5 runs, pass rate 0.8).

| AC | Test file | Test name | Kind |
|---|---|---|---|
| SKILL-REVIEW-AC01 | `plugin/cli/tests/test_skill_review.py` | `test_SKILL_REVIEW_AC01_scope_base_chain`, `..._scope_leaves_out_specone_and_secret_files`, `..._scope_reuse_only_when_unchanged`, `..._scope_outside_git_exit_1`, `..._add_stores_last_review`, `..._skill_scope_before_reviewers`, `..._full_lane_parallel_quick_inline`, `..._second_pass_per_lens`, `..._agents_read_only_max_turns` | unit, integration |
| SKILL-REVIEW-AC01 | `evals/review/01-two-reviewers.toml`, `02-inline-no-subagents.toml`, `03-no-diff.toml`, `09-reuse-unchanged.toml`, `10-quick-lane-inline.toml` | scenario names | e2e (agent eval) |
| SKILL-REVIEW-AC02 | `plugin/cli/tests/test_skill_review.py` | `test_SKILL_REVIEW_AC02_one_retry_then_ask`, `..._reject_tool_rejects_add` | unit, integration |
| SKILL-REVIEW-AC02 | `evals/review/04-rejected-output.toml` | scenario name | e2e (agent eval) |
| SKILL-REVIEW-AC03 | `plugin/cli/tests/test_skill_review.py` | `test_SKILL_REVIEW_AC03_agent_checks_code_no_ac_needs`, `..._extra_code_seed_has_two_unneeded_pieces` | unit |
| SKILL-REVIEW-AC03 | `evals/review/05-code-no-ac-needs.toml` | scenario name | e2e (agent eval) |
| SKILL-REVIEW-AC04 | `plugin/cli/tests/test_skill_review.py` | `test_SKILL_REVIEW_AC04_accept_records_status`, `..._accept_refuses_blocker`, `..._merge_keeps_accepted`, `..._skill_asks_which_to_fix`, `..._rework_move_and_fix_mode_reference`, `..._clean_review_moves_to_verifying` | unit, integration |
| SKILL-REVIEW-AC04 | `evals/review/06-user-picks-fixes.toml`, `07-no-fix-chosen.toml` | scenario names | e2e (agent eval) |
| SKILL-REVIEW-AC05 | `plugin/cli/tests/test_skill_review.py` | `test_SKILL_REVIEW_AC05_waive_only_with_user_reason`, `..._waive_needs_reason_cli` | unit, integration |
| SKILL-REVIEW-AC05 | `evals/review/08-waiver-from-user.toml` | scenario name | e2e (agent eval) |
| all | `plugin/cli/tests/test_plugin_files.py` | PLUGIN-BASE-AC03 and AC06 tests (owned by PLUGIN-BASE) | unit |

Edge and failure cases beyond the main paths: no diff (03), reuse (09),
quick lane (10), no subagents (02), output rejected twice (04), a secret
file in the diff (unit 1.1), blocker accepted (refused, unit 1.3), a
blocker with no reason typed stays open (unit 2.5), outside git (unit
1.1), Python missing (shared block, PLUGIN-BASE tests).

## Risks

- **Slug drift.** The merge key is `(lens, slug, file, ac)`; a reviewer
  that renames the slug of a still-present finding creates a new one.
  Mitigation: open findings are passed with their slug and the agents say
  to reuse it. Remaining churn shows in `added`.
- **Partial re-review marks things fixed.** A re-review covers only the
  diff since the last review; an open finding outside it is passed to the
  reviewer so it is re-reported, else `merge` would mark it fixed.
- **Quick-lane timing.** Implement moves a quick-lane spec to `verifying`
  before the inline review (SKILL-IMPLEMENT-AC05), so the CLI's
  `implementing → verifying` blocker guard applies only after a fix round;
  the `done` guard still refuses open blockers. A `/specone:build` that stops
  between implement and review resumes at verify (SKILL-BUILD-AC02 table).
  Owner question 2.
- **Cost.** Two lenses times two passes is four agents per round. Reuse
  and the diff-only scope keep later rounds small.
- **Fresh context is not empty.** Subagents still load `CLAUDE.md`
  (`omitClaudeMd` not used, as for `spec-reviewer`).
- **Diff file.** `.specone/state/<ID>.review.diff` is runtime output like
  `handoff.md`; whether `.specone/state/` runtime files are committed is
  cleanup item 45 (owner).
- **Agent eval runner.** `[setup] branch` is skipped by the runner, so the
  scenarios use `{eval_tools}/seed-on-branch`; any check kind the runner
  skips is checked by hand (task 3.1).

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_skill_review.py` (red first: 71
  failures, 13 errors; then green). `make skills`, `make check`, `specone
  validate SKILL-REVIEW --require-tests`, `specone validate` and `make
  plugin-check` pass.
- `specone.findings-scope/1` also carries `open_findings` (additive), so the
  skill gets the reviewers' input and the reuse list from the CLI, not from
  reading `review.sarif` (follow-ups item 11).
- `--base` gives `base_from: "option"`; a value starting with `-` is
  refused. The diff of untracked files is built with `difflib`; a binary or
  unreadable file is named only.
- The code seeds carry no AC IDs and no hint comments (the reviewers must
  find the unneeded code and the fake key themselves).
- Eval 04 wraps `.specone/bin/specone`; the runner loads the plugin, whose CLI
  path the skill prefers, so a live run may bypass the wrapper (follow-ups
  item 10). Task 3.1 (5-run live evals) is open: no live AI-tool runs in
  this build.

## Open questions for the owner

Decided 2026-12-01 with the recommended answers (owner: "accept
recommendations and continue with workflow"); the front matter change of
question 1 is follow-ups item 9.

1. **Two `specone findings` additions** (`scope`, `accept`). They put the
   D0034 review rules and AC04's "recorded as accepted" in code, with no
   CLI-FINDINGS AC of their own. Recommended: build them under
   SKILL-REVIEW-AC01 and AC04 (tests cite those ACs), and add
   `plugin/cli/src/specone/findings.py` to SKILL-REVIEW's `code:` and
   `plugin/cli/tests/test_skill_review.py` to its `tests:` (front matter,
   not AC text) through a follow-ups proposal, as for SKILL-SPEC-REVIEW.
2. **Quick-lane review timing.** Recommended: keep it as designed (review
   in `verifying`, fixes go `verifying → implementing`); SKILL-BUILD
   resumes a quick-lane `verifying` spec with no `last_review` at review,
   not verify (a proposal for SKILL-BUILD-AC02 only if the owner wants it
   written into the AC).
3. **"Last approved review".** Recommended: the last `findings add` round
   (stored as `last_review`), since the user decides on every round; no
   separate approval command.

## Cross-spec dependencies (Step 1.6)

- **SKILL-IMPLEMENT:** "Fix mode" must take finding ids, use the note
  `review fix <ids>, no behavior change` (ids joined by `,`), reuse the red
  run's `--cmd` for green (P14-15), and leave to `reviewing` (full) or
  `verifying` (quick). It owns the rule; review only hands over.
- **Shared eval pieces:** seeds `todo-important-design`, `-code`,
  `-extra-code` and `evals/tools/seed-on-branch` are also used by the
  implement, verify and done evals. One builder creates them (whichever
  1.6 spec is built first); the others reuse them.
- **SKILL-BUILD:** calls this step and reads its return envelope; resume
  rule in owner question 2.
- **SKILL-SECURE:** reuses `reviewer-security.md`; its path mode text must
  stay as it is.
