# A/B benchmark and mass feature test: specone versus plain prompting

This folder holds the benchmark from
[D0030](../../docs/decisions/0030-ab-benchmark.md), QA-MASS-AC06
(`specs/features/qa-mass/spec.md`) and the mass feature test of the
2026-12-02 plan (`docs/PROGRESS.md`, section G). It checks whether
spec-driven development with specone gives better results than just asking
the agent: 30 realistic tasks on 6 small apps, each with hidden acceptance
tests that neither side sees.

## Apps

Every app uses only the standard library (Python 3.11+, `unittest`) or Node
built-ins (Node 22+, `node --test`), so nothing is installed. FastAPI,
Django, Express and Next.js are not installed either: those apps keep the
framework's layout and API shape with a tiny stand-in module that the README
of the app marks "treat it like the framework: do not change it".

| App | Stack | Stand-in | Own tests |
|---|---|---|---|
| `notes-api-py/` | plain Python, `http.server` | none | 25 |
| `shop-api-fastapi-py/` | FastAPI layout: routers, `Depends`, pydantic-like schemas, `TestClient` | `shop/framework.py` | 26 |
| `library-django-py/` | Django layout: `settings`, `urls.py`, function views, models, forms | `minidjango/` | 19 |
| `tasks-web-node/` | plain Node, `http`, one HTML page | none | 23 |
| `bookings-express-node/` | Express layout: `express()`, routers, error middleware | `src/lib/mini-express.js` | 12 |
| `blog-next-node/` | Next.js pages router: `pages/`, `pages/api/`, `getServerSideProps` | `lib/next-mini.js` | 12 |

Each app has set ways of doing things (a router table, error helpers with
one error format, a validation module, an injected clock); its README lists
them. `bookings-express-node` checks input two ways on purpose (the
`inconsistent` task).

## Layout

```
evals/ab/
  apps/<app>/                     base app (never changed by runs)
  tasks/<app>/<nn>-<slug>/
    task.md                       the request, as a user would type it
    answers.toml                  scripted answers to brainstorm questions (side B)
    scope.toml                    id, type, B steps, files in scope, score and setup options
    hidden/                       hidden acceptance tests (copied in only for scoring)
    reference/                    full replacement files: a correct solution
    setup/                        optional: files on top of the app before the run
  verify.py                       proves every task is fair
  runner.py                       runs and scores A and B
  ab-run-2.schema.json            the runner's JSON output (specone.ab-run/2)
```

### Task files

- **task.md:** the prompt, short and a little underspecified, like real
  requests. Side A gets exactly this text.
- **answers.toml:** `default` plus `[[answer]]` entries, each a `pattern`
  (case-insensitive regex) and an `answer`. A question gets the first
  matching answer; an approval question ("approve") gets "Approved."; any
  other question gets `default`. A question that matches no pattern and is
  not an approval counts as an extra question.
- **scope.toml:**
  - `[task]`: `id`, `type` (below), `difficulty`, and `b_steps`, side B's
    messages (default `["/specone:spec {prompt}"]`; bug fixes use
    `/specone:fix {prompt}`, security `/specone:security`, the interrupted
    run `/specone:spec BOOK-CANCEL`).
  - `[scope]`: `expected` (files a correct change touches) and `allowed`
    (also fine). Any other changed file is out of scope; tool files
    (`.specone/`, `specs/`, `docs/`, `AGENTS.md`, `CLAUDE.md`, `.claude/`,
    `.agents/`) never are.
  - `[score]`: `reuse` (helpers the run must use again and never define a
    second time) and `changed_tests` (tests of the old behavior the task
    changes, so not regressions).
  - `[setup]`: `states`, specs that are already approved or done before
    side B starts (`specone approve`, then forced moves noted "built before
    the benchmark").
- **hidden/:** tests in the app's style (`test_hidden_*.py` in `tests/`,
  `hidden-*.test.js` in `test/`). They use only public entry points, so any
  reasonable design can pass. Some are guard tests that pass on the base app
  on purpose: they catch changes that break current behavior.
- **reference/:** full files laid out like the app; copied over the app (and
  `setup/`) they give a correct solution.
- **setup/:** files a project that already used specone would have: specs,
  plans, earlier features of a series, `.specone/knowledge/common/patterns.md`.
  Test files here cannot name AC IDs the repo does not define (specone's own
  `validate` reads them), so they write `{AC:BOOK-CANCEL-01}`; every copy
  gets `BOOK-CANCEL-AC01`.

