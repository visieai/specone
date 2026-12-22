# Full project review after v0.9.0 (2026-12-06)

**Triage 2026-12-12 (v0.21.0 plan in `docs/PROGRESS.md`):** Groups B to D: the open fixes go into v0.21.0 (SKILL-WORDING, CI-HYGIENE); D3 was dropped (`specone verify` is listed as a Phase 2 plan, not as shipped); B6, B7 and D9 are features, frozen; C1, C2 (eval tiers) and C3, C6 (repo settings) wait for the owner.

**Closed 2026-12-20 (proposals audit; owner decided the open items). Shipped: A1-A15 (D0051, v0.10.0 to v0.14.0, HARDENING), B1 (FULL-DIFF), B2-B5, B9, B11 (SKILL-WORDING, IMPLEMENTER-WORDING, v0.21.0), C4 (RELEASE-GUARD and the tag and `dist` rulesets), C5, C9, C10 (CI-HYGIENE), C7, C8, D1, D2, D4, D6, D10-D12. Superseded: B10 (SKILL-TRIM, DESC-TRIM). Rejected: C1, C2 (eval tiers), C6 (CI on non-main PRs), D3 (DOCS-SYNC). Next small batch: C3 (the review smoke job checks its output) and D5 (a repo-wide link check). Frozen ideas (PROGRESS): B6 `specone pr`, B7 `scope check`, B8 finding IDs on resume, D9 risk-based reviews.**

**Earlier status (closed, see the line above): group A accepted 2026-12-06 (D0051); groups B to D wait for the owner (D0034).** Source: four
read-only reviews of `feat/lean-flow` (CLI core; skills and agents; product
and docs; CI, release, evals and the review Action), plus what the
SKILL-TICKET and VERIFY-CHECK builds showed. The owner asked for a full
review against the goal: agentic spec-driven development. Every item names
its evidence. **Type** says whether an item is a bug against an existing,
approved AC (fixable with `/specone:fix`, a failing test first) or needs an
owner decision (it changes an approved AC or a decision).

Recommended order: A (proof integrity) first, because the proof is
specone's reason to exist; then B, C, D. Already fixed during the review:
the review Action README pins (`002857a`).

## A. Proof integrity: a spec can reach `done` without real proof

