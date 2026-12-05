# Step 1.7 follow-ups (review and E2E)

Status: decided 2026-12-01 at the Phase 1 exit checkpoint. The owner
accepted every recommendation ("accept recommendations and continue with
workflow"); each item ends with a bold **Outcome** line. Spec text changes
carry a History line "Changed by owner-accepted recommendation"; the code
items are built in Step 1.7b. From the Step
1.7 read-only review and the Python, Node and tools E2E runs (2026-12-01).
Each item needs an owner decision because it changes frozen AC text, a
public JSON contract or product behaviour. The review fixes that needed no
such change are already built (see CHANGELOG, "Fixed (Step 1.7 review)").

## Setup for new users

1. **`specone init --app name=path` on an existing config adds nothing**
   (review 4, Python E2E bug 2). CLI-INIT-AC03 makes the config
   create-only, so the output says only "skipped .specone/config.toml" and
   `stack detect --app <name>` then says "unknown app". Recommendation:
   change CLI-INIT-AC03 so `--app` on an existing config appends each
   missing `[[apps]]` block (name, path, detected commands) and lists the
   config as updated; existing lines never change. Smaller option: a
   warning `app_not_added` with the TOML to paste.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-INIT-AC03: `--app` on an existing config appends each missing `[[apps]]` block); code to build.**
2. **The init skill proposes `python -m unittest` without checking that
   `python` exists** (review 5, Python E2E bug 3). On macOS only `python3`
   exists, so the red run exits 127. SKILL-INIT-AC01 names the exact
   command. Recommendation: change SKILL-INIT-AC01 (and better: let `specone
   stack detect` pick it, CLAUDE.md rule 7) to propose the interpreter that
   answers `--version`, `python3` first on POSIX.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-STACK-AC02 reports `interpreter`; SKILL-INIT-AC01 proposes only an interpreter that answers `--version`); code to build.**
3. **A stdlib-only Python package is not detected, and the init skill has
   no step for `no_apps`** (review 14, Python E2E bug 1). Recommendation:
   detect a top-level folder with `__init__.py` plus a `tests/` folder of
   `test_*.py` as a Python app (CLI-INIT-AC01 / CLI-STACK change), and add
   a SKILL-INIT step: on `no_apps`, ask for the app name and path, then run
   `specone init --app name=path` (needs item 1).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-INIT-AC01 detects a stdlib package with `tests/`; CLI-STACK-AC02 suggests `<interpreter> -m unittest`; SKILL-INIT-AC01 asks for the app on `no_apps`); code to build.**
4. **Init detection picks the folder name, `kind: other`, no package
   manager** (Node E2E U8). The app is named after the folder (`node`), not
   package.json `name`; a `node:http` server is `other`; `package_manager`
   is null although the test command is `npm test`. Recommendation: use
   package.json `name` (slugged) as the default app name, add `node:http` /
   `http.createServer` to the server signals, and report `npm` when the
   test command is `npm test` and no lockfile names another manager.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-INIT-AC01 package.json `name` as a slug; CLI-STACK-AC03 `npm` when nothing names another manager; CLI-STACK-AC06 `node:http` server signal); code to build.**

## Next step and metrics

5. **Project-level `specone next` keeps suggesting `adopt` after adoption**
   (review 10). CLI-CONTEXT-AC07's test asserts `adopt` when only generated
   specs exist. Recommendation: when adopted specs exist, return `prove`
   with `specone validate --require-tests` (and the host check); keep `adopt`
   only when `specone adopt --check` would change something.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-CONTEXT-AC07: `adopt` only when there are no specs or `adopt --check` would change something, else `prove`); code to build.**
6. **Questions are undercounted in metrics** (Node E2E U3, Python E2E 9).
   Only the spec skill records questions; the init, approval, review
   decisions and done knowledge questions are never recorded (5 recorded,
   14 asked). This lowers the A/B "questions" number (QA-MASS-AC06).
   Recommendation: one rule in every skill that asks the user ("record each
   question with `specone metrics record ... --question`"), with a skill test
   per skill.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (PLUGIN-BASE-AC06 and a new shared block `record-question`; the command is `specone metrics add <ID> --question`, the real name); code to build. `/specone:init` has no spec ID yet, so its questions are not recorded.**
7. **`specone metrics` alone errors; no project summary** (Node E2E U4).
   Recommendation: a Phase 2 `specone metrics` (no action) project summary;
   make `metrics record` after done not rewrite the summary (the metrics
   file is dirty after the final commit).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-METRICS Constraints: a repeated `record` with nothing new leaves the file unchanged); code to build now; the project summary is Phase 2 (ROADMAP).**
