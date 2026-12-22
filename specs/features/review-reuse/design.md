# Design: Reuse a spec's last review when a change does not touch its files (REVIEW-REUSE)

## Host plan

None.

## Approach

One new function in `findings.py`, `review_untouched(project, spec, commit, end, paths)`,
decides whether the files changed since a review commit leave the spec's own
files alone: no secret file (`secret_renames` plus `is_secret`), no
`.specone/config.toml`, valid `code`/`tests` entries equal to those in
`spec.md` at the commit, no path under an entry (`_folder_glob` plus a
`<entry>/` prefix for a plain entry) and none in the spec's folder except
`review.sarif`, `spec.md`, `pr.md` and `changes/*.md`. A spec with no
entries reuses only when no path is left. A new helper lists paths since a
commit with rename detection off (both paths of a rename) plus `git status`
paths (both paths of a staged rename); it returns None when `git diff`
fails. `findings scope` (no `--task`, `--full` or `--base`) calls it with
committed plus working-tree paths; `review_at_head` calls it for the
review commit and each lens commit to HEAD, after `unchanged_since`.
Rejected: a second copy of the rule in `workflow.py` (the two could
disagree). Risk: code a spec imports but does not list never forces a new
review (accepted in the spec; batch reviews read the whole diff).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/findings.py` | `review_untouched`, paths helper, scope `reuse` and text | REVIEW-REUSE-AC01, REVIEW-REUSE-AC02 |
| `plugin/cli/src/specone/workflow.py` | `review_at_head` accepts a review `review_untouched` keeps | REVIEW-REUSE-AC03 |
| `docs/cli-json.md` | `reuse` rule of `findings-scope/1` | REVIEW-REUSE-AC01 |
| `specs/features/{cli-findings,cli-workflow,done-lean}/spec.md` | History line for the amendment | REVIEW-REUSE-AC01, REVIEW-REUSE-AC03 |
| `plugin/cli/tests/test_review_reuse.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git `diff --name-only --no-renames`, `show <commit>:./<path>` | 2.x | already used by `unchanged_since` and `_spec_hashes` (workflow.py) |

## New dependencies

None.

## Tasks

- [ ] 1.1 Write failing tests for REVIEW-REUSE-AC01, REVIEW-REUSE-AC02 and REVIEW-REUSE-AC03 (covers: REVIEW-REUSE-AC01, REVIEW-REUSE-AC02, REVIEW-REUSE-AC03)
- [ ] 1.2 `review_untouched` and the paths helper (covers: REVIEW-REUSE-AC01, REVIEW-REUSE-AC02; reuse: `_folder_glob` (plugin/cli/src/specone/context.py:232), `secret_renames` (plugin/cli/src/specone/context.py:1205), `_spec_hashes` pattern (plugin/cli/src/specone/workflow.py:700))
- [ ] 1.3 `findings scope` reuse rule and text; `--base` turns reuse off (covers: REVIEW-REUSE-AC01, REVIEW-REUSE-AC02; reuse: `_scope` (plugin/cli/src/specone/findings.py:1880))
- [ ] 1.4 Done guard accepts a review `review_untouched` keeps, per lens (covers: REVIEW-REUSE-AC03; reuse: `review_at_head` (plugin/cli/src/specone/workflow.py:976))
- [ ] 1.5 `docs/cli-json.md` and History lines of the amended specs (covers: REVIEW-REUSE-AC01, REVIEW-REUSE-AC03; reuse: `findings-scope/1` row (docs/cli-json.md:52))
