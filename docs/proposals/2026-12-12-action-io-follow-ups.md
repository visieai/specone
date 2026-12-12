# Follow-ups from ACTION-IO

**Status: accepted 2026-12-12; both items go into v0.21.0 as spec REVIEW-SPECS-PATH (item 1 needs the owner's re-approval of ACTION-IO-AC03).** Decide at the next checkpoint
(D0034). Nothing here changes an accepted decision or an approved AC until
the owner accepts it.

## 1. AC03 does not name the Windows path rules for `specs-path`

**Problem.** Since #88, the review Action rejects a `specs-path` that
contains a backslash (`\`) or starts with a drive (such as `C:` or
`C:\`). Approved ACTION-IO-AC03 says only "`specs-path` is inside the
repository and contains no `..`"; the Windows rules are written in
`design.md`, not in the spec (review warning
`spec-compliance/spec-ac03-windows-paths-undocumented`).

**Proposal.** The owner re-approves AC03 with that line changed to:
"`specs-path` is a relative path inside the repository, uses `/` as the
separator, has no drive (such as `C:`) and contains no `..`". The code and
tests already do this; the edit only makes the spec say so. No code change.

## 2. Prove that a symlink at `specs-path` cannot leave the checkout

**Problem.** The ACTION-IO review noted (`security/specs-path-symlink-escape`),
and a later static audit repeated, that spec discovery in the review Action
(`(tree / specs_path).rglob("spec.md")` in `review/src/specone_review/mapping.py`,
`build_map` and the fallback in `_owners`) and its reads do not resolve
paths, so a committed symlink could make them list or read files outside the
checkout.

**What the code does today (checked 2026-12-12 on `main`).** It is not
reachable: the review only works on trees written by `materialize`
(`review/src/specone_review/workspace.py`), which writes regular files only
(modes `100644` and `100755`) and skips symlinks, submodules and unsafe
paths; `run.py` passes only those trees to `build_map`. `specs-path` itself
is relative, has no `..`, and (since PR #88) no backslash or drive. The gap
is that no test proves symlinks are skipped, so a later change to
`materialize` could open it without any test failing.

**Proposal.** Add one regression test (REVIEW-MAP or FORK-SECURITY): a
commit with a symlink at the specs path, and one inside it pointing at a
`spec.md` outside the repo; the review lists no spec from outside. Optional
defence in depth: resolve the specs folder once and require it to be inside
the resolved tree (`Path.resolve()` plus `is_relative_to`). Build it with
`/specone:fix`. If item 1 is accepted, AC03 can say "... and does not
resolve outside the repository".
