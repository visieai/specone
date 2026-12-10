# Design: specone approve takes a pull request; one approve command (APPROVE-PR)

## Host plan

None.

## Approach

`specone approve <ID> --pr <n>` replaces `specone approval import`. The gh
checks stay in `approval.py`, which loses its command (`register`, `run`,
its schema) and becomes a helper: `pr_approver(project, spec, pr)` returns
the approver login and review URL, or raises `PrRefused` carrying a
`state.Refusal` (code, message, not forceable). `approve.run`:

1. `--pr` with `--by` is a `UsageError` (exit 2), checked first.
2. The usual `_refusals` (`not_in_spec_review`, `validation_errors`,
   `open_questions`); any refusal returns the `specone.approve/1` result
   with exit 1, as today.
3. `approval.pr_approver`: `gh_missing`, `gh_not_logged_in`, pull request
   head and author, then (AC05) `gh api --paginate
   repos/{owner}/{repo}/pulls/<n>/files`: some `filename` (or
   `previous_filename`) must start with the spec's folder
   (`specs/features/<folder>/`), else `pr_not_for_spec`; then the review and
   permission checks and the head AC hash, all unchanged. A `PrRefused`
   becomes `_result(spec_id, [refusal], state)`: exit 1, code in
   `refusals`, nothing written.
4. `approve.record(by=login, note="approved in GitHub review <url>")` (an
   owner `--note` is kept in front: `<note> (approved in GitHub review <url>)`); a
   move refused there is already a `specone.approve/1` refusal (exit 1).

`findings.py`: `bad_same_as` raises `SpeconeError(..., exit_code=1)` (AC04).

`guard.py`: drop the `("approval", "import")` rule and its raw-line check
(the command is gone; `approve --pr` is refused by the `approve` rule).
AC06 adds a gh rule beside HUMAN_ONLY:
- In each simple command, a word named `gh` (path allowed) whose next
  command words are `pr review` (skipping `-R/--repo`, `-b/--body`,
  `-F/--body-file` values) with `--approve`, `--approve=...`, or a short
  flag group holding `a` before a value letter (`-a`, `-ab x`). Also
  `gh alias set <name> '<expansion>'` whose expansion does that.
- Raw text (whole command, heredoc bodies included, quotes and backslashes
  removed): a `gh` word, a later `api` word, and later an `event` key set
  to `APPROVE` (`event=APPROVE`, `"event": "APPROVE"`, GraphQL
  `event: APPROVE`), case-insensitive. Comment and request-changes events
  never match.
- A line that cannot be split is checked on raw text for `gh ... pr ...
  review ... (--approve|-a...)`.
The reason text lists "approving a pull request with gh".

Docs: remove `approval` from cli-json.md (approve row gains `--pr` and the
codes, exit 1), delete `docs/schemas/approval-1.schema.json`, update skills
(spec review-and-approval, fix, security), AGENTS templates,
troubleshooting, ARCHITECTURE; regenerate portable skills with `make skills`.

