fix(UPGRADE-CMD): specone upgrade updates a pip install in a virtual environment

## What changed

- `specone upgrade` also updates a specone that `pip` installed in a virtual environment outside the project, from a release tag or `dist`. It runs that environment's own Python: `<python> -I -m pip install --upgrade "<git URL>"`.
- It changes nothing and shows that command when the environment is inside the project, has no `pip`, or specone came from another source.
- On Windows it shows the command, which works in PowerShell and `cmd` (not in Git Bash).
- A `pip` install outside a virtual environment stays an unknown install. The JSON field `install` has the new value `pip`.

Known limits:

- Not tested: a real update with `pip`. The plan was checked against one real `pip` install on macOS; the tests use a fake Python and no network.
- The test that runs the shown command in real PowerShell and `cmd` runs only on Windows CI; it had not run when this text was written.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| UPGRADE-CMD-AC06 | A pip install in its own environment is updated too | `plugin/cli/tests/test_upgrade_cmd.py` |

## Red and green

| Phase | Command | Exit code | Time |
|---|---|---|---|
| red | `make -C ../.. test-spec SPEC=UPGRADE-CMD` | 2 | 2027-01-02T09:04:14Z |
| green | `make -C ../.. test-spec SPEC=UPGRADE-CMD` | 0 | 2027-01-02T09:04:59Z |
| verify | `make -C ../.. check` | 0 | 2027-01-02T09:06:34Z |

## Review

Review: 30 findings in all rounds since 2026-12-29 (4 in this change: 2 major, 2 minor); open 0, fixed 30, waived 0.

## Waivers

Waivers: none

## Change note

[changes/2027-01-02-pip-install.md](changes/2027-01-02-pip-install.md)
