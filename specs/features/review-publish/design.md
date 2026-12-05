# Design: Post one review, SARIF and a job summary (REVIEW-PUBLISH)

## Host plan

None.

## Approach

Two new pure-core modules from `review/ARCHITECTURE.md` (Module map):
`publish.py` (plan and send the one review, the summary update and the
fixed-thread replies) and `sarif.py` (build, check, encode, write, upload).
`summary.py`, `markers.py`, `specdoc.py`, `store.py`, `checks.py`,
`errors.py`, `github.py`, `github_fake.py`, `run.py` and `cli.py` get small
additions. Build order is REVIEW-PUBLISH, FORK-SECURITY, FORK-PUBLISH,
EVAL-SUITE, so `publish.py` takes plain data (no `Event`, no `Inputs`) and
FORK-PUBLISH calls the same `run._publish` step for `mode: publish`.

**Flow step 8, new order** (one write at a time, PARTIAL-RUNS-AC02):
`next_statuses` (pure) -> read what is posted -> `publish.plan` (pure) ->
`publish.send` (review or in-place summary update, then fixed threads) ->
SARIF build, file and upload -> `incremental.advance` + `StoreRepo.save` ->
job summary -> outputs -> gate. The store is saved after publishing, so a
rate-limited publish write leaves `done=None` and records no reuse key
(REVIEW-INCREMENTAL-AC06). Only a trusted run (`mode: both`, not a fork;
later also `mode: publish`) reads markers for publishing or writes; an
analyze or fork run writes only the job summary (ACTION-IO-AC07).

- **One review (AC01):** `GitHubClient.create_review(number, commit_id,
  body, comments)` has no `event` parameter; `HttpGitHub` always sends
  `"event": "COMMENT"` (a module constant), and a test greps the package
  source for `APPROVE` and `REQUEST_CHANGES`. Each comment is
  `{path, line, side: "RIGHT", body}` plus `start_line`/`start_side` only
  for a range whose two ends sit in the same hunk. `publish.place` puts a
  finding on a line of the diff or returns None:
  - code finding: `end_line` if it is a head-side line of a hunk of that
    file (added or context); else the first line of the range in a hunk;
  - AC-level finding: the first non-blank added line inside its AC
    section of `spec.md` (`specdoc.ac_lines` on the head text); none when
    the section did not change;
  - None means **summary only**: the finding keeps its `max-comments`
    slot (COST-NOISE-AC02 counts findings, not placements) and is marked
    "summary only" in the body table.
  - (Superseded 2026-12-01 by the end-to-end fixes: a hunk finding now
    spans its first to last non-blank added line, `checks._hunk_anchor`;
    see the REVIEW-CHECKS design, Placement. Kept for history.)
  - **Anchor on the first NON-BLANK added line.** `checks._first_added`
    today anchors hunk findings on the hunk's first added line, which can
    be blank: the comment lands on an empty line and, worse, the
    fingerprint's code becomes `""`, so adding blank lines above moved code
    changes the fingerprint (the EVAL-SUITE run lost 4 of 5 moved findings).
    It now returns the first added line whose text is not blank, falling
    back to the first added line only when every added line is blank. The
    REVIEW-CHECKS design's Placement bullet is updated in the same task
    (design text, not AC text; owner question 1).
  - A **422** on `create_review` (GitHub refused a line, for example a
    diff that differs from ours) is retried once without comments. The
    body of that retry **keeps the refused comments' finding markers**
    (`<!-- specone-review:fp=... -->`, before the summary marker), and those
    findings show as "summary only". Later runs read finding markers from
    bot review bodies too, so the same comment is not planned again and a
    422 does not make a new review on every run (AC04).
