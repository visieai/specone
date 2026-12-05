# Proposal: clean up approved text made obsolete by the proof layer

- Date: 2026-12-01
- Status: accepted and applied (2026-12-01). All 47 items were approved by
  the owner on 2026-12-01; how each was applied is in "Applied" at the end.
- Raised by: lead engineer, from the redundancy audit of docs, plugin, evals
  and root files
- Decision asked: accept or reject this file as one batch (D0034 item 5).
  Single items can be struck out before accepting.

These items change approved text (ACs, decisions, skill behavior, the brief
or the roadmap), so they were not applied. Nothing here changes anything
until the owner accepts it. Duplicate text that changed no meaning was
already merged, and status lines were added to the decisions that later
decisions supersede; neither is repeated here.

Citations: D0031 = proof layer (no spec splitting, no parallel worktrees,
thinner plan and implement), D0032 = six use cases, D0033 = code review
product next, D0034 = stability.

## A. Project brief and roadmap

1. **Brief v0.3 framing.**
   - Change: rewrite brief section 1 to lead with the proof layer and link
     `USE_CASES.md`, mention `specone adopt` and the integrations, and bump the
     header from v0.2 (2026-11-30).
   - Reason: section 1 still describes a full idea-to-code pipeline (D0031,
     D0032).
   - Impact: brief only; no code or spec change.
2. **"Four commands" in Goal 3 and section 4.**
   - Change: "a few user commands (see USE_CASES)".
   - Reason: wrong since D0019 and D0023 (fix, secure, help); D0032 defines
     the surface by use cases.
   - Impact: brief only.
3. **Goal 5 "Safe parallelism".**
   - Change: remove the goal, or reword it as "Too-large work gets a warning
     and a suggestion to split by hand".
   - Reason: D0031 item 3 drops parallel worktrees and spec splitting.
   - Impact: brief only.
4. **Section 5 splitting and parallel work.**
   - Change: remove the `split` and `integrating` states, the `integrating`
     row in backward moves, Stage 3 "Size check and split", Stage 5 item 4
     (worktrees) and Stage 6 Integrate. Replace them with "too large → warn
     and suggest a split by hand" (the current Phase 1 behavior).
   - Reason: D0031 item 3; USE_CASES "Not for".
   - Impact: brief; check whether CLI-STATE also lists these states (a
     separate CLI-STATE proposal if so).
5. **Sections 6, 9, 10 and 12.**
   - Change: drop `specone split-graph` from the CLI table and add
     `specone adopt` and `specone verify` (use cases 3 and 6); drop the
     `spec-splitter` agent (section 9); drop the `[split]` and `[parallel]`
     config (section 10); drop the "Work vs work" and "Code vs code
     (integration)" rows (section 12).
   - Reason: D0031 items 2 and 3, D0032.
   - Impact: brief; `[split]` limits are also used by SKILL-SPEC-AC05 (see
     item 20).
6. **Stage 4 Plan and Stage 5 Implement.**
   - Change: rewrite as thin steps that defer to the host's plan when one
     exists.
   - Reason: D0031 items 3 and 4 (revised at Steps 1.5 and 1.6).
   - Impact: brief; goes with items 21 and 22.
7. **Section 18 Future direction.**
   - Change: GitHub Action first, then a hosted App, in the separate repo
     `/Users/mamun/fspec-review`; link D0033.
   - Reason: written before D0033.
   - Impact: brief only.
8. **ROADMAP Phase 2.**
   - Change: rename "Safety gates and parallelism" to "Safety gates"; remove
     `spec-splitter`, `specone split-graph`, worktree-isolated parallel
     implementers, the integration stage, and the "split" and "parallel
     safety" exit evals; decide whether `/specone:reverse` stays (see item 15).
   - Reason: D0031 item 3.
   - Impact: roadmap only.
9. **ROADMAP Phase 1 table.**
   - Change: add `specone adopt` and the first integrations to 1.4; make 1.6
     the thin plan and implement; note that focus moves to the review product
     after 1.2/1.3 and 1.4-1.7 come later.
   - Reason: D0031 items 2-4, D0033 item 1.
   - Impact: roadmap only; the step specs are revised at those steps with
     owner approval anyway.
10. **ROADMAP 1.7 fixture.**
    - Change: replace `evals/fixtures/todo-app` (does not exist) with an
      existing fixture: `evals/ab/apps/tasks-web-node` or an
      `evals/mass/fixtures/node-*` fixture. Owner picks one.
    - Reason: the path is dead.
    - Impact: roadmap and the 1.7 end-to-end run.

## B. Decisions (amendments; decision text is never rewritten)

