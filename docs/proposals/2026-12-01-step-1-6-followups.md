# Proposal: Step 1.6 follow-ups

Status: decided 2026-12-01 at the Phase 1 checkpoint. The owner accepted
every recommendation ("accept recommendations and continue with
workflow"); each item ends with a bold **Outcome** line. Spec text changes
carry a History line "Changed by owner-accepted recommendation"; the code
items are built before Step 1.7.

## From SKILL-PLAN (2026-12-01)

Source: `specs/features/skill-plan/design.md` ("Open questions for the
owner", "Risks" and "Build notes").

1. **Coverage check for a revised plan in the CLI** (SKILL-PLAN-AC02,
   CLAUDE.md rule 7).
   - Why: no move re-enters `planned`, so for a revision the plan skill
     compares `design.tasks[].covers` with `trace[].id` itself. The rule is
     stricter than the plan guard (unit test
     `test_SKILL_PLAN_AC02_revision_rule_never_weaker_than_guard`), and
     `/specone:build` meets the guard again at `planned -> implementing`, but
     the check is prose, not CLI code.
   - Change: an additive `design.missing_acs` in `specone.context/1`, filled
     by the plan guard's own function (CLI-CONTEXT, new AC). The skill then
     reads that list instead of comparing.
   - Recommended: yes, as a new CLI-CONTEXT AC (additive schema field).
     The design question's recommendation ("a proposal") was accepted on
     2026-12-01; this is that proposal.
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CONTEXT-AC05: `design.missing_acs` and `design.files`); code to build.**

2. **Host plan discovery in the CLI** (SKILL-PLAN-AC02).
   - Why: the skill finds a host plan by a Glob name match (adopted source,
     then Spec Kit `specs/*/tasks.md`, then Superpowers
     `docs/superpowers/plans/*-<folder>.md`); a plan in a custom folder is
     missed.
   - Recommended: later, after ADOPT ships: `host_plans` candidates in
     `specone.context/1`. **Accepted 2026-12-01 as "later": recorded, nothing
     built.**
   - **Outcome: Phase 1 checkpoint 2026-12-01: stays later (Phase 2, after the host flows are piloted); nothing built.**

3. **Agent eval runner: `max = 0` without `min` never passes**
   (QA-MASS-AC04, `evals/agent/runner.py`).
   - Why: `_count_ok` uses a default minimum of 1, so a check with only
     `count_max = 0` (or `max = 0`) fails even when the count is 0. Found
     while building SKILL-PLAN. The plan scenarios now set `count_min = 0`
     / `min = 0` explicitly; `evals/implement/08-green-and-trailers.toml`
     (`count_max = 0`) and `evals/spec-review/12-po-inline.toml`
     (`subagent` `max = 0`) still have the problem.
   - Change: in `_count_ok`, when a maximum is given and no minimum, the
     minimum is 0 (test first in `evals/agent/tests/`).
   - Recommended: yes (runner code, no AC text changes).
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint); code to build (runner `_count_ok`, test first; no AC text).**

4. **`evals/README.md` seed row for `export-csv-design`** (SKILL-IMPLEMENT
   seed).
   - Why: the row says 4 tasks with one over the context budget; the seed
     has 2 tasks and none over budget.
   - Recommended: fix the seed or the row when SKILL-IMPLEMENT is built
     (its owner), not in SKILL-PLAN.
   - **Done 2026-12-01 (SKILL-IMPLEMENT): the row now says 2 tasks; task
     1.2 names `src/todos/sample-todos.json` (added), so with
     `max_context_tokens = 5000` only task 1.2 is over budget.** Item 3:
     the implement scenarios set an explicit minimum on every maximum.
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint); already done, no change.**

## From SKILL-IMPLEMENT (2026-12-01)