| # | Problem | Evidence | Type | Suggested fix |
|---|---|---|---|---|
| A1 | An empty review closes open blockers: `findings add --lens <l>` with `[]` marks every open finding of that lens `fixed`, with no record of who closed it | `findings.py:545-552` (reproduced with a direct `merge()` call) | decision (CLI-FINDINGS-AC01 made "not reported again = fixed" the rule) | Mark a finding fixed only when its file changed since `first_seen`, or when the review names it; record which review closed it |
| A2 | Verify and review ignore uncommitted changes: `dirty` is recorded but never read | `workflow.py:1477` (written), `:615-620`, `:725-733` (not read) | bug (CLI-WORKFLOW-AC03 means "at HEAD") | Count only clean runs; done refuses while feature files are uncommitted |
| A3 | A spec can name its own `spec.md` (or `**/*.md`) as a test, so every AC counts as tested | `trace.py:440-455` (reproduced in a temp project) | bug (CLI-TRACE intent) | Never treat files under `specs_dir` or non-code files as tests; `validate` errors on such globs |
| A4 | Approval does not cover front matter `test`, `tests`, `code`: `test: "true"` after approval passes green | `approve.py:93-116`, `workflow.py:435-455`, `:800-802`; happened in SKILL-TICKET (`test: make test` added after approval) | decision (CLI-APPROVE-AC01 hashes ACs only) | Include `test` and `tests` in the approval hash, or snapshot the test commands at approval |
| A5 | Edits to `.specone/config.toml` (test, check, lint commands) are hidden from review and keep old verify and review results current | `tools.py:200`, `findings.py:1359`, `workflow.py:561`; happened in VERIFY-CHECK (`check` values changed after a review) | decision (CLI-WORKFLOW-AC08 lists `.specone/**` as non-feature) | Treat `config.toml` as a feature file |
| A6 | With no configured test command, any command passes verify (`--cmd true`) | `workflow.py:604-608` | bug | Refuse done without a configured test or `check`, or require the red/green command |
| A7 | Fix-mode `--force` skips every forceable guard, not only red/green (also `task_review_missing` and open task majors) | `state.py:674`; `implement/SKILL.md:273-274`, `verify/SKILL.md:192-195` | decision | A `--no-behavior-change` flag that waives only `red_green_missing` and is logged |
| A8 | Human-only actions have no human check: `approve --by`, `findings waive --by`, `findings accept`, `--force` accept any caller | `approve.py:476-491`, `findings.py:1009-1033`; the hook guards secret files only | decision | Hook denies these from agent Bash calls (or needs a TTY or token); `validate` warns on waived blockers like `forced_move` |
| A9 | The quick-lane file limit trusts the agent's estimate; lane changes leave no history | `workflow.py:1128-1140` | bug | Count branch files in `lane quick`; record lane changes |
| A10 | `testrun` counts a command that failed to start (`cd: no such file`, exit 1) as a matched red run | VERIFY-CHECK run at 11:44:57Z (`state.json`) | bug (CLI-WORKFLOW-AC05 excludes runs that cannot start) | Treat shell start errors like collection errors |
| A11 | The task-review guard counts tasks from an older spec's original build (before the state machine), which have no task commits and can never be reviewed, so every fix to an older spec is refused | CLI-TRACE fix 2026-12-06 (`task_review_missing` for 1.3-5.0; forced once by owner decision) | bug (CLI-FINDINGS-AC05 means this build's tasks) | Count only tasks finished since the spec last entered `implementing` |
| A12 | CLI-TRACE-AC01 says files 'under the specs folder' never count as tests; with `specs_dir = "."` that literally excludes every file. The code excludes each spec's own folder, plus specs_dir when it is not the root | CLI-TRACE review F5 (accepted by the owner) | decision (AC01 wording) | Reword AC01: 'files in a spec's own folder, or under `specs_dir` when it is not the project root' |
| A13 | Dirty detection uses `git status`, which hides ignored files, including local `.git/info/exclude` patterns; an ignored test-loader file (for example a root `conftest.py`) can change a verify run unseen. Counting all ignored files would flag `.env`, build output and venvs | CLI-WORKFLOW review F10 part (b) (owner: proposal) | decision | Count ignored files only when a test runner loads them (for example `conftest.py`, `__init__.py` under test folders); never secret files or tool output |
| A14 | The done step edits `spec.md` (status, History) before the done move; when any commit lands after the review, `review_at_head` falls back to `spec_sha256`, which includes those non-AC lines, so done is refused | CLI-WORKFLOW done 2026-12-06 (`done_review_missing`; fixed by undoing a state-only commit) | bug (CLI-WORKFLOW-AC03: only feature-file changes should matter) | Compare only the AC sections (or the approval hash) in `review_at_head`, not the whole `spec.md` |
| A15 | `lane quick` counts branch files only when the spec's branch is checked out; on another branch only the self-reported estimate counts | CLI-WORKFLOW review (security, optional hardening) | decision (AC02 wording) | Count the spec's own branch by ref (merge base of `refs/heads/<spec branch>` with main) whenever it exists |

## B. Skills and agents

