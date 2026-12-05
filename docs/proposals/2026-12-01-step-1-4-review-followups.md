# Proposal: Step 1.4 review follow-ups

Status: accepted by the owner (2026-12-01: "accept recommendations"); each
item's outcome is in bold under it (item 27 needs one owner answer).
First raised (2026-12-01) for the owner at the Step 1.4 checkpoint
(D0034). Source: the plugin-docs, install and ux reviews of Step 1.4. The
fixer pass fixed every finding that changes no approved AC or accepted
decision (see `docs/PROGRESS.md`, "Step 1.4 review fixes"). These items
touch frozen text, so they wait for the owner. Each has a recommended
answer.

1. **Find-cli block: skip an unfilled `${CLAUDE_PLUGIN_ROOT}`**
   (PLUGIN-BASE-AC06, shared block `find-cli`).
   - Why: outside the Claude Code plugin the text stays literal, so a shell
     checks `/cli/bin/specone` first. It still works (the next path is
     tried), but costs one wasted check per skill.
   - Change: add "(skip it when the text `${CLAUDE_PLUGIN_ROOT}` was not
     replaced)" to the block in the PLUGIN-BASE spec and every skill.
   - Recommended: yes, low risk.
   - **Accepted 2026-12-01, text changed (PLUGIN-BASE `find-cli` block); Accepted 2026-12-01, built (the 13 skills carry the new block).**

2. **Skills run the CLI without a permission prompt** (skill front
   matter; owner goal "easy to use").
   - Why: every `specone` call asks for permission in Claude Code. The docs
     support `allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/cli/bin/specone" *)`.
   - Impact: changes all 13 skills' front matter; the field is in the
     Agent Skills spec (`allowed-tools`), so AC03 still holds.
   - Recommended: yes, after one live check that the pattern matches.
   - **Accepted 2026-12-01, text changed (PLUGIN-BASE Constraints); not built yet: `allowed-tools` waits for the one live check in an interactive Claude Code session (PROGRESS, manual live checks).**

3. **`/specone:init` does not ask the knowledge mode** (SKILL-INIT-AC01 as
   changed by D0036).
   - Why: owner said "want simple"; the first question a new user sees is
     technical (common or app-based).
   - Change: use the suggested mode, say it in one line, and say how to
     change it later (`specone init --knowledge <mode>`).
   - Recommended: yes.
   - **Accepted 2026-12-01, text changed (SKILL-INIT-AC01, D0036 amendment); Accepted 2026-12-01, built (accepted-items pass).**

4. **What "field rules of the Agent Skills specification" means**
   (PLUGIN-BASE-AC03).
   - Why: the reference validator (`skills-ref`) allows only `name`,
     `description`, `license`, `allowed-tools`, `metadata`,
     `compatibility`. 11 of 13 skills also carry `argument-hint` or
     `user-invocable` (Claude Code fields, D0028), so `skills-ref validate`
     fails on them, in the plugin and in the portable copies.
   - Options: (a) add a PLUGIN-BASE History line: "field rules" means the
     name and description rules plus documented host extras; (b) also strip
     both fields in `render_portable`, so the Codex, Cursor, Gemini and
     Copilot copies pass `skills-ref` (D0028 now rewrites only `name`).
   - Recommended: (a) now, (b) when a tool is seen rejecting them.
   - **Accepted 2026-12-01, text changed: option (a) (PLUGIN-BASE Constraints, D0028 amendment); option (b) later, when a tool rejects the fields.**

5. **`specone next` reason names bare `specone`** (CLI-CONTEXT next text).
   - Why: the reason "... then run specone stack detect --write --confirmed"
     is shown word for word by `/specone:help`, and bare `specone` is not on
     PATH in a project (`.specone/bin/specone` is). The `cli_command` field
     has the same bare name.
   - Change: name `.specone/bin/specone` in the reason and `cli_command` when
     the project has the launcher.
   - Recommended: yes; it changes JSON text that skills quote, so it goes
     with the owner's yes.
   - **Accepted 2026-12-01, text changed (CLI-CONTEXT Constraints); Accepted 2026-12-01, built (accepted-items pass).**

6. **Draft skills ship as "preview".** 10 of 13 skills and 6 of 7 agents
   still carry a `<!-- DRAFT -->` note and ship in the plugin and on
   `dist`; `/specone:help` lists `/specone:spec`, `/specone:build`, `/specone:fix`
   and `/specone:secure`. The README now calls them a preview.
   - Recommended: keep them (Steps 1.5-1.6 finish them).
   - **Accepted 2026-12-01: keep the drafts as a preview (nothing built; Steps 1.5-1.6 finish them).**

