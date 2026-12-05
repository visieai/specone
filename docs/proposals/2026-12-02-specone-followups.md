# specone v0.1.0 follow-ups (from the final recheck)

**Status: accepted 2026-12-02.** The owner accepted every recommendation in this file ("approve CLI-KNOWLEDGE and accept follow-up recommendations"). The owner later authorized implementing these accepted items with Copilot while H.2 remains quota-blocked; this does not bypass the release gate. Implement test-first with History lines on changed ACs.

Found on 2026-12-02 by the final review, the end-to-end run and the new-user
run. Each item would change approved AC text or CLI output beyond the rename
and the owner-settled 2026-12-02 plan, so each needs its recorded acceptance.
Each item has a recommendation and an implementation outcome.

1. **Review: specone's own files listed as "no spec covers" (REVIEW-MAP-AC04,
   e2e B4).** On a normal specone PR the summary lists
   `.specone/state/<ID>.json`, `.specone/metrics/<ID>.json` and the spec
   folder's `design.md`, `pr.md`, `changes/*.md` and `review.sarif` as files
   no spec covers. That is noise on every PR. Recommendation: add
   `.specone/**` and every file inside a spec's own folder
   (`<specs_dir>/<feature>/**`) to the skip list of AC04.
   **Outcome (2026-12-04):** Built in `review/src/specone_review/mapping.py`;
   AC04 now skips `.specone/**` and dynamically excludes each folder
   containing a feature `spec.md` in either the base or head tree. Tests
   cover both `specone map` and front-matter fallback paths, including a
   deleted feature folder.
2. **`specone next` names plugin commands for portable skills (CLI-CONTEXT,
   new-user bar 4).** After `specone init --tools claude` (no plugin) the
   real commands are `/specone-spec` and `/specone-build`, but `next` (and its
   `--json` `command`) says `/specone:spec`. The help skill now rewrites the
   name (fixed in this pass); other callers still see the plugin form.
   Recommendation: `next` reads the config's `tools` line and prints
   `/specone-<name>` when skills are placed and the plugin is not in use.
   **Outcome (2026-12-04):** Built in `plugin/cli/src/specone/context.py`;
   spec, project-level spec, and Superpowers status recommendations use the
   installed skill entry point via `skill_ref`. Regressions cover Claude and
   Agent Skills placements; `make check` and CLI-CONTEXT validation pass.
3. **`next` in a folder without setup says `specone init` (new-user bar 4).**
   A user who follows it gets no skills. Recommendation: say
   `specone init --tools <your tool>` with `claude` as the example.
   **Outcome (2026-12-04):** Superseded by D0040 B.2: `/specone:spec` sets up
   on first use, so the no-config `next` route stays `/specone:spec <idea>`
   with `specone init` as its CLI equivalent.
4. **`status` and `next` disagree after approval (new-user bar 4).**
   `status` shows `STATUS draft`, `STATE approved`, `WAITING FOR none`;
   `next` says "start build". Recommendation: `status` shows
   `WAITING FOR build` (the same step `next` names) for `approved`.
   **Outcome (2026-12-04):** Built in `plugin/cli/src/specone/status.py`;
   `waiting_for` is `build` for approved specs, with schema and AC coverage.
   The workflow tests and CLI-WORKFLOW validation pass.
5. **init's next steps start with jargon (new-user bar 4).** Step 1 is
   `stack detect --write --confirmed`, before the first spec.
   Recommendation: lead with `/specone:spec <idea>` (or `specone new`), and
   move the stack line to "check the detected stack" as step 2.
   **Outcome (2026-12-04):** Built in `plugin/cli/src/specone/init.py`;
   first step writes the spec, and stack review/confirmation is step 2.
   Spec Kit adoption remains first when its warning is present. Init tests and
   CLI-INIT validation pass.
6. **Error messages without a fix command (new-user bar 3).**
   Recommendation, one line each:
   - `approve` without `--by`: add the example `--by "Your Name"`;
   - `new <ID>` for an ID that exists: suggest `specone next <ID>` or
     another ID;
   - `state set` refused: name the command for the first allowed state;
   - `validate NOPE`: list the known IDs, as `next NOPE` does;
   - unknown command: end with "see `specone --help`".
   **Outcome (2026-12-04):** Built across approve, new, state, validate and
   CLI parsing. Errors now show the approval example, `next <ID>`/alternative
   ID, the first allowed state command, known IDs, or top-level help as
   applicable. Targeted tests and validation pass.