Rejected: keeping `approval import` as an alias (two ways to approve);
parsing `--input` files for `gh api` (the guard never reads files; residual
risk noted in the change note).

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/approve.py | `--pr N` option, usage error with `--by`, call `approval.pr_approver`, refusals in `refusals` | APPROVE-PR-AC01, APPROVE-PR-AC02 |
| plugin/cli/src/specone/approval.py | No command; `pr_approver` + `PrRefused`; PR files check `pr_not_for_spec` | APPROVE-PR-AC01, APPROVE-PR-AC02, APPROVE-PR-AC03, APPROVE-PR-AC05 |
| plugin/cli/src/specone/findings.py | `bad_same_as` exit 1 | APPROVE-PR-AC04 |
| plugin/cli/src/specone/guard.py | Drop `approval import`; gh approve rules; reason text | APPROVE-PR-AC03, APPROVE-PR-AC06 |
| plugin/cli/tests/test_spec_pr_sync.py | Run `approve --pr`; refusals exit 1 in `refusals`; files route | APPROVE-PR-AC01, APPROVE-PR-AC02 |
| plugin/cli/tests/test_approve_pr.py | New: AC01-AC06 tests | APPROVE-PR-AC01, APPROVE-PR-AC02, APPROVE-PR-AC03, APPROVE-PR-AC04, APPROVE-PR-AC05, APPROVE-PR-AC06 |
| plugin/cli/tests/test_human_only.py | Approval-import class becomes `approve --pr`; span regex | APPROVE-PR-AC03 |
| plugin/cli/tests/test_finding_same_as.py | Expect exit 1 | APPROVE-PR-AC04 |
| docs/cli-json.md | Approve row with `--pr`; no approval row; same_as exit 1 | APPROVE-PR-AC03, APPROVE-PR-AC04 |
| docs/schemas/approval-1.schema.json | Deleted | APPROVE-PR-AC03 |
| plugin/skills/spec/review-and-approval.md | `specone approve <ID> --pr <number>` | APPROVE-PR-AC03 |
| plugin/skills/fix/SKILL.md | Drop `approval import` | APPROVE-PR-AC03 |
| plugin/skills/security/SKILL.md | Drop the `specone approval` line | APPROVE-PR-AC03 |
| plugin/cli/src/specone/templates/skills/ | Regenerated with `make skills` | APPROVE-PR-AC03 |
| plugin/templates/AGENTS.md | `specone approve <id> --pr <n>` | APPROVE-PR-AC03 |
| plugin/cli/src/specone/templates/AGENTS.md | Same | APPROVE-PR-AC03 |
| docs/troubleshooting.md | Human-only list | APPROVE-PR-AC03, APPROVE-PR-AC06 |
| plugin/cli/ARCHITECTURE.md | approve, approval and guard rows | APPROVE-PR-AC03, APPROVE-PR-AC06 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `argparse`, `re`, `shlex` | python >=3.11 | stack.md |
| GitHub REST `pulls/<n>/files` (`filename`, `previous_filename`, paginated) | optional external tool `gh` | not in stack.md; shapes pinned by fixtures |

## New dependencies

None.

## Tasks

Phase 1: tests first
- [x] 1.1 Update SPEC-PR-SYNC tests to `approve --pr` and exit-1 refusals; write failing tests for APPROVE-PR-AC01, APPROVE-PR-AC02 and APPROVE-PR-AC05 (covers: APPROVE-PR-AC01, APPROVE-PR-AC02, APPROVE-PR-AC05; reuse: FakeGh (plugin/cli/tests/test_spec_pr_sync.py:94))
- [x] 1.2 Write failing tests for APPROVE-PR-AC03 (no `approval` command, schema, doc mentions; guard refuses `approve --pr`) and APPROVE-PR-AC04 (exit 1) (covers: APPROVE-PR-AC03, APPROVE-PR-AC04; reuse: guard tests (plugin/cli/tests/test_human_only.py:564))
- [x] 1.3 Write failing tests for APPROVE-PR-AC06: gh approve forms refused, comment and request-changes allowed (covers: APPROVE-PR-AC06; reuse: denied/silent helpers (plugin/cli/tests/test_human_only.py:35))

Phase 2: code
- [x] 2.1 approve.py `--pr`, approval.py helper and files check (covers: APPROVE-PR-AC01, APPROVE-PR-AC02, APPROVE-PR-AC05; reuse: approve.run (plugin/cli/src/specone/approve.py:653))
- [x] 2.2 findings.py exit 1 (covers: APPROVE-PR-AC04; reuse: bad_same_as (plugin/cli/src/specone/findings.py:535))
- [x] 2.3 guard.py: drop approval import, gh approve rules (covers: APPROVE-PR-AC03, APPROVE-PR-AC06; reuse: HUMAN_ONLY (plugin/cli/src/specone/guard.py:138))
- [x] 2.4 Docs, schema removal, skills (then `make skills`), AGENTS templates (covers: APPROVE-PR-AC03, APPROVE-PR-AC04; new pattern: docs only)