Source: `specs/features/skill-implement/design.md` ("Open questions for
the owner" and "Build notes").

5. **specone's own uncommitted files at the branch switch**
   (SKILL-IMPLEMENT-AC01).
   - Why: `/specone:build` runs plan, then implement; the plan's `design.md`
     and state change are uncommitted, so AC01 read literally asks every
     time. The skill asks now, with "carry them to the new branch and commit
     them there" as the suggested answer.
   - Change: changes only in the spec's own folder and its
     `.specone/state/<ID>*` / `.specone/metrics/<ID>*` files do not count as
     uncommitted; they are carried to `specone/<id-lower>` and committed there
     first (SKILL-IMPLEMENT-AC01 text).
   - Recommended: yes.
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-IMPLEMENT-AC01); code to build (implement skill).**

6. **Scope lock data from the CLI** (SKILL-IMPLEMENT-AC04, CLAUDE.md rule 7).
   - Why: the skill reads the Files to change table itself; the CLI already
     parses it (`workflow.Design.files`) but `specone.context/1` does not
     output it. A unit test keeps the seed table equal to the parser.
   - Change: an additive `design.files` (`[{path, acs}]`) in
     `specone.context/1` (CLI-CONTEXT, new AC).
   - Recommended: yes (additive schema field).
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CONTEXT-AC05, with item 1); code to build.**

7. **Missing module on the red run** (SKILL-IMPLEMENT-AC03).
   - Why: with AC03 read literally, a test for a new module must turn
     "module not found" into an assertion (the test-writer loads the code
     inside the test). Less idiomatic; if the model forgets, the red run is
     rejected and retried.
   - Alternative: an import error naming a file marked New in Files to
     change counts as red.
   - Recommended: keep AC03 literal (no change).
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): AC03 kept literal; no change.**

8. **Seed test files and specone's own trace** (evals, CLI-TRACE).
   - Why: a seed test file that names made-up AC IDs and matches the
     default test globs is read by specone's own trace (`unknown_ac`). The
     implement seeds use `important_test.js` (Node runs it; the seed spec's
     `tests` path traces it), and other Step 1.6 seeds must do the same or
     write tests in setup commands (as HOST-SPECKIT does).
   - Change (optional): a `[trace] exclude` list in `.specone/config.toml`
     (CLI-TRACE, new AC), with `evals/seeds/**` in specone's own config.
   - Recommended: later; the naming rule is enough for Phase 1.
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): later at Phase 2 (`[trace] exclude`); the seed naming rule stays for Phase 1.**

## From SKILL-REVIEW (2026-12-01)

Source: `specs/features/skill-review/design.md` ("Open questions for the
owner" and "Build notes"). Design questions 1-3 were decided with their
recommended answers (owner, 2026-12-01: "accept recommendations and
continue with workflow"): `scope` and `accept` built under SKILL-REVIEW-AC01
and AC04 (Q1), quick-lane review timing kept as designed (Q2), the last
`findings add` round is the "last approved review" (Q3).

9. **SKILL-REVIEW front matter** (design question 1, second half).
   - Why: `specone findings scope` and `accept` live in
     `plugin/cli/src/specone/findings.py` and are tested in
     `plugin/cli/tests/test_skill_review.py`, but the spec's `code:` and
     `tests:` lines name only the skill, the agents and `evals/review/`.
   - Change: add both paths to SKILL-REVIEW's `code:` and `tests:` (front
     matter only, no AC text), with a History line.
   - Recommended: yes.
   - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-REVIEW front matter `code:` and `tests:`, History line); nothing to build.**

10. **Eval 04 and the plugin CLI** (QA-MASS-AC04, `evals/agent/runner.py`).
    - Why: `evals/review/04-rejected-output.toml` wraps
      `.specone/bin/specone` with `{eval_tools}/reject-findings-add`, but the
      runner loads the plugin with `--plugin-dir`, and the shared
      `find-cli` block prefers `${CLAUDE_PLUGIN_ROOT}/cli/bin/specone`, so a
      live run may never meet the wrapper.
    - Change: the runner gains a setup field (for example `cli_wrapper`)
      that points `SPECONE_CLI`-style at a wrapped copy, or the scenario runs
      with the portable `specone-review` skill instead of the plugin.
    - Recommended: decide with the first live run of `evals/review`
      (runner code only, no AC text).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): later at Step 1.7, decided with the first live run of `evals/review` (runner code only).**

