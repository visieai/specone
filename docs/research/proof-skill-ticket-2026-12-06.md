# Self-build proof: SKILL-TICKET built with specone (2026-12-06)

A small real feature in specone itself, built with specone v0.8.0 from the
repo (`plugin/cli/bin/specone`, `plugin/skills/*`), full lane, on branch
`feat/skill-ticket` (`2ebf2f5..cd519d4`, not pushed).

## Result

- State: `done`. 2 ACs, both tested (AC coverage 1.0). No forced moves.
- Red/green: red 08:15Z, green 08:20Z; review-fix red 09:47Z, green 09:52Z;
  verify `make test` (981 tests) exit 0. `make check` passed.
- Review: 3 minor findings (task 1, spec-compliance 1, security 1). F1/F2
  fixed (one rework loop); F3 accepted by the owner, guard proposed in
  `docs/proposals/2026-12-06-ticket-markup-guard.md`.
- Spec review: 6 findings applied; AC01 split into AC01 + AC02.

## Cost

- Time: approval 08:11Z to done 10:05Z (1 h 54 min), including owner waits
  and a reviewer re-run. Spec drafting before this session is not counted.
- Tokens: 332,108 subagent tokens recorded (`metrics.json`); the
  orchestrating session's own tokens are not recorded.
- Owner questions: 3 recorded (value format, display, approval), plus 2
  review decisions (re-approve after split; F3).

## Friction (each is a candidate fix)

1. **Installed plugin was 0.4.0** while the repo is 0.8.0; the loaded skill
   used `po_review`. Worked around by following the repo's skills and CLI.
2. **Spec app `plugin` is not in `[[apps]]`** (all 13 skill specs use it):
   no app knowledge, no stack, no test command. Worked around with
   `test: make test` in front matter and `--cmd` on red/green.
3. **Stale local `main`** (upstream gone): `findings scope`, verify's spec
   sync and `map --fill` used merge base `1334bb9`, pulling in ~130 v0.8
   files. `map --fill` wrote them into `code:`/`tests:`; reverted by hand.
   Worked around with `--base 8b53b85`.
4. **Uncommitted owner files** enter the review diff and keep
   `reuse` false; reviewers had to be told to ignore them.
5. **Planner made `make skills` its own code task** (1.4), so the
   per-task review rule (2+ code tasks) applied. Not a skill/CLI mismatch
   (corrected 2026-12-06). One commit with two tasks needed two `Task:`
   trailers.
6. **`task_reviews` lost on later lens records:** the guard reads only the
   last review (`findings.py:670-673`), and recording spec-compliance or
   security rebuilt it without `task_reviews`. **Fixed** on
   `fix/task-reviews-kept` (`bcecb09`, test cites CLI-FINDINGS-AC05).
7. **Done guard needs review and verify at HEAD.** This matches
   `docs/cli-json.md:456`; `next` reports `done` once both are at HEAD. The
   re-review was caused by extra commits this run made after the review
   (`6b366d3`, `7358b43`, `769cf85`), not by a CLI inconsistency
   (corrected 2026-12-06).
8. **Concurrent session in the same repo** added test lines between my
   snapshot and commit; one line was committed by mistake and removed
   (`7358b43`).
9. **Lint was not re-run after the review fix:** `make check` failed on
   E501 in the F1/F2 test; fixed in `0538c3d`. Verify ran `make test` only,
   because app `plugin` has no `lint` key (see item 2).
10. The live eval for the done skill was skipped by design (lean testing);
   the contract tests check the skill text, not a real done run.

## Common knowledge proposal (not written)

- When a rule describes a group of inputs with one example ("non-scalar,
  such as a list"), list every member in the instruction and the tests
  (list and mapping): review findings F1/F2 found a missed mapping value.
  Source: `plugin/skills/done/SKILL.md:102`.
