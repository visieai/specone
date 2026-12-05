# Design: Trusted publish job for fork pull requests (FORK-PUBLISH)

## Host plan

None.

## Approach

`mode: publish` runs in the `workflow_run` job, from the base branch's
workflow file, with the API key and a write token. It treats the analyze
artifact as hostile bytes. Everything that reaches the store, the gate or
GitHub is rebuilt from GitHub and from git objects in the base checkout
(decision 0003). The artifact is used only to cross-check the rebuild and
to pick between pull requests that all pass the checks.

Build order: REVIEW-PUBLISH, FORK-SECURITY, then this spec, then
EVAL-SUITE. This design reuses REVIEW-PUBLISH's `publish.plan`/`send`,
`sarif.py` and the store save unchanged. It also reuses FORK-SECURITY's
`fork.py` constants, its analyze artifact writer and its `review/examples/`
files. Where FORK-SECURITY already named a constant or artifact field,
FORK-SECURITY's name wins and this design follows it.

**Order of a publish run.** Every step before step 8 only reads. Steps 2
to 7 raise `fork.ArtifactRejected(check, field, detail)`, a `ReviewError`
subclass with exit code 1. A rejected run writes the job summary and
empty outputs. It makes no GitHub write, no store write and no LLM call
(AC03).

1. **Event (AC01).** `fork.run_info(event)` reads `workflow_run` and
   returns `RunInfo(run_id, head_sha, head_repo, head_owner, head_branch)`.
   A different event, or a `workflow_run` whose `event` is not
   `pull_request`, raises a plain `ReviewError`, not a rejection.
   `mode: publish` on a `pull_request` event is a plain `ReviewError` too.
2. **Download (AC03, size).** `fetch_artifact`:
   - Lists the run's artifacts named `fork.ARTIFACT_NAME`. It drops
     expired ones and ones whose `workflow_run.head_sha` is not
     `RunInfo.head_sha`, then takes the one with the highest `id`.
   - When no artifact is left, it rejects with `schema`/`artifact.json`.
   - A listed `size_in_bytes` over `fork.ARTIFACT_MAX_BYTES` is rejected
     before any download.
   - The download reads at most `ARTIFACT_MAX_BYTES + 1` bytes.
   - The 302 `Location` must use `https://` and is fetched without the
     `Authorization` header.
   - `fork.ARTIFACT_MAX_BYTES` is `10 * 1024 * 1024`, the same unit as
     `limits.ARTIFACT_HUNK_BYTES` and the `TEN_MB` of the PARTIAL-RUNS
     tests. It is read when the function runs, so tests can patch it.
3. **Unzip and schema (AC03, schema).** `parse_artifact`:
   - The zip must hold exactly one member, `artifact.json`. It is read
     with `zf.open(...).read(limit + 1)`, so neither the member's declared
     size nor a zip bomb matters.
   - These are all rejected as `schema` on `artifact.json`: `BadZipFile`,
     `zlib.error`, `RuntimeError` (an encrypted member), `EOFError`,
     `NotImplementedError` (unknown compression), `UnicodeDecodeError`,
     invalid JSON, `RecursionError` (deeply nested JSON), duplicate keys
     (an `object_pairs_hook`, so two parsers cannot read different values)
     and `NaN` or `Infinity` (a `parse_constant` hook).
   - Then a hand-written schema check runs: exact `schema` name, known
     keys only, and a type for every field. It includes the full shape of
     `specone.trace.specs[].acs[].id` and `.tests[].file`, so `mapping.links`
     can never raise on artifact data. The error names the JSON path, for
     example `specone.trace.specs[0].acs[1].id`.
4. **Head and pull request (AC01).**
   - `check_run`: the artifact's `head_sha` must equal `workflow_run.head_sha`
     (`head_sha`/`head_sha`). `workflow_run.head_repository` must not be
     null, because a deleted fork is rejected (`head_repository`/`head_sha`).
   - `find_pull` first tries `pulls_for_commit(head_sha)`. If nothing from
     it qualifies, it tries `open_pulls(head="<head_owner>:<head_branch>")`.
   - A pull request qualifies when it is open, `base.repo.full_name` is
     this repository, `head.sha` is the artifact's head SHA, and
     `head.repo.full_name` is `workflow_run.head_repository.full_name`.
   - The artifact's `pr_number` must name one of the qualified pull
     requests. It picks among them and never adds one.
   - With none qualified, or a `pr_number` that names none of them, the
     run is rejected as `pull_request`/`pr_number`.
   - The publish `Event` is then rebuilt from that pull request, with
     `is_fork=True`.
