# Design: Verify checks the whole branch through a secret-safe diff (FULL-DIFF)

## Host plan

None.

## Approach

`findings scope` gets `--full`. `run` refuses it with `--base` or `--task`
(usage error, AC03). `_scope(..., full=True)` takes the base from
`_base(project, spec, None, None)`: passing no last review skips
`last_review`, so the order is the merge base on the spec's branch, then the
first matched red run (AC01). No base: a `SpeconeError` naming both (AC03).
The changed files come from `context.changed_files(project, base,
include_config=True)` (committed, uncommitted and untracked, not ignored),
filtered with `tools.not_proof_file` as the task scope does, so the spec's
folder and `.specone/` (but not `.specone/config.toml`) are left out (AC02).
Secret files are listed and kept out of the diff; the diff goes to
`.specone/state/<ID>.full.review.diff` through the existing `_diff_text` and
`_mask_config_diff`; with nothing to show the file is removed and
`diff_file` is null; `reuse` is false (AC02). The verify skill's spec sync
runs the command and handles a null `diff_file` (AC04); `make skills`
refreshes the portable copy.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | `--full` | FULL-DIFF-AC01, FULL-DIFF-AC02, FULL-DIFF-AC03 |
| plugin/skills/verify/SKILL.md (+ portable copy) | spec sync uses it | FULL-DIFF-AC04 |
| docs/cli-json.md, specs/features/skill-verify/spec.md | option, History line | FULL-DIFF-AC01, FULL-DIFF-AC04 |
| plugin/cli/tests/test_full_diff.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib (`argparse`) | 3.11+ | plugin/cli/pyproject.toml |

## New dependencies

None.

## Tasks

### Phase 1: CLI and skill
- [ ] 1.1 Write failing tests: base order, secret-free diff, config masked, empty diff, no base, option errors, verify skill text (covers: FULL-DIFF-AC01, FULL-DIFF-AC02, FULL-DIFF-AC03, FULL-DIFF-AC04)
- [ ] 1.2 Add `--full` to `findings scope` (covers: FULL-DIFF-AC01, FULL-DIFF-AC02, FULL-DIFF-AC03; reuse: `_scope` (plugin/cli/src/specone/findings.py:1579), `_base` (plugin/cli/src/specone/findings.py:1371), `not_proof_file` (plugin/cli/src/specone/tools.py))
- [ ] 1.3 Verify skill spec sync uses `--full`; `make skills` (covers: FULL-DIFF-AC04; reuse: the Spec sync step (plugin/skills/verify/SKILL.md:120))
