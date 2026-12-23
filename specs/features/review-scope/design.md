# Design: Review diff holds only the spec's own files (REVIEW-SCOPE)

## Host plan

None.

## Approach

In `_scope`, the default mode (no `--task`, no `--full`) passes its changed
files (renames of secret files added, as today) through a new
`_kept_files(project, spec, base, changed)` in `findings.py`, which returns
the kept files and the left-out count (AC01, AC02). `secret_files` is still
computed from every changed file (HARDENING-AC01); `changed_files` and the
diff use the kept files only. `left_out` is 0 for `--task` and `--full`
(AC03), and `reuse`, `sync_reuse`, `base` and `open_findings` keep their
code paths.

`_kept_files` keeps a file by the AC02 marks:

- under B's `code`/`tests` entries (`_entry_matcher`, REVIEW-REUSE) or in
  B's spec folder; `.specone/config.toml`; a file an open finding of B names;
- uncommitted or untracked (`context._status_paths`);
- the files of commits found by two `git log --no-renames --name-only -z
  --relative` calls: `-n 2000 HEAD` (a subject scope naming B) and
  `--cc <base>..HEAD` (a subject with no scope or a scope naming no known
  spec; a merge's combined-diff files, its own conflict fixes);
- a file whose content (at most 8 MB, never a secret file) names one of B's
  AC IDs by `trace.find_ac_refs`.

Subject scopes are parsed like `task_range` (`type(scope)!?: `), split on
`, `, matched with case ignored against the IDs from `load_specs`. Any failed
git call, no HEAD, no base, or an empty, absolute or `..` entry keeps every
file (`left_out` 0). The text adds `<n> file(s) left out: changed only by
other specs' commits` when `left_out` > 0. The review skill tells the user
that count. REVIEW-REUSE-AC01's `changed_files` clause is amended through
`specone amend`.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/findings.py | `_kept_files`, `left_out` | REVIEW-SCOPE-AC01, REVIEW-SCOPE-AC02, REVIEW-SCOPE-AC03 |
| docs/schemas/findings-scope-1.schema.json, docs/cli-json.md | `left_out` | REVIEW-SCOPE-AC01 |
| plugin/skills/review/SKILL.md (+ placed copy) | one line on `left_out` | REVIEW-SCOPE-AC03 |
| specs/features/review-reuse/spec.md | AC01 amend | REVIEW-SCOPE-AC01 |
| plugin/cli/tests/test_review_scope.py | tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| git (`log --cc --name-only -z`) | 2.x | run in this repo |

## New dependencies

None.

## Tasks

### Phase 1: CLI and skill
- [ ] 1.1 Write failing tests: kept and left-out files, text line, secret files, each keep rule, several scopes, git failure, other modes, skill line (covers: REVIEW-SCOPE-AC01, REVIEW-SCOPE-AC02, REVIEW-SCOPE-AC03)
- [ ] 1.2 Keep only the spec's files in the default scope (covers: REVIEW-SCOPE-AC01, REVIEW-SCOPE-AC02, REVIEW-SCOPE-AC03; reuse: `_scope`, `_entry_matcher`, `task_range`'s subject rule (plugin/cli/src/specone/findings.py), `find_ac_refs` (plugin/cli/src/specone/trace.py), `_status_paths` (plugin/cli/src/specone/context.py))
- [ ] 1.3 Review skill tells the `left_out` count; `make skills`; schema and cli-json (covers: REVIEW-SCOPE-AC01, REVIEW-SCOPE-AC03; reuse: the scope step (plugin/skills/review/SKILL.md))
