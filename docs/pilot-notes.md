# Pilot notes

Read-only observations from the owner's real projects (D0018). Never read
`.env` or other secret files.

## kothokai-backend (`/Users/mamun/dev/me/kothokai-backend`, Python, FastAPI)

Pilot project confirmed by the owner; pilot schedule and rules in
[D0018](decisions/0018-early-pilot-kothokai-backend.md). Read-only facts
(2026-11-30):
- one `requirements.txt`, all 215 packages pinned with `==`; no
  `pyproject.toml`, no lockfile;
- Python version only in the `Dockerfile` (`FROM python:3.14-slim`);
- FastAPI 0.165.0, Starlette 1.10.0, Pydantic 2.14.4, SQLAlchemy 2.1.9,
  Alembic 1.20.1, Celery 5.7.0, Redis 8.2.0, pytest 9.2.0;
- offline tests: `pytest -m "not qdrant"`;
- has `.env`, which must never be read;
- has `docs/` with domain docs and `contract/` JSON.

These shape the Python side: pinned `requirements.txt` only, Python version
only in the Dockerfile. The final pilot test is a simple real feature built
with `/specone:spec` (D0018; `/specone:build` was folded into
`/specone:spec` by D0040). It runs after the v0.1.0 push (PROGRESS,
section I.4).

## kothokai-website (`/Users/mamun/dev/me/kothokai-website`, Node, Next.js), checked 2026-12-01

Facts:
- Next.js 16.4.6, React 19.3.1, TypeScript 6.0.3, Tailwind 4.3.5, ESLint
  10.16.0 (resolved from `package-lock.json` v3; `package.json` has ranges).
- Node version only in the Dockerfile: `FROM node:26.13.1-alpine` (two
  stages). No `.nvmrc`, `.node-version`, `engines` or `packageManager`.
- Scripts: `dev`, `build` (with `prebuild` content lint), `lint`
  (`eslint`), `lint:content`. **No `test` and no `typecheck` script**, yet
  one test file exists: `src/lib/checkout-return.test.ts`.
- `.claude/worktrees/` holds three full copies of `src/`; `.next/` holds
  build output.
- `docs-site/` is a Python mkdocs site (`requirements.txt`), so it is
  detected as a second app.
- Already has `AGENTS.md` and `CLAUDE.md`.

Gaps found and fixed in the specs (re-approved by the owner 2026-12-01):
1. Node runtime from Dockerfile `FROM node:<v>` → CLI-STACK-AC03.
2. File walker must not scan `.claude/worktrees/` or `.next/` → CLI-PROJECT
   walker uses git's file list in a git repo (respects `.gitignore`, skips
   nested worktrees), else skips hidden and build folders. Added to the spec
   as CLI-PROJECT-AC04; the code is built in the Steps 1.2/1.3 workflow
   (see [PROGRESS](PROGRESS.md)).
3. No test command → `no_test_command` warning (CLI-INIT-AC02) and a
   dependency-free suggestion such as `node --test` (SKILL-INIT-AC01).
4. App kind detection (D0026): website = `frontend-web`, backend =
   `backend-api`, docs-site = `docs` → CLI-STACK-AC06.

## Fixture build (2026-12-01)

Building the 14 D0022 fixtures (`evals/mass/fixtures/`) surfaced 12
ambiguities in CLI-STACK and CLI-INIT. All are resolved as Clarifications in
those specs' Constraints. Pipfile support was a real gap (D0022 lists it).
The `python-pipfile` fixture's `expected.json` holds the post-fix result in
its `spec_gap` field; the Step 1.3 test-writer makes it the expected result.

## Pilot run after Steps 1.2 + 1.3 (2026-12-01, read-only)

`specone stack detect --root <project> --json` and `specone init --dry-run`
(nothing written into either project):

| Project | Detected | Correct? |
|---|---|---|
| kothokai-backend | `backend-api`; Python 3.14 (Dockerfile:4); FastAPI 0.165.0 (requirements.txt:46), Starlette 1.10.0 (:188); test `pytest`; no lint/typecheck (none declared) | Yes |
| kothokai-website | `frontend-web`; Node 26.13.1 (Dockerfile:2); npm (package-lock.json); Next 16.4.6, React 19.3.1; lint `npm run lint`; `no_test_command` | Yes |
| kothokai-website/docs-site | `docs`; mkdocs 1.6.1; `runtime_missing`, `no_test_command` | Yes |

`init --dry-run` would create 14 files (backend) and 20 (website), skipping
the website's existing `AGENTS.md`. Running real `specone init` there writes
files, so it needs the owner's approval (D0018).

## Pilot build on kothokai-backend (2026-12-01): CURRENCY-TOTALS, quick lane

Run inline by an agent that also answered as the owner (every answer
ASSUMED). Branch `specone/currency-totals` from main; nothing pushed; main
untouched. No paid model runs.