7. **`gemini` vs `antigravity` name** (INSTALL-ANY-TOOL-AC02), already in
   PROGRESS: Gemini CLI was replaced by Antigravity CLI (`agy`); both read
   `.agents/skills/`. Recommended: add `antigravity` as a second name for
   the same folder.
   - **Accepted 2026-12-01, text changed (INSTALL-ANY-TOOL-AC02, D0028 amendment); Accepted 2026-12-01, built (accepted-items pass).**

8. **Ignored skill folders** (found by the Step 1.4 end-to-end test). A
   project `.gitignore` rule such as `skills/` also matches
   `.agents/skills/`, so the printed `git add` line silently adds no skills.
   - Change: `init --tools` runs `git check-ignore` on the paths it writes
     and warns `tools_ignored` naming the rule.
   - Recommended: yes.
   - Built 2026-12-01 (final end-to-end fixes, owner request): an additive
     warning only, no AC text changed.
   - **Accepted 2026-12-01, built (final end-to-end fixes).**

9. **Skill conflicts exit 0** (same test). Scripts and CI cannot tell that
   some skills were not placed.
   - Change: keep exit 0 (CLI-INIT never fails on existing files) but add
     a `skills_conflict` warning, so `--json` users can check it.
   - Recommended: the warning only.
   - **Accepted 2026-12-01, text changed (INSTALL-ANY-TOOL-AC03); Accepted 2026-12-01, built (accepted-items pass).**

10. **Plugin-syntax hints in non-Claude projects** (same test). `status`
    and `validate` hints say "(or /specone:spec)" even when only codex,
    cursor, gemini or copilot were set up. Recommended: name the skill
    as `specone-spec` when `.claude/` has no specone skills.
    - **Accepted 2026-12-01 (no AC text names the hint); Accepted 2026-12-01, built (accepted-items pass).**

## Final end-to-end test follow-ups (2026-12-01)

Source: the three final end-to-end checks (final-a, final-b, final-c). The
fixer built every fix the approved ACs allow (`docs/PROGRESS.md`, "Final
end-to-end fixes"). The items below need AC or decision text to change, so
they wait for the owner.

11. **Reopen a `done` spec whose ACs changed** (CLI-APPROVE-AC02,
    CLI-STATE-AC02).
    - Why: `done` allows only `draft`, and a stale approval refuses every
      move except to `po_review`, `blocked` or `cancelled` (not forceable).
      Editing the ACs first, as people do, is a dead end. The hints now
      give the one path that works today (undo the AC change, `state set
      draft`, change the ACs again, `po_review`, `approve`), but it is clumsy.
    - Change: add `done -> draft` to the moves a stale approval allows
      (draft is before approval, and `po_review` still clears it); the same
      for `blocked -> <blocked_from>` when that is `draft`.
    - Recommended: yes (AC02 text: "every move except to `draft` from
      `done`, `po_review`, `blocked` or `cancelled`").
    - **Accepted 2026-12-01, text changed (CLI-APPROVE-AC02, brief section 5); Accepted 2026-12-01, built (accepted-items pass).**

12. **`/specone:init` and `test_command_not_found`** (SKILL-INIT-AC01).
    - Why: AC01 proposes a test command only for `no_test_command`. When
      the detected command's program is missing (`pytest` not installed),
      the skill shows the warning but offers nothing, and the config keeps
      a command that cannot run. Handling it means replacing the `test`
      line init wrote, which the skill now never does.
    - Change: treat `test_command_not_found` like `no_test_command`
      (same no-new-dependency rule), and allow replacing the `test` line
      after a yes.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (SKILL-INIT-AC01, new CLI-STACK-AC07 `--test-command --replace`); Accepted 2026-12-01, built (accepted-items pass).**

13. **Quick lane after reopening to `po_review`** (CLI-WORKFLOW-AC02,
    CLI-APPROVE-AC02).
    - Why: `po_review` clears the approval, so `specone lane <ID> quick`
      then counts every AC as changed; a one-AC fix to a 5-AC spec in
      progress can never be quick. `/specone:fix` now runs the lane check
      before approval (it used to run after, so the limits never applied),
      which helps only for `done` specs (they keep the approval in `draft`).
    - Change: keep the cleared approval's `ac_hashes` as
      `previous_ac_hashes` and compare against them.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-APPROVE-AC02, CLI-WORKFLOW-AC02); Accepted 2026-12-01, built (accepted-items pass).**

14. **`done` with an open blocker** (CLI-FINDINGS-AC03, CLI-WORKFLOW-AC03,
    CLI-CONTEXT-AC02).
    - Why: the blocker guard stops `reviewing -> verifying` only; a forced
      or later finding can leave a `done` spec with an open blocker, and
      `next` checks blockers only for active states, so it hides it.
    - Change: the done guard also refuses open blockers; `next` reports
      them for `done` specs too.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-FINDINGS-AC03, CLI-WORKFLOW-AC03, CLI-CONTEXT-AC02, brief section 5); Accepted 2026-12-01, built (accepted-items pass).**

