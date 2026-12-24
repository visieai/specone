feat(SECURITY-NEXT): Security results end with how to fix them

## What changed

AC text amended in v0.32 only; the behavior was built and proven by the amending specs. AC01: an advisory with no fixed version gets a fix command; the watch line and the no-command `Next:` fallback are gone (AUDIT-NO-FIX). AC02: advisory waivers are stored in `.specone/audit-waivers.toml` for 30 days and `next` counts only advisories with no stored waiver (WAIVER-STORE). AC03: the fix commands count toward the weekly issue's 60,000-character cap (AUDIT-INPUTS). The earlier change note `changes/2026-12-22-security-next.md` covers v0.31.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| SECURITY-NEXT-AC01 | The security skill gives a fix command per open item | plugin/cli/tests/test_security_next.py |
| SECURITY-NEXT-AC02 | `specone audit` names the fix command | plugin/cli/tests/test_security_next.py |
| SECURITY-NEXT-AC03 | The weekly issue says how to fix | plugin/cli/tests/test_security_next.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T18:42:51Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 2 | 2026-12-22T19:06:49Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-22T19:24:13Z |
| green | `make -C ../.. test` (in `plugin/cli`) | 0 | 2026-12-23T09:22:05Z |
| verify | `make -C ../.. check` (in `plugin/cli`) | 0 | 2026-12-24T00:45:07Z |

## Review

Review: no findings.

## Waivers

Waivers: none

## Change note

[changes/2026-12-24-security-next.md](changes/2026-12-24-security-next.md)
