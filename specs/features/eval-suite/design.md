# Design: Evaluation suite for review quality and stability (EVAL-SUITE)

## Host plan

None.

## Approach

EVAL-SUITE is built last (R4), after REVIEW-PUBLISH, FORK-SECURITY and
FORK-PUBLISH are built and `make check` is green. It runs the **real
pipeline**: every specone-review run calls `run.run` with the production
reviewer (`reviewer=None`, so `checks.AcReviewer`) and the action's default
inputs (ACTION-IO-AC02). The harness only supplies the three seams of
`review/ARCHITECTURE.md` (Principles, item 2) plus a recorded git repository:

| Seam | Paid run (owner) | Tests |
|---|---|---|
| git | `recorded.Repo`: local work repo plus a local bare `origin` | same |
| specone | real specone (`--specone PATH`, through `SpeconeCli`) | `review/tests/support/eval_specone.DiskSpeconeRunner` (answers from the `--root` tree on disk); real-specone contract test when `SPECONE_EXE` is set |
| GitHub | `FakeGitHub` (the AC07 "local stand-in") | same |
| LLM | `RetryingClient(provider client)` wrapped in `CountingLlm` | `review/tests/support/eval_llm.OracleLlm` (answers from the labels; can inject misses, false positives and run-to-run changes) |

The corpus and the runner stay **inside this repository** (no separate repo
or shared package): the runner is the subpackage `review/src/specone_review/evalsuite/`
(type-checked and covered by `make check` like the rest), the corpus is data
under `review/evals/`. Nothing in the action imports `evalsuite`.

### Corpus (AC01)

`review/evals/corpus/<case-id>/`:

- `case.json`: `{"id", "kind", "clean_kind", "title", "pr_number",
  "deleted": [paths], "pushes": {...}}`. `kind` is one of
  `ac-test-deleted`, `ac-implemented-wrongly`, `unrequested-behavior`,
  `approved-ac-changed`, `clean`; `clean_kind` (clean only) is `rename`,
  `reformat` or `feature`.
- `labels.json`: `{"findings": [{"ac", "lens", "path", "start_line",
  "end_line", "note"}], "verdicts": {AC ID: verdict}}`. `ac` is null for
  `unrequested-change` (REVIEW-CHECKS gives that lens no AC). A clean case
  has `"findings": []`.
- `base/**` (the whole base tree) and `head/**` (only the files that change
  at head). **Every file under `base/` and `head/` ends in `.fixture`**;
  `recorded.py` strips the suffix when it commits. Without the suffix this
  repo's own `specone trace`/`validate`, ruff, mypy and unittest discovery
  would read corpus `test_*.py` files and `spec.md` files as ours.
  `case.json` and `labels.json` have no suffix and hold no test code.

`corpus.check(root, *, v1=False) -> list[str]` returns one problem per line,
each naming the case and the field. It rejects: a case ID outside
`[a-z0-9][a-z0-9-]{0,63}`; an absolute path, `..`, a backslash, a symlink or
any file without `.fixture` under `base/`/`head/`; a file over 256 KiB;
unknown kind, clean kind, lens or verdict; a label AC that no head (or base,
for removed ACs) spec defines; a line range outside the head file; labels on
a clean case; a defect case with no label. `--v1` also requires the decided
shape (EVAL-SUITE open question 3): 5 cases per defect kind and 10 clean,
with at least one `rename` and one `reformat` (recommended 3 each, owner
question 4). `corpus.digest(root)` is the SHA-256 over sorted
(path, bytes) pairs and goes into the results (AC06).

**AC-level findings** (`ac-tested`, the `spec-drift` blocker) have no code
location. For matching they are placed where SARIF places them
(REVIEW-PUBLISH-AC06): the AC's heading line in its head `spec.md`. Labels
for `ac-test-deleted` and `approved-ac-changed` therefore name the spec path
and the heading line.

The v1 corpus is 30 synthetic cases on 4 or 5 small fictional Python
projects (spec constraint: no customer code), drafted and labelled by the
lead engineer and spot-checked by the owner (decided 2026-12-01).

### Recorded pull requests (AC01, AC07)

`recorded.build(case, dest) -> Repo` runs inside a directory from
`tempfile.mkdtemp()` (the only place the suite ever deletes, and only its
own):

1. `git init --object-format=sha1` a bare `origin` and a work repo, with
   `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL` pointing to an empty file in
   the temp dir, `HOME` set to the temp dir, fixed `GIT_AUTHOR_*` and
   `GIT_COMMITTER_*` names, emails and dates, `commit.gpgsign=false`, and
   `uploadpack.allowAnySHA1InWant=true` on `origin`. The same case gives the
   same base and head SHAs on every machine.
2. Commit `base/` (suffix stripped), then apply `head/` and `deleted`,
   commit, push both to `origin`. Each extra push in `pushes` (used by AC03)
   is one more commit.

Every git call is an argv list with a timeout (never a shell), through the
same environment allowlist as `gitcmd` (no secret reaches git). `run.run`
then gets `Git(workspace)`, which fetches from the local `origin`, so no
network is touched.

### One specone-review run (`systems.SpeconeReview`)

For one (case, SHA, `FakeGitHub`), the harness:

- writes a same-repository `pull_request` event (head SHA, base SHA,
  `pr_number`) to a temp file and loads it with `event.load_event`;