| # | Problem | Evidence | Type | Suggested fix |
|---|---|---|---|---|
| B1 | Verify's spec sync has the agent build a raw `git diff`, which can include secret files; review forbids this | `verify/SKILL.md:118-126` vs `review/SKILL.md:84-86` | bug (SKILL-VERIFY, secret rule) | `specone findings scope <ID> --full` writes the whole-branch diff without secrets |
| B2 | The implementer has no quick-lane exception to the scope lock (no `design.md` there) | `agents/implementer.md:20,44` vs `implement/SKILL.md:253` | bug | Add "quick lane: no design.md; any non-test file" |
| B3 | Two routes for a file outside the plan: implementer `blocked` (ask the user) vs skill `replan` (no question) | `implementer.md:44-46`, `implement/SKILL.md:186-198`, `spec/SKILL.md:159` | bug | A `replan` status in the implementer envelope |
| B4 | `maxTurns: 60` equals the default `max_tool_calls = 60`, so agents hit the turn cap before writing a handoff | all `agents/*.md`; `init.py:120` | bug | `maxTurns` well above the budget, or budget = `maxTurns - 10` |
| B5 | The portable `specone-fix` names `references/test-writer.md`, which the generator never copies | `fix/SKILL.md:174`, `tools.py:362-366` | bug | Use the `${CLAUDE_PLUGIN_ROOT}/agents/` form; `make skills` fails on a missing reference |
| B6 | The done step does deterministic work (note names, type, range, PR tables) by hand | `done/SKILL.md:96-127,162-182` | decision (D0050 item 6, `specone pr`) | Build D0050 item 6 |
| B7 | Test-file and scope-lock checks are done by hand with copied globs | `implement/SKILL.md:147-157`; CLI has `is_test_file` (`trace.py:345`) | decision | `specone scope check <ID> --role test|code` |
| B8 | Resuming with open blockers gives implement no finding IDs | `context.py:705-713` | bug (Inference) | `next` returns `step: implement`, `mode: fix` and the IDs |
| B9 | Small contradictions: free text on the command line (`--note "start"`), verify "Both are null" unclear, done step 0 checks blockers but not majors | `implement/SKILL.md:115`, `verify/SKILL.md` step 1, `done/SKILL.md` step 0 | bug | Fix the wording |
| B10 | The same ~500-token block is in all 11 skills; one full run loads about 21k tokens of skill text | all `skills/*/SKILL.md` | decision | One shared reference file |
| B11 | Portable frontmatter keeps `argument-hint` and `user-invocable`, which claude.ai and the Skills API reject | `templates/skills/specone-spec/SKILL.md:4` | bug | Strip them in `render_portable`, or document the limit |

## C. CI, release and evals