- **Comment content (AC02):** `publish.comment_body` writes, in order:
  `**<severity>** · <lens> · <AC ID>: <AC title>`, the explanation
  (`first_sentences(summary, 3)`; a version string such as `v1.2` is not a
  sentence end), the evidence in a fenced block, "Found by n of m passes"
  (deterministic findings: "check without LLM"), the short fingerprint,
  how to waive ("reply `/specone waive <reason>` or resolve this thread;
  needs write access"), and last the marker
  `<!-- specone-review:fp=<fingerprint> -->`.
  - All model and pull request text (summary, evidence, AC title) goes
    through `publish.inert`: `html.escape`, then `markers.escape` (`<!--`,
    `-->`, `@name`), then a backslash before Markdown link and image
    syntax (`[ ] ( ) !`) and `#`, so model text cannot form a live link, an
    image, an issue backlink, a marker or a mention.
  - Evidence goes in a fence longer than any backtick run inside it (the
    `summary.code` rule), after `markers.escape`: `read_markers` reads raw
    bodies, so a forged marker inside a code block would still match.
    Evidence is cut at 2,000 characters with "(cut)".
- **Summary body (AC03):** `summary.render` gains the parts below; the
  current lines (`ACs touched: ...; settled: N.`, the findings table
  `| Severity | Lens | AC | Finding | ID |`, the cost line) stay as they
  are, because older tests and the EVAL-SUITE harness read them.
  - AC table `| AC | touched | tested | verdict |`, shown on every run
    (`-` when there is no verdict). `touched` says how:
    `code`, `tests`, `spec`, comma-joined (`summary.touched_how` from
    `ReviewMap`; owner question 2).
  - `Open findings by severity: blocker n, major n, minor n, nit n.`
    (all four, worst first).
  - `N earlier findings still open, M fixed, K settled.` "Earlier" means
    a fingerprint with a trusted marker on this pull request from an
    earlier run; its status after this run decides the bucket (`open`,
    `fixed`, `accepted` or `waived`).
  - Files no spec covers and findings over `max-comments` (already there).
  - `publish.review_body(markdown, summary_marker, kept)` cuts the
    Markdown so the whole body stays under 65,536 characters, adds
    "(summary truncated)" when cut, then appends the kept finding markers
    and the summary marker, so a cut never drops a marker.
  - The summary marker `<!-- specone-review:summary sha=<head> key=<key> -->`
    is written only from a complete run's `incremental.Done`; a failed or
    partial run writes none (REVIEW-INCREMENTAL-AC06). When a partial run
    updates an earlier summary in place, it **carries the earlier summary
    marker over unchanged**, so the marker fallback still knows the last
    complete run.
  - **The summary marker is read back.** `run._read_store`'s marker
    fallback (FINDINGS-STORE-AC06) reads `github.reviews(pr)` bodies
    besides issue and review comments, all filtered by the action's user
    ID, and keeps a rebuilt store when it has entries or a `PrState`
    (today a summary-only rebuild is dropped).
- **No duplicate posts (AC04):** `publish.read_posted(comments, reviews,
  bot_id)` returns the fingerprints in trusted markers (review comments,
  issue comments and bot review bodies) and the newest bot review whose
  body starts with `## specone-review` (other actions also post as
  `github-actions[bot]`, so the author ID alone is not enough).
  `publish.plan`:
  - new comments = `selection.inline` minus posted fingerprints minus
    findings with no placement;
  - new comments exist: one `create_review` with the full body;
  - none, and an earlier summary exists: `update_review_body` in place
    (`PUT /pulls/{n}/reviews/{id}`), keeping its finding markers;
  - none, and no earlier summary: one review with event `COMMENT` and no
    inline comments when the run has open findings or fails the gate (or
    is partial); else no review write, and the job summary says "no new
    findings to post" (AC04 as changed 2026-12-01, proposal item 1).
  - a reused run whose body (with the SARIF digest marker) equals the last
    summary's: no update and no SARIF upload (AC04, AC06 as changed
    2026-12-01, proposal item 2).
  - Markers by any other author are ignored, so a forged marker in a user
    comment never stops a post.
- **Fixed threads (AC05):** `store.Thread` gains `thread_id: str = ""`
  (GraphQL node ID) and `comment_id: int = 0` (first comment's database
  ID); `HttpGitHub.review_threads` asks for `id`. For each thread whose
  first comment is the bot's, whose finding is `fixed` after
  `next_statuses`, and that is not resolved, `plan.close` lists it.
  Reply and resolve are decided separately: reply "Fixed in <head[:7]>"
  (`POST /pulls/{n}/comments/{comment_id}/replies`) only when the bot has
  no "Fixed in" reply there yet; then `resolveReviewThread` (GraphQL). A
  run that replied but failed to resolve resolves on the next run without
  a second reply. The bot's own resolution changes no status
  (FINDINGS-STORE-AC04), so the entry stays `fixed`. A fixed finding that
  comes back reopens as `open` (FINDINGS-STORE-AC05) but its thread stays
  resolved; it is listed as open in the body (owner question 4).