11. **`open_findings` in `specone.findings-scope/1`** (built, for the record).
    - Why: the design lists the scope fields without the open findings, but
      the skill needs them for the reviewers' input and for the reuse path,
      and reading `review.sarif` by hand would put a deterministic step in
      prose (CLAUDE.md rule 7).
    - Done: additive `open_findings` (`id`, `lens`, `severity`, `slug`,
      `file`, `line`, `summary`) in the scope output. Recommended: keep.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): kept as built.**

## From SKILL-VERIFY (2026-12-01)

Source: `specs/features/skill-verify/design.md` ("Open questions for the
owner" and "Build notes"). Design question 1 was decided with its
recommended answer (owner, 2026-12-01: "accept recommendations and continue
with workflow"): this item is that proposal.

12. **Verify round count in the CLI** (SKILL-VERIFY-AC03, CLAUDE.md rule 7).
    - Why: "3 failed verify rounds in a row since the last user decision"
      is deterministic, but the skill counts it in prose from two files
      (`specone state get` history and `.specone/metrics/<ID>.json`). A unit
      test pins the rule on real CLI output; the model can still miscount.
    - Change: an additive `verify_rounds` field in `specone.state/1`: the
      `verifying -> implementing` moves whose note starts `verify failed:`,
      after the last move into `approved`, later than the latest metrics
      `question` entry with step `verify` (CLI-STATE, new AC). The skill
      and SKILL-BUILD's "3 verify rounds" limit then read one number.
    - Recommended: yes (additive schema field, no AC text of SKILL-VERIFY
      changes).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-STATE-AC06 `verify_rounds`); code to build (CLI, then verify and build skills read it).**

## From SKILL-DONE (2026-12-01)

Source: `specs/features/skill-done/design.md` ("Open questions for the
owner"). Both design questions were decided with their recommended answers
(owner, 2026-12-01: "accept recommendations and continue with workflow"):
question 1 (keep the files a refused done wrote; the re-run rule rewrites
them) is built; question 2 is this proposal.

13. **Change note and `pr.md` from the CLI** (SKILL-DONE-AC01, AC04;
    CLAUDE.md rule 7).
    - Why: the change-note AC table, the waiver list and the `pr.md`
      sections are deterministic, but the skill assembles them in prose from
      `specone trace`, `review.sarif` and the metrics summary. The model can
      drop a waiver or an AC row.
    - Change: a CLI command (for example `specone pr <ID> [--write]`, Phase 2)
      that prints or writes the deterministic parts (title, AC table with
      tests, review counts, waivers, decisions from forced moves); the skill
      adds only "What changed" prose.
    - Recommended: yes, as a Phase 2 spec (no SKILL-DONE AC text changes).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): later at Phase 2 (new spec CLI-PR, `specone pr`, in the ROADMAP Phase 2 list); no SKILL-DONE text change.**

## From SKILL-BUILD (2026-12-01)

Source: `specs/features/skill-build/design.md` ("Open questions for the
owner" and "Build notes"). Design question 3 (quick-lane order) needs no
answer: the built implement and review skills already settled it (SKILL-REVIEW
design question 2, owner-accepted). Design question 4 (runner additions
`interrupt_after` and `summary_max_words`) was built as designed (runner
code, test-first, no AC text).

14. **Start step from the CLI** (SKILL-BUILD-AC02, CLAUDE.md rule 7).
    - Why: the build's start table (state, lane, first unchecked task,
      last green run, quick-lane inline review) is deterministic logic in
      a prompt. A unit test parses the table and compares it with the CLI
      states and `specone next`, but the model still applies it by hand.
    - Change: an additive `step` field in `specone.next/1` (`plan`,
      `implement`, `review`, `verify`, `done` or null), computed from lane,
      `design.md` tasks, the last run and the last review (CLI-CONTEXT, new
      AC). The skill then reads `step` instead of the table.
    - Recommended: yes (additive schema field; no SKILL-BUILD AC text
      changes).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CONTEXT-AC06 `step` in `specone.next/1`); code to build (CLI, then build skill reads it).**