7. **Windows: the project launcher (new-user bar 7).** The skills call
   `.specone/bin/specone`, an sh file whose shell part runs `python3`. On
   Windows `python3` is often missing or the Store stub. Also `AGENTS.md`
   says "`python3 .specone/bin/specone` works too". Recommendation: init also
   writes `.specone/bin/specone.cmd` with `py`/`python` lookup, AGENTS.md
   names `python` on Windows, and the README
   Quick start gets one Windows line. Originally recommended a Windows CI
   run to verify.
   **Outcome (2026-12-04):** Built: init writes `.specone/bin/specone.cmd`
   with `py -3` then `python` fallback, and generated agent guidance and the
   README name it. Static launcher tests and CLI-INIT validation pass. Per
   D0041, Windows CI is waived for v0.1.0; runtime execution remains
   unverified and is not a release blocker. D0042 removes only the
   repository-root `specone.cmd`; the project-local launcher remains.
8. **README Quick start does not show the terminal path (new-user bar 2).**
   Only `init` output and `next` show `specone new`. Recommendation: one line
   under the Quick start: "No AI tool? `specone new <ID>` writes the spec
   template; `specone validate` checks it."
   **Outcome (2026-12-04):** Added a "No AI tool?" Quick start path using
   `specone new` and `specone validate`.
9. **The `module` launcher order (CLI-INIT-AC05, built in this pass).** AC05's
   Given names "a plugin, a git submodule or a plain copy", not an
   installed package (uv, pipx, pip). The launcher now runs `SPECONE_CLI`,
   then `specone` on PATH, then `python -m specone`, else exits 2 with the
   `uv tool install` line (design note in CLI-INIT design.md).
   Recommendation: add "or an installed package (uv, pipx)" to AC05's Given
   with a History line, so the behaviour is covered by the AC text too.
   **Outcome (2026-12-04):** Added installed packages (uv and pipx) to
   CLI-INIT-AC05; the existing installed-CLI tests cover the launcher.

## Recheck round 1 (2026-12-02): items that need an owner decision

The fixer fixed every high and major finding that needed no new decision
(see CHANGELOG "Fixed (recheck round 1)"). These change an approved AC or
add a new rule, so they wait for the owner (D0034).

10. **done commits its own files (ease 5).** done says "Never commit", but
    plan E2 lists `docs(<ID>): ...` as a flow commit, and a new user is left
    with uncommitted spec, change note, knowledge, `pr.md` and metrics files
    (plus first-use init files). Recommendation: done commits its own files
    as `docs(<ID>): done` on the feature branch, and Finish prints one exact
    `git add ...` line for the init files. Changes SKILL-DONE ACs.
11. **`knowledge record --summary` without a knowledge change (best-flow 3).**
    Any summary text passes the done guard, even when no knowledge file
    changed. Recommendation: `--summary` is refused unless a file under the
    knowledge paths changed on the branch (or in the worktree);
    `--nothing-new --reason` stays the escape. Changes CLI-KNOWLEDGE-AC02.
12. **Check `reuse:` / `new pattern:` by code (best-flow 4).** Only the
    architect prompt and (now) the design template example ask for it.
    Recommendation: `specone validate` warns on an unchecked code task line
    without `reuse:` or `new pattern:`, and checks the `file:line` in
    `reuse:` with the `knowledge_source_missing` logic. New CLI-VALIDATE AC.
    **Outcome:** Built in recheck round 2 as CLI-KNOWLEDGE-AC05 (owner plan C.3 and C.5): `plan_source_missing` error, `plan_reuse_missing` and `plan_latest_version` warnings while the plan is being built. The new AC waits for the owner's approval with the other CLI-KNOWLEDGE ACs.
13. **Findings must name real files and lines (best-flow 5).** `findings add`
    checks only the shape of `file` and that `line >= 1`. Recommendation:
    with a project root, reject a finding whose file is neither in the
    worktree nor at HEAD (a file the diff deletes is allowed), or whose line
    is past the end. Changes CLI-FINDINGS-AC01.
    **Outcome:** Built in recheck round 2 (owner plan C.3): CLI-FINDINGS-AC01 now refuses an invented file or a line past the end; a file git knows (deleted by the change) is allowed.