- **SARIF (AC06):** `sarif.build(counted, heading_lines, version)`:
  every open finding that passed reproduction (`gate.counted`, so any
  severity, not limited by `min-severity` or `max-comments`; unconfirmed
  and settled excluded). One run, `tool.driver.name` `specone-review`,
  rules sorted by ID, `automationDetails.id` `specone-review/` (category
  `specone-review`), each result with `ruleId` `<lens>/<rule>`,
  `level` from `LEVELS` (blocker and major `error`, minor `warning`, nit
  `note`), `message.text` the plain summary, and
  `partialFingerprints.primaryLocationLineHash` = our fingerprint.
  Code findings point at `path` and `startLine`/`endLine`; AC-level
  findings at their `spec.md` and the AC heading line
  (`specdoc.ac_lines`). Output is canonical (sorted keys, results sorted
  by path, line, fingerprint).
  - `sarif.check(doc)` checks the fields we write (version `2.1.0`,
    `$schema`, runs, tool name, every result's `ruleId`, `level`,
    `message.text`, location, fingerprint) by hand; the full JSON schema
    would need a dependency.
  - The file goes to `$RUNNER_TEMP/specone-review.sarif` and its path is the
    `sarif-file` output. `RUNNER_TEMP` missing (only outside Actions): the
    document is still built and uploaded, no file is written, `sarif-file`
    is empty and the summary says why (owner question 5). `sarif: false`:
    nothing is built, `sarif-file` is empty.
  - `sarif.upload` encodes gzip (`mtime=0`) then base64 and skips with a
    reason, before any call, when `check` fails, results exceed
    `MAX_RESULTS = 25_000`, or the gzip exceeds `MAX_GZIP_BYTES = 10 *
    1024 * 1024` (read at call time). It posts `commit_sha=<head>`,
    `ref=refs/pull/<n>/head`. A 403, 404, 413 or 422 that is not a rate
    limit means "code scanning not available or upload rejected": skipped,
    a summary note containing "SARIF" and "skipped" plus the reason, the
    run does not fail. A SARIF 403 is **not** the ACTION-IO-AC07 read-only
    path (a token without `security-events: write` can still post the
    review). A rate limit is a `github_rate_limit` partial and stops all
    later writes. Zero results are still uploaded, which closes earlier
    alerts for the pull request.
- **Job summary (AC07):** every run that gets past the no-specs exit
  writes `summary.render(...)` plus one review line: "Review: <url>" (new
  or updated), "No review posted: no new findings to post", "No review
  posted: the publish job posts it" (analyze), or the read-only note
  (fork, 403). The AC table, severity counts and cost line are always in
  it, also on reused and analyze runs. `review-url` is the review's
  `html_url` or empty.
- **Writes and failures:** order is review write, thread replies and
  resolves, SARIF upload, store save. A rate-limited write ends the
  GitHub phase (partial, names the call, no later write, fail closed). A
  non-rate-limit 403 on a review or thread write stops every later write
  and gives the read-only note (ACTION-IO-AC07); on the SARIF upload it
  only skips SARIF. A rate-limited publish-phase read (`reviews`,
  comments) is a partial with no writes.
- **Log lines (hardening).** Finding summaries come from the model and,
  in FORK-PUBLISH, rejection details come from the artifact. A newline in
  them can start a line such as `::warning ...` or `::stop-commands::`,
  which GitHub reads as a workflow command. New `errors.log_line(text)`
  replaces `\r`, `\n`, `\v`, `\f`, `\x1c`-`\x1e`, `\x85`, U+2028 and U+2029
  with their `repr` escapes; `cli.main` (both prints), `run._log_gate` and
  `run._log_dropped` use it. FORK-PUBLISH reuses it.

Rejected: one review per finding (AC01); `github/codeql-action/upload-sarif`
in `review/action.yml` (needs a pinned SHA and a second step; the REST endpoint
does the same and keeps the order "review, then SARIF, then gate" inside
one process); a new marker kind for the summary (author ID plus title is
enough); editing the old review on a run that posts a new one (AC01 asks
for exactly one review per run, not one per pull request); posting
inline comments one by one after a 422 (would break "exactly one review").

Risks: `place` must agree with GitHub's diff (merge base to head, `-M`);
FORK-PUBLISH takes its diff from GitHub `compare`, so the 422 fallback is
the safety net there. The SARIF category rule (`automationDetails.id`
prefix), the review, reply, resolve and code-scanning endpoints and the
SARIF limits are re-read in GitHub's docs before tasks 1.6 and 1.11.
Bare URLs in model text still autolink on GitHub; `inert` cannot stop that
without mangling text (they are not Markdown link syntax, and the comment
says it came from a model).

