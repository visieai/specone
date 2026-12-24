# specone use cases

specone does seven specific jobs. If a request does not fit one of them, it
is probably not specone's job (see "Not for" at the end). Each use case
names the person, the trigger, the commands, what they get, and how they
know it worked.

It works in Claude Code (verified), in OpenAI Codex and GitHub Copilot
(integration files verified) and in other AI tools that read skills
(compatible), on Linux, macOS and Windows.

> **What "verify is green" means:** `specone validate --require-tests`
> passes, `specone testrun <ID> --phase verify` passes, and no review
> blocker is open.

## 1. Set up an AI agent with real facts about my project

- **Who:** any developer starting to use AI agents on an existing repo.
- **When:** first time, or after big dependency upgrades.
- **Do:** nothing extra: the first `/specone:spec` or `/specone:fix` sets
  the project up. `/specone:init` sets it up again or changes settings.
- **Get:** each app detected with its kind (backend API, frontend web,
  docs), exact runtime and library versions with the file each came from,
  test/lint/typecheck commands (or one `check` command), and short
  knowledge notes drafted from the real code with sources. Nothing invented.
- **Done when:** you confirm the stack in one step, and agents stop using
  APIs that do not exist in your versions.
- **Example:** a FastAPI service → `backend-api`, Python 3.14 (Dockerfile),
  FastAPI 0.165.0 (`requirements.txt`).

## 2. Add a feature, safely

- **Who:** a developer with a feature, small or large.
- **When:** "Users can filter notes by tag."
- **Do:** `/specone:spec <idea>`; after you approve the ACs it goes on to
  done by itself. `/specone:spec <ID>` resumes a stopped run. Add
  `ticket: PROJ-123` to the spec to link your tracker.
- **Get:** a short spec with acceptance criteria you approve, tests that
  failed first and pass now, a review, and a PR description. specone asks only
  what it cannot find in the project. A small change takes the quick lane
  (no plan, one reviewer); a larger one gets a plan and a spec review first.
- **In a team:** another person can approve the spec in a normal pull
  request, and an engineer builds it after
  ([team workflow](guide.md#in-a-team-someone-else-approves-the-spec-engineers-build)).
- **Done when:** verify is green (see the note at the top): every AC has
  a passing test that was seen failing first, the app's `check` (or lint
  and types) passes on committed code, no open blockers.

## 3. Check my existing spec workflow's output

- **Who:** teams already using Spec Kit or Superpowers (`specone adopt`
  reads only these two).
- **When:** after the AI says "done".
- **Do:** `specone adopt`, then `specone validate
  --require-tests <ID>` (or the integration runs it for you:
  `/speckit.specone.verify` after `/speckit.implement`; with Superpowers,
  the plugin's hook adopts each plan as it is written, and untested plan
  tasks show in `/specone:status` and in CI)
- **Get:** a checked-by-code answer to "is every acceptance criterion named
  by a test, and is anything blocking?"
- **Done when:** `specone validate --require-tests` passes, or it lists
  exactly which AC is untested or which blocker is open.

## 4. Fix a bug so it stays fixed

- **Who:** a developer with a bug report.
- **When:** "Password reset link still works after it was used."
- **Do:** `/specone:fix <problem>`
- **Get:** the right behavior written as an AC, one test that reproduces
  the bug (it fails first and then guards against the bug), and the fix.
- **Done when:** the reproducing test passed after the fix and was recorded
  failing before it.

## 5. Check my project's security, code and dependencies

- **Who:** a developer or lead before a release, no spec needed.
- **When:** "Is this project safe to ship?"
- **Do:** `/specone:security [folder]`
- **Get:** one SARIF report with code issues and known vulnerabilities in
  the exact dependency versions you use (OSV), each with severity and a
  suggested fix; the ones you pick are fixed through the `/specone:fix`
  flow (spec, failing test, fix). Ones that cannot be tested are fixed
  directly and marked `Untested`.
- **Done when:** found, fixed and waived counts are reported, and every
  waiver has a reason.

## 6. Block untested work in CI

- **Who:** a team lead.
- **When:** every pull request.
- **Do:** add `specone validate --require-tests --from-state implementing`
  to CI; with Spec Kit or Superpowers, run `specone adopt --check` first so
  a source change that was never adopted fails the check.
- **Get:** a failing check when a spec is malformed, an AC has no test, a
  test cites an AC that does not exist, approved ACs changed without
  re-approval, or adopted Spec Kit or Superpowers files changed without
  `specone adopt`.
- **Done when:** the CI check is green.

## 7. Review each pull request against the specs

- **Who:** a team that wants a reviewer that knows the ACs.
- **When:** every pull request, in GitHub Actions.
- **Do:** add the free specone review Action with your own LLM API key
  ([setup](https://github.com/visieai/specone/blob/main/review/README.md)).
- **Get:** a review that says which ACs the change touches, which are
  tested, and where code and spec disagree (likely bugs too, if you turn
  that on). Checks that need no LLM run even without a key. It is free,
  with no paid tier.
- **Done when:** the review is posted on the pull request, and the check
  passes at the severity you set (`fail-on`).

## Not for

- Big multi-team planning with personas and sprints (use BMAD).
- Splitting work into parallel worktrees (use Spec Kitty).
- Replacing your spec tool: specone works alongside it.
- Judging whether a test really checks its AC: the CLI checks that a test
  names each AC and was seen failing, then passing; the review step and you
  judge the rest.
- Deploying or merging: specone never does these. It never pushes without
  your yes (`specone pr`).
