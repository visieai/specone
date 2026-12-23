# Design: Batch outcome report: metrics summary --since <ref> (METRICS-SINCE)

## Host plan

None.

## Approach

`metrics summary` gains `--since <ref>`. The flag is checked first (empty or
leading `-` is a usage error), then git resolves it with
`rev-parse --verify --quiet <ref>^{commit}`; a missing git, a folder outside a
work tree or an unknown ref raises `SpeconeError` naming the ref. For each
`done` spec, the copy of its `state.json` at that commit is read with
`git show <commit>:<prefix><path>` (`<prefix>` from `rev-parse --show-prefix`,
so a project in a subfolder works); a missing or bad copy counts as no move
into `done`. A spec is picked when the current history has more moves into
`done`. The lane statistics run over the picked specs only, and `since`
adds `{median, total}` per measure over `since.specs`; stored values that
are not whole numbers from 0 to 10^15 list the spec in `unreadable`.
Without the flag, `since` is null and nothing else changes.

`map --fill` records a refusal: when every spec branch is refused and one
reason is "is not based on the current <base>", `_usable_branch` calls
`metrics.add_entry(..., "fill_refused", <message>)` before raising, under a
lock taken without waiting (`state.locked(..., wait=False)`); any error of
that write is dropped, so the refusal is the same. Rejected: a skill-side
`metrics add` (not deterministic) and date-based picking (clock dependent).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/metrics.py` | `--since` flag, ref resolution, picking, `since` measures, text line; `add_entry` accepts `fill_refused` and a no-wait lock | METRICS-SINCE-AC01, METRICS-SINCE-AC02, METRICS-SINCE-AC03, METRICS-SINCE-AC04 |
| `plugin/cli/src/specone/map.py` | Record one `fill_refused` entry on an old-branch refusal | METRICS-SINCE-AC04 |
| `plugin/cli/src/specone/state.py` | `locked(..., wait=False)` raises when the lock is busy | METRICS-SINCE-AC04 |
| `docs/schemas/metrics-summary-1.schema.json` | `since` field | METRICS-SINCE-AC01, METRICS-SINCE-AC02 |
| `docs/schemas/metrics-1.schema.json` | `fill_refused` kind | METRICS-SINCE-AC04 |
| `docs/cli-json.md` | Document `--since`, `since` and `fill_refused` | METRICS-SINCE-AC01, METRICS-SINCE-AC04 |
| `specs/features/{metrics-baseline,map-fill-branch}/spec.md` | Amended AC text and History line | METRICS-SINCE-AC01, METRICS-SINCE-AC04 |
| `plugin/cli/tests/test_metrics_since.py` | New tests | all |
| `plugin/cli/tests/test_map_fill_branch.py` | An old-branch refusal now writes `metrics.json` | METRICS-SINCE-AC04 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`statistics`, `json`, `fcntl`, `msvcrt`) | 3.11+ | already used by `metrics.py` and `state.py` |
| git (`rev-parse`, `show`) | any supported | already run through `secrets.git` by `map.py` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for METRICS-SINCE-AC01, METRICS-SINCE-AC02, METRICS-SINCE-AC03 and METRICS-SINCE-AC04 (covers: METRICS-SINCE-AC01, METRICS-SINCE-AC02, METRICS-SINCE-AC03, METRICS-SINCE-AC04)
- [x] 1.2 `metrics summary --since`: resolve the ref, pick specs, `since` measures, text line, schema and docs (covers: METRICS-SINCE-AC01, METRICS-SINCE-AC02, METRICS-SINCE-AC03; reuse: `project_summary` (plugin/cli/src/specone/metrics.py:421), `git` (plugin/cli/src/specone/secrets.py:313))
- [x] 1.3 `map --fill` records a `fill_refused` entry on an old-branch refusal; no-wait lock; schema and docs (covers: METRICS-SINCE-AC04; reuse: `add_entry` (plugin/cli/src/specone/metrics.py:137), `locked` (plugin/cli/src/specone/state.py:687))