5. **Limits (AC03).** `check_limits`: the artifact's `limits` (`max_files`,
   `max_diff_lines`, `max_bytes`) must equal the publish job's own
   `max-files`, `max-diff-lines` and `limits.ARTIFACT_HUNK_BYTES`
   (`limits`/`limits.<name>`). This makes a capped artifact
   (PARTIAL-RUNS-AC03) checkable exactly. A mismatch names the setting to
   align in the two workflow files.
6. **Rebuild (AC02).**
   - `github.compare(base, head_sha)` uses the pull request's `base.sha`.
     It gives the merge base (`merge_base_commit.sha`).
     `github.compare_diff(base, head_sha)` uses the
     `application/vnd.github.diff` media type and gives the diff text,
     which `parse_diff` reads. `Git.diff` is never called in publish mode.
   - `git.fetch(base_sha, merge_base, head_sha)` downloads objects only:
     no checkout, no hooks, no filters.
   - `git.is_ancestor(merge_base, base_sha)` must hold, so the base tree
     and its approvals come from the base branch's own history. When it
     does not, the run raises a plain `ReviewError` naming GitHub's merge
     base.
   - `materialize` writes the merge base tree to `workdir/base` and the
     head tree to `workdir/head`: regular blobs only, mode 0644, and no
     `..` or `.git` components.
   - `build_map` runs specone `map`/`validate`/`trace` with `--root` on
     those trees, and `state get` on the base tree. Then
     `checks.deterministic` and `checks.screen` run.
   - Approvals on the base come only from the base tree's `state.json` files (D0045).
     The artifact's `base_sha`, `files`, `specone.validate` and `specone.map`
     are checked against the schema and never read again.
   - A 406 or 422 from `compare_diff` raises the plain
     `ReviewError("compare diff too large")`. It is not a rejection,
     because the artifact is not at fault.
7. **Tamper checks (AC03).**
   - **Diff (exact set).** `fork.artifact_diff(diff, capped)` is one pure
     function that the analyze writer and the publish check both call.
     `capped` comes from `limits.cap(..., max_bytes=ARTIFACT_HUNK_BYTES)`
     on the rebuilt map. The function returns the files and hunks an
     honest artifact holds, plus the sorted `omitted` paths:
     - When everything fits the caps (`Capped.full`), the artifact holds
       the whole diff and `omitted` is empty.
     - Otherwise each file keeps only its kept hunks; a file with none is
       left out and listed in `omitted`.

     `check_diff` requires the artifact's file list, parsed with
     `parse_diff`, to equal that list exactly: the same files in the same
     order, and for each file the same `path`, `old_path`, `status` and
     hunk tuple. The artifact's `omitted.files` must equal the rebuilt
     `omitted`. There is no subset rule and no "listed as omitted" escape;
     the R3 review found that rule could be bypassed (fix 2).
   - **Trace.** `check_trace` requires `mapping.links` (renamed from
     `_links`) of the artifact trace, with empty sets dropped and files
     sorted, to equal the rebuilt `ReviewMap.tested_at_head`. A difference
     names the first differing AC ID.
8. **Normal Flow, steps 6 to 9.** `_trusted(inputs, event)` is true for
   `mode: publish`, so the store is read and saved, `READ_ONLY_NOTE` is
   not added, and the LLM step runs (`cli.build_llm` builds a client for
   `publish`). `publish.send` posts one `COMMENT` review on the found pull
   request at `head_sha`. SARIF uses `refs/pull/<n>/head`. The fallback
   after a 422 keeps the refused comments' markers in the body (REVIEW-PUBLISH
   fix 9), so a later `workflow_run` for the same head does not post a
   second review.

