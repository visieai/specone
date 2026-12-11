# Design: make release prepares a release commit (MAKE-RELEASE)

## Host plan

None.

## Approach

One stdlib script, `scripts/release.py`, split into `plan` (all checks, builds
the new text of every file in memory, writes nothing) and `run` (writes the
files, then runs `scripts/dist.py releases`). A refusal therefore changes no
file. `make release VERSION=X.Y.Z` calls it. The release tag is replaced by
regex in a fixed list of docs; history files keep old tags. Rejected: editing
files one by one with checks in between (a refusal could leave a half release).

## Files to change

| File | Change | ACs |
|---|---|---|
| scripts/release.py | New script | MAKE-RELEASE-AC01, MAKE-RELEASE-AC02 |
| Makefile | `release` target | MAKE-RELEASE-AC01 |
| CONTRIBUTING.md | Release steps say `make release VERSION=X.Y.Z` | MAKE-RELEASE-AC01 |
| plugin/cli/tests/test_make_release.py | New tests | MAKE-RELEASE-AC01, MAKE-RELEASE-AC02 |
| .specone/knowledge/apps/cli/patterns/make-release.md | Pattern | MAKE-RELEASE-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (re, subprocess, argparse, datetime) | 3.11+ | tests run the script |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for both ACs (covers: MAKE-RELEASE-AC01, MAKE-RELEASE-AC02)
- [x] 1.2 Write scripts/release.py, the Makefile target and CONTRIBUTING steps (covers: MAKE-RELEASE-AC01, MAKE-RELEASE-AC02; new pattern: first release script)