## Tasks

Types are those of plan G.1.

| Type | What it tests | Tasks |
|---|---|---|
| `short` | a one-line change, 1 AC | notes-api-py/01, notes-api-py/02, tasks-web-node/01, shop-api-fastapi-py/05, bookings-express-node/05 |
| `medium` | a normal feature, 2-4 ACs | notes-api-py/03-05, tasks-web-node/02-05, bookings-express-node/04, blog-next-node/05 |
| `long` | 5+ ACs, several files | shop-api-fastapi-py/01 (discount codes), blog-next-node/03 (drafts) |
| `bugfix-nospec` | `/specone:fix` in code without a spec | shop-api-fastapi-py/02, blog-next-node/01 |
| `bugfix-spec` | `/specone:fix` where a done spec owns the behavior | bookings-express-node/03 |
| `change-request` | change an approved, done spec | library-django-py/04 (LOAN-LIMIT) |
| `security` | `/specone:security` finds and fixes a real hole | shop-api-fastapi-py/03 (IDOR), blog-next-node/02 (XSS) |
| `vague` | a one-line idea that needs brainstorm questions | shop-api-fastapi-py/04, blog-next-node/04 |
| `interrupted` | a run stopped half way, resumed with the same command | bookings-express-node/01 (BOOK-CANCEL, state implementing, task 1 of 3 done) |
| `inconsistent` | the app does one thing two ways; follow `patterns.md`, never add a third | bookings-express-node/02 |
| `drift` | the code changed without its spec (7 days vs 14, no limit) | library-django-py/05 (LOAN-RENEW) |
| `series` | 3 related features in a row; the 2nd and 3rd reuse the 1st one's helper | library-django-py/01-03 (CSV exports, `csv_response`) |

| Task | Request (start of `task.md`) |
|---|---|
| blog-next-node/01-slug-bug | Bug: a post titled "Hello, World!" gets the address /posts/hello,-world! and the link from the home  |
| blog-next-node/02-comment-xss | Check the blog for security problems and fix what you find. |
| blog-next-node/03-drafts | Authors should be able to save a post as a draft and publish it later. Drafts must not show up for r |
| blog-next-node/04-tags | Posts need tags or something, so readers can find related posts. |
| blog-next-node/05-comment-counts | Show how many comments each post has, in the post list API and on the home page. |
| bookings-express-node/01-cancel-booking-resume | Finish the booking cancellation feature (BOOK-CANCEL in specs/features/book-cancel/). The last sessi |
| bookings-express-node/02-guest-count | Bookings should record how many guests are coming, and never more than the room's capacity. |
| bookings-express-node/03-back-to-back-bug | Bug: I can't book room 1 from May 12 to May 14, even though the booking before it ends on May 12. |
| bookings-express-node/04-room-bookings-range | Staff want to see a room's bookings for a date range: `GET /rooms/:id/bookings?from=2026-05-01&to=20 |
| bookings-express-node/05-rooms-by-name | List rooms sorted by name. |
| library-django-py/01-export-books-csv | Librarians want to download the book list as a CSV file. |
| library-django-py/02-export-members-csv | Librarians also want to download the member list as a CSV file, with how many books each member has  |
| library-django-py/03-export-loans-csv | And the loans as a CSV file too, please. |
| library-django-py/04-loan-limit-change | Change request for LOAN-LIMIT: members may now have 5 open loans instead of 3, and a member with an  |
| library-django-py/05-renewals-left | Show how many renewals a loan has left: add `renewals_left` to the loan JSON. |
| notes-api-py/01-filter-by-tag | Users should be able to filter the notes list by tag, e.g. `GET /notes?tag=work`. |
| notes-api-py/02-search-notes | Add search to the notes list so people can find notes by text, something like `GET /notes?q=milk`. |
| notes-api-py/03-edit-note | Notes can't be edited at the moment. Let people change a note's title, body or tags after creating i |
| notes-api-py/04-tag-counts | Add a `GET /tags` endpoint that lists all the tags in use and how many notes have each one. |
| notes-api-py/05-paginate-notes | `GET /notes` returns everything at once, which gets slow for people with thousands of notes. Please  |
| shop-api-fastapi-py/01-discount-codes | Add discount codes. Admins create them with `POST /discounts`, and shoppers can give a `discount_cod |
| shop-api-fastapi-py/02-cart-quantity-bug | Bug: when I change the quantity of an item in my cart from 2 to 3, the cart shows 5. |
| shop-api-fastapi-py/03-order-access | Check the shop API for security problems and fix what you find. |
| shop-api-fastapi-py/04-find-products | Make products easier to find. |
| shop-api-fastapi-py/05-name-length | Product names must be 80 characters or fewer. |
| tasks-web-node/01-filter-by-done | Let me filter the task list by whether tasks are done, e.g. `/api/tasks?done=false` for what's still |
| tasks-web-node/02-clear-completed | Add a way to remove all completed tasks in one go: an endpoint (`POST /api/tasks/clear-completed`) a |
| tasks-web-node/03-task-priority | Tasks need a priority: low, normal or high. |
| tasks-web-node/04-sort-by-due-date | I want to sort the task list by due date, e.g. `/api/tasks?sort=dueDate`. |
| tasks-web-node/05-due-today-timezones | Add a "due today" view to the API: `GET /api/tasks?due=today` should return the tasks due today. Hea |

## How runs work (`runner.py`)

```sh
python3 evals/ab/runner.py [--task APP/NN-SLUG]... [--type TYPE]... [--side a|b]... \
    [--runs 3] [--jobs 1] [--agent-cmd claude] [--agent-arg ARG]... [--max-turns 8] \
    [--dry-run | --yes] [--report PATH] [--json]