- builds `Inputs` with `inputs.parse_inputs` from the action defaults plus
  `llm-provider`, `llm-model`, `llm-base-url` and the key from
  `SPECONE_REVIEW_API_KEY`, and `specs_path` from `inputs.config_specs_dir`
  on the checked-out head, as `cli.main` does;
- passes an `env` that holds only `GITHUB_OUTPUT`, `GITHUB_STEP_SUMMARY`
  and `RUNNER_TEMP` (temp paths) and **no** `GITHUB_TOKEN` (AC07);
- calls `run.run(..., report=collector)`.

**What the run reports.** `run.run` gains one keyword-only argument,
`report: Callable[[RunReport], None] | None = None`, called once at the end
of every run (reviewed or reused) with values the pipeline already has:

```python
@dataclass(frozen=True)
class RunReport:
    findings: tuple[Finding, ...]        # open findings after next_statuses
    posted: tuple[str, ...]              # fingerprints in selection.inline (what the review shows)
    settled: tuple[str, ...]             # found findings already accepted or waived
    verdicts: Mapping[str, str]          # AC ID -> verdict (new or carried)
    cost: budget.CostReport
    reused: bool
    partials: tuple[limits.Partial, ...]
```

It is reporting only: `None` (the default, and what `cli.main` passes)
changes nothing. This avoids scraping the job-summary markdown, whose
format no approved AC fixes. A **contract test** keeps the report honest
against what was really posted: every inline comment in `FakeGitHub`
carries a `fp=` marker in `posted`; every fingerprint in `posted` is
either such an inline comment, a marker kept in a bot review body by the
422 fallback (REVIEW-PUBLISH, `markers.fingerprints`), or an AC-level
finding listed in the summary body; and every `posted` fingerprint is in
the SARIF file with the same lens, rule and location.