14. **The end review needs both lenses at HEAD (best-flow 8).** Today any
    one lens recorded at HEAD satisfies done. Recommendation: store the
    lenses in `last_review` and require `spec-compliance` and `security` at
    the same commit (forceable, as now). Changes CLI-WORKFLOW done guard AC.
    **Outcome:** Built in recheck round 2 (owner plan C.6): `last_review.lenses`; done needs `spec-compliance` and `security` at HEAD (forceable, as before).
15. **Chained feature series in the A/B corpus (best-flow 7).** Series steps
    2 and 3 start from a hand-written `patterns.md`, so "the knowledge step
    writes a pattern and the next feature reuses it" is never measured.
    Recommendation: a chained mode where side B's step N+1 starts from side
    B's own step-N result; keep the seeded file only for the "inconsistent
    codebase" type.
16. **Old eval folder names (best-flow 9).** `evals/build/` and
    `evals/secure/` (and their `skill = "build"`/`"secure"` labels) name
    removed or renamed skills. Recommendation: move them to
    `evals/spec-build/` and `evals/security/` and update the README.
    Pure rename; deferred only to keep this pass small before the paid
    re-run uses these paths.
17. **init auto mode question count (ease 7).** `no_apps` asks the app name
    and the stack is a second question; with nothing to confirm the stack is
    never marked confirmed, so `next` shows the internal
    `stack detect --write --confirmed` line. Recommendation: fold the app
    name into the one question, and run `--write --confirmed` when there is
    nothing to confirm. Changes SKILL-INIT-AC01.
18. **Free text on the command line in examples (ease 8, C5).** About 24
    skill examples put free text inline (`--question '<question>'`,
    `--note "..."`) although every skill says free text never goes on the
    command line, and the timing words differ ("right after you ask it").
    Recommendation: one consistency pass over the skills that uses the
    stdin form (`-`) in every example and one wording for question timing.
    **Outcome:** Built in recheck round 2: every placeholder example uses `-` with the text on stdin (`--title` and `--po-finding` now read stdin too, CLI-CORE-AC04), and the question timing is one rule ("just before the message that asks it").
19. **`validate` does not report a spec whose `app` is unknown (e2e bug 3).**
    The A/B fixtures named `bookings-express-node` while init records the
    package.json name `bookings`; `validate` said nothing and `testrun`
    failed with `app_unknown`. The fixtures are fixed and `evals/ab/verify.py`
    now checks it. Recommendation: `specone validate` reports `app_unknown`
    as an error for a spec whose `app` is not in `config.toml`. New
    CLI-VALIDATE rule.

## Recheck round 2 (2026-12-02): items that need an owner decision

The round-2 fixer built every high and major finding whose change follows
the owner plan (CHANGELOG "Fixed (recheck round 2)"). These change an
approved AC beyond the plan, or need a choice.

20. **`finish-step` "When run alone" in hidden steps (consistency 8).** The
    internal steps are `user-invocable: false`, so "When run alone, run
    `specone next`" never applies, but PLUGIN-BASE-AC06 requires the
    `finish-step` block in every internal step. Recommendation: drop the
    block and that part of AC06; each step keeps only its return envelope.
21. **`/specone:help` groups (consistency 11).** Plan B.1 groups
    `/specone:security` and `/specone:init` as "Extras"; help lists
    `security` with the main commands and `init` only under `all`.
    Recommendation: SKILL-HELP-AC02 lists main (`spec`, `fix`), when lost
    (`help`, `status`) and extras (`security`, `init`), like B.1.
22. **Duplicate handoff handling (consistency 7).** The spec skill handles a
    step `status: "handoff"`, but no step returns it; implement handles its
    own agents' handoffs. Recommendation: drop the branch from the spec
    skill (SKILL-BUILD-AC05 text), implement owns handoffs.
23. **Per-task reviews leave no record when clean (best-flow 5).**
    Recommendation: `findings add --lens task --task N` stores
    `task_reviews[N] = {commit, at}`; `metrics record` and the A/B runner
    count them; `status` warns when a code task of a 2+ task feature has
    none. Changes CLI-FINDINGS-AC05 and CLI-METRICS.
24. **Task re-review range can include a later task (best-flow 6).** A fix
    for task N committed after task N+1 makes the `base..end` range of task
    N include N+1's code. Recommendation: build the task diff from task N's
    own commits only (each commit against its parent). Changes
    CLI-FINDINGS-AC05 (`base`/`end` fields).