15. **Quick-lane file limit in the CLI** (SKILL-BUILD-AC04, CLI-WORKFLOW).
    - Why: the CLI checks the AC and app limits of the quick lane; the
      changed-file count (`quick.max_files`) and a new dependency are
      counted by the implement step in prose.
    - Change: `specone lane <ID> quick --check --json` also reports
      `quick.max_files` from the branch diff, without changing the lane
      (CLI-WORKFLOW, new AC).
    - Recommended: yes.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-WORKFLOW-AC08 `specone lane <id> quick --check`, Constraints line); code to build.**

## From SKILL-FIX (2026-12-01)

Source: `specs/features/skill-fix/design.md` ("Build notes"). Design
questions 1-2 were decided with their recommended answers (owner,
2026-12-01) and built. The Python seed `pwreset-done` follows item 8's
naming rule (`testsuite/tests_pwreset.py`).

16. **`specone map` paths and `--root`** (CLI-MAP).
    - Why: `specone map --root <dir> src/a.js` resolves `src/a.js` against
      the working directory, not `--root`, and fails with "path outside
      the project root". Skills run in the project root, so they are not
      hit; scripts and tests that pass `--root` must give absolute paths.
    - Change: resolve relative file arguments against `--root` when it is
      given (CLI-MAP, new AC or Constraints line).
    - Recommended: later (no skill is affected; raise at the Step 1.6
      checkpoint).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): later at Phase 2 (no skill is affected).**

## From SKILL-SECURE (2026-12-01)

Source: `specs/features/skill-secure/design.md` ("Open questions for the
owner"). The skill is built with each question's recommended interim
behavior; nothing here changes approved AC text.

17. **No network** (design question 1; CLI-AUDIT owner question 2).
    - Why: `specone audit` exits 1 and writes nothing without OSV, so no
      report and no recorded waivers.
    - Built (recommended answer): show the code findings and the CLI
      message, write no report, fix nothing, suggest running
      `/specone:secure` again when online.
    - Alternative (would need a CLI-AUDIT change): an offline report with
      `dependencies: unavailable`.
    - Recommended: keep as built.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): kept as built.**

18. **Several picked advisories on one package** (design question 2,
    CLI-AUDIT).
    - Why: with different `upgrade_to` values the skill would have to
      compare versions (rule 7).
    - Change: an additive `packages[].upgrade_to` in `specone.audit/1` (the
      lowest version that fixes all of the package's advisories), computed
      by CLI-AUDIT (new AC).
    - Built until then: the skill shows each advisory's `upgrade_to` and
      asks which to install (suggested: the most severe one's).
    - Recommended: yes (additive schema field).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-AUDIT-AC03 `packages[].upgrade_to`); code to build (CLI, then secure skill).**

19. **Generic secret assignment masking** (design question 3,
    CLI-FINDINGS).
    - Why: `mask_secret_values` masks known token shapes only; a value
      such as `API_KEY = "<literal>"` (the `secret-files` seed) is not
      masked by the CLI, so eval 02 depends on the model never quoting it.
    - Change: also mask `<NAME containing key|secret|token|password> =
      "<8+ chars>"` in `summary` and `evidence` (CLI-FINDINGS, new AC).
    - Recommended: yes.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-FINDINGS-AC04 generic secret assignments); code to build.**

20. **Runner `tool` field is an exact name** (QA-MASS-AC04 runner).
    - Why: `tool_call` and `order` compare `tool` with `==`, but several
      earlier scenarios use `tool = "Write|Edit"` (for example
      `evals/fix/03`, `evals/fix/06`, `evals/build/09`, `evals/plan/06`, `evals/spec/02`, `evals/spec/04`, `evals/spec-review/05`). Such a check never matches: a `min`
      check fails and an `order` whose `then` is alternated passes
      without proving anything. The `evals/secure` scenarios use one exact
      name per check (with `any_of` where two tools are allowed), and a
      test enforces it.
    - Change: treat `tool` as a full-match regex in the runner (runner
      code and its tests, README line), or rewrite the older scenarios.
    - Recommended: regex in the runner (no AC text changes).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint); code to build (runner `tool` as a full-match regex, tests, evals README line; no AC text).**