11. **D0030 item 2, Side B.**
    - Change: decide whether the A/B benchmark compares plain prompting
      with `/specone:spec` + `/specone:build` (D0030) or host-alone with
      host-plus-specone (proposed in `docs/research/alongside.md` after D0031).
    - Reason: D0031 did not say which applies.
    - Impact: an amendment to D0030; QA-MASS-AC06 and `evals/ab/`.
12. **D0025 item 7, "the spec checker".**
    - Change: amendment saying the lead reruns `make check` and
      `specone validate` only.
    - Reason: the interim spec checker was removed in Step 1.1.
    - Impact: D0025 amendment only.
13. **D0021 item 3, "at most 7 ACs, otherwise split".**
    - Change: amendment "otherwise split by hand into separate specs".
    - Reason: D0031 drops automated splitting (status line already says
      "partly superseded").
    - Impact: D0021 amendment; goes with item 20.
14. **D0033 item 1 and D0034 item 5.**
    - Change: none; confirm that both stand (D0033 reorders steps, D0034
      freezes Phase 1 scope).
    - Reason: the two read as being in tension.
    - Impact: none if confirmed.
15. **`kb` and `reverse`.**
    - Change: confirm that `/specone:kb` and `/specone:reverse` are "Not for"
      (status lines on D0006 and D0023 now say so), and remove them from the
      roadmap (Phase 2 `/specone:reverse`, Phase 3 `/specone:kb`), brief
      section 6 "Optional" line and the specs in item 24.
    - Reason: D0032 ("anything outside the six use cases is Not for").
    - Impact: roadmap, brief, SKILL-HELP, SKILL-INIT, an eval.
16. **D0016 item 2 and D0027 item 1 scope.**
    - Change: confirm that the task checklist and one fresh agent per task
      apply only when there is no host plan (status lines now say so).
    - Reason: D0031 item 3.
    - Impact: goes with items 21, 22 and 41.

## C. Skills, agents, evals and their specs

17. **SKILL-BUILD Constraints**: remove "The `split` and `integrating` states
    are Phase 2; build will treat a `split` spec like `draft` then."
    Reason: D0031. Impact: one spec line (re-approval of SKILL-BUILD).
18. **SKILL-IMPLEMENT Constraints**: remove "Parallel worktrees are Phase 2."
    Reason: D0031. Impact: one spec line.
19. **SKILL-SPEC Constraints**: remove "Splitting a spec with the
    `spec-splitter` agent is Phase 2." Reason: D0031. Impact: one spec line.
20. **SKILL-SPEC-AC05 size limits.**
    - Change: keep as a plain "too large" warning (rename `split.*` limits)
      or drop; also `plugin/skills/spec/SKILL.md` and
      `evals/spec/07-too-large.toml`.
    - Reason: D0031, USE_CASES "Not for".
    - Impact: an approved AC, the skill and one eval.
21. **Thinner plan (Step 1.6).**
    - Change: revise SKILL-PLAN-AC02 (every template section) and AC06, the
      architect agent's full template, and `evals/plan/03`, `04`, `08`,
      `09`. Keep the version check (AC03, evals 05-06) and the
      new-dependency stop (AC04).
    - Reason: D0031 item 3.
    - Impact: SKILL-PLAN, architect agent, evals.
22. **Thinner implement (Step 1.6).**
    - Change: reconsider separate test-writer and implementer agents with one
      fresh agent per task (SKILL-IMPLEMENT-AC07, `evals/implement/11`) and
      task check-off in `design.md` (AC05). Keep red-then-green evidence
      (AC02, AC03, evals 04-06).
    - Reason: D0031 item 3.
    - Impact: SKILL-IMPLEMENT, two agents, evals.
23. **SKILL-REVIEW and D0034.**
    - Change: replace the Constraint "A second pass that verifies findings,
      and the other review lenses, are Phase 2" with D0034 item 2: two-pass
      reproduction, review only the diff since the last approved review,
      reuse results when nothing changed. Update `review/SKILL.md` step 1
      (base...HEAD diff) and the reviewer agents' `"verified": false`.
    - Reason: D0034 ("Where it is built": SKILL-REVIEW, Step 1.6).
    - Impact: SKILL-REVIEW, review skill, two agents.
24. **`kb` and `reverse` in specs.**
    - Change: remove SKILL-HELP Constraint "`kb` and `reverse` join the
      `/specone:help all` list ..." and the matching line in
      `evals/help/03-main-then-all.toml`; remove SKILL-INIT Non-goal
      "`/specone:reverse`, Phase 2", or mark both "Not for".
    - Reason: D0032. Impact: two spec lines, one eval.