25. **SKILL-IMPLEMENT-AC07 wording (correctness 4, best-flow 7).** The AC
    says "when task N is green and committed"; there is no per-task green
    run. The skill now says "when task N's implementer returned `ok` and its
    `Task: N` commit exists; never run a green testrun per task".
    Recommendation: the same words in the AC.
26. **`next` after `specone init --tools claude` (item 2 again).** `skill_ref`
    now names `/specone-<name>` when `.claude/skills/specone-<name>` exists
    (validate and status hints), but `specone next` still prints the
    plugin form `/specone:spec`. Recommendation: `next` uses `skill_ref`
    (changes CLI-CONTEXT-AC03 output).
   **Outcome (2026-12-04):** Built with item 2; project `next` uses the
   portable `specone-spec` entry point when placed.
27. **e2e round-2 findings B4 to B7, B14, B16.** The fixer's copy of the
    end-to-end report was cut off after B1, so B4 (long feature), B6, B7
    (`/specone:fix` on a done spec: `approval_stale` shown as expected),
    B14 (inconsistent codebase not built to done) and B16 (Superpowers hook
    nit) were not seen in full. Built from the visible parts: B1 (zero-AC
    spec), B2 (syntax error counted as red), B3 (caches counted as feature
    files) and B5 (the test-writer now updates the tests of a changed AC).
    Recommendation: the lead re-reads the full report and re-raises any of
    B4, B6, B7, B14 or B16 that is still open.

## Recheck round 3 (2026-12-02): items that need an owner decision

Item 23 is now built (`last_review.task_reviews` and the
`task_review_missing` guard). The items below need the owner.

28. **Changes to init files are never reviewed (security 2, 5).** D.1
    (frozen) leaves `.specone/**`, `AGENTS.md` and placed `specone-*`
    skills out of every review scope. So a branch that changes the config's
    `test` command (run with a shell), the launcher `.specone/bin/specone`,
    or agent instructions is never seen by the security reviewer.
    Recommendation: keep them out of the feature-file count (lane, handoffs,
    `map --fill`), but list them under a new `specone_files` key in
    `findings scope` and always put them in the review diff for the
    security lens; `specone init --check` warns when the launcher differs
    from the rendered template. Changes CLI-FINDINGS-AC05 and D.1.
29. **Tracked caches are hidden from review (security 3).** A committed
    change under `node_modules/` or a committed `*.pyc` never shows in a
    review. Recommendation: skip these paths only when untracked or
    ignored; list tracked ones under `skipped_files` in the scope output so
    the reviewer can flag them. Changes CLI-WORKFLOW-AC08.
30. **Verify asks again about a behavior the owner already decided (ease
    3).** Spec sync asks "change the code or the spec?" for a mismatch the
    owner accepted or waived in review. Recommendation: skip a mismatch
    that matches an accepted or waived finding and list it as "already
    decided". Changes SKILL-VERIFY-AC02.
31. **STATUS and STATE columns (ease 6).** `specone status` shows "STATUS
    draft, STATE approved" after approval, which confuses a new user.
    Recommendation: name the front-matter column SPEC, or show it only when
    it is `deprecated`. Changes CLI-WORKFLOW-AC06 text output.
32. **The knowledge record does not check that a knowledge file changed
    (best-flow 1b).** `--summary` is accepted with no change under
    `.specone/knowledge/`. Recommendation: `--summary` needs a changed
    knowledge file since the merge base (or in the working tree); else use
    `--nothing-new`. Changes CLI-KNOWLEDGE-AC02.
33. **`specone next` for a done spec with uncommitted files (ease 1,
    alternative).** The done step now commits its files and says "push and
    open a PR". Recommendation: also give `next` a `ship` action for a
    done spec whose files are not committed. Changes CLI-CONTEXT-AC02.
34. **Round-3 report parts not seen (e2e bugs 3 to 14, other lists).** The
    fixer's copy of the reports was cut off (e2e after bug 2, correctness
    after item 9, consistency after item 7, ease after item 8, best-flow
    after item 6). Built from the visible text: bug 1 (resume), bug 2
    (proof records lost on reset), bug 3 (`/specone:fix` attaching to a
    spec that only shares a file), plus every visible item above.
    Recommendation: the lead re-reads the full reports (e2e bugs 4 to 14,
    including bug 7 in the resume case and bug 11, a green run that hung)
    and re-raises anything still open.