## From ADOPT (2026-12-01)

Source: `specs/features/adopt/design.md` ("Open questions for the owner",
question 1, recommendation accepted 2026-12-01: "a proposal"; this is that
proposal) and "Build notes".

21. **Adopted specs in `specone next` and `specone status`** (CLI-CONTEXT,
    CLI-WORKFLOW).
    - Why: a generated spec (`generated: specone adopt`) has no state file,
      so `next` and `status` treat it like an specone draft and may suggest
      `/specone:spec SK003-USER-AUTH`, although its host tool owns the flow.
    - Change: list specs with `generated: specone adopt` as `adopted` with no
      next step of their own (new AC in CLI-CONTEXT and CLI-WORKFLOW).
    - Recommended: yes. Until then adopt writes no state file.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CONTEXT-AC07, CLI-WORKFLOW-AC06 `adopted` in status); code to build. Also fixes E2E bug 4 (`specone next` sent adopted drafts to `/specone:spec`).**

22. **Plan steps in the generated AC text** (ADOPT, no AC change).
    - Why: a Superpowers test step is recorded only when its checkbox title
      names a test (`(?i)\btests?\b`); a step titled "Verify it fails" is
      left out of the AC's Then lines (the task still gets its AC).
    - Change: also record steps that have a `Run:` line.
    - Recommended: yes, small; build with HOST-SUPERPOWERS if its evals
      show the gap.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (ADOPT-AC02: steps with a `Run:` line count as test steps); code to build.**

## From HOST-SPECKIT (2026-12-01)

Source: `specs/features/host-speckit/design.md` ("Open questions for the
owner", questions 1 and 2) and the build notes in its Tasks.

23. **Spec Kit CLI `specify` as an eval-only tool** (design question 1).
    - Why: `evals/host-speckit/01-07` and the test
      `test_HOST_SPECKIT_AC01_specify_extension_add_dev_registers_hook`
      need `specify` (`specify-cli` 1.4.5). It is not a runtime dependency
      of specone and is not installed on this machine.
    - Change: none in specone; the owner installs it when running those evals
      (`uv tool install specify-cli==1.4.5`). The test also needs
      `SPECONE_HOST_TESTS=1`, because `specify init` may reach the network and
      unit tests never do.
    - Recommended: approve as an eval-only tool the owner installs.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): `specify-cli==1.4.5` is an eval-only tool the owner installs when running `evals/host-speckit`; no specone change.**

24. **`[host] requires` in eval scenarios** (design question 2, QA-MASS-AC04
    runner).
    - Why: without `specify`, the setup commands of `evals/host-speckit/`
      fail and the checks fail, instead of the scenario being reported as
      skipped. (Today the scenarios are skipped earlier, because this
      checkout has no `dist` branch.)
    - Change: an optional `[host] requires = ["specify"]`; the runner
      reports `skipped: needs specify` when a named program is not on
      `PATH`.
    - Recommended: yes, small runner change with a test; build at the start
      of Step 1.7 or with HOST-SUPERPOWERS.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint); code to build at the start of Step 1.7 (runner `[host] requires`, test first).**

25. **Runtime lock left by `specone adopt`** (ADOPT, no AC change).
    - Why: `specone adopt` leaves `.specone/adopted.json.lock` behind. It is
      git-ignored (`.specone/.gitignore`, `*.lock`) like the state locks, so
      HOST-SPECKIT-AC04 holds, but a file-hash check sees it.
    - Change: none needed; optionally remove the lock file after a write.
    - Recommended: keep as is (same as the state locks).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): kept as is.**

## From HOST-SUPERPOWERS (2026-12-01)

Source: `specs/features/host-superpowers/design.md` ("Open questions for the
owner", questions 2 and 3, and the build notes). Design question 1 (the
`specone superpowers` command group) was accepted and built.

