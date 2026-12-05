# Proposal: Step 1.5 follow-ups

Status: accepted by the owner (2026-12-01: "accept recommendations"); each
item's outcome is in bold under it.
First raised (2026-12-01) for the owner at the Step 1.5 checkpoint
(D0034). Source: the SKILL-SPEC build (design
`specs/features/skill-spec/design.md`, "Open questions for the owner" and
"Build notes"). Nothing here was built; each item touches approved AC text,
an approved spec's front matter or adds CLI behavior, so it waits for the
owner. Each has a recommended answer.

1. **Size check in the CLI** (SKILL-SPEC-AC05, CLAUDE.md rule 7).
   - Why: no CLI command compares a spec with `[size]`; the skill counts
     ACs and apps in prose, and estimated files is the model's guess.
   - Change: an additive `size` result in `specone.lane/1`
     (`exceeded_size: [{limit, max, actual}]` for `size.max_acs` and
     `size.max_apps`, plus an optional `--estimated-files N` for
     `size.max_estimated_files`), never a refusal. The skill then shows
     those rows instead of counting.
   - Recommended: yes, as a new CLI-WORKFLOW AC (additive schema field).
   - **Accepted 2026-12-01, text changed (new CLI-WORKFLOW-AC07); Accepted 2026-12-01, built (accepted-items pass).**

2. **Knowledge before the spec has an ID** (SKILL-SPEC-AC03).
   - Why: `specone context` needs a spec ID, so the skill picks its own
     pre-draft file list (`product.md`, `stack.md`, `domain.md`,
     `conventions.md`, `architecture.md` when a component is named,
     `apps`-mode modules by name). `stack.md` exists (written by `specone
     init` / `stack detect`), so the "stack knowledge file" part of the
     design's question is settled.
   - Change: `specone context --app <name> --json` without an ID returns the
     same list, and the skill reads what it returns.
   - Recommended: yes, later (no behavior gap today; it moves a fixed list
     from prose to code).
   - **Accepted 2026-12-01: later (nothing built now).**

3. **Questions asked before `specone new`** (SKILL-SPEC-AC01).
   - Why: `specone metrics add` needs a spec ID, and `spec.md` must not
     exist before the last answer, so the skill holds its questions and
     records them right after `specone new`. If the user stops before the
     spec is created, those questions are not in metrics.
   - Recommended: keep it as built; no CLI change.
   - **Accepted 2026-12-01: kept as built (no change).**

4. **Tracing the skill evals** (SKILL-SPEC front matter `tests:`).
   - Why: `tests: [evals/spec/]` is a folder entry that traces nothing
     (same as SKILL-INIT, SKILL-HELP and PLUGIN-BASE). `specone validate
     SKILL-SPEC --require-tests` passes through
     `plugin/cli/tests/test_skill_spec.py`, which cites every AC.
   - Change: move the `dir/` to `dir/**` rewrite into trace (CLI-MAP
     Risks), or add `plugin/cli/tests/test_skill_spec.py` to the spec's
     `tests:`.
   - Recommended: the trace rewrite, once, for every skill spec.
   - **Accepted 2026-12-01, text changed: the trace rewrite (CLI-TRACE Constraints); Accepted 2026-12-01, built (accepted-items pass).**

5. **"At most 7 ACs" writing rule** (SKILL-SPEC-AC05 vs. the draft skill).
   - Why: the draft skill told the model to write at most 7 ACs, which made
     the AC05 warning "more than `size.max_acs` ACs" unreachable. It was
     replaced by "write the ACs the idea needs; the size check warns".
   - Recommended: confirm (built this way; no AC text changed).
   - **Accepted 2026-12-01: confirmed as built.**

