# Design: CI fetches only the previous release tag for the upgrade tests (CI-FETCH-TAGS)

## Host plan

None.

## Approach

New `scripts/fetch_release_tag.py` (standard library and `git` only):

- `parse_version(text)`: `vX.Y.Z` or `X.Y.Z` digits only to a tuple, else
  `None` (drops `-rc1`, `v1.x`).
- `pick(tags, head_version, head_commit)`: the shared rule. `tags` maps a
  tag name to its commit; it returns the newest `vX.Y.Z` tag whose version
  is not above `head_version` and whose commit is not `head_commit`, else
  `None`.
- `remote_tags(ls_remote_output)`: tag to commit; a peeled `^{}` line wins
  over the tag object line.
- `local_tags(repo, env)` and `head_commit(repo, env)`: `git for-each-ref
  refs/tags` (`%(objectname)` / `%(*objectname)`) and `git rev-parse HEAD`;
  used by the upgrade tests (AC04).
- `head_version(root)`: the `__version__ = "..."` line of
  `plugin/cli/src/specone/__init__.py`; missing gives `ReleaseTagError`.
- `run_git(args, step, tag, runner)`: up to 3 attempts, 60 s timeout each
  (a timeout is a failed attempt), no sleep. Failure raises
  `ReleaseTagError("<step> failed after 3 attempts[ for <tag>]: <stderr>")`;
  `FileNotFoundError` raises `git not found`. Any `scheme://user@` in stderr
  is masked.
- `main(argv=None, root=None, runner=subprocess.run)`: ls-remote, pick,
  fetch `+refs/tags/<tag>:refs/tags/<tag>` at depth 1, print
  `fetched <tag>`; no tag prints `no previous v* release tag on origin` and
  returns 0; an error prints `fetch_release_tag: <message>` to stderr and
  returns 1.

`ci.yml`: `check` and `os-tests` checkouts drop `fetch-depth: 0`; a
`Fetch the previous release tag` step runs `python scripts/fetch_release_tag.py`
after `setup-python` (in `os-tests` with the job's `code != 'false'`
condition). `changes`, `mass`, `review-smoke` are unchanged.

`test_upgrade_release.py`: `previous_release` loads the script with
`importlib` and calls `pick(local_tags, head_version, head_commit)`; no
`--merged`. `NO_TAG` becomes
`no previous v* release tag (run python scripts/fetch_release_tag.py)`.
The UPGRADE-TEST-AC04 `fetch-depth: 0` test is replaced by the AC01 test.

The spec's `test` field stays unset (setting it stales the approval); red
and green pass `--cmd "make -C ../.. test-spec SPEC=CI-FETCH-TAGS"`.

Rejected: `fetch-tags: true` (measured 7.8 MB). Kept: a 5 s pause between
retries (`PAUSE_S`), as `actions/checkout` waits before it retries; tests
replace the `pause` hook, so they stay fast.

## Files to change

- `scripts/fetch_release_tag.py` (new), `.github/workflows/ci.yml`
- `plugin/cli/tests/test_fetch_release_tag.py` (new),
  `plugin/cli/tests/test_upgrade_release.py`

## Tasks

1. Script with the shared rule, retries and messages (CI-FETCH-TAGS-AC02, CI-FETCH-TAGS-AC03).
2. `ci.yml` checkouts and fetch step (CI-FETCH-TAGS-AC01).
3. Upgrade tests use the rule from the script (CI-FETCH-TAGS-AC04).