26. **`/specone:superpowers-check` in `/specone:help`** (design question 2,
    SKILL-HELP-AC01 is frozen).
    - Why: `/specone:help` lists only its fixed commands, so users of
      Superpowers do not see the check skill there.
    - Change: list it under the advanced commands when
      `docs/superpowers/plans/` exists (a SKILL-HELP AC change and a small
      `specone next`/help input, or a skill rule).
    - Recommended: yes, as a SKILL-HELP change at the Step 1.6 checkpoint;
      nothing built now.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-HELP-AC02 lists `/specone:superpowers-check` when `docs/superpowers/plans/` exists); code to build (help skill).**

27. **Manual check with the real Superpowers plugin** (design question 3,
    task 4.4).
    - Why: the evals simulate Superpowers by writing the plan file; only a
      live session with `superpowers` installed proves the hook fires after
      `writing-plans` and the skill fits before
      `finishing-a-development-branch`.
    - Change: none in specone; install Superpowers from its marketplace in a
      scratch Claude Code session (scratchpad only), run `brainstorming`,
      `writing-plans`, `executing-plans`, then `/specone:superpowers-check`;
      remove it afterwards.
    - Recommended: yes, when the owner approves installing the plugin (it
      is a live AI-tool run, so it was not done in the build).
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): later at Step 1.7 (manual check); installing the Superpowers plugin in a scratch session still needs the owner's go-ahead at that time.**

28. **Plan in a nested project folder** (HOST-SUPERPOWERS, no AC change).
    - Why: the hook adopts a plan only when the nearest `.specone/config.toml`
      above it is the project whose `docs/superpowers/plans/` holds it. In a
      monorepo with one config at the top and a plan in
      `packages/web/docs/superpowers/plans/`, the hook says "specone is not
      set up here" (the spec covers the default folder at the project root).
    - Change: later, with the configurable plan folder (spec Constraints).
    - Recommended: keep for Phase 1; `/specone:superpowers-check` with the
      plan path (or `specone init` in that folder) still covers it.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): kept for Phase 1.**

## From the Step 1.6 reviews (2026-12-01, fixer pass)

Source: the spec-coverage, security and ux reviews of Step 1.6. Every
finding that needed no frozen text was fixed (see `docs/PROGRESS.md`,
"Step 1.6 review fixes"). These need an owner decision.

29. **Done guard needs a verify run and a review** (CLI-WORKFLOW-AC03,
    spec-coverage finding 2).
    - Why: `_done_guard` checks only `validate --require-tests`, so a
      quick-lane spec can go implementing -> verifying -> done with no
      review recorded and no verify run. The build evals now check this
      (findings for both lenses, `review.sarif`, a matched verify run, in
      order), but only the CLI can enforce it.
    - Change: the move to `done` also needs a matched `verify` run of the
      configured test since the last move into `verifying`, and a
      `last_review` at HEAD (CLI-WORKFLOW-AC03 text).
    - Recommended: yes, early in Step 1.7.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (CLI-WORKFLOW-AC03 done guard); code to build (early in the code pass).**

30. **Free text from stdin** (CLI-STATE, CLI-FINDINGS, CLI-WORKFLOW option
    text; security finding 4).
    - Why: skills put the user's words, bug reports and subagent notes into
      `--note`, `--reason` and `--question`. Inside double quotes `$(...)`
      and backticks run. Built now as a stopgap: every skill that does this
      has one rule to single-quote free text and write `'` as `'\''`.
    - Change: `--note -`, `--reason -`, `--question -` read the value from
      stdin; skills pass it with a quoted heredoc (`<<'EOF'`).
    - Recommended: yes, Step 1.7.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CORE-AC04 `-` reads free text from stdin); code to build (CLI, then skills use quoted heredocs).**

31. **Red run with the configured test command** (CLI-WORKFLOW-AC05,
    security finding 6).
    - Why: `testrun --phase red --cmd false` fails, then a green run of the
      real test passes, so the red/green guard is met although the real
      tests never failed.
    - Change: when the app has a configured `test`, a red run counts only
      when it used that command (or green must use the red run's command,
      with no exception for the configured test).
    - Recommended: yes, the first form.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (CLI-WORKFLOW-AC05, first form); code to build.**

