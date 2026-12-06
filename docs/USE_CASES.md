# specone use cases

specone does six specific jobs. If a request does not fit one of them, it is
probably not specone's job (see "Not for" at the end). Each use case names
the person, the trigger, the commands, what they get, and how they know it
worked.

> **Built today (v0.10.0):** the CLI commands and the user commands
> `/specone:spec`, `/specone:fix`, `/specone:status`, `/specone:help`,
> `/specone:security` and `/specone:init` (plan B of 2026-12-02).
> **Phase 2:** a single `specone verify` command (spec CLI-VERIFY,
> owner decision 2026-12-01). Until it exists, "verify is green" means:
> `specone validate --require-tests` passes, `specone testrun <id> --phase
> verify` passes, and no review blocker is open.

## 1. Set up an AI agent with real facts about my project

- **Who:** any developer starting to use AI agents on an existing repo.
- **When:** first time, or after big dependency upgrades.
- **Do:** nothing extra: the first `/specone:spec` or `/specone:fix` sets
  the project up. `/specone:init` sets it up again or changes settings.
- **Get:** each app detected with its kind (backend API, frontend web,
  docs), exact runtime and library versions with the file each came from,
  test/lint/typecheck commands (or one `check` command), and short knowledge notes drafted from the
  real code with sources. Nothing invented.
- **Done when:** you confirm the stack in one step, and agents stop using
  APIs that do not exist in your versions.
- **Example:** pilot backend → `backend-api`, Python 3.14 (Dockerfile),
  FastAPI 0.165.0 (`requirements.txt`).

## 2. Add a small feature, safely

- **Who:** a developer with a clear, small change (the quick lane).
- **When:** "Users can filter notes by tag."
- **Do:** `/specone:spec <idea>`; after you approve the ACs it goes on to
  done by itself. `/specone:spec <ID>` resumes a stopped run.
- **Get:** a short spec with acceptance criteria you approve, tests that
  failed first and pass now, a review, and a PR description. specone asks only
  what it cannot find in the project.
- **Done when:** verify is green (see the note at the top): every AC has
  a passing test that was seen failing first, the app's `check` (or lint
  and types) passes on committed code, no open blockers.

## 3. Prove my existing spec workflow's output (proof layer)

- **Who:** teams already using Spec Kit, OpenSpec, BMAD, Superpowers or
  Spec Kitty.
- **When:** after the AI says "done".
- **Do:** `.specone/bin/specone adopt`, then `.specone/bin/specone validate
  --require-tests <ID>` (or the integration runs it for you:
  `/speckit.specone.verify` after `/speckit.implement`; with Superpowers,
  the plugin's hook adopts each plan as it is written, and untested plan
  tasks show in `/specone:status` and in CI)
- **Get:** a checked-by-code answer to "is every acceptance criterion really
  tested, did the tests fail before the code, does the code match the
  spec, and is anything blocking?"
- **Done when:** the verify report is green, or it lists exactly which AC is
  untested or which blocker is open.

## 4. Fix a bug so it stays fixed

- **Who:** a developer with a bug report.
- **When:** "Password reset link still works after it was used."
- **Do:** `/specone:fix <problem>`
- **Get:** the right behavior written as an AC, a test that reproduces the
  bug (fails first), the fix, and a regression test that guards it forever.
- **Done when:** the reproducing test passed after the fix and was recorded
  failing before it.

## 5. Check my project's security, code and dependencies

- **Who:** a developer or lead before a release, no spec needed.
- **When:** "Is this project safe to ship?"
- **Do:** `/specone:security [folder]`
- **Get:** one SARIF report with code issues and known vulnerabilities in
  the exact dependency versions you use (OSV), each with severity and a
  suggested fix; the ones you pick are fixed with a regression test.
- **Done when:** found, fixed and waived counts are reported, and every
  waiver has a reason.

## 6. Block untested work in CI

- **Who:** a team lead.
- **When:** every pull request.
- **Do:** add `specone validate --require-tests` to CI; with Spec Kit or
  Superpowers, run `specone adopt --check` first so a source change that was
  never adopted fails the check (`specone verify` joins in Phase 2).
- **Get:** a failing check when a spec is malformed, an AC has no test, a
  test cites an AC that does not exist, approved ACs changed without
  re-approval, or adopted Spec Kit or Superpowers files changed without
  `specone adopt`.
- **Done when:** the CI check is green.

## Not for

- Big multi-team planning with personas and sprints (use BMAD).
- Splitting work into parallel worktrees (use Spec Kitty).
- Replacing your spec tool: specone works alongside it (D0031).
- Deploying, merging or pushing: specone never does these.