8. **"Who approves?" is asked although the config answers it** (Node E2E
   U5, `reviewers.spec = "self"`). Recommendation: the spec skill reads the
   reviewers config and asks only when it is unset.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (SKILL-SPEC-REVIEW-AC02: asks who approves only when `reviewers.spec` is unset); code to build (spec skill).**

## Build flow

9. **Done never fills `code:` and `tests:` in the spec front matter**
   (Python E2E 4). So `specone map` cannot find the owner of files a spec
   built, and `/specone:fix` always makes a new spec. Recommendation: a CLI
   helper (rule 7) that fills `code:`/`tests:` from the spec's branch diff
   at done, called by the done skill (SKILL-DONE change).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (new CLI-MAP-AC05 `specone map --fill <id>`; CLI-MAP-AC04 read-only without `--fill`; SKILL-DONE-AC01 calls it); code to build.**
10. **The review base is the first red run's commit, which already holds
    the tests** (Python E2E 5). The review diff never shows the test files,
    and the base was taken from an invalid red run (exit 127, `matched:
    false`). Recommendation: base the review on the merge base with the
    main branch (fall back to the first *matched* red run); CLI-FINDINGS
    change.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (SKILL-REVIEW Constraints: base order `--base`, last review, merge base, first matched red run); code to build.**
11. **`specone lane <ID> quick --estimated-files N` ignores N for
    `quick.max_files`** (Python E2E 6). CLI-WORKFLOW checks max_files only
    from the branch diff (`--check`). Recommendation: when
    `--estimated-files` is given, also check it against `quick.max_files`
    before the lane is set.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-WORKFLOW-AC02: `--estimated-files` checked against `quick.max_files`); code to build.**
12. **`stack detect --test-command X` without `--replace` returns
    `command: X` with `action: kept`** (Python E2E 7). `command` shows the
    requested command, not the one in use (`previous`). This is the
    `specone.stack/1` contract. Recommendation: return the command in use as
    `command` and the request as `requested` (a schema change; minor).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-STACK-AC07: `command` is the command in use, `requested` the request; `specone.stack/1` minor change); code to build.**
13. **Config changes made during a build stay on that spec's branch**
    (Python E2E 8). The test-command fix stayed on `specone/note-important`,
    so a fix branch from main had the broken command again.
    Recommendation: the skills that change `.specone/config.toml` tell the
    user to commit that change on the main branch (or a separate small PR).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (SKILL-IMPLEMENT, SKILL-VERIFY and SKILL-SECURE Constraints); code to build (skill text).**
14. **The implement step leaves specone files dirty** (Node E2E U9).
    Implement commits code but never `.specone/state`, `.specone/metrics` or
    `review.sarif`. Recommendation: decide one rule (D0034 cleanup item 45
    is the same question): commit specone runtime files with the code, or
    ignore them all.
   **Outcome: Accepted 2026-12-01, but the item asks for one rule and names none (the same open question as cleanup item 45), so it still needs the owner's pick. Lead's recommended answer: commit `.specone/state/<ID>.json`, `.specone/metrics/<ID>.json` and `review.sarif` with the code in each step's commit (CI already reads the state files, README "CI"), and keep regenerated files ignored (`*.lock`, `state/*.review.diff`, plus `state/*.handoff.md`). Nothing built until the owner picks.**
15. **The change-note suffix (`-2`, `-3`) lives only in the done skill
    prompt** (review 12). Picking a free file name is deterministic (rule
    7). Recommendation: a Phase 2 CLI helper that returns the next free
    change-note path; the skill calls it.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); Phase 2, folded into the CLI-PR spec (ROADMAP); nothing built now.**
16. **Front matter `status` stays `draft` after `specone approve`** (Node
    E2E U6). Q4a kept `status` as document status, so this is by design.
    Recommendation: no change now; show the workflow state next to it in
    `specone status` text.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); front matter `status` unchanged; text changed (CLI-WORKFLOW-AC06: the text output shows the workflow state next to `status`); code to build.**
17. **`specone context <ID> --task` lists only the code file** (Node E2E
    U7). It leaves out the existing tests and test helpers a test-writer
    needs, and `modules/routes.md` in apps mode. Recommendation: add the
    test files that cite the task's ACs and the app's test helpers to
    `files`, and include module knowledge files in apps mode.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-CONTEXT-AC04: task `files` add the tests that cite its ACs, the app's test helpers and, in `apps` mode, module files); code to build.**
