# Design: A GitHub review of a spec pull request approves the spec (SPEC-PR-SYNC)

## Host plan

None.

## Approach

New command `specone approval import <ID> --pr <n>` (human-only), in a new
module `approval.py`. Each refusal is a `SpeconeError("<code>: <why>",
exit_code=2)` raised before any write (specone.error/1 has no `code` field
and its schema is frozen, so the reason code leads the message):

1. The spec must be in `spec_review` and pass `approve._refusals`
   (`not_in_spec_review`, `validation_errors`, `open_questions`).
2. `gh` through `secrets.find_program` and `secrets.run_quietly` (argv list,
   no shell, timeout, cwd = project root): `gh_missing`; `gh auth status`
   fails: `gh_not_logged_in`; bad exit, JSON or shape: `gh_bad_output`.
3. `gh api repos/{owner}/{repo}/pulls/<n>`: head sha `^[0-9a-f]{40}$`,
   author login `^[A-Za-z0-9-]{1,39}$` (gh fills `{owner}/{repo}`).
4. `gh api --paginate repos/{owner}/{repo}/pulls/<n>/reviews`: per user the
   latest review that is not `COMMENTED`; keep `APPROVED` ones with
   `commit_id` == head, user != author, and an `html_url` of the shape
   `https://<host>/<o>/<r>/pull/<n>#pullrequestreview-<digits>`. Newest
   first, take the first whose `repos/{owner}/{repo}/collaborators/<login>/permission`
   `role_name` (else `permission`) is `admin`, `maintain` or `write`.
   None at all: `no_approving_review`; only author or no-access reviewers:
   `reviewer_not_allowed`.
5. `gh api repos/{owner}/{repo}/contents/<spec rel path>?ref=<sha>`: decode
   base64, `spec.parse_spec`, and its `spec_hash` (the AC hash) must equal
   the local one, else `head_differs`.
6. `approve.record(project, spec, by=login, note="approved in GitHub review <url>")`
   (the same path as `specone approve`); the fields of `specone.approve/1`
   under the command's own schema `specone.approval/1` (CLI-CORE-AC03:
   one schema per command; end review F5). A move refused after the
   checks is still a refusal: exit 2 with its code.
7. A failed collaborator-permission lookup (GitHub answers 404 for a
   non-collaborator) counts as no write access: that reviewer is skipped,
   and with no other writer the refusal is `reviewer_not_allowed`.

Everything gh returns is untrusted data: parsed as JSON, shape-checked,
never run, never put in a shell.

Rejected: the workflow + bot-commit sync (owner, 2026-12-09: a token commit
runs no CI and can dismiss the review); `gh pr view --json reviews` (no
review URL); a `code` field in specone.error/1 (frozen schema).
Risks: the Windows fake `gh` needs a `.cmd` wrapper.

## Files to change