6. **Obvious defaults are written, not asked** (SKILL-SPEC-AC01).
   - Why: a live run of eval 02 asked 4 questions for a clear idea. The
     skill now asks only when the answer changes an AC and there is no
     safe default, and lists the defaults it chose under Constraints and
     non-goals, where the product-owner review and approval see them.
   - Recommended: confirm (built this way; it is how AC01's "at most one
     question" can hold for a clear idea).
   - **Accepted 2026-12-01: confirmed as built.**

## SKILL-SPEC-REVIEW build (2026-12-01)

Source: the SKILL-SPEC-REVIEW build (design
`specs/features/skill-spec-review/design.md`, "Open questions for the
owner" and "Build notes"). Nothing here was built beyond the design.

7. **Stale `review-request.md`** (SKILL-SPEC-REVIEW-AC02, AC03).
   - Why: `specone approve` leaves `review-request.md` in place, so a spec
     that went to a developer, was approved and is later reopened shows
     `developer_review` in `specone status` at once.
   - Change: `specone approve` renames it to `review-request.done.md` (or
     records it in the history and deletes it). New CLI-APPROVE AC.
   - Recommended: yes, rename (keeps the reviewer's notes). Until then the
     skill leaves the file alone.
   - **Accepted 2026-12-01, text changed: rename (new CLI-APPROVE-AC05); Accepted 2026-12-01, built (accepted-items pass).**

8. **Reopen from `blocked` or `cancelled`** (SKILL-SPEC-REVIEW-AC03).
   - Why: AC03 names every other state but not these two.
   - Built: no move; the skill shows the state, the CLI's `allowed` moves
     and the one `specone next` step.
   - Recommended: keep it as built; for `cancelled`, the next step is a
     new spec. Add it to AC03 only if the owner wants it specified.
   - **Accepted 2026-12-01: kept as built (AC03 unchanged).**

9. **Spec `tests:` entry for SKILL-SPEC-REVIEW** (front matter, not AC
   text).
   - Why: `tests: [evals/spec-review/]` traces nothing (item 4).
     `specone validate SKILL-SPEC-REVIEW --require-tests` passes through
     `plugin/cli/tests/test_skill_spec_review.py`, which cites every AC.
   - Recommended: the same answer as item 4 (the trace rewrite, once).
   - **Accepted 2026-12-01, text changed: same as item 4 (CLI-TRACE Constraints); Accepted 2026-12-01, built (accepted-items pass).**

10. **`specone validate <unknown ID>` is not `specone.error/1`**
    (SKILL-SPEC-REVIEW-AC04).
    - Why: the design assumed `specone.error/1`; the CLI returns
      `specone.validate/1` with one `unknown_spec` error (no file, no line)
      and exit 1, while `specone state get` returns `specone.error/1`.
    - Built: `/specone:validate` handles both (one line, nothing changed).
    - Recommended: keep the CLI as it is (the issue list is the validate
      contract); no change.
    - **Accepted 2026-12-01: CLI kept as it is (no change).**

11. **Eval 11 cannot see a refused `approve`** (SKILL-SPEC-REVIEW-AC02).
    - Why: the skill clears open questions before it asks who approves
      (the design), so `specone approve` is not refused in a good run. The
      scenario checks the order (question answered before `approve`), no
      `--force`, no open item left, and the final `approved` state; the
      refusal itself is covered by the unit test
      `test_SKILL_SPEC_REVIEW_AC02_open_question_blocks_approve`.
    - Recommended: confirm.
    - **Accepted 2026-12-01: confirmed.**

## Step 1.5 review follow-ups (2026-12-01)

Source: the Step 1.5 reviews (spec-coverage, plugin-docs, ux). Every other
finding was fixed in skill text, eval scenarios and `evals/README.md`
(CHANGELOG, Unreleased). These items change approved AC text or another
spec's built CLI behavior, so they wait for the owner.

12. **`specone next` for `po_review` skips the review** (CLI-CONTEXT; ux 2).
    - Why: for a spec in `po_review` without `review-request.md`, `next`
      gives `specone approve <ID> --by <name>`. A user who stops between the
      draft and approval is told to approve directly, which skips the
      product-owner review and the open questions. The skill must show
      that step (Finish never makes up another).
    - Change: return `command: /specone:spec <ID>` for that case and keep
      `specone approve ...` as `cli_command` (as `draft` already does).
    - Recommended: yes, as a CLI-CONTEXT change (no schema change).
    - **Accepted 2026-12-01, text changed (CLI-CONTEXT Constraints); Accepted 2026-12-01, built (accepted-items pass).**

13. **`developer review` reason reads backwards** (CLI-CONTEXT; ux 11).
    - Why: "a developer asked for a review of the spec"; it is the user
      who asked a developer. The skill shows it verbatim.
    - Change: "the spec waits for a developer to review and approve it".
    - Recommended: yes (one string, with item 12).
    - **Accepted 2026-12-01, text changed (CLI-CONTEXT Constraints); Accepted 2026-12-01, built (accepted-items pass).**

14. **"With an offer to run it" on the developer route**
    (SKILL-SPEC-REVIEW-AC02; ux 1).
    - Why: on the developer route `specone next` gives the developer's
      `specone approve` command. Offering to run it would self-approve the
      spec the user just sent away, against "never run `specone approve` on
      this route".
    - Built: Finish shows that command as the one the developer runs and
      does not offer to run it.
    - Change: add to AC02 "(on the developer route, the command is shown
      as the developer's, without an offer to run it)".
    - Recommended: yes, confirm as built.
    - **Accepted 2026-12-01, text changed (SKILL-SPEC-REVIEW-AC02); the behavior was already built.**

15. **`maxTurns` on every specone agent** (plugin-docs 4).
    - Why: `product-owner` now has `maxTurns: 60` (the docs list the field
      and plugin subagents keep it); the other six agents (drafts for later
      steps) still rely on the prose limit.
    - Recommended: add `maxTurns` to each agent when its step is built.
    - **Accepted 2026-12-01: `maxTurns` is added to each agent when its step is built (Step 1.6 agents).**
    - **Built 2026-12-01 for the review step: `reviewer-spec-compliance` and `reviewer-security` have `maxTurns: 60` (SKILL-REVIEW).**
    - **Built 2026-12-01 for `architect` (SKILL-PLAN); the other Step 1.6 agents get it when their step is built.**
    - **Built 2026-12-01 for `test-writer` and `implementer` (SKILL-IMPLEMENT).**
    - **SKILL-FIX (2026-12-01): `/specone:fix` adds no agent of its own (it runs the build steps' agents), so nothing to add.**

16. **`turn = 1` in drafts of later steps** (spec-coverage 4).
    - Why: `evals/help/05` uses `turn` as the README defines it (reply to
      the first `say`, now written out). `evals/build/06-blocked-asks`
      checks a mid-run question with `turn = 1`, which points at the last
      turn.
    - Recommended: use `answered_by = '(?i)semicolon'` there when Step 1.6
      builds SKILL-BUILD (not touched now: later step).
    - **Accepted 2026-12-01: `answered_by = '(?i)semicolon'` in `evals/build/06` when Step 1.6 builds SKILL-BUILD.**
    - **Accepted 2026-12-01, built** (SKILL-BUILD, Step 1.6: `evals/build/06-blocked-asks.toml`; test `test_SKILL_BUILD_AC02_eval_06_uses_answered_by`).
    - **Accepted 2026-12-01, built** (same style in SKILL-FIX, Step 1.6: `evals/fix/02-several-owners.toml` checks the pick question with `answered_by`; test `test_SKILL_FIX_AC01_every_ac_has_a_scenario`).

## Step 1.5 end-to-end check (2026-12-01)

Source: an end-to-end check that followed the skill text by hand. The
skill-text bugs were fixed (CHANGELOG, Unreleased). This item needs
approved AC text changed, so it waits for the owner.

17. **A spec blocked from `approved` cannot return** (CLI-STATE-AC02,
    CLI-APPROVE-AC01).
    - Why: CLI-STATE-AC02 allows `blocked` to go back only to the state it
      came from (`approved`) or `cancelled`. CLI-APPROVE-AC01 makes
      `specone state set <ID> approved` exit 1 "with or without `--force`",
      and `specone approve` exit 1 for a spec not in `po_review`. So the
      only way out is `cancelled`. `specone state set` lists `approved` in
      `allowed`, `specone context` lists it in `allowed_next`, and
      `specone next` gives `cli_command: specone state set <ID> approved ...`,
      which is refused (`use_approve`, not forceable). Repro: approve a
      spec, `state set <ID> blocked --question q`, then try either command.
    - Change (recommended): (a) CLI-APPROVE-AC01 gains "except a spec
      returning from `blocked` to `approved` whose approval is not stale:
      that move is an unblock, not an approval"; (b) CLI-STATE-AC02 also
      allows `blocked` to `po_review` (a rework move that clears the
      approval, CLI-APPROVE-AC02), so a spec whose ACs changed while
      blocked can be approved again. Built test-first in `state.py`
      (`_run_set`, `allowed_moves`) and `approve.py` (`_use_approve_guard`,
      `reapprove_hint`).
    - Alternative: refuse `blocked` from `approved` (the spec is not yet
      being worked on; reopen it instead). Changes CLI-STATE-AC02 too.
    - Until then: `/specone:spec <ID>` on a blocked spec makes no move and
      shows `allowed_next` from `specone context` and the one next step.
    - **Accepted 2026-12-01, text changed: options (a) and (b) (CLI-APPROVE-AC01, CLI-STATE-AC02, brief section 5); Accepted 2026-12-01, built (accepted-items pass).**