18. **A finding that was accepted must be asked about again** (Node E2E,
    report cut off before U1-U2). An accepted finding cannot simply stand,
    and F2 stayed `accepted` after the code was removed (closed statuses
    never become fixed). Recommendation: re-check against the full Node
    report before deciding; likely let `accepted` stand without a new
    question.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint) as "re-check first". The full Node report is not on disk (it stopped before U1-U2), so the code pass reproduces it: a review with an accepted finding, then a second review. No AC text changed. Recommended answer if it reproduces: an `accepted` finding stands without a new question.**
   **Outcome 2026-12-05 (checkpoint, owner: "Approve, reproduce first"): not reproduced; already the behavior.** A second review that reports the same finding again keeps it `accepted`: `findings add` merges it into the accepted entry (`merge` in `findings.py`, `CLOSED`), it is not in `added` and never reopened, and the review skill asks only about open findings (step 4). `test_SKILL_REVIEW_AC04_merge_keeps_accepted` covers exactly this (review, accept, review twice more) and passes. F2 staying `accepted` after its code was removed is by design: closed statuses are never marked fixed (D0034). No change.

## Safety and data

19. **Generic secret masking covers only quoted values** (review 13).
    Unquoted `PASSWORD=hunter2hunter` (`.env` style) and YAML `password:
    abcdefgh123` are written as they are. Recommendation: extend
    CLI-FINDINGS-AC04 to unquoted values of 8+ characters up to the end of
    the line or whitespace (the linear matcher from review fix 1 supports
    this).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); text changed (CLI-FINDINGS-AC04 also masks unquoted values of 8 or more characters); code to build.**
20. **`adopt --check` fails on any source edit, even moved lines**
    (review 7). The README text now says so (fixed). Recommendation: keep
    the behaviour (line numbers help reviewers); revisit only if teams
    complain.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); behaviour kept; the README already says so. No change.**
21. **`specone adopt --app X` with no paths keeps recorded apps silently**
    (review 3 follow-up). The fix keeps them; a warning `app_kept` would
    add a code to the `specone.adopt/1` warnings enum. Recommendation: add
    the `app_kept` warning in Phase 2 with a schema minor bump.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); Phase 2 (ROADMAP), with a `specone.adopt/1` minor bump then; nothing built now.**
22. **`approve` stores the real `git config` name and email** in
    `.specone/state/<ID>.json` (Python E2E 11), even when commits use another
    identity. Recommendation: keep (it is the approver's identity), and
    say so in the README privacy note.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); behaviour kept; README privacy note added.**
23. **The green run was accepted with `dirty: true`** (Python E2E 10). By
    design (implement commits after green). Recommendation: no change.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); no change.**

## Tools

24. **Strict `skills-ref validate` rejects `argument-hint`** (tools E2E
    B4). PLUGIN-BASE Constraints (D0028) keep host fields until a tool is
    seen rejecting them; no tool rejected them. Recommendation: keep, and
    note in the README that strict `skills-ref` flags these two fields.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); `argument-hint` kept; README note added.**
25. **Two docs links in `tools.py` redirect** (tools E2E B6): codex skills
    to learn.chatgpt.com, cursor skills to docs.grok.com. Folders are still
    right. Recommendation: update the URLs and `CHECKED` date at the next
    docs check (data only).
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); code (data) item: after a docs check, update the two URLs and the `CHECKED` date in `tools.py` and `docs/research/plugin-formats.md`.**
26. **Clones without symlinks show deleted links after init** (tools E2E
    B7, `core.symlinks=false`): `git status` shows ` D .agents/skills/...`;
    `git add -A` would replace the links with copies. Recommendation: a
    README note and an init warning when the repo has
    `core.symlinks=false`.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); README note added; text changed (INSTALL-ANY-TOOL Constraints: init warns `symlinks_disabled`); code to build.**
27. **`codex debug prompt-input`** could check by script that Codex loads
    `.agents/skills/specone-*` and AGENTS.md. Not run (needs the owner's
    OK; it may call a model). Recommendation: check its docs first; run
    once if it is local only.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); lead item: read the `codex debug prompt-input` docs first and run it once only if it is local (no model call). No AC text.**

## Harness notes (not specone bugs)

- The E2E setup `rsync --exclude build` also drops `plugin/skills/build`;
  use `--exclude /build`.
- Two agents shared one frozen copy and raced; give each E2E agent its own
  copy.