15. **Red/green can be faked** (CLI-WORKFLOW-AC04, AC05).
    - Why: `--cmd false` then `--cmd true` passes the red-before-green
      guard; a red run that fails on an `ImportError` or collection error
      counts as red.
    - Change: the green run must use the same command as the red run (or
      the app's configured `test`), and a red run whose output shows an
      import, syntax or collection error is recorded as `red_invalid`.
    - Recommended: yes for the same-command rule; the error detection
      after more pilot data.
    - **Accepted 2026-12-01, text changed: the same-command rule (CLI-WORKFLOW-AC05, brief section 5); the error detection waits for pilot data (CLI-WORKFLOW Constraints). Accepted 2026-12-01, built (accepted-items pass).**
    - **Skill part built 2026-12-01 (SKILL-IMPLEMENT): the green run never adds a `--cmd` the red run did not have; red-for-the-wrong-reason stays a skill judgement (error signatures) until the CLI detection.**

16. **Secrets in finding evidence** (CLI-FINDINGS-AC01).
    - Why: evidence text is written to `review.sarif` as given; a review
      that quotes a key puts it in git.
    - Change: mask values that match the secret patterns before writing.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-FINDINGS-AC01); Accepted 2026-12-01, built (accepted-items pass).**

17. **`--require-tests` in CI fails on every draft spec**
    (CLI-VALIDATE, CLI-APPROVE-AC03).
    - Why: a new draft has no tests by design, so the README CI step goes
      red as soon as someone opens a spec.
    - Change: `--require-tests` applies to specs from `implementing` on
      (or add `--from-state implementing`).
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed as `--require-tests --from-state implementing` (CLI-TRACE-AC03; the proposal's second option, so `--require-tests` alone keeps its meaning for ADOPT-AC04 and HOST-SPECKIT-AC02); Accepted 2026-12-01, built (accepted-items pass; README CI step uses it).**

18. **Approval has no identity check** (CLI-APPROVE-AC01).
    - Why: `--by` is free text; an agent can approve as anyone.
    - Change: also record `git config user.name`/`user.email` in the
      approval, and let CI compare it with a list of approvers in config.
    - Recommended: record now, compare in Phase 2.
    - **Accepted 2026-12-01, text changed: record now (CLI-APPROVE-AC01); comparing with approvers is Phase 2 (CLI-APPROVE Constraints). Accepted 2026-12-01, built (accepted-items pass).**

19. **Forced moves are invisible to CI** (CLI-APPROVE-AC04).
    - Why: `forced: true` sits only in the history; `validate` is silent.
    - Change: `validate` warns `forced_move` for each forced entry since the
      last approval (an error with `--strict`).
    - Recommended: yes, as a warning.
    - **Accepted 2026-12-01, text changed as a warning (CLI-APPROVE-AC04); Accepted 2026-12-01, built (accepted-items pass).**

20. **`blocked -> <state>` without `--note`** (CLI-STATE-AC02).
    - Why: the answer to the blocked question is lost when the return has
      no note (seen with `blocked -> verifying`).
    - Change: leaving `blocked` needs `--note` (the answer), exit 2 without.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-STATE-AC02, brief section 5); Accepted 2026-12-01, built (accepted-items pass).**
    - **Skill part built 2026-12-01 (SKILL-IMPLEMENT): leaving `blocked` passes `--note "<answer>"`.**
    - **Skill part built 2026-12-01 (SKILL-BUILD): `/specone:build` passes the user's answer word for word as `--note` (no more `--note "answered"`) and takes the target from `specone next`'s `cli_command` (origin, `approved` unblock, or `po_review` when stale); eval `evals/build/06` checks the note, new eval `10-blocked-from-approved`.**

21. **App-based modules for PyPA `src/<pkg>/` and flat FastAPI layouts**
    (CLI-INIT-AC06, D0036 rule).
    - Why: the main package rule misses `src/<pkg>/` (PyPA src layout) and
      a flat FastAPI app whose routers sit in top-level folders, so those
      apps get `no_modules`.
    - Change: add `src/<pkg>/` as a main-package location, and for a flat
      app the top-level packages next to `main.py`.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-INIT-AC06, D0036 amendment); Accepted 2026-12-01, built (accepted-items pass).**