`Outcome` (per run) = the report's posted findings as `Comment(ac_id, lens,
path, start_line, end_line, fingerprint, inline)`, the new comments of
this run (`fp=` markers in `FakeGitHub` writes made during the run, plus
markers kept in a new bot review body), verdicts, `CountingLlm.calls`,
`cost_usd`, tokens, seconds (injected `clock`, default `time.monotonic`)
and the exit code.

### Quality metrics and gate (AC02)

`metrics.py` is pure.

- **Match:** a comment matches a label when `ac`, `lens` and `path` are
  equal and `[start_line, end_line]` overlap. One label can be matched by
  several comments; each comment is correct or wrong on its own.
- **Precision** of one run: correct posted comments ÷ all posted comments,
  pooled over the corpus. With no posted comment at all it is 1.0 (owner
  question 3); the recall gate still fails a reviewer that posts nothing.
- **Recall** per defect kind of one run: labels matched by at least one
  posted comment ÷ labels of that kind.
- **Verdict accuracy:** labelled verdicts equal to the run's verdict ÷
  labelled verdicts; a missing verdict is wrong; `None` when no outcome has
  verdicts (PR-Agent).
- **Comments, cost and time per pull request:** per case, then the mean.
- **Median of K = 3:** precision, recall per kind and verdict accuracy are
  the median of the three runs; per-case comments, cost and time are the
  median per case, then averaged.
- **Gate** (specone-review only; baselines never gate):
  `gate(summary, cases, *, agreement, stability) -> list[str]`, empty means
  pass. It fails when median precision < `MIN_PRECISION = 0.80`, any kind's
  median recall < `MIN_RECALL = 0.60`, any clean case's median comments
  > 0, agreement < `MIN_AGREEMENT = 0.80` (AC04), or any AC03 check fails.
  Each reason names the metric, the value and the threshold.

Quality runs use **reuse off**: each of the K runs gets a fresh `FakeGitHub`
and an empty store, so no state carries between runs.

### Stability with reuse on (AC03)

`stability.sequence(case, reviewer, workdir)` on one `FakeGitHub` and one
store (state ref in `FakeGitHub`):

1. Review at head (run A).
2. Review the same SHA again: must make 0 LLM calls and post 0 new
   comments.
3. Push one file that no spec covers and is not under a skip glob (the push
   in `case.json`, or `docs/notes-<n>.txt` by default) and review: 0 new
   comments.
4. Waive the first posted finding of run A with a `/specone waive <short>
   <reason>` reply from a write-access user (FINDINGS-STORE).
5. Push moved code: 3 blank lines inserted at the top of each changed code
   file. Review: every fingerprint of run A is found again (open or
   settled, from `RunReport.findings` and `settled`), the waived one is in
   `settled` and is **not** posted, and the re-raised count is 0.

**Re-raised** = fingerprints posted as a new comment in a later run of the
sequence that were already posted or settled earlier. A case where run A
posts nothing reports "no waiver tested" for step 4 (it is not a failure).
`stability.count_re_raised` is reported for every case and its total must
be 0.

**Anchor fix (needed for step 5 and for AC02):** `checks._first_added`
places a hunk finding on the hunk's first added line, which can be blank.
A blank anchor makes the fingerprint's normalized code `""` (decision 0004
item 1), so inserted blank lines change the fingerprint and an added
function after a blank separator is flagged on the blank line, outside its
label. The prior build showed the gate then fails on the label oracle (all
5 unrequested cases miss; 4 of 5 wrong-implementation cases lose their
fingerprint after the move). The fix places the finding on the **first
non-blank added line** of the hunk, falling back to the first added line
when every added line is blank, and counts `+` lines when advancing the
line number. This changes only REVIEW-CHECKS design text (line 64,
Placement), not an AC or a decision; owner question 1.

### Agreement with reuse off (AC04)

Agreement = |F1 ∩ F2| ÷ |F1 ∪ F2|, where Fi is the set of
(case ID, fingerprint) posted by quality run i, pooled over the whole
corpus. Runs 1 and 2 of the K = 3 quality runs are already two fresh
reviews at the same head SHA, so no extra LLM spend. A corpus where both
runs post nothing has agreement 1.0.

### Baselines (AC05)

`baselines.py`, both with `review(repo, sha, github) -> Outcome`:

- **PlainPrompt(llm, *, model, prices):** one request per pull request
  through the same `LlmClient`: the head `spec.md` texts as the prefix, the
  unified diff as the user part, asking for JSON
  `{"comments": [{"ac", "lens", "path", "line", "summary"}], "verdicts":
  {...}}`. The reply is checked by hand like `replies.py`; bad items are
  dropped and counted. Fingerprints use `fingerprint.fingerprint` on the
  anchored line, so agreement is comparable. Cost uses `budget.cost` with
  the same price table.
- **PrAgent(command, runner):** runs the owner-installed PR-Agent CLI as an
  argv list (no shell) with a timeout, `cwd` a temp checkout of the head,
  and an environment that holds only the LLM key variable PR-Agent needs
  and the model setting, never a GitHub token. It reads PR-Agent's local
  review output and maps each issue to `Comment(ac_id=None, lens=None,
  path, lines)`. Its version string must match `^[0-9A-Za-z.+-]{1,40}$`
  to be printed. Cost is reported as "n/a" (the suite cannot see it).

PR-Agent reports no AC, lens or verdict, so under the AC02 rule every one
of its comments is wrong. The report therefore shows the AC02 tables for
all three systems and, beside them, a **location-only** table (same file,
overlapping lines) for all three (owner question 2).

### Results and report (AC06)

`suite.run(...)` writes `results.json` (canonical JSON, sorted keys) and
`posts.json` (every `FakeGitHub` write per system, run and case) to
`--out`. Keys: `date`, `provider`, `model`, `versions`
(`specone_review.__version__`, `specone --version`, PR-Agent, Python),
`corpus.size`, `corpus.sha256`, `k`, `complete`, `gate.passed`,
`gate.reasons`, and per system `runs`, `summary`, `agreement`, and for
specone-review `stability`.

`report.render(results) -> str` is pure and deterministic: date, versions,
provider, model, corpus size and hash, every metric for every system side
by side, the location-only table, stability, the gate result, and a section
**"Where a baseline wins"** that lists each metric where a baseline beats
specone-review (or says "none"). An incomplete run renders "incomplete" at
the top. The report holds numbers, fixed words, case IDs (checked by
`corpus.check`) and version strings (checked as above), never model or
PR-Agent text. `publish RESULTS --out docs/research/eval-results.md`
writes it.

### Offline from GitHub (AC07)

The `evalsuite` package never imports `HttpGitHub` or reads
`GITHUB_TOKEN`; it only builds `FakeGitHub`. git talks only to the local
`origin`. The only network use is the provider client in a paid run. Tests
block `socket.socket`, `socket.create_connection` and
`urllib.request.urlopen` while the whole suite runs with `OracleLlm`.

### Command line and spending

`python -m specone_review.evalsuite check|run|publish`:

- `check CORPUS [--v1]`: exit 0, or 2 with the problems.
- `run --corpus --provider --model [--base-url] --specone PATH
  [--pr-agent CMD] --max-total-usd N --out DIR`: key from
  `SPECONE_REVIEW_API_KEY` (never printed). Refuses (exit 2) a model with no
  entry in `budget.PRICES` (Waiting item 7), a missing or non-positive
  `--max-total-usd`, or a corpus that fails `check --v1`. Before each
  review, if spent + the largest single review cost so far would pass the
  cap, it stops, marks the results incomplete and exits 1.
  Exit 0 gate passed, 1 gate failed or incomplete, 2 usage error.
- `publish RESULTS [--out PATH]`.

Every line the suite prints that holds outside text (case titles, finding
summaries, PR-Agent output, error details) goes through `errors.log_line`
(added in R3), so it cannot start a `::workflow-command` line if the suite
is ever run in CI.

The paid run is an owner step (task 1.21), never run by an agent.

**Rejected:** scraping the job-summary markdown for findings and verdicts
(couples the numbers to unapproved formatting; the prior build needed a
contract test just to notice); a separate eval repository or package
(more moving parts, no gain); running PR-Agent against real GitHub
(breaks AC07); an LLM judge for comments (AC02 forbids human or model
judgement during a run; matching is against labels).

## Risks

- **Harness proves the harness, not the quality.** With `OracleLlm` the
  tests show the pipeline, matching and gate logic work; the quality
  numbers exist only after the owner's paid run. With 30 cases one case
  moves a defect kind's recall by 20 points.
- **PR-Agent's local mode and output format are not verified** against the
  version that will be pinned. The adapter keeps parsing in one function
  with a recorded sample (`review/tests/support/eval_pr_agent.py`); re-check
  against PR-Agent's docs at pinning time. If PR-Agent cannot run without
  the GitHub API, AC05 and AC07 conflict for that baseline: report it as
  "not run" and ask the owner.
- **Labels follow the anchor rule.** A hunk finding sits on one line; a
  label's range must cover the changed block a human would point at. The
  labelling guide in `review/evals/README.md` says so; the owner's spot-check
  catches labels drawn to fit the tool.
- **Verdict labels** assume the pipeline gives a verdict for every touched
  AC; an AC REVIEW-CHECKS does not send to the model (for example a
  spec-only change) shows `-` and counts as wrong. The corpus labels only
  the verdicts the pipeline is asked for (`checks.AcReviewer` order).
- **The report seam can drift** from what is posted; the contract test
  (task 1.9) fails when it does.
- **`OracleLlm` must not see labels through the prompt.** It answers by
  case ID and hunk position from the labels, never by reading
  `labels.json` paths out of the prompt text, so a prompt change cannot
  make it cheat.
- **Real specone and corpus specs.** `specone validate --root .` on this repo
  must still give 0 errors with `review/evals/` present (task 1.20 checks it).
- **Slow tests.** The offline whole-suite test runs about 40 `run.run`
  calls over local git; it runs once in `setUpClass` and on a 6-case
  corpus, not the 30-case one.

## Interfaces (`review/src/specone_review/evalsuite/`)

```python
# corpus.py
Kind = Literal["ac-test-deleted", "ac-implemented-wrongly", "unrequested-behavior",
               "approved-ac-changed", "clean"]
