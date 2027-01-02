# Change note: specone upgrade updates a pip install (UPGRADE-CMD)

- Type: fix
- Date: 2027-01-02
- Spec: `specs/features/upgrade-cmd/spec.md`
- Commit range: 8eb329bf..HEAD (branch `fix/upgrade-cmd`)
- Review: 30 findings in all rounds since 2026-12-29 (4 in this change: 2 major, 2 minor); open 0, fixed 30, waived 0.

## What changed

- `specone upgrade` also updates a specone that `pip` installed in a virtual environment outside the project, from a release tag or `dist`. It runs that environment's own Python: `<python> -I -m pip install --upgrade "<git URL>"`.
- It changes nothing and shows that command when the environment is inside the project, has no `pip`, or specone came from another source.
- On Windows it shows the command, which works in PowerShell and `cmd` (not in Git Bash).
- A `pip` install outside a virtual environment stays an unknown install. The JSON field `install` has the new value `pip`.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| UPGRADE-CMD-AC06 | new | `plugin/cli/tests/test_upgrade_cmd.py` |

AC01 to AC05 are unchanged.

## Decisions made during the work

- Approval: akmamun approved UPGRADE-CMD-AC06 on 2027-01-02.
- pipx installs with pip too, so an environment that holds a uv or pipx file never counts as a `pip` install.
- "Inside the project" is judged by the environment's folder, because its `python` is often a link to one outside.
- Waivers: none. Forced moves: none.

## Follow-ups

- Not tested: a real update with `pip`. The plan was checked against one real `pip` install on macOS; the tests use a fake Python and no network.
- The test that runs the shown command in real PowerShell and `cmd` runs only on Windows CI; it had not run when this text was written.