32. **Missing `review.sarif` after a review** (CLI-FINDINGS-AC03, security
    finding 7, second half).
    - Why: deleting `review.sarif` makes `load_findings` return no findings,
      so an open blocker no longer blocks. (The first half, a crash on very
      deeply nested JSON, is fixed: exit 1 naming the file.)
    - Change: when the state has `last_review` but the file is missing, the
      blocker guard refuses with "review.sarif is missing; run the review
      again".
    - Recommended: yes.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (CLI-FINDINGS-AC03 missing `review.sarif`); code to build.**

33. **OSV opt-out and private packages** (CLI-AUDIT, security finding 10).
    - Why: `specone audit` discloses package names and versions to OSV. Built
      now: a text line naming what was sent, README and cli-json notes; git
      URLs, local paths and aliases are never sent.
    - Change: optionally skip workspace packages and `"private": true`
      packages, and a flag to list without sending.
    - Recommended: keep for Phase 1 (the notice is enough); revisit with the
      review Action.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint): kept for Phase 1; revisit with the review Action.**

34. **Where `specone verify` goes** (ux finding 2; brief, D0032,
    HOST-SPECKIT Constraints).
    - Why: UC3 named `specone verify`, which exists nowhere in the roadmap.
      Docs now show the working commands (adopt, then `validate
      --require-tests`, or the two host checks).
    - Change: either a CLI-VERIFY spec (one command: adopt, validate,
      trace, open blockers) or drop the name from the brief, D0032 and the
      HOST-SPECKIT constraint.
    - Recommended: CLI-VERIFY in Phase 2; change the brief, D0032 and
      HOST-SPECKIT text now to say UC3 uses adopt plus `validate
      --require-tests`.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint) (checkpoint Q3), text changed (brief, D0032 amendment, HOST-SPECKIT Constraints, USE_CASES, README, SKILL-HELP-AC02; CLI-VERIFY in the ROADMAP Phase 2 list); CLI-VERIFY itself later at Phase 2.**

35. **`specone next` suggests adopt** (CLI-WORKFLOW, ux finding 10).
    - Why: with `.specify/` and no specs, `next` says "write the first
      spec". Built now: init's next list starts with the adopt step when
      `speckit_found` fires, and `specone adopt` ends with
      `next: .specone/bin/specone validate --require-tests <IDs>`.
    - Change: `next` suggests `specone adopt` in that case.
    - Recommended: yes, together with item 21.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (new CLI-CONTEXT-AC07, with item 21); code to build.**

36. **`/specone:secure` next step after fixes** (SKILL-SECURE-AC01, ux
    finding 11).
    - Why: after fixes are left uncommitted on `specone/secure-<date>`,
      `specone next` names unrelated spec work.
    - Change: when fixes were made, the one next step is "Review and commit
      the branch `specone/secure-<date>`"; otherwise `specone next`.
    - Recommended: yes.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-SECURE-AC01); code to build (secure skill).**

37. **One reason for a group of findings** (SKILL-SECURE-AC05, ux finding
    16).
    - Why: 30 low findings need 30 typed reasons (8 messages).
    - Change: one typed reason may cover a named group ("all lows:
      F7-F30"); each waiver still lists its own ID and the same words.
    - Recommended: yes.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-SECURE-AC05); code to build (secure skill).**

38. **Plan revision from `/specone:build`** (SKILL-PLAN-AC02,
    SKILL-IMPLEMENT-AC04; spec-coverage finding 5).
    - Why: no build path passes the plan step a reason for change; the
      plan step runs only up to `planned`, and implement adds an approved
      out-of-plan file to `design.md` itself.
    - Change: on implement's scope-lock "yes", build loads the plan step
      with the reason, and the plan step accepts `implementing` for a
      revision.
    - Recommended: yes, Step 1.7; until then the current rule stands.
    - **Outcome: Accepted 2026-12-01 (Phase 1 checkpoint), text changed (SKILL-PLAN-AC02, SKILL-IMPLEMENT-AC04); code to build (build, plan and implement skills).**