@dataclass(frozen=True)
class Label: ac_id: str | None; lens: Lens; path: str; start_line: int; end_line: int; note: str
@dataclass(frozen=True)
class Case: id: str; kind: Kind; clean_kind: str | None; title: str; pr_number: int
            deleted: tuple[str, ...]; pushes: Mapping[str, Mapping[str, str | None]]
            labels: tuple[Label, ...]; verdicts: Mapping[str, str]; path: Path
class CorpusError(Exception)
def check(root: Path, *, v1: bool = False) -> list[str]
def load(root: Path) -> list[Case]           # sorted by ID; raises CorpusError on any problem
def digest(root: Path) -> str

# recorded.py
@dataclass(frozen=True)
class Repo: case: Case; workspace: Path; origin: Path; base_sha: str; head_sha: str
def build(case: Case, dest: Path) -> Repo
def push(repo: Repo, files: Mapping[str, bytes | None], message: str) -> str   # new head SHA

# systems.py
@dataclass(frozen=True)
class Comment: ac_id: str | None; lens: Lens | None; path: str; start_line: int
               end_line: int; fingerprint: str; inline: bool
@dataclass(frozen=True)
class Outcome: comments: tuple[Comment, ...]; new_comments: tuple[str, ...]
               settled: tuple[str, ...]; verdicts: Mapping[str, str]; llm_calls: int
               cost_usd: Decimal | None; tokens: int; seconds: float; exit_code: int
class Reviewer(Protocol):
    def review(self, repo: Repo, sha: str, github: FakeGitHub) -> Outcome
class CountingLlm:                          # LlmClient; counts complete() calls
class SpeconeReview:                          # Reviewer
    def __init__(self, llm: LlmClient, *, specone: SpeconeCli, provider: str, model: str,
                 base_url: str | None, workdir: Path, prices: Mapping[str, Price],
                 clock: Callable[[], float] = time.monotonic) -> None

# metrics.py
MIN_PRECISION: Final = 0.80; MIN_RECALL: Final = 0.60; MIN_AGREEMENT: Final = 0.80
def matches(comment: Comment, label: Label, *, location_only: bool = False) -> bool
@dataclass(frozen=True)
class RunScore: precision: float; recall: Mapping[str, float]; verdict_accuracy: float | None
                comments: Mapping[str, int]; cost_usd: Mapping[str, Decimal | None]
                seconds: Mapping[str, float]
def score(cases: Sequence[Case], outcomes: Mapping[str, Outcome], *,
          location_only: bool = False) -> RunScore
def summarize(runs: Sequence[RunScore]) -> Summary          # medians (AC02)
def agreement(a: Mapping[str, Outcome], b: Mapping[str, Outcome]) -> float
def gate(summary: Summary, cases: Sequence[Case], *, agreement: float,
         stability: Sequence[StabilityResult]) -> list[str]

# stability.py
NO_WAIVER: Final = "no waiver tested"
@dataclass(frozen=True)
class StabilityResult: case_id: str; second_llm_calls: int; second_new_comments: int
                       unrelated_new_comments: int; moved_lost: tuple[str, ...]
                       waived: str | None; waived_posted: bool; re_raised: int; note: str
def sequence(case: Case, reviewer: SpeconeReview, workdir: Path) -> StabilityResult
def count_re_raised(runs: Sequence[Outcome]) -> int

# baselines.py
class PlainPrompt:                          # Reviewer
    def __init__(self, llm: LlmClient, *, model: str, prices: Mapping[str, Price]) -> None
class PrAgent:                              # Reviewer
    def __init__(self, command: Sequence[str], runner: Runner) -> None

# suite.py
PRIMARY: Final = "specone-review"
def run(cases: Sequence[Case], primary: SpeconeReview, *, baselines: Mapping[str, Reviewer],
        workdir: Path, out: Path, corpus_root: Path, date: str, provider: str, model: str,
        versions: Mapping[str, str], k: int = 3,
        max_total_usd: Decimal | None = None) -> dict[str, Any]