25. **SKILL-HELP main commands.**
    - Change: revise SKILL-HELP-AC01 and AC02 and `help/SKILL.md` ("five main
      commands", spec-then-build pitch) to lead with the six use cases,
      including `specone verify` and `specone adopt`, when those ship.
    - Reason: D0032. Impact: two approved ACs, the help skill, evals.
26. **Plugin and marketplace description.**
    - Change: new wording in `plugin/.claude-plugin/plugin.json` and
      `.claude-plugin/marketplace.json`, for example "The proof layer for
      spec-driven development: checks by code that every acceptance
      criterion is tested, tests failed first, and nothing ships with open
      blockers."
    - Reason: D0031, D0032 positioning. Impact: two manifest strings.
27. **QA-MASS Constraints.**
    - Change: remove "Non-goal: comparing specone with plain prompting. That
      uses the pilot and the metrics (D0021)."
    - Reason: contradicts QA-MASS-AC06 (A/B benchmark, D0030).
    - Impact: one spec line.
28. **fix skill and `specone map`.**
    - Change: `fix/SKILL.md` step 1 finds the owning spec with `specone map`
      instead of `code` paths and keywords.
    - Reason: only if `2026-12-01-fspec-map.md` is accepted.
    - Impact: fix skill.
29. **Scope lock.**
    - Change: add D0034 item 3 (implement changes only the files the plan
      lists, plus their tests) to SKILL-IMPLEMENT and `implement/SKILL.md`.
    - Reason: D0034 item 3. Impact: SKILL-IMPLEMENT; interacts with items
      21 and 22.
30. **One canonical shared block per skill (audit M1, M2).**
    - Change: define "Find the CLI", the Python 3.11 check, the secret list
      and the "Finish" block once in PLUGIN-BASE (which owns "Python checked
      first", AC02); skills keep exact copies (Agent Skills stand alone) and
      a PLUGIN-BASE test checks the copies match. The secret list itself
      stays owned by CLI-PROJECT-AC03.
    - Reason: copies have drifted; plan, implement, review, verify, done and
      help have no Python check (D0023 for Finish).
    - Impact: PLUGIN-BASE spec (new AC or Constraint), a new test, six
      skills gain the Python check. (The secret lists were already made
      complete as a safe fix.)
31. **Blocked/handoff envelope (audit M3).**
    - Change: define the agent return envelope once (D0027 amendment or a
      SKILL-BUILD shared section) and pick one success word: agents return
      `"status": "done"`, while plan, implement and review expect `"ok"` and
      knowledge-curator returns `"ok"`.
    - Reason: the 7 copies disagree; D0027.
    - Impact: 7 skills, 7 agents.
32. **Fix mode in one place (audit M4).**
    - Change: keep the rule in `implement/SKILL.md` "Fix mode"; review step 5
      and verify "When a check fails" step 3 say only "hand to implement in
      fix mode".
    - Reason: written three times; SKILL-VERIFY already points to
      SKILL-REVIEW-AC04.
    - Impact: review and verify skill text.
33. **Reopen rule in one place (audit M5).**
    - Change: `fix/SKILL.md` and `verify/SKILL.md` send the user to the spec
      skill's "Reopen" route instead of repeating the state table.
    - Reason: owner is SKILL-SPEC-REVIEW-AC03.
    - Impact: fix and verify skill text.
34. **Quick-lane limits from the CLI (audit M6).**
    - Change: spec, fix, build and implement skills show only the limits
      `specone lane` names, instead of restating D0017.
    - Reason: D0017 plus `[quick]` config is the single source.
    - Impact: four skills.
35. **Knowledge drafting rules (audit M7).**
    - Change: keep the rules (source comment, reading order, token budget,
      goals never stated as fact) only in the knowledge-curator agent; define
      its output once, closing the gap where `done/SKILL.md` expects
      "proposed items as a diff, each with a source and date" but the curator
      returns a whole drafted file.
    - Reason: three copies and a contract gap (SKILL-INIT, SKILL-DONE).
    - Impact: init and done skills, curator agent.
36. **Finding fields (audit M8).**
    - Change: the finding fields live in the CLI-FINDINGS schema
      (`docs/schemas/`); agents give one example and link to it; review and
      secure skills stop restating them.
    - Reason: four copies; D0011 (finding format is a public contract).
    - Impact: two agents, two skills. Wait until the schema work in
      `docs/schemas/` lands.
37. **Product-owner checklist (audit M9).**
    - Change: the checklist lives only in `product-owner.md`; `spec/SKILL.md`
      says "use the product-owner checklist", and its inline fallback (no
      subagents) reads the agent file.
    - Reason: two copies (SKILL-SPEC-REVIEW).
    - Impact: spec skill, fallback mode.
38. **New dependency in plan vs architect (audit M10).**
    - Change: one rule in the architect return contract: either
      `new_dependencies` in an ok result (`plan/SKILL.md`) or a `blocked`
      result (`architect.md`). Owner picks.
    - Reason: the two disagree (SKILL-PLAN-AC04).
    - Impact: plan skill, architect agent.
39. **Fixture names (audit M11).**
    - Change: the fixture list lives in `evals/mass/fixtures/README.md`
      (QA-MASS); `evals/README.md` links to it; QA-MASS-AC01 and the
      scenarios use the real names (there is no `node-npm` or
      `python-fastapi`; 66 and 10 scenarios use them).
    - Reason: three lists, none matching `evals/mass/fixtures/` (D0022).
    - Impact: QA-MASS-AC01, eval scenarios. Do after the mass workflow
      lands.

## D. Root files and templates

40. **templates/AGENTS.md rule 1.**
    - Change: "write a change proposal (`changes/proposals/<date>-<slug>.md`);
      only a human reopens the spec" instead of "update the spec and get it
      approved again".
    - Reason: D0034 item 1; the template is referenced by CLI-INIT-AC02.
    - Impact: user-facing template.
41. **templates/design.md Tasks.**
    - Change: add a "host plan" variant or a pointer to the host's plan.
    - Reason: D0031 item 3 (with D0016 item 2, D0027 item 1).
    - Impact: template; Step 1.4-1.6 spec revisions.
42. **Move `templates/` to `plugin/templates/`.**
    - Change: move it so an installed plugin can reach the files that
      `plan/SKILL.md`, `done/SKILL.md` and `architect.md` point to.
    - Reason: D0028 (only `plugin/` is copied on install), D0029 (templates
      inside `plugin/`).
    - Impact: CLI-WORKFLOW design (SPEC_TEMPLATE must equal
      `templates/feature-spec.md`), brief section 15, CONTRIBUTING.md.
43. **`depends_on` in templates/feature-spec.md.**
    - Change: keep for ordering and conflicts, or remove.
    - Reason: its main user was the split graph (D0031 item 3).
    - Impact: template, CLI-VALIDATE front matter rules.
44. **.gitmodules URL.**
    - Change: switch `/Users/mamun/specone-knowledge-common` to the GitHub
      remote.
    - Reason: D0009; CI (`submodules: recursive` and the conventions.md
      check) fails on GitHub until then.
    - Impact: needs the owner's remote.
45. **Runtime files in this repo.**
    - Change: decide whether `.specone/state/*.handoff.md` (regenerated, D0027),
      `.specone/reports/` and `.specone/metrics/` are ignored or committed as
      dogfooding evidence.
    - Reason: product choice.
    - Impact: `.gitignore`.
46. **`make dist`.**
    - Change: add the `dist` target in Step 1.4.
    - Reason: D0029. Impact: Makefile (reminder only).
47. **CI calls the Makefile.**
    - Change: `.github/workflows/ci.yml` runs `make lint typecheck coverage`
      instead of repeating the recipes, with a Makefile variable for tools
      outside `.venv`.
    - Reason: the recipes are duplicated (the 90% threshold now lives only
      in `plugin/cli/pyproject.toml`).
    - Impact: CI and Makefile; a small refactor.

## Applied (2026-12-01)

Applied as written, after checking each item against the current files.
Spec changes carry a History line naming the item.

- **Applied (41):** 1-10, 12, 13, 15, 17-42, 46, 47.
- **Confirmed, no change needed (3):** 14 and 16 (both decisions stand; the
  status lines already say so) and 43 (`depends_on` kept for ordering and
  conflicts, so the template, `specone new` and CLI-VALIDATE are unchanged).
- **Not applied, need the owner (3):**
  - 11: which Side B the A/B benchmark compares is a product decision the
    item leaves open.
  - 44: the GitHub URL of `specone-knowledge-common` is not known yet.
  - 45: whether runtime files are ignored or committed is a product choice
    the item leaves open.
- **Choices made where an item offered options (lead's pick, easy to
  change):** 3 reworded, not removed; 10 `evals/ab/apps/tasks-web-node`
  (Node) plus `evals/ab/apps/notes-api-py` (Python); 20 kept as a "too
  large" warning, limits renamed to `[size]` (`max_acs`,
  `max_estimated_files`, `max_apps`), also in `specone init`'s default
  config; 22 separate agents and one fresh agent per task apply only
  without a host plan, task check-off kept; 31 one envelope in a D0027
  amendment, success word `"ok"`; 38 the architect lists new packages in
  `new_dependencies` of an `ok` result and the plan skill asks; 39
  `node-npm` became `node-npm-next` and `python-fastapi` became
  `python-requirements-pinned`.
- **Follow-up found:** CLI-WORKFLOW Constraints still mention the dropped
  `integrating` state (item 4 asked to check CLI-STATE; it has none). That
  needs its own proposal.