**The analyze side (task 1.3, needs owner Q1).** Exact checking only works
if both jobs build the diff the same way. In `mode: analyze`, `run.py`
therefore takes the diff from `github.compare_diff(base_sha, head_sha)`,
which is read-only and allowed with `contents: read`, and the merge base
from `compare`. That diff feeds the map, the checks and the artifact.
`Git.diff` is still used in `mode: both`. The analyze writer stores
`fork.artifact_diff(...)` as diff text, `omitted.files` and `limits`.
When FORK-SECURITY has already shipped these fields under other names,
this task only adds what is missing.

**Untrusted text in logs.** Each value that comes from the artifact, the
pull request or the model is put into error text through `fork.quote`
(`json.dumps(..., ensure_ascii=True)`, cut to 200 characters). Field names
and check names are constants from our code. An unknown key is named by
its parent path and quoted in the detail. `errors.log_line(text)` escapes
`\r \n \v \f \x1c-\x1e \x85    ` and other `Cc` characters the
way `repr` does. It is applied to every line printed in `cli.main`,
`run._log_gate` and `run._log_dropped`. So no log line can start with
`::` and become a workflow command in the job that holds the key.

**Rate limits while reading.** A rate-limited `GitHubError` from steps 2
to 6 is caught in `run.run` by `_stopped_before_review`. That function
writes the summary with a `github_rate_limit` partial (PARTIAL-RUNS-AC02)
and empty outputs, then exits by the fail-closed rule. Nothing is posted.

Rejected options:
- Trusting the artifact's diff or trace. This breaks decision 0003.
- `actions/download-artifact`. It needs an action SHA, and the REST API
  path keeps the size check before the download.
- Accepting a subset of hunks. The bypass is described in step 7.
- Checking out the pull request. This breaks FORK-SECURITY-AC05.
- Fetching the head files through the contents API. It is limited to 300
  files, needs one call per file, and `git fetch` of a SHA already gives
  content addressed by hash.

## Risks

- **The two jobs must build the same diff.** This rests on owner Q1.
  Without it, an honest fork pull request can be rejected because local
  `git diff -M` and GitHub's compare detect renames, binary files or
  limits differently. Different `specone` versions in the two jobs can
  also change the trace. The examples pin the same action SHA in both
  files, which pins specone too.
- **Fetching a fork commit by SHA from `origin`.** GitHub serves commits
  reachable from `refs/pull/<n>/head`; `actions/checkout` relies on this.
  The behaviour is not verified on a real repository, so it has to be
  checked on a real public fork pull request before task 1.8 is closed.
  The local test sets `uploadpack.allowReachableSHA1InWant=true` on the
  bare origin.
- **Private repositories.** With `persist-credentials: false` (the
  FORK-SECURITY example), `git fetch` has no credentials (owner Q3).
- **Large diffs.** GitHub's diff media type has an undocumented size
  limit. Its status codes are taken to be 406 or 422, and a 5xx stays a
  plain `GitHubError`. Both fail the run with nothing posted. A git
  fallback would need a change to AC02.
- **Artifact listing fields** (`workflow_run.head_sha` on each artifact,
  `expired`, the 410 for a gone artifact) and the endpoints in the Stack
  check must be re-read in GitHub's REST docs before tasks 1.5 and 1.7.