def exit_code(results: Mapping[str, Any]) -> int

# report.py
WINS_HEADING: Final = "Where a baseline wins"
def render(results: Mapping[str, Any]) -> str

# cli.py, __main__.py
def main(argv: Sequence[str] | None = None) -> int
```

Changes outside the package: `run.run(..., report=None)` and
`run.RunReport` (above); `checks._first_added` (anchor fix);
`specdoc.ac_line(text, ac_id) -> int` only if REVIEW-PUBLISH did not
already add the heading-line helper for SARIF.

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/src/specone_review/evalsuite/__init__.py`, `__main__.py`, `cli.py` | Package and `check`/`run`/`publish` commands | EVAL-SUITE-AC01, EVAL-SUITE-AC02, EVAL-SUITE-AC06, EVAL-SUITE-AC07 |
| `review/src/specone_review/evalsuite/corpus.py` | Corpus format, `check`, `load`, `digest` | EVAL-SUITE-AC01 |
| `review/src/specone_review/evalsuite/recorded.py` | Recorded pull requests as local git repos with fixed SHAs; extra pushes | EVAL-SUITE-AC01, EVAL-SUITE-AC03, EVAL-SUITE-AC07 |
| `review/src/specone_review/evalsuite/systems.py` | `Comment`, `Outcome`, `CountingLlm`, `SpeconeReview` | EVAL-SUITE-AC02, EVAL-SUITE-AC07 |
| `review/src/specone_review/evalsuite/metrics.py` | Matching, precision, recall, verdict accuracy, medians, agreement, gate | EVAL-SUITE-AC02, EVAL-SUITE-AC04 |
| `review/src/specone_review/evalsuite/stability.py` | Reuse-on sequence, re-raised count | EVAL-SUITE-AC03 |
| `review/src/specone_review/evalsuite/baselines.py` | `PlainPrompt`, `PrAgent` | EVAL-SUITE-AC05 |
| `review/src/specone_review/evalsuite/suite.py` | K runs, stability, baselines, spend cap, `results.json`, `posts.json` | EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05, EVAL-SUITE-AC06 |
| `review/src/specone_review/evalsuite/report.py` | `eval-results.md` rendering | EVAL-SUITE-AC05, EVAL-SUITE-AC06 |
| `review/src/specone_review/run.py` | `report=` keyword and `RunReport` | EVAL-SUITE-AC02, EVAL-SUITE-AC03 |
| `review/src/specone_review/checks.py` | `_first_added`: first non-blank added line | EVAL-SUITE-AC02, EVAL-SUITE-AC03 |
| `review/evals/corpus/<case>/**` | 30 synthetic cases, `.fixture` files | EVAL-SUITE-AC01 |
| `review/evals/README.md` | Corpus format, labelling guide, paid-run steps | EVAL-SUITE-AC01, EVAL-SUITE-AC06 |
| `docs/research/eval-results.md` | Written by `publish` after the paid run | EVAL-SUITE-AC06 |
| `review/tests/test_eval_suite.py` | Tests | EVAL-SUITE-AC01 to EVAL-SUITE-AC07 |
| `review/tests/support/eval_corpus.py` | Small seeded corpus writer (fake AC IDs via `review/tests/support/ac.py`) | EVAL-SUITE-AC01, EVAL-SUITE-AC02 |
| `review/tests/support/eval_specone.py` | `DiskSpeconeRunner` | EVAL-SUITE-AC02, EVAL-SUITE-AC03 |
| `review/tests/support/eval_llm.py` | `OracleLlm` | EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05 |
| `review/tests/support/eval_pr_agent.py` | Recorded PR-Agent output, `FakePrAgentRunner` | EVAL-SUITE-AC05 |
| `specs/features/eval-suite/spec.md` | Front matter `code:`/`tests:` only | all |
| `specs/features/review-checks/design.md` | Placement text: first non-blank added line | EVAL-SUITE-AC03 |
| `review/ARCHITECTURE.md` | Module-map row for `evalsuite/`; `run.run` `report=`; `review/evals/` line | all |
| `docs/PROGRESS.md` | R4 entry and owner items | all |

No workflow file changes: the suite runs locally (offline tests run in
`make check`; the paid run is manual). So no new action SHAs and no new
job permissions.

## Test plan per AC

All tests in `review/tests/test_eval_suite.py`, named `test_EVAL_SUITE_ACnn_...`.
Fake spec IDs and AC IDs come from `review/tests/support/ac.py`. No test touches
the network, GitHub or a real LLM.