22. **Next.js modules only from `src/app`** (CLI-INIT-AC06).
    - Why: route folders under `pages/` / `src/pages/` (pages router) and
      `components`/`lib` give no modules.
    - Change: add `pages/` and `src/pages/` after `app/` and `src/app/`.
    - Recommended: yes for `pages/`.
    - **Accepted 2026-12-01, text changed: `pages/` and `src/pages/` (CLI-INIT-AC06, D0036 amendment); Accepted 2026-12-01, built (accepted-items pass).**

23. **Generated `stack.md` is over the context budget** (CLI-STACK-AC04,
    CLI-CONTEXT-AC04).
    - Why: a real backend's `stack.md` is about 4,500 tokens (full
      dependency table), always over `file_token_budget = 1500`, so every
      `context` call warns `file_over_budget`.
    - Change: exempt `stack.md` from the per-file budget, or write the full
      table to `stack-deps.md` (not loaded) and keep `stack.md` short.
    - Recommended: the split.
    - **Accepted 2026-12-01, text changed: the split into `stack-deps.md` (CLI-STACK-AC04); Accepted 2026-12-01, built (accepted-items pass).**
    - **Skill part built 2026-12-01 for the plan step (SKILL-PLAN: the architect gets the `stack-deps.md` path and Greps it).**
    - **Skill part built 2026-12-01 for the review step (SKILL-REVIEW: the security reviewer gets the `stack-deps.md` path).**

24. **Spec Kit files ignored without a hint** (ADOPT, not built).
    - Why: a project with `.specify/` and `specs/<n>-<name>/` gets no word
      that specone sees them until `specone adopt` ships.
    - Change: `init` warns `speckit_found` naming `specone adopt` (Step 1.4).
    - Recommended: yes, with ADOPT.
    - **Accepted 2026-12-01, text changed (CLI-INIT Constraints, `speckit_found`); Accepted 2026-12-01, built (with ADOPT: `init.py`, init-1 schema, `test_CLI_INIT_AC01_speckit_found_names_specone_adopt`).**

25. **`init` re-run without `--tools` forgets the tools**
    (INSTALL-ANY-TOOL-AC03).
    - Why: a re-run without `--tools` does not refresh or check the placed
      skills, so a stale copy after an specone update stays silent.
    - Change: record `tools = [...]` in the config and re-check them on
      every `init`.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (INSTALL-ANY-TOOL-AC03, CLI-INIT-AC03); Accepted 2026-12-01, built (accepted-items pass).**

26. **AGENTS.md section printed on every re-run** (CLI-INIT-AC03).
    - Why: when AGENTS.md exists without the `## specone` heading (the user
      merged it in their own words), init prints the whole section again
      each time.
    - Change: print it once, then a one-line reminder; or accept a
      `<!-- specone -->` marker as "has the section".
    - Recommended: the marker.
    - **Accepted 2026-12-01, text changed: the marker (CLI-INIT-AC03); Accepted 2026-12-01, built (accepted-items pass).**

27. **Front matter `status` never changes** (CLI-STATE, D0017).
    - Why: `status: draft` stays in `spec.md` while the state file says
      `done`; readers of the Markdown are misled.
    - Change: drop `status` from the template (the state file is the
      truth), or let moves update it.
    - Recommended: drop it from new specs; validate ignores it.
    - **Accepted 2026-12-01; not applied, needs one owner answer: front matter `status` is the document status (`draft`, `active`, `deprecated`, brief sections 5 and 8), not the pipeline state, and SKILL-DONE-AC01 (Step 1.6) sets it to `active` at done. Dropping it would also change CLI-VALIDATE-AC01 and AC04, CLI-WORKFLOW-AC06 and SKILL-DONE-AC01. Recommended now: keep `status` (SKILL-DONE fixes the misleading `draft`).**
    - **Closed 2026-12-01 (Phase 1 checkpoint Q4a): kept. Front matter `status` stays the document status; no spec text changes.**

28. **`specone new` owner from the OS user** (CLI-WORKFLOW-AC01).
    - Why: `owner` comes from the login name, not `git config user.name`.
    - Change: use `git config user.name` when set, else the OS user.
    - Recommended: yes.
    - **Accepted 2026-12-01, text changed (CLI-WORKFLOW-AC01); Accepted 2026-12-01, built (accepted-items pass).**
