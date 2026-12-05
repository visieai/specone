# Per-spec state and metrics in the spec folder (D0045)

**Status: accepted 2026-12-05.** The owner approved the AC changes ("Approve
all"), then dropped the old-path support ("dont need old path v1 path
check"): items 12 and 13 were removed before they were built.

Every change below only swaps a path. Each changed AC gets a History line
citing D0045.

## Path changes in approved ACs and constraints

| # | Spec, AC | Old text | New text |
|---|---|---|---|
| 1 | CLI-STATE, Constraints | Only the CLI writes `.specone/state/<spec-id>.json`. | Only the CLI writes `<specs_dir>/<spec-id>/state.json` (D0045). Its lock lives in the local `.specone/state/` folder. |
| 2 | CLI-METRICS-AC01 | appended to `.specone/metrics/<id>.json` | appended to `<specs_dir>/<id>/metrics.json` |
| 3 | CLI-METRICS-AC02 | `.specone/metrics/<id>.json` matches schema | `<specs_dir>/<id>/metrics.json` matches schema |
| 4 | CLI-METRICS, Constraints | Only the CLI writes `.specone/metrics/<id>.json` | Only the CLI writes `<specs_dir>/<id>/metrics.json` |
| 5 | SKILL-DONE-AC04 | writes `.specone/metrics/<id>.json` | writes `<specs_dir>/<id>/metrics.json` |
| 6 | SKILL-IMPLEMENT-AC01 | Changes in the spec's own folder and its `.specone/state/<ID>*` and `.specone/metrics/<ID>*` files are carried | Changes in the spec's own folder (which now holds `state.json` and `metrics.json`) are carried |
| 7 | CLI-INIT-AC02 | the folders `.specone/state/`, `.specone/metrics/`, `.specone/reports/` and `specs/features/` exist | the folders `.specone/state/` (local working files, git-ignored), `.specone/reports/` and `specs/features/` exist; `.specone/metrics/` is no longer created |
| 8 | REVIEW-CHECKS-AC04 | the base state file `.specone/state/<spec-id>.json` | the base state file `<specs_dir>/<spec folder>/state.json` |
| 9 | REVIEW-MAP-AC03 | the base state file `.specone/state/<spec-id>.json` | the base state file `<specs_dir>/<spec folder>/state.json` |
| 10 | CLI-CONTEXT-AC04 | `.specone/state/<id>.handoff.md` | unchanged: handoff notes stay local and git-ignored |
| 11 | CLI-FINDINGS-AC05 | `.specone/state/<id>.task-<N>.review.diff` | unchanged: review diffs stay local and git-ignored |

## Dropped by the owner (not built)
12. CLI-INIT-AC07 (init moves old files) and 13. the review Action's
    fallback to the old path on a base branch: "dont need old path v1 path
    check".

## Also changed (no AC text)
- D0011 item 2: the state file path, with a note pointing to D0045.
- `docs/PROJECT_BRIEF.md` section 8 layout, `docs/cli-json.md`,
  `docs/schemas/state-1.schema.json` description, guide and install docs,
  `plugin/cli/ARCHITECTURE.md`, `review/ARCHITECTURE.md`.
- `.specone/.gitignore` written by init: ignore all of `state/`.
- Skills and agents that name the old paths; their portable copies.
- CHANGELOG 0.2.0 ("breaking: per-spec state and metrics moved into the
  spec folder; move them with `git mv`"). Version 0.2.0 everywhere.
- specone's own repository: its committed `.specone/state/*.json` moves
  with `git mv`.
