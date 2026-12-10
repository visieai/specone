feat(APPROVE-PR): specone approve takes a pull request; one approve command

## What changed

`specone approve <ID> --pr <n>` replaces `specone approval import`. It runs
the same SPEC-PR-SYNC checks through `gh`, and now also checks that the pull
request changes a file in the spec's folder (`pr_not_for_spec`). Its output
is `specone.approve/1`, and every refusal exits 1 with its code in
`refusals`. `--pr` with `--by` is a usage error (exit 2).

The `specone approval` command and the `approval-1` schema are removed from
the CLI, docs, skills and AGENTS templates. `bad_same_as` now exits 1.

The HUMAN-ONLY guard refuses `specone approve`, with or without `--pr`. It
also refuses agents approving a pull request with `gh`: `gh pr review
--approve`/`-a`, and a `gh api` review write with event `APPROVE` or with no
inline `COMMENT` or `REQUEST_CHANGES` event. Comment and request-changes
reviews still pass.

This spec amends SPEC-PR-SYNC-AC01 to AC03 and FINDING-SAME-AS-AC02. Both are
unreleased, and the owner approved the amendment by approving this spec. Their
tests were updated.

## Acceptance criteria

| AC | Title | Tests |
|---|---|---|
| APPROVE-PR-AC01 | approve takes a pull request | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_spec_pr_sync.py |
| APPROVE-PR-AC02 | Refusals look like approve's | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_spec_pr_sync.py |
| APPROVE-PR-AC03 | One command only | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_human_only.py |
| APPROVE-PR-AC04 | bad_same_as exits 1 | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_finding_same_as.py |
| APPROVE-PR-AC05 | The pull request must be the spec's own | plugin/cli/tests/test_approve_pr.py |
| APPROVE-PR-AC06 | Agents cannot approve a pull request on GitHub | plugin/cli/tests/test_approve_pr.py |

## Red and green

| Phase | Command | Exit | Time (UTC) |
|---|---|---|---|
| red | make -C ../.. test | 2 | 2026-12-09T18:58:37Z |
| green | make -C ../.. test | 0 | 2026-12-09T19:06:15Z |
| red (review fixes) | make -C ../.. test | 2 | 2026-12-09T19:40:12Z |
| green (review fixes) | make -C ../.. test | 0 | 2026-12-10T00:02:28Z |
| verify | make -C ../.. check | 0 | 2026-12-10T00:22:49Z |

## Review

9 findings: 0 blocker, 1 major, 6 minor and 2 nit (spec-compliance 5, security 4).
8 are fixed, including the major: the gh check was quadratic, which could time
the hook out. 1 is open: F9, a nit (the guard does not cover `gh alias import`
or aliases the user already has).

## Waivers

Waivers: none

## Change note

[changes/2026-12-10-approve-pr.md](changes/2026-12-10-approve-pr.md)