| # | Problem | Evidence | Type | Suggested fix |
|---|---|---|---|---|
| C1 | No paid eval result has ever counted (D0043 waiver); the skills, which are the product, have no end-to-end check | `PROGRESS.md` (H.2, "Paid evals" open) | decision | A named release smoke set (about 5 scenarios, 1 run) before each release, recorded in the release notes |
| C2 | The eval suite is about 700 runs (141 of 149 scenarios at `runs = 5`), too large to run | `evals/**/*.toml`, `evals/README.md` | decision | Tiers: release smoke set; full suite on demand |
| C3 | The review Action never runs for real: `SPECONE_REVIEW_SMOKE` is unset, and the smoke job uses `analyze` with `fail-on: never` and checks no outputs | `ci.yml:60-76`; `gh variable list` empty | decision (repo setting is the owner's) | Turn smoke on and assert outputs; specone reviews its own PRs |
| C4 | A release can run from any `v*` tag on any commit; no tag ruleset; `dist` unprotected; `make mass` skipped | `release.yml:6-45`; no rulesets | decision | Check the tag commit is on `origin/main`, run `make mass`, add a `v*` tag ruleset |
| C5 | No test ties the review package version to the CLI version or the README pins (this let `review/README.md` stay at v0.8.0) | `test_plugin_files.py:232-234`, `review/tests/test_action_io.py:398` | bug | One test: all versions equal and every `@vX.Y.Z` pin matches |
| C6 | CI runs only on PRs to `main`; merges into feature branches are not checked | `ci.yml:3-7` | decision | `pull_request` with no branch filter, plus `workflow_dispatch` |
| C7 | Linux only; macOS never tested (Windows waived, D0041) | `ci.yml:16,43` | decision | A cheap `macos-latest` job running `make test` |
| C8 | 11 model-free eval scenarios and `make tool-check` never run in CI | `Makefile:57-61` | bug | Run them in the `mass` job |
| C9 | Eval code (`evals/agent/runner.py`, 1,701 lines) is not linted or type-checked | `Makefile:21-35` | decision | Add `evals/` to ruff and mypy |
| C10 | The review README and examples still point at a mutable tag and a `RELEASE_SHA` TODO | `review/examples/*.yml:52-57` | bug | The release step writes the SHA into the docs |

## D. Product and docs

| # | Problem | Evidence | Type | Suggested fix |
|---|---|---|---|---|
| D1 | Two vocabularies for the four stages; README still shows 9 steps | D0050 vs `simpler-specone.md` item 6; `README.md:20`, `guide.md:99-107` | decision | Close simpler-specone item 6 as covered by D0050; use D0050's names |
| D2 | Six proposals wait; some items already shipped (`ticket:` in v0.9.0; smaller skills in v0.8.0) | `docs/proposals/` status lines | decision | One checkpoint pass: close shipped items, merge overlaps, decide the rest |
| D3 | Docs promise a `specone verify` command that does not exist and now clashes with `check` | `USE_CASES.md:11-14,87`, `PROJECT_BRIEF.md:25,302`, `ROADMAP.md:80` | decision | Keep or drop CLI-VERIFY after VERIFY-CHECK; align the docs |
| D4 | ROADMAP no longer describes the plan (MCP and a badge "planned for v0.2"; one very long history line) | `ROADMAP.md:21,104-106` | decision | Rewrite as the v0.x plan (D0050, frontend-ready) |
| D5 | Broken links after the pilot-name scrub | `ROADMAP.md:30,66` (`0018-early-pilot-pilot backend.md`) | bug | Fix the links; add a link check |
| D6 | No first-10-minutes path: no sample spec, approval prompt, red/green excerpt or time and cost | `README.md` quick start | decision | A README section with a sample run and honest cost ranges by lane |
| D7 | Positioning: "full framework" vs "proof layer" in different places | `plugin.json`, `README.md:143-145`, `USE_CASES.md` | decision | One line used everywhere: full idea-to-done flow with proof; also a proof layer on Spec Kit or Superpowers |
| D8 | Two docs disagree on the self-build proof: the README asks for a real project; SKILL-TICKET was built in specone's own repo | `README.md:184-186`, `PROGRESS.md` | decision | One status list, linked from the README |
| D9 | Speed and cost are the main adoption risk (332k tokens for 2 ACs; 583k for 3) | D0050; VERIFY-CHECK `metrics.json` | decision (D0050 item 4) | After A: risk-based reviews behind the A/B gate |
| D10 | Small mismatches: `specone approve` listed as a user command; guide says verify runs tests, lint and type check (not `check`); `[models]` effect unclear | `README.md` terminal table, `guide.md:105` | bug | Align the docs |
| D11 | The README lists many AI tools, but only Claude Code's agent flow is tested end to end | `README.md` tool list vs `docs/PROJECT_BRIEF.md` (Claude Code first) | decision | Label the other tools "compatible, unverified" until each has end-to-end evidence |
| D12 | "Proof" is stronger in wording than in fact: trace shows a test mentions an AC ID, red/green shows a command failed then passed; neither shows the test checks the AC (only review judges that) | `trace.py` (mention scan), CLI-WORKFLOW-AC05 | decision | Say the limit plainly in the README, or add a stronger check (for example, the red run must fail in the AC's own test) |

## Decision needed

1. Group A: accepted (D0051). A2, A3, A6, A9, A10 are being fixed through
   `/specone:fix`; A1, A4, A5, A7, A8 follow as their own specs; A11 to A13
   were found during that work and wait for the owner.
2. For B, C and D: approve, change or drop each item, or batch them for the
   next checkpoint.