| File | Change | ACs |
|---|---|---|
| plugin/cli/src/specone/approval.py | New: `approval import` command, gh reads, checks | SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC02 |
| plugin/cli/src/specone/approve.py | Extract `record()` from `run`; run calls it | SPEC-PR-SYNC-AC01 |
| plugin/cli/src/specone/guard.py | HUMAN_ONLY `("approval","import")`; on a line shlex cannot split, `RAW_APPROVAL` then a later `RAW_IMPORT` after quotes and backslashes are removed; docstring and reason text list it | SPEC-PR-SYNC-AC03 |
| plugin/cli/tests/test_spec_pr_sync.py | New: fake `gh` on PATH, fixture JSON, AC01-AC02 tests (AC03 tests are in test_human_only.py) | SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC02 |
| plugin/cli/tests/test_human_only.py | HUMAN_ONLY_SPAN includes `approval import` | SPEC-PR-SYNC-AC03 |
| plugin/templates/AGENTS.md | Rule 7 names `specone approval import` as human-only too | SPEC-PR-SYNC-AC03 |
| plugin/cli/src/specone/templates/AGENTS.md | Same as plugin/templates/AGENTS.md | SPEC-PR-SYNC-AC03 |
| plugin/skills/spec/review-and-approval.md | Developer route: a GitHub review the owner imports with `specone approval import`; never run it yourself | SPEC-PR-SYNC-AC03 |
| plugin/skills/fix/SKILL.md | Never run `specone approve` or `specone approval import` | SPEC-PR-SYNC-AC03 |
| plugin/skills/security/SKILL.md | Never-runs list adds `specone approval` | SPEC-PR-SYNC-AC03 |
| plugin/cli/src/specone/templates/skills/ | Regenerated with `make skills` | SPEC-PR-SYNC-AC03 |
| docs/cli-json.md | Guard row lists it; approve row names `approval import`; new `specone.approval/1` row | SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC03 |
| docs/proposals/2026-12-09-spec-pr-sync-follow-ups.md | New: review findings that need an owner decision (D0034) | SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC03 |
| docs/schemas/approval-1.schema.json | New: `specone.approval/1`, the approve-1 fields under the command's own name (CLI-CORE-AC03) | SPEC-PR-SYNC-AC01 |
| docs/troubleshooting.md | Human-only list adds it | SPEC-PR-SYNC-AC03 |
| plugin/cli/ARCHITECTURE.md | guard row lists it; new approval.py row | SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC03 |
| docs/proposals/2026-12-09-spec-pr-approval.md | Status: sync design replaced by the CLI import (owner decision 2026-12-09, SPEC-PR-SYNC) | SPEC-PR-SYNC-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python stdlib `base64`, `json`, `re`, `urllib.parse.quote` | python >=3.11 | stack.md |
| argparse nested subparsers | python >=3.11 | code in plugin/cli/src/specone/findings.py:840 |
| `secrets.find_program`, `secrets.run_quietly` | in repo | code in plugin/cli/src/specone/secrets.py:171, :269 |
| `gh` CLI and GitHub REST (pulls, reviews, collaborators permission `role_name`, contents) | optional external tool | not in stack.md; shapes pinned by fixtures |

## New dependencies

None.

## Tasks

Phase 1: tests first
- [x] 1.1 Write failing tests for SPEC-PR-SYNC-AC01: fake gh (Python script plus `gh.cmd` on Windows), approval with by=login, note has the review URL (covers: SPEC-PR-SYNC-AC01; new pattern: no fake gh exists yet)
- [x] 1.2 Write failing tests for SPEC-PR-SYNC-AC02: each reason code, exit 2, state.json unchanged (no gh, not logged in, no review on head, author only, read-only reviewer, later changes requested, head differs, not spec_review, bad sha/login/URL) (covers: SPEC-PR-SYNC-AC02; reuse: the fake gh of task 1.1)
- [x] 1.3 Write failing tests for SPEC-PR-SYNC-AC03: guard denies `specone approval import X --pr 1` in split, raw and `--root` forms; `-h` allowed; AGENTS templates and skills name it (covers: SPEC-PR-SYNC-AC03; reuse: guard tests (plugin/cli/tests/test_human_only.py:462))

Phase 2: record path
- [x] 2.1 Extract `record()` from approve.run, behavior unchanged (covers: SPEC-PR-SYNC-AC01; reuse: approve.run (plugin/cli/src/specone/approve.py:653))

Phase 3: command
- [x] 3.1 approval.py: register `approval import`, state and approve refusals first, gh runner and shape checks, review pick and permission check, head AC hash compare and record (covers: SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC02; reuse: nested subparsers (plugin/cli/src/specone/findings.py:840), find_program (plugin/cli/src/specone/secrets.py:171), run_quietly (plugin/cli/src/specone/secrets.py:269), parse_spec (plugin/cli/src/specone/spec.py:229), spec_hash (plugin/cli/src/specone/approve.py:109), _refusals (plugin/cli/src/specone/approve.py:562))

Phase 4: guard and docs
- [x] 4.1 guard.py HUMAN_ONLY, RAW_KEYWORD, docstring, reason text (covers: SPEC-PR-SYNC-AC03; reuse: HUMAN_ONLY (plugin/cli/src/specone/guard.py:138))
- [x] 4.2 AGENTS templates, skills (then `make skills`), cli-json.md, troubleshooting.md, ARCHITECTURE.md, proposal status (covers: SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC03; new pattern: docs only)