| AC | Tests |
|---|---|
| EVAL-SUITE-AC01 | The seeded test corpus passes `check`; one test per `check` problem (missing kind, no rename or reformat case, missing or malformed `labels.json`, labels on a clean case, a defect case without labels, range outside the file, missing file, unknown lens/AC/verdict/kind, missing `.fixture`, `..`, absolute path, symlink, oversize file, bad case ID), each naming case and field; `load` raises on the same; `--v1` counts; `digest` stable and changes with any byte. The real `review/evals/corpus` has 30 cases, passes `check --v1`, every clean case has no labels and at least one rename and one reformat case exist. `recorded.build`: same SHAs twice and under a different outer git env; head tree equals `head/` without suffix; deleted files gone; `push` adds a commit. CLI `check` exit 0 and 2. |
| EVAL-SUITE-AC02 | `matches`: each differing field fails, `None` AC matches only `None`, overlap edges, location-only mode. `score`: pooled precision, 1.0 with no comments, recall per kind, verdict accuracy (missing = wrong, `None` without verdicts), per-case comments/cost/time. `summarize`: median of 3, mean of per-case medians. `gate`: precision 0.80 passes and 0.79 fails, one kind at 0.59 fails, a clean case with median 1 fails, 0/0/5 passes; reasons name metric, value and threshold. `SpeconeReview` with `OracleLlm` on every seeded case posts exactly its labels and verdicts; `CountingLlm` counts. Anchor fix: an added function after blank lines is anchored on its `def` line and matches its label. Contract test: report `posted` = `fp=` markers in `FakeGitHub` (plus AC-level summary rows), and each is in SARIF with the same lens, rule and location. A 422 on `create_review` keeps the markers in the body and the posted set is unchanged. Suite runs K = 3 by default; `run` refuses a model without a price and a missing cap (exit 2). |
| EVAL-SUITE-AC03 | Reuse-on sequence with a steady `OracleLlm`: second run 0 calls and 0 new comments; unrelated push 0 new comments; after the move push no fingerprint lost and the waived one settled and not posted; `re_raised` 0. With a store-less reviewer (fresh `FakeGitHub` each run) re-raised is counted and the gate fails. "no waiver tested" when nothing is posted. Without the anchor fix (blank first added line in the hunk) the move test would lose the fingerprint: a unit test on `_first_added` covers the blank-first, all-blank and deletion-only hunks. |
| EVAL-SUITE-AC04 | `agreement`: pooled intersection over union; summary-only (AC-level) findings count; empty cases add nothing; nothing posted anywhere = 1.0; gate 0.79 fails and 0.80 passes; the suite uses runs 1 and 2 of the K runs; an oracle that changes one of 3 findings between runs gives 2/4. |
| EVAL-SUITE-AC05 | `PlainPrompt`: one request with the specs and diff, reply parsed into comments and verdicts, bad items dropped and counted, fingerprints follow moved code. `PrAgent`: argv, cwd, environment without any GitHub token, parsed issues with no AC/lens/verdict, timeout and non-zero exit raise `ReviewError`, its label score 0 and location score from the sample. Baselines never change the gate in either direction. The report shows all systems side by side plus the location-only table. |
| EVAL-SUITE-AC06 | `results.json` holds date, provider, model, versions, corpus size and SHA-256, every metric and the gate; `render` shows all of them, "n/a" where a value is missing, "Where a baseline wins" names the metric or says "none"; same results give identical text; incomplete results say so; no model or PR-Agent text reaches the report (a summary with `\n::warning` and `<script>` in `posts.json` does not appear); `publish --out` writes the file; a missing or malformed results file exits 2. |
| EVAL-SUITE-AC07 | The `evalsuite` sources never name `HttpGitHub` or `GITHUB_TOKEN`; the whole suite on a 6-case corpus completes with no token in the environment and with sockets, `create_connection` and `urlopen` blocked; every write lands in `FakeGitHub.writes` and in `posts.json`; the spend cap stops before passing the cap, marks the run incomplete and exits 1; a finding summary with `\n::warning` printed by the suite comes out as one escaped line. |

## Older tests to update

EVAL-SUITE itself changes only one behaviour of older code, the anchor
rule. The rest of this list are R3 changes that EVAL-SUITE depends on;
they must already be updated (and green) before task 1.1 starts. If any
of them is still red at that point, fix it first in the R3 files, not by
weakening an assertion.

**Changed by EVAL-SUITE (anchor on the first non-blank added line):**