## Interfaces

```python
# publish.py
FIXED_REPLY = "Fixed in {sha7}"
@dataclass(frozen=True)
class Placement: path: str; line: int; start_line: int | None
def place(found: Finding, diff: Sequence[FileDiff],
          ac_lines: Mapping[str, tuple[int, int]]) -> Placement | None
def first_sentences(text: str, limit: int = 3) -> str
def inert(text: str) -> str                       # html, markers, mentions, link/image syntax
def comment_body(found: Finding, ac_title: str, reproduce: int) -> str
@dataclass(frozen=True)
class SummaryReview: review_id: int; html_url: str; summary_marker: str | None
                     kept: tuple[str, ...]        # finding markers in its body
@dataclass(frozen=True)
class Posted: fingerprints: frozenset[str]; last_summary: SummaryReview | None
def read_posted(comments: Sequence[Mapping[str, Any]], reviews: Sequence[Mapping[str, Any]],
                bot_id: int) -> Posted
@dataclass(frozen=True)
class Plan:
    comments: tuple[dict[str, Any], ...]          # REST review comment objects
    comment_fps: tuple[str, ...]                  # same order as comments
    summary_only: frozenset[str]                  # fingerprints with no placement
    update: SummaryReview | None                  # set: update in place, no new review
    create: bool
    close: tuple[Thread, ...]                     # fixed, unresolved bot threads
    replied: frozenset[str]                       # thread IDs that already have "Fixed in"
def plan(inline: Sequence[Finding], *, posted: Posted, diff: Sequence[FileDiff],
         ac_lines: Mapping[str, tuple[int, int]], titles: Mapping[str, str],
         threads: Sequence[Thread], statuses: Mapping[str, str], reproduce: int,
         bot_login: str) -> Plan
def review_body(markdown: str, *, summary_marker: str | None, kept: Sequence[str]) -> str
@dataclass(frozen=True)
class Sent: review_url: str; notes: tuple[str, ...]
            stop: Partial | None                  # github_rate_limit
            read_only: bool                       # non-rate-limit 403 on a review/thread write
def send(github: GitHubClient, *, pr: int, head_sha: str, plan: Plan, markdown: str,
         summary_marker: str | None) -> Sent

# sarif.py
LEVELS: Mapping[Severity, str]; AUTOMATION_ID = "specone-review/"
MAX_RESULTS = 25_000; MAX_GZIP_BYTES = 10 * 1024 * 1024
def build(findings: Sequence[Finding], *, heading_lines: Mapping[str, int],
          version: str) -> dict[str, Any]
def check(doc: Mapping[str, Any]) -> list[str]   # problems; [] = fine
def encode(doc: Mapping[str, Any]) -> tuple[str, int]   # (base64 of gzip, gzip bytes)
def write(doc: Mapping[str, Any], path: Path) -> None
def upload(github: GitHubClient, doc: Mapping[str, Any], *, commit_sha: str,
           ref: str) -> str | None               # None = uploaded; else the skip reason
                                                 # raises GitHubError only when rate limited

# summary.py (additions)
def touched_how(review_map: ReviewMap) -> dict[str, tuple[str, ...]]   # AC -> ("code","spec",...)
@dataclass(frozen=True)
class Earlier: open: int; fixed: int; settled: int
def render(..., touched_how: Mapping[str, Sequence[str]] | None = None,
           earlier: Earlier | None = None, summary_only: frozenset[str] = frozenset(),
           review_line: str | None = None) -> str
def severity_line(findings: Sequence[Finding]) -> str

# specdoc.py
def ac_lines(text: str) -> dict[str, tuple[int, int]]   # AC ID -> (heading line, last line)
# markers.py
def fingerprints(body: str) -> list[str]          # every finding marker in a body
# errors.py
def log_line(text: str) -> str
# store.py
class Thread: fingerprint; resolved_by; replies; thread_id: str = ""; comment_id: int = 0
# github.py (protocol + HttpGitHub; FakeGitHub mirrors them and records writes)
def reviews(self, number: int) -> list[dict[str, Any]]                 # paged
def create_review(self, number: int, commit_id: str, body: str,
                  comments: Sequence[dict[str, Any]]) -> dict[str, Any]   # event COMMENT inside
def update_review_body(self, number: int, review_id: int, body: str) -> None
def reply(self, number: int, comment_id: int, body: str) -> None
def resolve_thread(self, thread_id: str) -> None
def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None
```

