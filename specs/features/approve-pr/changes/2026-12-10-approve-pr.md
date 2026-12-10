# Change note: specone approve takes a pull request; one approve command (APPROVE-PR)

- Type: feature
- Date: 2026-12-10
- Spec: `specs/features/approve-pr/spec.md`
- Commit range: 010e557..HEAD

## What changed

`specone approve <ID> --pr <n>` replaces `specone approval import`. It runs
the same checks through `gh`: an approving review of the head commit by a
user with write access who is not the author, and the same AC hash. It also
checks that the pull request changes a file in the spec's folder
(`pr_not_for_spec`). The output is `specone.approve/1`, and every refusal
exits 1 with its code in `refusals`, the same as plain `specone approve`.
`--pr` with `--by` is a usage error (exit 2). An owner `--note` is kept in
front of the review URL.

The `specone approval` command and the `approval-1` schema are gone, along
with every mention in docs, skills and the AGENTS templates. A refused
`same_as` (`bad_same_as`) now exits 1, the same as other data refusals.

The HUMAN-ONLY guard still refuses `specone approve` for agents, with or
without `--pr`. It now also refuses agents approving a pull request with
`gh`: `gh pr review --approve` or `-a` (also `gh.exe`, `GH`, a substituted
`gh` and a `gh alias set` expansion), and `gh api` calls that send the
review event `APPROVE` or write a review without an inline `COMMENT` or
`REQUEST_CHANGES` event. Comment and request-changes reviews still pass.
The check is one linear pass.

**Amended ACs:** this spec amends SPEC-PR-SYNC-AC01 to AC03 (command shape,
exit 1 refusals) and FINDING-SAME-AS-AC02 (exit 1). Those specs are done
but not released. The owner approved the amendment by approving this spec
(D0034), and their tests were updated to the new behaviour.

## Acceptance criteria

| AC | Status | Tests |
|---|---|---|
| APPROVE-PR-AC01 | new | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_spec_pr_sync.py |
| APPROVE-PR-AC02 | new | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_spec_pr_sync.py |
| APPROVE-PR-AC03 | new | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_human_only.py |
| APPROVE-PR-AC04 | new | plugin/cli/tests/test_approve_pr.py, plugin/cli/tests/test_finding_same_as.py |
| APPROVE-PR-AC05 | new | plugin/cli/tests/test_approve_pr.py |
| APPROVE-PR-AC06 | new | plugin/cli/tests/test_approve_pr.py |

## Decisions made during the work

- SPEC-PR-SYNC-AC01 to AC03 and FINDING-SAME-AS-AC02 are amended by this
  spec, with the owner's approval. The tests that asserted the old command
  or exit 2 were updated.
- `approval.py` stays as the gh-check helper behind `approve --pr`. It no
  longer registers a command.
- Review: 9 findings (1 major, 6 minor, 2 nit). 8 were fixed, including the
  major: the gh check was quadratic, which could time the hook out. F9 (nit)
  stays open: the guard cannot see `gh alias import` or aliases the user
  already has. No waivers, no forced moves.
- The guard is best effort on the command text. Known limits: an approving
  review body in a file passed with an inline `COMMENT` event, existing gh
  aliases, and non-gh clients (curl). A command that only mentions
  `gh api ... event=APPROVE` in quoted text or a heredoc is refused too.

## Follow-ups

- F9: decide whether the guard should also refuse `gh alias import`.