- **The analyze job writes no artifact when the repository has no specs**
  (FORK-SECURITY's early exit). The publish job then rejects the run as
  `schema`/`artifact.json` and posts nothing. That is correct, but it is
  noisy in the Actions tab. Recommend that the analyze job writes a
  minimal artifact; that change belongs to FORK-SECURITY.
- **Shared LLM path.** The LLM findings of a publish run anchor where
  REVIEW-CHECKS puts them. The EVAL-SUITE report found that this can be a
  blank added line, and the fix (first non-blank added line) belongs to
  REVIEW-CHECKS through a proposal. FORK-PUBLISH tests put scripted
  findings on non-blank lines, so they do not depend on that fix.

## Interfaces

`fork.py` (publish side; the analyze writer and `Artifact` belong to
FORK-SECURITY):

```python
ARTIFACT_NAME = "specone-review"                 # FORK-SECURITY's value wins
ARTIFACT_MEMBER = "artifact.json"
ARTIFACT_MAX_BYTES = 10 * 1024 * 1024
Check = Literal["size", "schema", "head_sha", "head_repository", "pull_request",
                "limits", "diff", "trace"]

class ArtifactRejected(ReviewError):           # exit 1
    check: Check; field: str
    # str(): "artifact rejected: <check> check failed on field <field>: <detail>"

def quote(value: object, limit: int = 200) -> str

@dataclass(frozen=True)
class RunInfo: run_id: int; head_sha: str; head_repo: str | None
               head_owner: str | None; head_branch: str
def run_info(event: Event) -> RunInfo          # ReviewError when not a pull_request workflow_run

@dataclass(frozen=True)
class ArtifactLimits: max_files: int; max_diff_lines: int; max_bytes: int
@dataclass(frozen=True)
class ReceivedArtifact:                        # name kept from R3: `Artifact` is FORK-SECURITY's
    pr_number: int; head_sha: str
    diff: tuple[FileDiff, ...]; omitted: tuple[str, ...]
    limits: ArtifactLimits
    trace: Mapping[str, Any]                   # shape already checked

def fetch_artifact(github: GitHubClient, run: RunInfo) -> bytes
def parse_artifact(data: bytes) -> ReceivedArtifact
def check_run(artifact: ReceivedArtifact, run: RunInfo) -> None
def find_pull(github: GitHubClient, repo: str, run: RunInfo,
              artifact: ReceivedArtifact) -> dict[str, Any]
def check_limits(artifact: ReceivedArtifact, inputs: Inputs) -> None
def artifact_diff(diff: Sequence[FileDiff], capped: Capped
                  ) -> tuple[tuple[FileDiff, ...], tuple[str, ...]]   # shared with analyze
def check_diff(artifact: ReceivedArtifact, expected: tuple[FileDiff, ...],
               omitted: tuple[str, ...]) -> None
def check_trace(artifact: ReceivedArtifact, tested_at_head: Mapping[str, tuple[str, ...]]) -> None
```

`github.py` (the Protocol, `HttpGitHub` and `FakeGitHub`; every one is a
read):

```python
def pulls_for_commit(self, sha: str) -> list[dict[str, Any]]   # GET /commits/{sha}/pulls (paged)
def open_pulls(self, head: str) -> list[dict[str, Any]]        # GET /pulls?state=open&head=owner:branch
def compare(self, base: str, head: str) -> dict[str, Any]      # GET /compare/{base}...{head}
def compare_diff(self, base: str, head: str) -> str            # same path, Accept: application/vnd.github.diff
def run_artifacts(self, run_id: int, name: str) -> list[dict[str, Any]]  # GET /actions/runs/{id}/artifacts?name=
def download_artifact(self, artifact_id: int, max_bytes: int) -> bytes
    # GET /actions/artifacts/{id}/zip with the token, no redirect follow; Location must be
    # https; fetched without Authorization; reads at most max_bytes + 1; rate limit sets
    # rate_limited like every other call
```

`_api_request` gains the keyword-only `query=` (URL-encoded) and
`accept=` arguments, plus `raw=True` to return text. Existing calls do
not change. `FakeGitHub` gains `commit_pulls`, `pulls`, `compares` (keyed
by `(base, head)`, holding JSON and diff text; a missing key raises a 404
`GitHubError`), `artifacts` (keyed by `(run_id, name)`) and `downloads`
(a record of each download). None of these is in `writes`.

Other modules:

```python
# errors.py
def log_line(text: str) -> str                 # control and line-break characters escaped
# mapping.py
def links(trace: Mapping[str, Any]) -> dict[str, set[str]]   # was _links
# limits.py
@dataclass(frozen=True)
class Capped: ...; full: bool = False         # True only on the "everything fits" branch
# run.py
def _trusted(inputs: Inputs, event: Event) -> bool   # publish, or both and not a fork
def _publish_sources(...) -> _Sources          # steps 1-7; _Sources also used by both/analyze
# cli.py
build_llm: mode in {"both", "publish"}
```

## Test plan

The tests go in `review/tests/test_fork_publish.py`; the builders go in
`review/tests/support/fork_case.py`. The builders make the `workflow_run` event,
pull requests, compare payloads built from a `FakeGit` diff, artifact JSON
and zips, `corrupt_deflate` and `mark_encrypted` (stdlib `zipfile` and
`struct`), plus `RecordingGit` and `ArgvRecorder`. The fixture AC IDs come
from `review/tests/support/ac.py`.

There is no network, no GitHub call and no LLM call. `HttpGitHub` tests
replace `HTTPSHandler.https_open`, so urllib's own redirect code runs.
Checked-in fixture files, if any, end in `.fixture` (the EVAL-SUITE
lesson: the repository's own `specone trace` reads `**/test_*.py`). Fixture
trees are built in a `tempfile.mkdtemp()` and removed only there.
Scripted LLM findings sit on non-blank added lines.

| AC | Tests |
|---|---|
| FORK-PUBLISH-AC01 | <ul><li>The pull request is found by commit.</li><li>It is found by `owner:branch` when the commit lookup gives nothing, or nothing that qualifies.</li><li>The review, the SARIF ref and the store use the found number and the head SHA.</li><li>With two qualified pull requests, `pr_number` picks one.</li><li>Rejected with no fetch, no write and no LLM call:<ul><li>head SHA mismatch (`head_sha`)</li><li>null head repository (`head_repository`)</li><li>pull request closed, other base repository, different head SHA, different head repository, none found, or `pr_number` naming no qualified pull request (`pull_request`/`pr_number`)</li></ul></li><li>A non-`pull_request` `workflow_run`, and `mode: publish` on a `pull_request` event, each give a plain `ReviewError`.</li><li>`HttpGitHub` paths and queries are checked.</li></ul> |
| FORK-PUBLISH-AC02 | <ul><li>The diff comes from compare (three dots, diff Accept header); `Git.diff` is never called in publish mode.</li><li>Only the base, the merge base and the head are fetched.</li><li>A merge base that is not an ancestor of base gives a `ReviewError`.</li><li>The trees match the merge base and the head; no file has the executable bit.</li><li>specone argv uses `--root` under the work folder; `state get` runs on the base tree.</li><li>Approval on the base decides `spec-drift`.</li><li>Changing the artifact's `base_sha`, `files`, `validate` or `map` changes nothing: same exit code, outputs, review and store.</li><li>The store is saved after the review, and `build_llm` returns a client.</li><li>End to end on a local bare origin (fork commit reachable only through `refs/pull/1/head`):<ul><li>a real analyze run's artifact is accepted and exactly one review is posted</li><li>a second `workflow_run` for the same head posts no second review</li><li>after a 422 on a comment line, a second run posts no second review (the body keeps the markers)</li></ul></li><li>A rate-limited read gives the `github_rate_limit` partial, nothing posted, exit 1.</li><li>A 406 or 422 from `compare_diff` gives "compare diff too large".</li><li>FORK-SECURITY-AC05 and AC06 in publish mode:<ul><li>a marker script in the pull request is never run</li><li>the fake API key appears in no log, output, comment or SARIF</li></ul></li></ul> |
| FORK-PUBLISH-AC03 | <ul><li>**Size:**<ul><li>a listed size over the limit is never downloaded; exactly at the limit is downloaded</li><li>a download over the limit while the listed size is small is rejected</li><li>a zip bomb is read only up to the limit plus one byte</li><li>an expired artifact, a missing artifact and one from another head SHA are rejected</li></ul></li><li>**Zip and JSON**, each a `schema` rejection on `artifact.json`: not a zip, two members, wrong name, empty, corrupt deflate, encrypted member, not UTF-8, not JSON, a JSON array, duplicate key, `NaN`, nesting deep enough to hit recursion.</li><li>**Schema:** one case per field, each naming its JSON path; an unknown key is named by its parent path.</li><li>**Limits:** a mismatch names `limits.max_files`.</li><li>**Diff (exact):**<ul><li>rejected: a changed `+` line, an extra file, a missing file, a missing hunk, an extra hunk, a changed status or `old_path`, a reordered file list</li><li>rejected: an empty diff with every path in `omitted.files` (the R3 bypass), and an omitted list longer or shorter than the rebuilt one</li><li>accepted: an honest two-hunk artifact, and an honest capped artifact whose `omitted` equals the rebuilt one</li></ul></li><li>**Trace:** a trace that claims a test, or hides one, names the AC ID; a malformed trace shape is a `schema` error on `specone.trace...`.</li><li>**Through `cli.main`**, for size, schema, head_sha, pull_request, limits, diff and trace: exit 1, stderr holds `artifact rejected: <check> check failed on field <field>: `, nothing is written, no LLM call is made, and the job summary names the check.</li><li>**Log injection:**<ul><li>a forged AC ID `ac_id("SHOP", 9) + "\n::warning title=x::y"` yields no stderr line that starts with `::`</li><li>`log_line` cases cover `\r`, `\x85` and ` `</li><li>an LLM summary with a newline in `_log_gate` cannot start a line either (this test also cites ACTION-IO-AC05)</li></ul></li><li>**Redirects:** a non-`https` `Location` is refused, and the redirect carries no `Authorization` header.</li></ul> |

## Files to change

| File | Change | ACs |
|---|---|---|
| `review/ARCHITECTURE.md` | GitHub client additions; "Publish side" under the fork section; Flow `mode: publish` order (steps 1 to 7 above); `errors.log_line`; `mapping.links`; `Capped.full`; analyze diff from compare | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/fork.py` | The publish-side interfaces above; `artifact_diff` shared with the analyze writer | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/github.py` | Six reads, `_api_request` `query`/`accept`/`raw`, a download opener that does not follow redirects | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/github_fake.py` | `commit_pulls`, `pulls`, `compares`, `artifacts`, `downloads` and their methods | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/run.py` | `_Sources`, `_publish_sources`, `_trusted`; remove the "not available yet" error; analyze diff from compare; rate-limit stop before the review; `log_line` in the logs | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/cli.py` | `build_llm` for publish; `log_line` on both prints | FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/src/specone_review/errors.py` | `log_line` | FORK-PUBLISH-AC03 |
| `review/src/specone_review/mapping.py` | `_links` renamed to `links` | FORK-PUBLISH-AC03 |
| `review/src/specone_review/limits.py` | `Capped.full` | FORK-PUBLISH-AC03 |
| `review/examples/specone-review-publish.yml` | Replace `TODO(FORK-PUBLISH)` with a comment; a note that `max-files`/`max-diff-lines` must match the analyze job; no new `uses:` and no SHA | FORK-PUBLISH-AC03 |
| `README.md` | Publish-side rejections, matching limits in both files, private repository note (owner Q3) | FORK-PUBLISH-AC03 |
| `specs/features/fork-publish/spec.md` | Front matter `code:`/`tests:` only; no AC text | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| `review/tests/test_fork_publish.py`, `review/tests/support/fork_case.py` | New tests and builders | FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03 |
| Older test files (next section) | Seed compare payloads for analyze runs | FORK-PUBLISH-AC02 |

## Older tests to update

The tests in this table change because of FORK-PUBLISH's own behaviour.
Each change is legitimate and none touches AC text.

| Test | Why it changes | Change |
|---|---|---|
| `review/tests/test_action_io.py::test_ACTION_IO_AC04_analyze_run_sets_every_output` | The analyze run now reads `compare`/`compare_diff` (task 1.3); `FakeGitHub` raises 404 on an unseeded compare | Seed `FakeGitHub.compares` from the fixture's `FakeGit` diff through the `fork_case.seed_compare` helper, in `PipelineCase.run_action` |
| `review/tests/test_action_io.py::test_ACTION_IO_AC05_analyze_job_runs_gate` | Same | Same helper; `writes == []` still holds, because compare is a read |
| `review/tests/test_findings_store.py::test_FINDINGS_STORE_AC03_analyze_run_never_writes_ref` | Same | Seed compares in the run helper |
| `review/tests/test_findings_store.py::test_FINDINGS_STORE_AC05_waived_finding_settled_in_analyze_run` | Same | Same |
| `review/tests/test_review_checks.py::test_REVIEW_CHECKS_AC01_analyze_reports_untested_ac_with_no_llm_call` | Same | Seed compares in `ShopRunCase.run_action` |
| `review/tests/test_review_checks.py::test_REVIEW_CHECKS_AC04_analyze_reports_blocker_with_no_llm_call` | Same | Same |
| FORK-SECURITY's analyze-artifact tests in `review/tests/test_fork_security.py` (AC02 and AC03, any that compare `artifact.diff` with `FakeGit.diff` or check the artifact keys) | The artifact diff now comes from compare, through `fork.artifact_diff`, and gains `limits` (and `omitted.files` if FORK-SECURITY left it out) | Seed compares; expect the new keys |
| `review/tests/test_action_io.py::test_ACTION_IO_AC07_cli_builds_no_llm_without_key_or_in_analyze` | Not broken: `analyze` still gets None. Listed so nobody "fixes" it to cover publish | None |

Changes that come from the earlier R3 specs, not from FORK-PUBLISH. They
must already be in place, and FORK-PUBLISH must not undo them:
- **`RUNNER_TEMP` for analyze runs** (FORK-SECURITY-AC02). Six tests set
  it in their env helpers: ACTION_IO AC04 and AC05, FINDINGS_STORE AC03
  and AC05, REVIEW_CHECKS AC01 and AC04. These are the same six tests as
  in the table above, so update their helpers once.
- **The 4-column AC table** (`| AC | touched | tested | verdict |`,
  REVIEW-PUBLISH-AC03). Affects REVIEW_CHECKS AC02 (three tests) and
  REVIEW_INCREMENTAL AC02.
- **SARIF upload counted as a write** (REVIEW-PUBLISH-AC06). Affects:
  - REVIEW_MAP_AC04 (`job_summary_lists_not_covered_once_no_inline`):
    exclude `upload_sarif`.
  - FINDINGS_STORE_AC06 (`store_with_unknown_status_uses_markers`):
    assert no `create_commit` or `set_ref`.
  - REVIEW_INCREMENTAL_AC04 (`nothing_new_is_posted`): assert no
    `create_review` or `reply`.
- **Thread `id` in `review_threads` items.** Affects
  `test_clients::test_FINDINGS_STORE_AC04_review_threads_across_pages`.
- **REVIEW_PUBLISH AC05 `stored_thread`** passes its arguments only by
  keyword.
- **REVIEW_PUBLISH AC06 `once` finding** moved to line 5.

The publish run reuses the trusted path, so tests that assert
`gh.writes` for trusted runs need no further change.

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `zipfile` (`ZipFile`, `open().read(n)`, `BadZipFile`), `zlib.error`, `json.loads` hooks (`object_pairs_hook`, `parse_constant`) | Python 3.11+ stdlib | Python docs |
| `urllib.request` redirect handling (`HTTPRedirectHandler.redirect_request` returning None gives `HTTPError` 302) | Python 3.11+ stdlib | Python docs |
| REST: `GET /repos/{o}/{r}/commits/{sha}/pulls`, `GET /pulls?state=open&head=`, `GET /compare/{base}...{head}` (JSON and `application/vnd.github.diff`), `GET /actions/runs/{id}/artifacts?name=`, `GET /actions/artifacts/{id}/zip` (302) | API version `2022-11-28` (the version the client sends) | GitHub REST docs. To re-read before tasks 1.5 and 1.7: artifact `workflow_run.head_sha`, `expired`, the 410 status and the diff size errors |
| `workflow_run` payload: `head_sha`, `head_repository` (null for a deleted fork), `head_branch`, `event`, `id`, empty `pull_requests` for forks | GitHub webhook docs | GitHub docs; to re-read with task 1.5 |
| `git fetch origin <sha>` (reachable through `refs/pull/<n>/head`), `git merge-base --is-ancestor` | git 2.x on GitHub runners | git docs; real-repository check before closing task 1.8 (Risks) |
| `specone validate/trace/map/state get --json` | specone schemas `validate/1`, `trace/1`, `map/1`, `state/1` | `docs/schemas/` (unchanged from REVIEW-MAP) |
| GitHub Actions | No new `uses:`; artifact read through REST with `actions: read`; checkout SHA `3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1) is already in `ci.yml` | `.github/workflows/ci.yml` |

## New dependencies

None.

## Tasks

- [x] 1.1 Update `review/ARCHITECTURE.md`: publish Flow steps 1 to 7, the GitHub reads, `fork` publish interfaces, `errors.log_line`, `mapping.links`, `Capped.full`, analyze diff from compare (covers: FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)
- [x] 1.2 Write failing tests: `fork_case.seed_compare`; the analyze artifact diff equals `artifact_diff` of the compare diff, with `limits` and `omitted.files`; update the older tests listed above (covers: FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)
- [x] 1.3 Implement compare-based diff in `mode: analyze`, `Capped.full`, `fork.artifact_diff` and the `limits` field in the analyze writer; this task depends on owner Q1 (covers: FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)
- [x] 1.4 Write failing tests: run info, pull request lookup by commit and by branch, qualify rules, `pr_number` choice, every AC01 rejection with no fetch, write or LLM call; `HttpGitHub` lookup paths (covers: FORK-PUBLISH-AC01)
- [x] 1.5 Re-read the REST and `workflow_run` docs; implement `run_info`, `check_run`, `find_pull`, `pulls_for_commit`, `open_pulls` and the fake fields (covers: FORK-PUBLISH-AC01)
- [x] 1.6 Write failing tests: size, zip, JSON and schema rejections, the expired, missing and other-head artifact, the redirect without a token, the `https`-only `Location`, the bounded read (covers: FORK-PUBLISH-AC03)
- [x] 1.7 Implement `run_artifacts`, `download_artifact`, `fetch_artifact`, `parse_artifact`, `quote`, `ArtifactRejected` (covers: FORK-PUBLISH-AC03)
- [x] 1.8 Write failing tests for the rebuild: compare paths and media type, fetch set, ancestor check, trees, specone argv, base approval, hint fields ignored, store saved, LLM step runs, end to end on a local bare origin with `refs/pull/1/head`, no duplicate review on a second run or after a 422, compare too large, rate-limited read (covers: FORK-PUBLISH-AC02)
- [ ] 1.9 Implement `compare`, `compare_diff`, `_publish_sources`, `_Sources`, `_trusted`, `_stopped_before_review`, `build_llm` for publish; remove the "not available yet" error; check fetch by SHA on a real public fork pull request (covers: FORK-PUBLISH-AC02) — built (FORK-PUBLISH build, 2026-12-01); the fetch of a fork commit by SHA on a real public fork pull request is still to be checked on a real repository
- [x] 1.10 Write failing tests: exact diff check (each tamper case, the omitted-files bypass, honest full and honest capped artifacts), limits mismatch, trace claim or hide, malformed trace shape, `cli.main` rejection message for each check (covers: FORK-PUBLISH-AC03)
- [x] 1.11 Implement `check_limits`, `check_diff`, `check_trace`, `mapping.links`; the job summary and empty outputs on a rejection (covers: FORK-PUBLISH-AC03)
- [x] 1.12 Write failing tests: forged newline in an artifact value, an LLM summary in `_log_gate`, `log_line` cases; publish-mode FORK-SECURITY-AC05 marker and AC06 key-absence tests (covers: FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)
- [x] 1.13 Implement `errors.log_line` and use it in `cli.main`, `_log_gate` and `_log_dropped` (covers: FORK-PUBLISH-AC03)
- [x] 1.14 Update `review/examples/specone-review-publish.yml` comments, the README section and the spec front matter `code:`/`tests:` (covers: FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)
- [x] 1.15 Run `make check` and `specone validate --root . FORK-PUBLISH --require-tests` (covers: FORK-PUBLISH-AC01, FORK-PUBLISH-AC02, FORK-PUBLISH-AC03)

## Owner questions

1. Should the analyze job take its diff (and merge base) from GitHub
   `compare` too, so honest artifacts match exactly? Recommended: yes
   (task 1.3). Without it, the exact check can reject honest fork pull
   requests on renames, binary files or limits.
   **Accepted 2026-12-01** (PROGRESS owner question 15).
2. Should the artifact carry `limits`, and should a mismatch with the
   publish job's `max-files`/`max-diff-lines` be rejected? Recommended:
   yes; the examples and the README say to keep both files the same.
3. Private repositories: `git fetch` of the head needs credentials, but
   the example uses `persist-credentials: false`. Recommended for v1:
   keep `false` and have the README tell private repositories to set
   `persist-credentials: true` in the publish job. That job checks out
   only the base branch and runs no pull request code.
4. Should the publish job apply `fail-on` to its findings as `mode: both`
   does? The job's status is visible only in the Actions tab, not on the
   pull request (FORK-SECURITY-AC03). Recommended: yes, the same gate as
   `both`, which needs no extra code.