`update_review_body` returns None, as `review/ARCHITECTURE.md` and the
existing `ForbiddenGitHub` in `review/tests/test_action_io.py` already say; the
URL comes from the review found by `read_posted`. `FakeGitHub` gains
`reviews: dict[int, list[dict]]`; `create_review` stores the review as the
bot account with `id` and `html_url`, adds bot inline comments with
`path`/`line`, and opens one thread per comment with a string `id`
(`PRRT_<n>`); `reply` and `resolve_thread` update those threads. Every new
write calls `_check(method)` first and records `(method, args)`.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/publish.py` | New: place, comment body, posted markers, plan, body, send | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC02, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05 |
| `review/src/specone_review/sarif.py` | New: build, check, encode, write, upload | REVIEW-PUBLISH-AC06 |
| `review/src/specone_review/summary.py` | 4-column AC table, severity line, earlier line, summary-only mark, review line | REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC07 |
| `review/src/specone_review/checks.py` | `_first_added`: first non-blank added line | REVIEW-PUBLISH-AC01 |
| `review/src/specone_review/specdoc.py` | `ac_lines` | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC06 |
| `review/src/specone_review/markers.py` | `fingerprints(body)` | REVIEW-PUBLISH-AC04 |
| `review/src/specone_review/store.py` | `Thread.thread_id`, `comment_id`; `read_threads` fills them | REVIEW-PUBLISH-AC05 |
| `review/src/specone_review/errors.py` | `log_line` | REVIEW-PUBLISH-AC02 |
| `review/src/specone_review/github.py` | `reviews`, `create_review`, `update_review_body`, `reply`, `resolve_thread`, `upload_sarif`; thread `id` | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06 |
| `review/src/specone_review/github_fake.py` | The same methods in memory, writes recorded | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06 |
| `review/src/specone_review/run.py` | Flow step 8 order, `_publish`, review bodies in the marker fallback, `sarif-file` and `review-url` outputs, `log_line` | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC06, REVIEW-PUBLISH-AC07 |
| `review/src/specone_review/cli.py` | `log_line` on both error prints | REVIEW-PUBLISH-AC02 |
| `review/tests/test_review_publish.py` | New: all tests below | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC02, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06, REVIEW-PUBLISH-AC07 |
| Older test files (see "Older tests to update") | Assertions that this spec legitimately changes | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06 |
| `specs/features/review-checks/design.md` | Placement bullet: first non-blank added line | REVIEW-PUBLISH-AC01 |
| `review/ARCHITECTURE.md` | Flow step 8 order, publishing and SARIF interfaces, `Thread` fields, review bodies in the marker fallback, `log_line`, `RUNNER_TEMP` rule | REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC06 |
| `specs/features/review-publish/spec.md` | Front matter `code:` and `tests:` only | REVIEW-PUBLISH-AC01 |

No `review/action.yml`, workflow or example change: the upload uses the REST API,
so no third-party action and no SHA is needed.

## Test plan

All in `review/tests/test_review_publish.py`, named `test_REVIEW_PUBLISH_ACnn_...`;
fixture AC IDs from `review/tests/support/ac.py`; `FakeGitHub`, `StubLlm` and the
fake specone runner; no network, no subprocess. `Thread` fixtures are built
with keywords only (the lost R3 helper passed `resolved_by` and `replies`
both by position and by keyword and raised `TypeError`). Fixtures that
need a finding to stay unconfirmed put it on a line no pass-2 finding
covers (`noise._same` matches by AC and overlapping location).

| AC | Tests |
|---|---|
| REVIEW-PUBLISH-AC01 | `place`: added line, context line, range in one hunk gets `start_line`, range across hunks gets one line, outside every hunk is None, AC-level finding on the first non-blank added line of its section, unchanged section is None, never `position`. `_first_added`: blank lines first give the first non-blank line; all-blank hunk gives the first added line; a move that adds 3 blank lines above keeps the fingerprint. `HttpGitHub.create_review` body has `event: COMMENT` and no parameter can change it; no package source file holds `APPROVE` or `REQUEST_CHANGES`. Run: 3 placeable findings give exactly one `create_review` with 3 comments on `head_sha`; 422 is retried once without comments and the retry body holds their finding markers |
| REVIEW-PUBLISH-AC02 | `first_sentences` keeps 3, does not split `v1.2`; `comment_body` has severity, lens, AC ID and title, explanation, evidence, "n of m", "check without LLM" for deterministic, short fingerprint, waive text, and ends with the marker; forged `<!-- specone-review:fp=... -->`, `-->`, `@octocat`, `[x](https://e)`, `![](https://e)` and `#12` in summary, evidence and title: `read_markers` on the body finds only the real fingerprint, no live `@name`, no unescaped `[`/`!`; evidence with a backtick run cannot close its fence. `log_line`: a summary `"x\n::warning::y"` prints on one line; `cli.main` error with a newline prints one line |
| REVIEW-PUBLISH-AC03 | `render`: header `AC \| touched \| tested \| verdict` with `code`/`tests`/`spec`; severity line with all four counts; "N earlier findings still open, M fixed, K settled" from three trusted markers (one open, one fixed, one waived); not-covered files; over-limit list; summary-only mark. `review_body`: marker last, body under 65,536 with "(summary truncated)" and all markers kept; `None` writes no marker. Run: complete run's marker is `summary_marker(head, key)`; budget stop, LLM error and size cap write none; a partial in-place update carries the earlier marker. `_read_store` with no state ref reads a summary marker that exists only in a bot review body |
| REVIEW-PUBLISH-AC04 | `read_posted`: bot review comments, issue comments and bot review bodies count; another author's marker and another bot-login-less review do not; newest bot review starting with `## specone-review` is the summary. Run: second run with nothing new: no `create_review`, one `update_review_body` on the first review, no comment; marker in a user comment does not stop a post; a third run after a 422 fallback creates no new review; first run with no inline comment makes no review write; REVIEW-INCREMENTAL-AC07 re-run after a budget stop posts no comment twice |
| REVIEW-PUBLISH-AC05 | `plan.close` holds only unresolved, bot-started, `fixed` threads; a user's "Fixed in" reply does not count as the bot's. Run: one reply "Fixed in <sha7>" then one resolve; open finding's thread, resolved thread and user thread untouched; status stays `fixed`; second run sends nothing; a resolve that failed after the reply is retried next run with no second reply. `HttpGitHub`: reply path, GraphQL `resolveReviewThread`, thread `id` read |
| REVIEW-PUBLISH-AC06 | `build`: version, `$schema`, `automationDetails.id`, sorted rules, `ruleId`, each level, `primaryLocationLineHash`, code region, AC heading line in `spec.md`; canonical output. `check` rejects missing `ruleId`, wrong version, no runs. `encode` round-trips (gunzip of base64). `upload`: ref `refs/pull/<n>/head`; 403, 404, 413, 422 give a reason; rate limit raises; failed `check`, 25,001 results and a patched small `MAX_GZIP_BYTES` skip with no call. Run: upload holds a nit, a below-`min-severity` and an over-`max-comments` finding, not unconfirmed or waived ones; file at `$RUNNER_TEMP/specone-review.sarif` equals the uploaded document; rejected upload adds a "SARIF ... skipped" note, exit 0, store still saved; SARIF 403 does not give the read-only note; `sarif: false` uploads nothing and `sarif-file` is empty; no `RUNNER_TEMP`: uploaded, no file, note, `sarif-file` empty |
| REVIEW-PUBLISH-AC07 | Job summary of a full run (AC table, severity line, cost, "Review: <url>", `review-url` set), a reused run (link to the updated review), an analyze run (no write, names the publish job), a run with nothing to post, a fork run (read-only note) |

## Older tests to update

These assert behaviour that the approved REVIEW-PUBLISH ACs change; each
change narrows or updates the assertion and keeps the test's own AC.

- **3-column AC table -> 4 columns (AC03):**
  - `review/tests/test_review_checks.py::VerdictTableTest::test_REVIEW_CHECKS_AC02_summary_shows_each_verdict_in_the_ac_table`: header `["AC", "touched", "tested", "verdict"]`, verdict at `row[3]`;
  - `review/tests/test_review_checks.py::test_REVIEW_CHECKS_AC02_verdicts_findings_and_prompt_order_in_a_run` and `::test_REVIEW_CHECKS_AC02_two_passes_confirm_the_finding`: rows such as `| <SHOP AC1> | code, spec | yes | partly |`;
  - `review/tests/test_review_incremental.py::test_REVIEW_INCREMENTAL_AC02_new_verdicts_reach_table_and_store`: `| <SHOP AC> | code | yes | implemented |`;
  - the `review/tests/test_review_checks.py` module docstring line naming the table.
- **SARIF upload and summary update counted as writes (AC04, AC06):**
  - `review/tests/test_review_map.py::test_REVIEW_MAP_AC04_job_summary_lists_not_covered_once_no_inline`: leave `upload_sarif` and `update_review_body` out, and assert no review comment has a not-covered path;
  - `review/tests/test_findings_store.py::test_FINDINGS_STORE_AC06_store_with_unknown_status_uses_markers` (the "unreadable store is never overwritten" assertion): assert no `create_commit` and no `set_ref` instead of `writes == []`;
  - `review/tests/test_review_incremental.py::test_REVIEW_INCREMENTAL_AC04_nothing_new_is_posted`: assert no `create_review`, `reply` or `resolve_thread` (the in-place `update_review_body` and the SARIF re-upload are not new comments; owner question 6).
- **Thread items gain `id` (AC05):** `review/tests/test_clients.py::test_FINDINGS_STORE_AC04_review_threads_across_pages`: expected items gain `"id"` (and the `thread_node` fixture gains an `id`).
- **Not changed, checked:** `ACTION_IO_AC05`/`AC06`/`AC07` `writes == []` tests are analyze, no-specs or fork runs, which make no write; `PARTIAL_RUNS_AC02` rate-limit tests still hold, because publish writes come first and a rate-limited write stops every later one. The analyze-run `RUNNER_TEMP` requirement is FORK-SECURITY's, not this spec's: this design writes no file and raises nothing when `RUNNER_TEMP` is missing, so no older test needs `RUNNER_TEMP` for REVIEW-PUBLISH.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `gzip.compress(mtime=0)`, `base64`, `json`, `html.escape`, `re` | Python 3.11+ stdlib | Python docs |
| `POST /repos/{o}/{r}/pulls/{n}/reviews` (`commit_id`, `body`, `event`, `comments[].path/line/side/start_line/start_side`) | REST `2022-11-28` | GitHub REST docs; re-read before task 1.6 |
| `PUT /repos/{o}/{r}/pulls/{n}/reviews/{id}`, `GET .../reviews` (paged) | REST `2022-11-28` | GitHub REST docs; re-read before task 1.8 |
| `POST /repos/{o}/{r}/pulls/{n}/comments/{id}/replies`, GraphQL `resolveReviewThread`, `PullRequestReviewThread.id` | REST and GraphQL | GitHub docs; re-read before task 1.10 |
| `POST /repos/{o}/{r}/code-scanning/sarifs` (`commit_sha`, `ref`, `sarif` gzip+base64), category from `automationDetails.id`, 10 MB gzip and 25,000 results limits | REST `2022-11-28` | GitHub code scanning docs; re-read before task 1.11 |
| SARIF 2.1.0 (`partialFingerprints`, `automationDetails`) | OASIS SARIF 2.1.0 | Spec and GitHub's SARIF support page |
| `github/codeql-action/upload-sarif` | not used | rejected (see Approach) |

## New dependencies

None. No new action and no SHA.

## Tasks

- [x] 1.1 Update `review/ARCHITECTURE.md`: Flow step 8 order, publishing and SARIF interfaces, `Thread` fields, review bodies in the marker fallback, `log_line`, the `RUNNER_TEMP` rule (covers: REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC06)
- [x] 1.2 Write failing tests: `place`, `_first_added` on blank lines and a blank-line move keeping the fingerprint, `ac_lines` (covers: REVIEW-PUBLISH-AC01)
- [x] 1.3 Implement `publish.place`, `specdoc.ac_lines`, the `checks._first_added` fix and the REVIEW-CHECKS design Placement bullet (covers: REVIEW-PUBLISH-AC01) — the `_first_added` fix and the Placement bullet were already made by EVAL-SUITE task 1.10
- [x] 1.4 Write failing tests: `comment_body`, `first_sentences`, `inert` against forged markers, mentions, links, images and `#n`, the evidence fence, `log_line` in `_log_gate` and `cli.main` (covers: REVIEW-PUBLISH-AC02)
- [x] 1.5 Implement `publish.comment_body`, `inert`, `first_sentences`, `errors.log_line` and its use in `cli.py` and `run.py` (covers: REVIEW-PUBLISH-AC02)
- [x] 1.6 Write failing tests, then implement `create_review` in `HttpGitHub` and `FakeGitHub` (event fixed), the one-review run and the 422 retry keeping finding markers (covers: REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC04)
- [x] 1.7 Write failing tests: `render` table, severity line, earlier line, summary-only mark; `review_body` cut and markers; no marker on partial runs; carried marker on a partial update; summary marker read from a bot review body (covers: REVIEW-PUBLISH-AC03)
- [x] 1.8 Implement `summary` additions, `touched_how`, `review_body`, `markers.fingerprints`, `reviews` and `update_review_body` in both clients, and review bodies in `run._read_store` (covers: REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04)
- [x] 1.9 Write failing tests, then implement `read_posted`, `plan` and `send` for skip, create and in-place update, with the write-failure rules (rate limit, 403) (covers: REVIEW-PUBLISH-AC04)
- [x] 1.10 Write failing tests, then implement `Thread.thread_id`/`comment_id`, thread `id` in `HttpGitHub`, `reply`, `resolve_thread` and fixed-thread closing with separate reply and resolve (covers: REVIEW-PUBLISH-AC05)
- [x] 1.11 Write failing tests, then implement `sarif.build`, `check`, `encode`, `write`, `upload`, `upload_sarif` in both clients, the `sarif-file` output and the skip notes (covers: REVIEW-PUBLISH-AC06)
- [x] 1.12 Write failing tests, then implement the run wiring: Flow step 8 order, store saved after publishing, job summary review line, `review-url` output (covers: REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC06, REVIEW-PUBLISH-AC07)
- [x] 1.13 Update the older tests listed in "Older tests to update", each narrowed to what its own AC forbids (covers: REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06)
- [x] 1.14 Fill `code:` and `tests:` in the REVIEW-PUBLISH front matter (covers: REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC07)
- [x] 1.15 Run `make check` and `specone validate --root . REVIEW-PUBLISH --require-tests` (covers: REVIEW-PUBLISH-AC01, REVIEW-PUBLISH-AC02, REVIEW-PUBLISH-AC03, REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC05, REVIEW-PUBLISH-AC06, REVIEW-PUBLISH-AC07)
- [x] 1.16 Owner-accepted 2026-12-01 (proposal 2026-12-01-e2e-review-followups items 1 and 2): failing tests, then `publish.plan(needs_review=)` (a first run with open findings or a failing gate creates one review without inline comments) and `publish.send(reused=, sarif_marker=)` with `sarif.digest` and `markers.sarif_marker` (a reused run whose body, which holds the SARIF digest, equals the last summary's sends no update and no upload) (covers: REVIEW-PUBLISH-AC04, REVIEW-PUBLISH-AC06)

## Owner questions

Each has a recommended answer; none changes AC text.
**Answered 2026-12-01:** the owner accepted every recommendation
(PROGRESS owner question 14); questions 3 and 6 then changed AC04 and AC06
through proposal items 1 and 2.

1. Anchor hunk findings on the first non-blank added line (changes the
   REVIEW-CHECKS design text, not an AC)? Recommended: yes.
2. AC03 `touched` column: REVIEW-MAP lists every AC of a touched spec, so
   "yes" would always show. Recommended: show how (`code`, `tests`, `spec`).
3. First run with nothing to post inline and no earlier summary: no review
   at all (strict AC04). Recommended: build strictly; a body-only first
   review would need an AC04 proposal. **Decided 2026-12-01:** the owner
   accepted the AC04 proposal; a first run with open findings or a failing
   gate posts a body-only review (task 1.16).
4. A fixed finding that comes back keeps its bot-resolved thread (AC04
   forbids a duplicate comment). Recommended: list it as open in the body;
   "unresolve the thread" as a later proposal.
5. `RUNNER_TEMP` missing (outside Actions): upload anyway, no file,
   `sarif-file` empty, note. Recommended: yes (no error).
6. A reused run (REVIEW-INCREMENTAL-AC04) updates the summary in place and
   re-uploads SARIF; please confirm this fits "no new comment is posted".
   Recommended: yes. **Decided 2026-12-01:** confirmed; a reused run whose
   summary text and SARIF equal the last run's now sends neither (task 1.16).