**Feature.** `by_currency` (`app/utils/money.py`) sums order value per
currency for the dashboard analysis and the weekly report. Order writers
upper-case the currency in some paths and not in others, so one shop could
see "BDT" and "bdt" as two rows. Now codes that differ only in case or
spaces are one upper-case row, and a blank code counts as no currency. 2
ACs, 2 real files (`app/utils/money.py`, `tests/test_money_by_currency.py`).
Rejected: (1) make `bare_host` (`app/utils/domains.py`) strip ports and
trailing dots: callers already pass `urlparse().hostname`, and it guards
domain ownership, so it is riskier for little gain; (2) a small read-only
endpoint: needs auth, the database and app start-up, and the suite cannot
start here (see bug 1).

**Steps.**

| Step | Result | Time |
|---|---|---|
| Read code, pick feature | PASS | about 3 min |
| Spec: new, write, validate, lane, approve | PASS (0 errors; 2 expected `untested_ac` warnings) | about 1 min |
| Implement: branch | PASS (asked, as the skill says, because init files were untracked) | under 1 min |
| Implement: tests, red | FAIL, then PASS: red with the configured `pytest` hit 5 collection errors in other test files (local settings); red with `--cmd` was valid but does not count | about 1 min |
| Implement: green, move to `verifying` | FAIL (`red_green_missing`), then PASS after the owner changed the test command | about 1 min |
| Review, both lenses inline | PASS (0 findings) | under 1 min |
| Verify | PASS (test pass; lint and typecheck skipped, not configured; validate clean) | under 1 min |
| Done | PASS (state `done`; owner committed the files) | under 1 min |

CLI calls took about 0.15 s each. Metrics: 6 questions, 0 findings, 0
rework, 0 forced moves, AC coverage 2/2.

**Questions asked** (none about the feature itself: the idea named who,
what and the result):

| # | Question | Needed? | Answer (ASSUMED) |
|---|---|---|---|
| 1 | Use the quick lane (2 of 2 ACs, 1 app, about 2 of 3 files, no new dependency)? | yes | quick |
| 2 | Approve AC01 and AC02? | yes | yes |
| 3 | Branch: init files (`.specone/`, `AGENTS.md`) are untracked; stop to commit or stash? | no, if init had been committed | carry them; commit them on the feature branch, without lock files |
| 4 | Red/green refused because `pytest` cannot collect here; set the test command to the new test file for this pilot? | yes (bug 1) | yes; restore `pytest` after done |
| 5 | Did this change teach something new? | yes (quick-lane rule) | no |
| 6 | Update `stack.md` (13 versions changed on main since init)? | yes | no (unrelated to this feature) |

**Bugs and UX issues.**

1. **No way forward when the configured suite cannot run locally**
   (high). CLI-WORKFLOW-AC05 counts only a red run of the configured test
   command, and the skills say never use `--cmd` for red. Repro: a project
   whose `pytest` fails at collection; `specone testrun X --phase red --cmd
   "pytest tests/test_new.py"`, then `--phase green` with the same `--cmd`;
   `specone state set X verifying` gives `red_green_missing`. The only way
   out was to change `[[apps]].test` with `stack detect --test-command ...
   --replace`, record red at the tests-only commit, then restore it.
2. **A collection-error red run counts as red in the CLI** (medium). The
   first red run (`pytest`, exit 2, "errors during collection") was
   recorded `matched: true` and fills the guard's red set; only the skill
   text says it does not count. Repro: run `specone testrun X --phase red`
   where `pytest` cannot collect; `state get` shows it matched. A
   deterministic check (pytest exit codes 2 to 5, the skill's error
   signatures) belongs in the CLI.
3. **Init files on the feature branch count as feature files** (medium).
   In a repo where init was not committed, `AGENTS.md` lands on the branch:
   `lane --check` counts it toward `quick.max_files` (3 of 3 with 2 real
   files), `findings scope` lists it, and `map --fill` writes it into the
   spec's `code:` list. Repro: `specone init` without committing, build a
   spec, run `specone map --fill X`.
4. **`lane --check` shows `quick.max_acs` actual 0** (low). It counts ACs
   changed since approval, not the spec's ACs (2). Repro: `specone lane X
   quick --check --json` in `implementing`.
5. **Stale init is not reported** (low). This init came from an older CLI:
   no `.specone/.gitignore` (so `*.lock` files show as untracked), no
   `knowledge/common/` (the spec skill reads `conventions.md`), and
   `[split]` instead of `[size]` (ignored silently; same values here).
   `specone init --dry-run` lists 8 missing files, but `next` and `status`
   say nothing.
6. **Generated `stack.md` is over the knowledge budget** (low). 215 pinned
   packages make it 4,591 tokens, so every `specone context` warns
   `file_over_budget` and asks the user to shorten a generated file.
7. **Spec-step questions have no step** (low). The spec skill's `metrics
   add --question` has no `--step`, so its questions are stored with
   `step: null`.
8. **`pytest` is only on PATH with the venv active** (UX). `testrun` runs
   the bare command; the agent had to put `.venv/bin` on PATH first.
