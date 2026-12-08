# Change note: Release only from main, after the full checks (RELEASE-GUARD)

- Type: feature
- Date: 2026-12-08
- Spec: `specs/features/release-guard/spec.md`
- Commit range: 4abc152..HEAD

## What changed

The release workflow now refuses a `v*` tag whose commit is not on `main`,
before it builds or publishes anything. It also runs `make mass` (as CI
does) before it builds `dist` or creates the GitHub Release. The check is
`python scripts/dist.py check-main --tag <tag>`: it passes only when
`origin/main` contains the tag's commit, and refuses when anything cannot
be resolved. `CONTRIBUTING.md` says to tag the merge commit on `main` and
names the repository settings the owner can add.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| RELEASE-GUARD-AC01 | new | `plugin/cli/tests/test_dist.py` |
| RELEASE-GUARD-AC02 | new | `plugin/cli/tests/test_dist.py` |
| RELEASE-GUARD-AC03 | new | `plugin/cli/tests/test_dist.py` |

## Decisions made during the work

- The spec was reopened once (owner re-approved, 2026-12-08): the test
  command became `make -C ../.. test`, because the app folder has no
  Makefile, and AC03 no longer names a `CONTRIBUTING.md` section.
- No waivers and no forced moves.

## Follow-ups

- The owner adds a tag rule for `v*` tags and branch protection for `dist`
  (finding F2: the check stops mistakes; only a tag rule stops a tagger
  who edits the check on an unmerged commit).
- Finding F1 (nit): `design.md` names the wrong `CONTRIBUTING.md` section.
