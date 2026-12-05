# Design: Map a pull request to specs and ACs (REVIEW-MAP)

## Host plan

None.

## Approach

`build_map` turns base, head and the diff into a `ReviewMap`
(`review/ARCHITECTURE.md`, Mapping) with no LLM. `Git.fetch` gets base and
head; `workspace.materialize` writes each tree as plain files from git
objects (`ls-tree` + `cat-file --batch`; regular blobs only, no checkout,
hooks or attribute filters). specone runs on each tree through `SpeconeCli`
(`--root <tree> ... --json`).

- **Changed code (AC01):** `specone map --json <files>` on head; when specone
  has no `map` command (decided 2026-12-01), `specdoc` reads each spec's
  front matter `code:`/`tests:` and `globs.match` does the matching. A
  touched spec lists all its ACs and gets the hunks of its matched files.
- **Test links (AC02):** `specone trace --json` on base and on head; for
  each AC, test files gained (head minus base) and lost (base minus head).
  Both always run: the head trace also gives `tested_at_head`, which the
  `ac-tested` check needs on every run.
- **Changed specs (AC03):** `specdoc.parse_acs` on the base and head text
  of each changed `spec.md`; added, changed (AC hash differs) and removed
  IDs with both hashes. `approved_on_base`: `specone state get <id> --json`
  on the base tree has `approval.ac_hashes[<AC ID>]`. `approval_stale`:
  `specone validate --json` on the head tree has that issue code for the
  spec.
- **Not covered (AC04):** changed paths matched by no spec, minus the skip
  globs of AC04 (a constant tuple in `mapping.py`), sorted, once.
- **Format problems (AC05):** error issues from head `validate` grouped
  by spec ID; mapping of the other specs goes on.
- **Exact (AC06):** sorted lists and keys everywhere; `ReviewMap.to_json`
  is canonical; no `LlmClient` is passed to the mapping step at all.

Rejected: `git worktree`/checkout of the pull request (runs hooks and
filters; FORK-SECURITY-AC05); an LLM guess for unmapped files (spec
constraint); importing specone (specone D0011).

Risks: specone prints no head AC hashes, so `specdoc.ac_hash` copies the
documented CLI-APPROVE rule; a contract test compares it with hashes that
real `specone approve` wrote (task 1.6), and we ask specone to expose
`ac_hashes` in `specone map --json`. specone's glob semantics must match
ours: `globs.py` is tested on specone's own glob examples. The real-specone
contract tests run when `SPECONE_EXE` is set (locally now, in CI once specone
is installable).

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/gitcmd.py` | `Git`: fetch, merge-base, diff, ls-tree, cat-file | REVIEW-MAP-AC01, REVIEW-MAP-AC02, REVIEW-MAP-AC03 |
| `review/src/specone_review/workspace.py` | `materialize(git, sha, dest)` | REVIEW-MAP-AC02, REVIEW-MAP-AC03 |
| `review/src/specone_review/diff.py` | `parse_diff`, `changed_lines` | REVIEW-MAP-AC01 |
| `review/src/specone_review/globs.py` | `match(pattern, path)` with `**` | REVIEW-MAP-AC01, REVIEW-MAP-AC04 |
| `review/src/specone_review/specdoc.py` | Front matter, AC sections, `ac_hash` | REVIEW-MAP-AC01, REVIEW-MAP-AC03 |
| `review/src/specone_review/specone_cli.py` | `SpeconeCli` and `subprocess_runner` | REVIEW-MAP-AC01, REVIEW-MAP-AC02, REVIEW-MAP-AC03, REVIEW-MAP-AC05 |
| `review/src/specone_review/mapping.py` | `ReviewMap`, `build_map`, skip globs | REVIEW-MAP-AC01, REVIEW-MAP-AC02, REVIEW-MAP-AC03, REVIEW-MAP-AC04, REVIEW-MAP-AC05, REVIEW-MAP-AC06 |
| `review/src/specone_review/summary.py` | Not-covered list and format errors in the summary | REVIEW-MAP-AC04, REVIEW-MAP-AC05 |
| `review/tests/test_review_map.py` | Tests (temp git repos, fake specone runner) | REVIEW-MAP-AC01, REVIEW-MAP-AC02, REVIEW-MAP-AC03, REVIEW-MAP-AC04, REVIEW-MAP-AC05, REVIEW-MAP-AC06 |
| `review/tests/support/fake_specone.py` | Fake `Runner` with canned specone payloads | REVIEW-MAP-AC01, REVIEW-MAP-AC02 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `subprocess.run` (list argv, `timeout`, `check=False`) | Python 3.11+ stdlib | Python docs |
| `git ls-tree -r -z`, `git cat-file --batch`, `git diff --no-ext-diff --no-textconv -M`, `git merge-base --is-ancestor` | git 2.x on GitHub runners | git docs |
| `specone validate/trace/state get/stack detect --json` | specone schemas `validate/1`, `trace/1`, `state/1`, `stack/1` | `docs/schemas/` |
| `specone map --json` | specone schema `map/1` (shipped in the local specone) | `docs/schemas/map-1.schema.json`; front-matter fallback kept for older specone |
| specone AC hash rule | CLI-APPROVE design | `specs/features/cli-approve/design.md` in specone |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests: a change to a file matching LOGIN's `code:` lists LOGIN and all its ACs with the hunks; with `map` available its result is used, without it the front matter gives the same result (covers: REVIEW-MAP-AC01)
- [x] 1.2 Implement `diff.py`, `globs.py`, front matter in `specdoc.py`, `SpeconeCli.map` and the mapping of changed files (covers: REVIEW-MAP-AC01)
- [x] 1.3 Write failing tests: adding, changing and deleting a test file runs trace on base and head and lists each AC that gained or lost a test with the files (covers: REVIEW-MAP-AC02)
- [x] 1.4 Implement `gitcmd.py`, `workspace.materialize` (regular blobs only; symlinks skipped) and the test-link diff (covers: REVIEW-MAP-AC02)
- [x] 1.5 Write failing tests: a changed `spec.md` lists added, changed and removed ACs with base and head hashes, `approved_on_base` from the base state file and `approval_stale` from head validate (covers: REVIEW-MAP-AC03)
- [x] 1.6 Implement `specdoc.parse_acs`, `ac_hash` and the spec-change step; contract test against hashes written by real `specone approve` when `SPECONE_EXE` is set (covers: REVIEW-MAP-AC03)
- [x] 1.7 Write failing tests: unmatched files appear once, sorted, in the summary and never inline; every skip glob of AC04 is skipped and not listed (covers: REVIEW-MAP-AC04)
- [x] 1.8 Implement not-covered list and skip globs (covers: REVIEW-MAP-AC04)
- [x] 1.9 Write failing tests: validate errors for one touched spec are listed under it and the other touched specs are still mapped (covers: REVIEW-MAP-AC05)
- [x] 1.10 Implement format-problem grouping (covers: REVIEW-MAP-AC05)
- [x] 1.11 Write failing tests: mapping twice gives identical `to_json`, and the step takes no LLM client (a `StubLlm` passed to the run records zero calls) (covers: REVIEW-MAP-AC06)
- [x] 1.12 Make ordering canonical where the test shows a difference (covers: REVIEW-MAP-AC06)
- [x] 1.13 Run `make check` and `specone validate` (covers: REVIEW-MAP-AC01, REVIEW-MAP-AC02, REVIEW-MAP-AC03, REVIEW-MAP-AC04, REVIEW-MAP-AC05, REVIEW-MAP-AC06)
