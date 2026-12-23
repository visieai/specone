# Design: A full review closes a finding that was fixed before it was recorded (FIX-FIRST)

## Host plan

None.

## Approach

All of it lives in `findings.py`, around the existing `merge` and
`_keep_open` of `findings add`.

Input (AC02). `fixed` joins `INPUT_FIELDS`. An item with `"fixed": true`
is a fixed claim, checked by a new `_check_claim` instead of `_check_one`:
only `lens`, `fixed`, `same_as` and `evidence` count (other known fields
are ignored); it is refused with a `fixed` error when the run has `--task`,
`same_as` is missing, `evidence` is empty, or `same_as` does not name an
open end-review finding of this lens. `fixed` of `false` or null is a
normal finding; any other value is refused. Claims are split from the
reported findings before `merge`, so `same_as`, duplicate and location
checks see only real reports. The evidence is masked like `evidence`.

Store (AC01). `merge` sets `seen_commit` (the run's HEAD, or null) on every
new or reported finding, and pops `fix_claim` from a reported one (AC02
And). A finding without `seen_commit` uses the commit `_older_changed`
finds from `first_seen`; that `git log --before` lookup moves to a small
helper `_commit_at(root, first_seen)` used by both.

Close (AC01, AC02). The unreported-finding loop of `merge` gets a claim
step, run by a `_claims` closure built in `_add` (it knows HEAD, the lens,
`dirty` and the new `last_review`):

- a finding of this lens claimed in this run: no HEAD gives `claim needs
  git`; a `seen_commit` that is not strictly older than HEAD
  (`_strictly_older`) gives `claim at the reported commit`; a dirty run
  gives `claim dropped`; else `fix_claim` is stored. Then FINDINGS-CLOSE
  (`keep_open`) closes it at once when its code changed; else it closes
  with `fixed_by.claim: true` when `last_review.lenses` has the other lens
  at HEAD and neither lens is in `dirty_lenses`, else `claim waits for the
  other lens`;
- a finding of this lens with an old claim, not claimed again: the claim
  is removed and FINDINGS-CLOSE applies as today;
- an open finding of the other end-review lens with a claim: an end review
  of this lens at the claim's commit, clean, closes it (`claim: true`);
  any other end review drops the claim (`claim dropped`).

Task runs (`--task`) never touch claims. The skill and agents (AC03): the
reviewer agents' **Return** say to re-check each open finding at its
`file:line`, report it again when still present, and report it with
`"fixed": true`, `same_as` and evidence only when the line no longer shows
the problem; the review skill says to pass claims through the second pass
and record them. Schemas and `docs/cli-json.md` gain `fixed`,
`seen_commit`, `fix_claim` and `fixed_by.claim`. FINDINGS-CLOSE-AC01,
CLI-FINDINGS-AC01 and FINDING-SAME-AS-AC01 are amended through
`specone amend`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | `fixed` input, `_check_claim`, `seen_commit`, `fix_claim`, claim close step, `_commit_at` | FIX-FIRST-AC01, FIX-FIRST-AC02, FIX-FIRST-AC03 |
| docs/schemas/findings-1.schema.json | `seen_commit`, `fix_claim`, `fixed_by.claim` | FIX-FIRST-AC01 |
| docs/cli-json.md | input `fixed`, stored fields, claim reasons | FIX-FIRST-AC01, FIX-FIRST-AC02 |
| plugin/agents/reviewer-spec-compliance.md, plugin/agents/reviewer-security.md, plugin/skills/review/SKILL.md (+ placed copies by `make skills`) | re-check open findings, fixed claims | FIX-FIRST-AC03 |
| specs/features/findings-close/spec.md, specs/features/cli-findings/spec.md, specs/features/finding-same-as/spec.md | amends | FIX-FIRST-AC01, FIX-FIRST-AC02 |
| plugin/cli/tests/test_fix_first.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git (`merge-base --is-ancestor`, `log --before`) | 2.x | already used by `_strictly_older` and `_older_changed` |

## New dependencies

None.

## Tasks

### Phase 1: CLI
- [x] 1.1 Write failing tests: claim stored and closed by the other lens, closed at once with both lenses, change closes as today, seen_commit; claim reasons and dropped claim; input refusals; report and silence remove a claim; unclaimed rule unchanged; agent and skill text (covers: FIX-FIRST-AC01, FIX-FIRST-AC02, FIX-FIRST-AC03)
- [ ] 1.2 Fixed claims in findings add: input check, seen_commit, fix_claim, the claim close step (covers: FIX-FIRST-AC01, FIX-FIRST-AC02, FIX-FIRST-AC03; reuse: `merge`, `_keep_open`, `_older_changed`, `_strictly_older`, `_check_same_as` (plugin/cli/src/specone/findings.py), `secrets.mask_secret_values`)
- [ ] 1.3 Schemas, cli-json, reviewer agents, review skill and amends of FINDINGS-CLOSE, CLI-FINDINGS and FINDING-SAME-AS (covers: FIX-FIRST-AC01, FIX-FIRST-AC02, FIX-FIRST-AC03; reuse: the `findings/1` row (docs/cli-json.md))