- `review/tests/test_review_checks.py` module docstring (line 23, "the first
  added line of H"): reword to "the first non-blank added line". No
  assertion changes: the fixtures `HUNK_1` to `HUNK_3` start with a
  non-blank added line, so
  `test_REVIEW_CHECKS_AC02_finding_is_on_the_first_added_line_of_the_hunk`
  and `test_REVIEW_CHECKS_AC03_hunk_without_added_line_is_dropped_and_counted`
  keep their expected lines.
- Any older test whose hunk starts with a blank added line would now get a
  different location and fingerprint. A search found none in
  `test_review_checks.py`, `test_cost_noise.py`,
  `test_review_incremental.py` and `test_findings_store.py`; task 1.10
  runs the full suite to confirm.

**Changed by R3, required before this build (from the R3 review and
fixer):**

- `RUNNER_TEMP` for analyze runs (`fork.artifact_dir` needs it): the env
  helpers `PipelineCase.run_action` in `review/tests/test_action_io.py` (covers
  ACTION-IO AC04 and AC05 analyze tests such as
  `test_ACTION_IO_AC04_analyze_run_sets_every_output` and
  `test_ACTION_IO_AC05_analyze_job_runs_gate`, and FINDINGS-STORE AC03 and
  AC05 analyze tests such as
  `test_FINDINGS_STORE_AC03_analyze_run_never_writes_ref` and
  `test_FINDINGS_STORE_AC05_waived_finding_settled_in_analyze_run`) and
  `ShopRunCase.run_action` in `review/tests/test_review_checks.py`
  (`test_REVIEW_CHECKS_AC01_analyze_reports_untested_ac_with_no_llm_call`,
  `test_REVIEW_CHECKS_AC04_analyze_reports_blocker_with_no_llm_call`).
- The 4-column AC table `AC | touched | tested | verdict`
  (REVIEW-PUBLISH-AC03): `test_REVIEW_CHECKS_AC02_summary_shows_each_verdict_in_the_ac_table`
  (header row at line 679 and the two verdict rows) and the REVIEW-INCREMENTAL
  AC02 summary row (`| <AC> | code | yes | implemented |`), plus the
  `review/tests/test_review_checks.py` docstring line 32.
- SARIF upload and the in-place summary update counted as writes
  (REVIEW-PUBLISH-AC04, AC06): `test_REVIEW_MAP_AC04_*` that counts
  comment writes must exclude `upload_sarif`;
  `test_REVIEW_INCREMENTAL_AC04_*` on a reused run must assert no
  `create_review` and no `reply` instead of no write at all;
  FINDINGS-STORE-AC06 tests that assert `gh.writes == []` on a trusted
  run (`test_FINDINGS_STORE_AC06_unreadable_ref_uses_markers_and_says_so`
  family, line 793) must assert no `create_commit` and no `set_ref`.
  Analyze and fork runs keep `writes == []`.
- `review/tests/test_review_publish.py` `stored_thread`: keyword-only `Thread`
  construction (R3 fixer item 1a).
- The FINDINGS-STORE-AC06 waived-entry fixture seeded with the fingerprint
  after `checks.screen` (R3 review item 1e).
- `test_ACTION_IO_AC01_third_party_actions_pinned_to_full_sha` stays red
  until the owner gives a verified `actions/upload-artifact` SHA (R3
  owner question). EVAL-SUITE adds no action, so it does not change this.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `subprocess.run` (argv list, `timeout`, `check=False`, `env`) | Python 3.11+ stdlib | Python docs |
| `tempfile.mkdtemp`, `shutil.rmtree` (own temp dirs only) | Python 3.11+ stdlib | Python docs |
| `statistics.median`, `decimal.Decimal`, `hashlib.sha256`, `json` | Python 3.11+ stdlib | Python docs |
| `git init --object-format`, `GIT_CONFIG_NOSYSTEM`, `GIT_CONFIG_GLOBAL`, `GIT_AUTHOR_DATE`/`GIT_COMMITTER_DATE`, `uploadpack.allowAnySHA1InWant` | git 2.x | git docs; re-read at build (task 1.3) |
| `FakeGitHub` writes, `create_review`, `reviews`, `upload_sarif` | this repo after R3 | `review/src/specone_review/github_fake.py` after R3 |
| SARIF shape and `markers.fingerprints` | this repo after R3 (REVIEW-PUBLISH) | `review/src/specone_review/sarif.py`, `markers.py` after R3 |
| specone `validate/trace/state get --json` | specone schemas `validate/1`, `trace/1`, `state/1` | `docs/schemas/` (read-only) |
| PR-Agent local review mode and output | not pinned yet | **Unverified**: read PR-Agent's docs for the pinned release before task 1.15 (owner question 2) |
| Provider prices | `budget.PRICES` (empty) | Owner fills from the providers' pricing pages (Waiting item 7) |

## New dependencies

None at runtime or in `requirements-dev.txt`. PR-Agent is an external tool
the owner installs for the paid run only, in its own virtual environment
outside this repo, at a pinned version; it is never imported. This needs
owner approval before the paid run (owner question 2).

## Tasks

- [x] 1.1 Confirm the precondition: R3 built, the "Older tests to update" R3 items applied, `make check` green apart from the owner's upload-artifact pin (covers: EVAL-SUITE-AC01, EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05, EVAL-SUITE-AC06, EVAL-SUITE-AC07)
- [x] 1.2 Write failing tests: corpus format, every `check` problem, `load`, `digest`, `--v1` counts, `.fixture` rule, CLI `check` (covers: EVAL-SUITE-AC01)
- [x] 1.3 Write failing tests, then implement `corpus.py` and `recorded.py` (fixed SHAs, extra pushes, own temp dir only) (covers: EVAL-SUITE-AC01, EVAL-SUITE-AC07)
- [x] 1.4 Write `review/tests/support/eval_corpus.py`, `eval_specone.DiskSpeconeRunner` and `eval_llm.OracleLlm` (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04)
- [x] 1.5 Write failing tests: `matches`, `score`, `summarize`, `gate` thresholds and reasons (covers: EVAL-SUITE-AC02)
- [x] 1.6 Implement `metrics.py` scoring, medians and gate (covers: EVAL-SUITE-AC02)
- [x] 1.7 Write failing tests: `run.run(report=...)` gives findings, posted, settled, verdicts, cost and reused; `None` changes nothing (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03)
- [x] 1.8 Implement `RunReport` and the `report=` keyword in `run.py`; update `review/ARCHITECTURE.md` (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03)
- [x] 1.9 Write failing tests, then implement `systems.py` (`CountingLlm`, `SpeconeReview`) with the contract test against `FakeGitHub` markers, the 422 body markers and SARIF (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC07)
- [x] 1.10 Write failing tests for the non-blank anchor (blank-first, all-blank, deletion-only hunks; added function after blank lines), then change `checks._first_added` and the REVIEW-CHECKS design Placement text; run the full suite (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03)
- [x] 1.11 Write failing tests: reuse-on sequence, waiver, move push, re-raised count, store-less reviewer (covers: EVAL-SUITE-AC03)
- [x] 1.12 Implement `stability.py` (covers: EVAL-SUITE-AC03)
- [x] 1.13 Write failing tests, then implement `metrics.agreement` and its gate (covers: EVAL-SUITE-AC04)
- [x] 1.14 Write failing tests, then implement `baselines.PlainPrompt` (covers: EVAL-SUITE-AC05)
- [ ] 1.15 Read PR-Agent's docs for the release the owner picks; write `review/tests/support/eval_pr_agent.py` from them; write failing tests, then implement `baselines.PrAgent` (covers: EVAL-SUITE-AC05, EVAL-SUITE-AC07)
- [x] 1.16 Write failing tests, then implement `suite.py` (K runs, agreement from runs 1 and 2, stability, baselines, spend cap, `results.json`, `posts.json`, log-line escaping) (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05, EVAL-SUITE-AC07)
- [x] 1.17 Write failing tests, then implement `report.py` and the `publish` command (covers: EVAL-SUITE-AC05, EVAL-SUITE-AC06)
- [x] 1.18 Write failing tests, then implement `cli.py` and `__main__.py` (`check`, `run` refusals and exit codes, `publish`) and the offline whole-suite test with the network blocked (covers: EVAL-SUITE-AC01, EVAL-SUITE-AC06, EVAL-SUITE-AC07)
- [ ] 1.19 Write the 30-case `review/evals/corpus` and `review/evals/README.md` (format, labelling guide, paid-run steps); `check --v1` passes and the label oracle passes the gate; owner spot-checks 6 cases (covers: EVAL-SUITE-AC01)
- [x] 1.20 Fill the EVAL-SUITE front matter `code:`/`tests:`; run `make check`, `specone validate --root . --require-tests` (0 errors with `review/evals/` present) and update `docs/PROGRESS.md` (covers: EVAL-SUITE-AC01, EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05, EVAL-SUITE-AC06, EVAL-SUITE-AC07)
- [x] 1.20a Owner-accepted 2026-12-01 (PROGRESS owner question 25): `review/evals/make_corpus.py` (the v1 generator, typed and linted with `src` and `tests`) and a test that it rebuilds `review/evals/corpus` byte for byte (covers: EVAL-SUITE-AC01)
- [ ] 1.21 Owner step: fill `budget.PRICES`, install PR-Agent at the pinned version, run `python -m specone_review.evalsuite run ... --max-total-usd N`, then `publish` to `docs/research/eval-results.md`; commit the raw `results.json` and `posts.json` under `review/evals/results/<date>/` (covers: EVAL-SUITE-AC02, EVAL-SUITE-AC03, EVAL-SUITE-AC04, EVAL-SUITE-AC05, EVAL-SUITE-AC06)

## Build status (2026-12-01)

Built on the tree restored from the R2 snapshot. **REVIEW-PUBLISH (R3) is
not built in it** (no `publish.py`, `sarif.py`, `create_review`,
`upload_sarif` or `FakeGitHub.pr_reviews`), so task 1.1's precondition is
not met. Everything EVAL-SUITE owns is built; the 8 EVAL-SUITE tests that
read a posted review, inline comments, SARIF or `fp=` markers in the
stand-in's writes stay red until REVIEW-PUBLISH is built. Tasks 1.9, 1.12
and 1.16 are built but stay open for those tests; 1.15 waits for the
owner's PR-Agent release (the recorded sample is unverified); 1.19 waits
for the owner's spot-check of 6 cases; 1.20 waits for a green `make check`.

- The corpus generator used for `review/evals/corpus` was a one-off script outside
  the repository; the corpus is the reviewed artifact.
- `review/tests/support/eval_llm.OracleLlm` follows moved code: an added blank
  line the case does not have shifts the rest of the hunk (up to 10
  lines), so the AC03 move push is recognised and labels are found at the
  moved anchor.
- `run.RunReport.posted` is the `noise.select` inline selection, so the
  scores do not depend on REVIEW-PUBLISH; `Comment.inline` and
  `Outcome.new_comments` come from the stand-in and do.

## Owner questions (recommended answer first)

1. **Anchor on the first non-blank added line** (REVIEW-CHECKS design
   text, not an AC or decision). Yes: without it the gate fails on the
   label oracle and moved code loses its fingerprints.
2. **PR-Agent:** score it with the strict AC02 tables (where it gets 0)
   plus a location-only table for all three systems, verdict accuracy
   "n/a", cost "n/a"; install it for the paid run at a pinned release in its
   own venv outside the repo; if it cannot run without the GitHub API,
   report it "not run" rather than give it network access.
3. **Edge values:** precision 1.0 when nothing is posted (recall still
   gates); agreement pooled over the corpus from runs 1 and 2; agreement
   1.0 when both runs post nothing; AC-level findings count as posted
   comments located at the AC heading; action default inputs for every
   eval run.
4. **Corpus and spend:** 30 synthetic cases on 4 or 5 fictional projects,
   at least 3 rename-only and 3 reformat-only clean cases, owner
   spot-checks 6; a required suite-wide cap such as `--max-total-usd 50`;
   raw results committed under `review/evals/results/<date>/`.