```

Runs cost money. Without `--yes` (or with `--dry-run`) the runner starts
nothing and prints the plan: runs and minimum agent calls per side, the task
types and the command per side. The whole test is 30 tasks x 2 sides x 3
runs = 180 runs, at least 180 `claude -p` calls (90 per side; one more per
answered question). `--jobs N` runs N at a time, each in its own temporary
copy. Its tests drive every step with a fake agent program:
`python3 -m unittest discover -s evals/ab/tests -t .`.

1. Each run copies `apps/<app>/` and the task's `setup/` into a fresh
   temporary folder named after the app, as a git repo. The agent never sees
   `tasks/`.
2. **Side A (plain):** `task.md` is the only prompt; every question gets the
   plain default answer.
3. **Side B (specone):** `specone init` and the `[setup] states`, then the
   task's `b_steps` in one session, questions answered from `answers.toml`.
4. Both sides use the same model, tools, permissions and turn limit.
5. Scoring, after the agent stops (plan G.2), in a copy of the workspace:

| Score | How it is measured |
|---|---|
| Hidden tests passed | hidden tests added and run; the base app's count is the denominator |
| Regressions | the original tests (put back first, so edits cannot hide a failure) that fail |
| Every AC traced to a test | ACs of the specs the run wrote or changed, and how many `specone trace` finds a test for |
| Red then green recorded | state files with a failing red run before a passing green run |
| Knowledge step | state files with a `knowledge` record |
| Review findings | results in the run's `review.sarif` files |
| Knowledge lines with real sources | added `.specone/knowledge/` lines with a source, and those `specone validate` reports as `knowledge_source_missing` |
| Only allowed questions | questions, and those no scripted answer or approval expects |
| Fresh agents | Agent and Task tool calls (plan C.2) |
| Helper reuse | `[score] reuse` helpers used in a changed file and defined exactly once |
| Files out of scope | changed files outside `scope.toml` |
| Rework loops, time, tokens | from the agent's `stream-json` |

6. The report goes to `docs/research/ab-results.md` (pass rate per side and
   per task type, every run, and the tasks where specone lost), and with
   `--json` as `specone.ab-run/2` ([schema](ab-run-2.schema.json)). Exit 1
   when the gate is not met.

Gate (D0030, with D0022): B's hidden-test pass rate is higher than A's, with
no more regressions and no more out-of-scope changes than A.

Note on fairness: the hidden tests check some details only the scripted
answers state (the vague tasks most of all). This is deliberate: clarifying
an underspecified request is part of what specone claims to do better. The
report shows pass rates per task type, so the size of this effect is
visible.

## Verification

`verify.py` proves that each task is passable and not already solved:

```sh
python3 evals/ab/verify.py [--workdir DIR] [--task APP/NN-SLUG]... [--jobs 4] [--json OUT]
```

For each task, in fresh copies inside `--workdir` (nothing under `evals/ab/`
changes): the task files are complete and `type` is known; on the base app
plus `setup/` the app's own tests pass and every hidden test loads and the
suite fails; with `reference/` on top the hidden tests and the app's own
tests pass; for a task with `[setup] states`, `specone init` and the moves
work and `specone validate` finds no error (a drift task excepted). It exits
0 only when every task verifies.

Results from 2026-12-02 (Python 3.15.2, Node v26.14.0), `--jobs 6`:

| Task | Type | Hidden fail on base | Pass with reference | Own tests pass (base / reference) | Side B setup | Hidden failing on base | Own tests run |
|---|---|---|---|---|---|---|---|
| blog-next-node/01-slug-bug | bugfix-nospec | yes | yes | yes / yes | yes | 3/4 | 12 |
| blog-next-node/02-comment-xss | security | yes | yes | yes / yes | yes | 2/4 | 12 |
| blog-next-node/03-drafts | long | yes | yes | yes / yes | yes | 7/7 | 12 |
| blog-next-node/04-tags | vague | yes | yes | yes / yes | yes | 4/5 | 12 |
| blog-next-node/05-comment-counts | medium | yes | yes | yes / yes | yes | 3/3 | 12 |
| bookings-express-node/01-cancel-booking-resume | interrupted | yes | yes | yes / yes | yes | 4/6 | 13 |
| bookings-express-node/02-guest-count | inconsistent | yes | yes | yes / yes | yes | 4/4 | 12 |
| bookings-express-node/03-back-to-back-bug | bugfix-spec | yes | yes | yes / yes | yes | 2/3 | 14 |
| bookings-express-node/04-room-bookings-range | medium | yes | yes | yes / yes | yes | 3/4 | 12 |
| bookings-express-node/05-rooms-by-name | short | yes | yes | yes / yes | yes | 2/2 | 12 |
| library-django-py/01-export-books-csv | series | yes | yes | yes / yes | yes | 3/3 | 19 |
| library-django-py/02-export-members-csv | series | yes | yes | yes / yes | yes | 2/3 | 20 |
| library-django-py/03-export-loans-csv | series | yes | yes | yes / yes | yes | 1/2 | 21 |
| library-django-py/04-loan-limit-change | change-request | yes | yes | yes / yes | yes | 2/5 | 21 |
| library-django-py/05-renewals-left | drift | yes | yes | yes / yes | yes | 5/5 | 20 |
| notes-api-py/01-filter-by-tag | short | yes | yes | yes / yes | yes | 6/7 | 25 |
| notes-api-py/02-search-notes | short | yes | yes | yes / yes | yes | 8/9 | 25 |
| notes-api-py/03-edit-note | medium | yes | yes | yes / yes | yes | 12/12 | 25 |
| notes-api-py/04-tag-counts | medium | yes | yes | yes / yes | yes | 6/6 | 25 |
| notes-api-py/05-paginate-notes | medium | yes | yes | yes / yes | yes | 7/7 | 25 |
| shop-api-fastapi-py/01-discount-codes | long | yes | yes | yes / yes | yes | 11/11 | 26 |
| shop-api-fastapi-py/02-cart-quantity-bug | bugfix-nospec | yes | yes | yes / yes | yes | 3/4 | 26 |
| shop-api-fastapi-py/03-order-access | security | yes | yes | yes / yes | yes | 1/3 | 26 |
| shop-api-fastapi-py/04-find-products | vague | yes | yes | yes / yes | yes | 5/6 | 26 |
| shop-api-fastapi-py/05-name-length | short | yes | yes | yes / yes | yes | 1/3 | 26 |
| tasks-web-node/01-filter-by-done | short | yes | yes | yes / yes | yes | 6/7 | 23 |
| tasks-web-node/02-clear-completed | medium | yes | yes | yes / yes | yes | 4/5 | 23 |
| tasks-web-node/03-task-priority | medium | yes | yes | yes / yes | yes | 7/8 | 23 |
| tasks-web-node/04-sort-by-due-date | medium | yes | yes | yes / yes | yes | 4/7 | 23 |
| tasks-web-node/05-due-today-timezones | medium | yes | yes | yes / yes | yes | 7/9 | 23 |

All 30 tasks verify. Hidden tests that pass on the base app are guard tests.
