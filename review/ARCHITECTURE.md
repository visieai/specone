# specone review Action: architecture

Developer doc for the review Action in `review/` (command `specone-review`;
users: [README](README.md)).
Setup and checks are the repo's: `make setup`, then `make check` from the
repo root ([CONTRIBUTING](../CONTRIBUTING.md)). Layout: `action.yml`,
`src/specone_review/` (described here), `tests/`, `evals/`, `examples/`; its specs
are in the repo's `specs/features/` (app `action`).

The shared contract for the `specone_review` package. Designs in
`specs/features/<id>/design.md` build on it; change it here first. Python
3.11+, standard library only at runtime (decision 0006), `mypy --strict`,
ruff with Google docstrings, branch coverage at least 90%. Simplest design
that satisfies the ACs (specone D0021); stable reviews (specone D0034,
decision 0004).

Build order: R1 ACTION-IO, FINDINGS-STORE, REVIEW-MAP; R2 REVIEW-CHECKS,
REVIEW-INCREMENTAL, COST-NOISE, PARTIAL-RUNS; R3 REVIEW-PUBLISH,
FORK-SECURITY, FORK-PUBLISH; R4 EVAL-SUITE (`docs/review/ROADMAP.md`).

## Principles

1. **Read, never run.** The tool reads pull request files as bytes. It
   never runs project code, install scripts, tests, hooks or anything from
   an artifact (FORK-SECURITY-AC05). The only programs it starts are `git`
   and `specone`, with argument lists (never `shell=True`), fixed timeouts,
   and an environment without the API key.
2. **Three seams, all injected.** Every outside effect goes through one of
   three interfaces, passed in by `run.py`: `SpeconeCli` (subprocess),
   `LlmClient` (HTTPS) and `GitHubClient` (HTTPS). Tests use a fake runner,
   `StubLlm` and `FakeGitHub`; no test touches the network.
3. **Pure core.** Mapping, fingerprints, store merge, gate, noise rules,
   budget math, SARIF and markdown are pure functions over frozen
   dataclasses, so they are tested without fakes.
4. **Deterministic first.** Mapping and the checks that need no LLM run
   before any LLM call and decide what the LLM sees (COST-NOISE-AC05).

## Module map

Imports only point down this table. No module imports one above it.

| Module | Role | Spec | Release |
|---|---|---|---|
| `evalsuite/` | Evaluation suite: corpus checks, recorded pull requests, systems (`SpeconeReview`, baselines), metrics and gate, stability, results and report, `python -m specone_review.evalsuite`. Imports `run.py` and lower modules; imported by nothing in the action | EVAL-SUITE | R4 |
| `cli.py` | `main(argv) -> int`: build clients, call `run.run`, map errors to exit codes | ACTION-IO | R1 |
| `run.py` | The pipeline per `mode` (see Flow) | all | R1, grows each release |
| `fork.py` | Analyze artifact write; publish-side artifact checks and rebuild | FORK-SECURITY, FORK-PUBLISH | R3 |
| `publish.py` | Placement, comment body, posted markers, plan and send of the one review, summary update, fixed-thread replies | REVIEW-PUBLISH | R3 |
| `sarif.py` | SARIF 2.1.0 build, local shape check, gzip+base64, file, upload with skip reasons | REVIEW-PUBLISH-AC06 | R3 |
| `summary.py` | AC table (`touched_how`), severity and earlier lines, notes; review body and job summary markdown; `inert`, `code`, `code_safe` | REVIEW-PUBLISH, ACTION-IO-AC06 | R1 (minimal), R3 |
| `incremental.py` | Last reviewed SHA, ACs to re-check, reuse key | REVIEW-INCREMENTAL | R2 |
| `checks.py` | `ac-tested`, `spec-drift` (blocker) and `unrequested-change/secret-entry-hides-files` (major: a `[secrets] files` entry only the head config adds hides changed files from the model; the finding names the entry and the files, never their contents, SECRET-LIST-AC07) without LLM; LLM lenses from parsed replies | REVIEW-CHECKS | R2 (deterministic part R1 for the gate) |
| `prompts.py` | Prompt building: stable prefix, one AC per prompt, quoted data | COST-NOISE-AC05, FORK-SECURITY-AC06 | R2 |
| `secrets.py` | Secret-file denylist and value masking, a copy of the CLI's rules (a test keeps them equal; the Action never imports the CLI); `prompts.py` drops hunks and test files of secret-named files and masks secret values in the rest | REVIEW-HARDEN-AC08 | R2 |
| `replies.py` | Schema check of model JSON replies; drop invalid findings | REVIEW-CHECKS-AC06 | R2 |
| `noise.py` | `min-severity`, `max-comments`, two-pass reproduction | COST-NOISE-AC01 to AC03 | R2 |
| `budget.py` | Worst-case cost check before each call, cost report, price table | COST-NOISE-AC04, AC06 | R2 |
| `limits.py` | Size caps, fixed AC order, partial-run notes | PARTIAL-RUNS-AC03 | R2 |
| `llm.py` | `LlmClient` protocol, Anthropic and OpenAI-compatible clients, retry | ACTION-IO, PARTIAL-RUNS-AC01 | R2 |
| `store.py` | Findings store: model, status changes, merge, read/write on the state ref | FINDINGS-STORE | R1 |
| `markers.py` | Hidden marker format, parse (trusted authors only), escaping | FINDINGS-STORE-AC06, REVIEW-PUBLISH-AC02 | R1 |
| `fingerprint.py` | Code and AC-level fingerprints, short form | FINDINGS-STORE-AC01, AC02 | R1 |
| `gate.py` | Counted findings and the `fail-on` exit code | ACTION-IO-AC05 | R1 |
| `mapping.py` | `ReviewMap`: touched specs and ACs, test link changes, spec changes, not covered files | REVIEW-MAP | R1 |
| `specdoc.py` | Read `spec.md` as text: front matter `code:`/`tests:`, AC sections, AC hash | REVIEW-MAP, FINDINGS-STORE-AC02 | R1 |
| `globs.py` | Front matter glob and skip-glob matching (`**` aware) | REVIEW-MAP-AC01, AC04 | R1 |
| `workspace.py` | Write base and head trees as plain files from git objects | REVIEW-MAP, FORK-PUBLISH | R1 |
| `gitcmd.py` | `git` subprocess wrapper: fetch, merge-base, diff, ls-tree, cat-file, is-ancestor | REVIEW-MAP, REVIEW-INCREMENTAL | R1 |
| `specone_cli.py` | `SpeconeCli`: run `specone ... --json` as a subprocess, check `schema` | REVIEW-MAP | R1 |
| `diff.py` | Unified diff parser: files, hunks, changed lines | REVIEW-MAP | R1 |
| `github_fake.py` | `FakeGitHub`: in-memory GitHub that records writes (tests and EVAL-SUITE-AC07) | tests, EVAL-SUITE | R1 |
| `github.py` | `GitHubClient` protocol and `HttpGitHub` (REST + GraphQL, rate-limit and server-error retries) | many | R1, grows |
| `inputs.py` | `Inputs`: parse and check every action input, defaults | ACTION-IO-AC02, AC03 | R1 |
| `event.py` | `Event`: event name, pull request, fork or not, `workflow_run` data | ACTION-IO, FORK-SECURITY-AC04 | R1 |
| `outputs.py` | Write `GITHUB_OUTPUT` and `GITHUB_STEP_SUMMARY` | ACTION-IO-AC04 | R1 |
| `findings.py` | `Finding`, `Severity`, `Lens` types shared by all modules | REVIEW-CHECKS-AC06 | R1 |
| `errors.py` | `ReviewError` (exit 1), `InputError` (exit 2), `StopReason` | all | R1 |

Outside the package: `action.yml` (composite action), `examples/`
(workflow files, FORK-SECURITY-AC07, R3), `evals/` (labelled corpus and
its README; the runner is `specone_review.evalsuite`, EVAL-SUITE, R4), `tests/` (`unittest`, one file per spec,
`tests/support/` for `StubLlm`, the fake specone runner and fixtures).

## Shared types (`findings.py`, `errors.py`)

```python
class Severity(enum.IntEnum):            # order matters: higher is worse
    NIT = 0; MINOR = 1; MAJOR = 2; BLOCKER = 3
    @classmethod
    def parse(cls, text: str) -> Severity   # "blocker" | "major" | "minor" | "nit"

Lens = Literal["ac-tested", "ac-implemented", "unrequested-change", "spec-drift", "correctness"]
Origin = Literal["deterministic", "llm"]

@dataclass(frozen=True)
class Location:
    path: str                            # POSIX, relative to the repo root
    start_line: int                      # head side, 1-based
    end_line: int
    code: str                            # the lines it points at (for the fingerprint)

@dataclass(frozen=True)
class Finding:
    lens: Lens
    rule: str                            # specone "slug", e.g. "no-test"
    severity: Severity
    summary: str                         # at most 3 sentences
    evidence: str                        # never empty (REVIEW-CHECKS-AC06)
    origin: Origin
    ac_id: str | None
    location: Location | None            # None for AC-level findings
    spec_path: str | None                # AC-level findings: the spec.md path
    ac_hash: str | None                  # AC-level findings
    passes: int                          # passes that reported it (1 or 2)
    fingerprint: str                     # set by fingerprint.fingerprint()

class ReviewError(Exception): exit_code = 1
class InputError(ReviewError): exit_code = 2  # names the input and allowed values
StopReason = Literal["budget", "input_tokens", "llm_error", "github_rate_limit", "github_error",
                     "size_cap"]  # github_error: a GitHub call that still fails (REVIEW-HARDEN-AC02)
class Stopped(Exception): reason: StopReason   # a limit refused the next LLM call (COST-NOISE-AC04)
def log_line(text: str) -> str           # every str.splitlines() separator -> its repr escape
```

Every line the tool prints starts with `specone-review: ` and goes through
`errors.log_line` (`cli.main`, `run._log_gate`, `run._log_dropped`): AC
IDs, paths and summaries can come from the pull request, an artifact or
the model, and a line break in one could start a log line with a workflow
command such as `::warning` or `::stop-commands::` (FORK-SECURITY-AC06).

## Inputs, event and outputs (ACTION-IO)

`action.yml` passes each input as an environment variable
`SPECONE_REVIEW_<NAME>` (upper case, `-` to `_`); PR title and body are never
put in `${{ }}` inside `run` (FORK-SECURITY-AC07). The composite steps:
`actions/setup-python` (SHA-pinned); the build backend from
`review/build-requirements.txt` (setuptools, hash-pinned,
`--require-hashes`); then `pip install --no-build-isolation --no-deps
"$GITHUB_ACTION_PATH"` and the same for `"$GITHUB_ACTION_PATH/../plugin/cli"`
(the specone CLI of the same commit, so the release tag pins both; D0038),
so nothing unpinned is fetched; then `specone-review`.

```python
@dataclass(frozen=True)
class Inputs:
    api_key: str; llm_provider: Literal["anthropic", "openai"]; llm_base_url: str
    llm_model: str | None; github_token: str; mode: Literal["both", "analyze", "publish"]
    specs_path: str; min_severity: Severity; max_comments: int; reproduce: Literal[1, 2]
    fail_on: Severity | None             # None = "never"
    sarif: bool; correctness: bool; state_ref: str; budget_usd: Decimal
    max_input_tokens: int; max_files: int; max_diff_lines: int

def parse_inputs(env: Mapping[str, str], config_specs_dir: str | None) -> Inputs
    # raises InputError naming the input and its allowed values (AC03)

@dataclass(frozen=True)
class Event:
    name: str                            # GITHUB_EVENT_NAME
    repo: str                            # owner/name
    pr_number: int | None
    base_sha: str | None; head_sha: str
    head_repo: str                       # full name; differs from repo for a fork
    is_fork: bool
    workflow_run: dict[str, Any] | None  # for mode: publish

REFUSED_EVENT_MESSAGE: str              # "refuses pull_request_target", names both examples
def refuse_unsafe_event(name: str | None) -> None
    # ReviewError on pull_request_target; the first statement of cli.main's
    # try, called with os.environ.get("GITHUB_EVENT_NAME") only, so no input,
    # secret, event file or .specone/config.toml is read first (FORK-SECURITY-AC04)
def load_event(env: Mapping[str, str]) -> Event
    # calls refuse_unsafe_event again (second line) before opening the payload

def write_outputs(env: Mapping[str, str], values: Mapping[str, str]) -> None
def append_summary(env: Mapping[str, str], markdown: str) -> None
```

Outputs (ACTION-IO-AC04) are always written, also on reuse, partial and
analyze runs: `findings-count`, `blockers-count`, `acs-touched`,
`acs-untested`, `cost-usd`, `reused`, `sarif-file`, `review-url`.

## specone as a subprocess (`specone_cli.py`)

specone-review never imports specone (specone D0011). It runs the installed
`specone` launcher with `--root <tree> <command> ... --json` and reads only
documented JSON contracts.

```python
class Runner(Protocol):
    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed: ...
@dataclass(frozen=True)
class Completed: returncode: int; stdout: str; stderr: str

class SpeconeCli:
    def __init__(self, exe: Sequence[str], runner: Runner = subprocess_runner) -> None
    def validate(self, root: Path, ids: Sequence[str] = ()) -> dict[str, Any]  # specone.validate/1
    def trace(self, root: Path) -> dict[str, Any]                              # specone.trace/1
    def map(self, root: Path, files: Sequence[str]) -> dict[str, Any] | None   # None: command missing
    def state(self, root: Path, spec_id: str) -> dict[str, Any] | None         # specone.state/1; None: unknown spec
    # any other specone.error/1 raises SpeconeStateError (a ReviewError); build_map lists it
    # under validate_errors and counts the spec's changed ACs as not approved
SPEC_ID_RE   # specone's spec ID format; `state` returns None and `validate` raises for any other ID
    def stack(self, root: Path) -> dict[str, Any]                              # specone.stack/1 (`stack detect`)
```

- `subprocess_runner` calls `subprocess.run(argv, cwd=..., timeout=...,
  capture_output=True, text=True, check=False, env=child_env())`, where
  `child_env()` keeps only `ENV_ALLOWLIST` (`PATH`, `HOME`, `SYSTEMROOT`,
  `TEMP`, `TMP`, `USERPROFILE`, `LANG`, `LC_ALL`); no `SPECONE_REVIEW_*` or
  token variable reaches specone or git. `subprocess_bytes_runner` does the
  same for `git cat-file --batch-check` and `--batch` (bytes in and out).
- `PATH` keeps only absolute entries: an empty, `.` or relative entry is a
  folder of the current directory, which is the pull request's checkout
  (git) or tree (specone), so a `git` or `specone` file there could run. The
  constant `PYTHONDONTWRITEBYTECODE=1` is added, so a Python-based specone
  writes no `__pycache__` into its install (FORK-SECURITY-AC05).
- `resolve_exe(name, *, path, cwd, windows) -> str`: on Windows only, both
  runners replace `argv[0]` with the absolute path found on the filtered
  `PATH` and refuse a result inside `cwd` (`ReviewError`), because
  `CreateProcess` searches the current directory first. On POSIX the name
  is kept. A pure function, tested with `windows=True` on any OS.
- Exit codes 0 and 1 both carry a JSON payload (validate exits 1 on
  errors); the payload's `schema` must match the expected name and major
  version, else `ReviewError("specone <cmd>: unexpected output")`.
- A spec ID from a pull request reaches an argv only when it matches
  `SPEC_ID_RE` (`--root=/x` in a front matter `id` could read as an
  option).
- `map` returns None when specone reports an unknown command; the caller
  then uses `specdoc` front matter (REVIEW-MAP-AC01, decided 2026-12-01).
- The test fake is a `Runner` that returns canned payloads by argv and
  records calls (`tests/support/fake_specone.py`).

## Data trees (`gitcmd.py`, `workspace.py`, `diff.py`)

specone needs files on disk. `workspace.materialize(git, sha, dest)` writes
the tree of one commit as plain files: `git ls-tree -r -z <sha>`, then
`git cat-file --batch-check` for the sizes and `git cat-file --batch` calls
of at most 64 MB each (`gitcmd.BLOB_BATCH_BYTES`) for the regular blobs (mode
100644 or 100755, written 0644); a missing or odd object is a review error
naming it (REVIEW-HARDEN-AC07). Symlinks and submodules are skipped, and so is any path for which
`workspace._unsafe(path)` holds: a `..` part, or a `.git` part in any
letter case (`sub/.GIT/config` must never become a git config that git or
specone reads, FORK-SECURITY-AC05). No checkout, no hooks, no
`.gitattributes` filters. The diff runs with `--text`, so a `-diff` or
`binary` line in the pull request's `.gitattributes` cannot drop a file's
hunks; a file with a NUL byte in the first 8000 bytes of its base or head
blob gets no hunks, as git's own binary rule does (`diff.without_binary`
on the materialized trees, so a mid-file change counts too), and a later
NUL drops only its own hunk, with a note (SECRET-LIST-AC07). Base and head trees go to a temp dir;
specone runs on each with `--root`.

```python
class Git:
    def __init__(self, repo: Path, runner: Runner = subprocess_runner) -> None
    def fetch(self, *refs: str) -> None          # git fetch --no-tags --depth=? origin <refs>
    def merge_base(self, a: str, b: str) -> str
    def is_ancestor(self, a: str, b: str) -> bool
    def diff(self, a: str, b: str) -> str        # git diff --no-color --no-ext-diff --no-textconv --text -U3 -M a b
    def changed_paths(self, a: str, b: str) -> list[ChangedPath]
    def tree(self, sha: str) -> Iterator[tuple[str, str, str]]   # (mode, blob sha, path)
    def blobs(self, shas: Sequence[str]) -> Iterator[bytes]

@dataclass(frozen=True)
class Hunk: path: str; old_start: int; old_len: int; new_start: int; new_len: int; lines: tuple[str, ...]
@dataclass(frozen=True)
class FileDiff: path: str; old_path: str | None; status: Literal["A", "M", "D", "R"]; hunks: tuple[Hunk, ...]
def parse_diff(text: str) -> list[FileDiff]
def file_to_json(d: FileDiff) -> dict[str, Any]          # path, old_path, status, hunks[] (artifact)
def file_from_json(data: Mapping[str, Any]) -> FileDiff  # ValueError on a bad shape (FORK-PUBLISH)
def changed_lines(diff: FileDiff) -> frozenset[int]                # head-side line numbers
```

## Mapping (REVIEW-MAP)

```python
@dataclass(frozen=True)
class AcRef: ac_id: str; title: str; text: str; base_hash: str | None; head_hash: str | None
@dataclass(frozen=True)
class SpecChange: spec_id: str; path: str; added: tuple[str, ...]; changed: tuple[str, ...]
                  removed: tuple[str, ...]; approved_on_base: frozenset[str]; approval_stale: bool
@dataclass(frozen=True)
class TestLinkChange: ac_id: str; gained: tuple[str, ...]; lost: tuple[str, ...]
@dataclass(frozen=True)
class ReviewMap:
    touched: dict[str, tuple[AcRef, ...]]        # spec ID -> its touched ACs
    hunks: dict[str, tuple[Hunk, ...]]           # spec ID -> hunks of its code/tests/spec
    spec_changes: tuple[SpecChange, ...]
    test_links: tuple[TestLinkChange, ...]
    tested_at_head: dict[str, tuple[str, ...]]   # AC ID -> test files (from trace)
    not_covered: tuple[str, ...]                 # sorted; AC04 globs and spec folders removed
    validate_errors: dict[str, tuple[str, ...]]  # spec ID -> messages (+ unreadable base state)
    def to_json(self) -> dict[str, Any]          # stable key order (AC06, artifact)

def build_map(base: Path, head: Path, diff: Sequence[FileDiff], specone: SpeconeCli,
              specs_path: str, *, head_approvals: bool = True) -> ReviewMap
    # head_approvals=False (a fork pull request, run._build): a changed approved AC is
    # approval_stale unless the base approval already holds its head hash (REVIEW-CHECKS-AC04)
def links(trace: Mapping[str, Any]) -> dict[str, set[str]]   # AC ID -> test files (FORK-PUBLISH reads artifacts with it)
```

`limits.cap` returns `Capped(acs, hunks, partial, full=False)`; `full` is
True only when the whole diff fits every cap (FORK-PUBLISH-AC03).

`specdoc.py` parses `spec.md` text (front matter `id`, `code`, `tests`;
`### <ID>: <title>` sections) and computes the **AC hash** with the
CLI's hash version 2 rule (AC-HASH-FULL: heading line plus every whole
clause, continuation and fenced lines included, HTML comments left out,
whitespace collapsed, SHA-256), and the version 1 hash (keyword lines only)
for approvals without `hash_version`. specone has no command that prints
head AC hashes, so this is a copy of the CLI rule, checked against
`specone.approve.ac_hashes` on every spec of this repo
(`tests/support/cli_hash.py`). A fork's changed approved AC is compared
with the hash of its approval's version; an unknown version is stale. Base approvals come from `<base>/<spec folder>/state.json`
via `specone state get` on the base tree, under the **base** front matter
`id`; `approval_stale` from `specone validate --json` on the head tree. A
pull request that renames a spec's `id` would hide its changed approved
ACs from head `validate` (which knows only the new ID), so a rename of a
spec with an approved changed AC sets `approval_stale` too
(REVIEW-CHECKS-AC04). An `id` not in specone's format is never used.

## Findings store and fingerprints (FINDINGS-STORE)

```python
def fingerprint(f: Finding) -> str               # sha256 hex, AC01 or AC02 formula
def short(fp: str, lens: str) -> str             # "<lens>/<first 6 hex>"

Status = Literal["open", "fixed", "accepted", "waived"]
@dataclass(frozen=True)
class Entry: fingerprint: str; status: Status; who: str; reason: str; sha: str; date: str
            lens: str = ""; origin: str = ""; ac_id: str = ""; path: str = ""; code_hash: str = ""
            pr: str = ""                          # the pull request that last saw it open; only a
                                                  # run of that pull request marks it fixed ("" = any)
@dataclass(frozen=True)
class Store:
    entries: dict[str, Entry]
    prs: dict[int, PrState]                       # per pull request (REVIEW-INCREMENTAL)
@dataclass(frozen=True)
class PrState:                                    # R1 files (SHA and key only) still load
    last_reviewed_sha: str; reuse_key: str
    merge_base: str = ""                          # "" (R1 or markers only): no earlier result
    findings: tuple[dict[str, str], ...] = ()     # incremental.encode: strings, no code
    verdicts: dict[str, str] = {}                 # AC ID -> carried verdict
    settings_key: str = ""                        # incremental.settings_key; a change => full
    def to_json(self) -> str                      # sorted keys, schema "specone-review.store/1"

def next_statuses(store: Store, found: Sequence[Finding], ctx: StatusContext) -> Store  # AC04, AC05
def merge(ours: Store, theirs: Store, base: Store | None = None) -> Store
    # AC07: with base, a fingerprint or pull request only one side changed takes that side;
    # when both changed it (or without base): waived > accepted > fixed > open, newer date
class StoreRepo:                                  # AC03, AC06, AC07
    def __init__(self, gh: GitHubClient, ref: str) -> None
    def load(self) -> tuple[Store, str | None]   # (store, ref commit sha); None when missing
    def save(self, store: Store, parent: str | None, retries: int = 3, *,
             base: Store | None = None, pr: int | None = None) -> bool
        # blob -> tree -> commit(parent) -> update ref with force=false (fast-forward
        # only, so it fails if the ref moved); on failure re-load, merge (three-way with
        # base), retry; a re-loaded store that is unreadable gives up (False);
        # `prune` keeps the state of at most 100 pull requests (this run's and
        # the 99 highest others, `store.MAX_PR_STATES`); finding entries are
        # never pruned (REVIEW-HARDEN-AC06)
class Thread: fingerprint: str; resolved_by: str | None; replies: tuple[Reply, ...]
              thread_id: str = ""; comment_id: int = 0   # GraphQL node ID; first comment's ID
```

Markers (`markers.py`): `<!-- specone-review:fp=<hex> -->` on inline
comments, `<!-- specone-review:summary sha=<sha> key=<hex> -->` on the
summary. `read_markers(comments, bot_id)` keeps only comments whose
`user.id` equals the action's account, and reads only their trailing
marker lines (`trailing(body)`): a marker-like text quoted higher up in
the action's own body (a file name, model text) never counts.
`fingerprints(body)` lists every finding marker of a text and
`summary_markers(body)` every summary marker; callers that trust the
result pass `trailing(body)`. Text from the pull request or the model is
written with `summary.inert` (prose: HTML, markers, mentions, `[ ] ( ) !`
and `#` escaped), `summary.code` (code spans: `<!--` and `-->` broken by a
zero-width space) or `summary.code_safe` (code blocks: every `<`, the `>`
of `-->` and `@name` broken). `escape(text)` turns `<!--`, `-->`
into `&lt;!--`, `--&gt;` and `@name` into `@​name`.

## LLM client (`llm.py`)

```python
@dataclass(frozen=True)
class LlmRequest:
    system: str                          # one fixed text (prompt version)
    prefix: str                          # cacheable, one per spec: both task instructions,
                                         # spec text, hunks H1..Hn (REVIEW-HARDEN-AC04)
    user: str                            # task, then one AC, its tests, stack summary
    max_tokens: int                      # always set (COST-NOISE-AC04)
    cache: bool = True                   # False: no cache marker (one-call spec)
@dataclass(frozen=True)
class LlmReply: text: str; input_tokens: int; output_tokens: int; cached_input_tokens: int
                cache_write_input_tokens: int = 0     # COST-NOISE-AC06
    # Client mapping: Anthropic input_tokens, cache_creation_input_tokens,
    # cache_read_input_tokens, output_tokens; OpenAI prompt_tokens - cached_tokens,
    # 0, prompt_tokens_details.cached_tokens, completion_tokens.
class LlmError(Exception): status: int | None; retry_after: float | None

class LlmClient(Protocol):
    def count_input_tokens(self, request: LlmRequest) -> int
    def complete(self, request: LlmRequest) -> LlmReply   # raises LlmError

class AnthropicClient:      # POST {base}/v1/messages (anthropic-version 2026-10-21); count via
                            # /v1/messages/count_tokens; system, then prefix block with
                            # cache_control, then user block; post injected (default post_json)
class OpenAICompatibleClient:  # POST {base}/chat/completions; no count endpoint, so the
                            # count is ceil(UTF-8 bytes / 3), an estimate (REVIEW-HARDEN-AC05);
                            # system message, then one user message: prefix + "\n\n" + user
# A reply without the documented fields is LlmError(200, None), not retried. cli.build_llm
# wraps the provider client in RetryingClient in mode both with an api-key.
class RetryingClient:       # wraps a client: 3 retries at 2, 4, 8 s or retry-after if longer,
                            # never over MAX_RETRY_AFTER_S = 300 s; 120 s timeout
                            # (PARTIAL-RUNS-AC01); sleep is injected
```

HTTPS uses `urllib.request` with the default `ssl` context; the key goes
only in the auth header and is never logged (FORK-SECURITY-AC06).
`post_json` sends every caller header (the key among them) as an
unredirected header and refuses a redirected reply, so the key never
reaches a redirect target; a cut-off reply (`IncompleteRead`,
`BadStatusLine`) is a retryable `LlmError(None, None)`. Tests
use `tests/support/stub_llm.py`: `StubLlm(replies)` returns scripted
replies or errors per call and records each request.

## GitHub client (`github.py`, `github_fake.py`)

```python
class GitHubClient(Protocol):
    # identity and access
    def bot_account(self) -> tuple[int, str]       # (user ID, login); job token: github-actions[bot]
    def permission(self, user: str) -> str             # "admin" | "write" | "read" | ...
    # pull request data
    def pull(self, number: int) -> dict[str, Any]
    def pulls_for_commit(self, sha: str) -> list[dict[str, Any]]   # GET /commits/{sha}/pulls (paged)
    def open_pulls(self, head: str) -> list[dict[str, Any]]        # GET /pulls?state=open&head=owner:branch
    def compare(self, base: str, head: str) -> dict[str, Any]      # GET /compare/{base}...{head}
    def compare_diff(self, base: str, head: str) -> str            # same, Accept: application/vnd.github.diff
    # workflow artifacts (FORK-PUBLISH-AC03)
    def run_artifacts(self, run_id: int, name: str) -> list[dict[str, Any]]  # GET /actions/runs/{id}/artifacts?name=
    def download_artifact(self, artifact_id: int, max_bytes: int) -> bytes
        # GET /actions/artifacts/{id}/zip; the 302 is not followed by urllib: the Location
        # must be https and is fetched without Authorization; reads at most max_bytes + 1
    def review_comments(self, number: int) -> list[dict[str, Any]]
    def issue_comments(self, number: int) -> list[dict[str, Any]]
    def reviews(self, number: int) -> list[dict[str, Any]]
    def review_threads(self, number: int) -> list[dict[str, Any]]   # GraphQL: resolved, resolver
    # writes (always one at a time, PARTIAL-RUNS-AC02)
    def create_review(self, number: int, commit_id: str, body: str,
                      comments: Sequence[dict[str, Any]]) -> dict[str, Any]   # event "COMMENT" only
    def update_review_body(self, number: int, review_id: int, body: str) -> None
    def reply(self, number: int, comment_id: int, body: str) -> None
    def resolve_thread(self, thread_id: str) -> None
    def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None
    # git data for the store ref
    def get_ref(self, ref: str) -> str | None
    def read_blob_at(self, commit_sha: str, path: str) -> bytes | None
    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str
    def set_ref(self, ref: str, sha: str, create: bool) -> bool     # False on 409/422 (moved)
class GitHubError(Exception): status: int; rate_limited: bool
```

`HttpGitHub` adds the rate-limit rule (wait `retry-after` or 60 s, at
most `github.MAX_RETRY_AFTER_S` = 300 s, 3 retries) and the server-error
rule: a 500 to 599, a dropped connection or a timeout is retried after 2, 4
and 8 seconds (`github.SERVER_RETRY_WAITS_S`) for GET, PUT, PATCH, GraphQL
and the git blob, tree and commit POSTs. Writes that must not land twice
(creating a review, replying, uploading SARIF) go through `publish.resend`,
which re-reads the pull request before it sends again (REVIEW-HARDEN-AC02).
It also turns a non-rate-limit 403 on a write into
`GitHubError(rate_limited=False)`, which `run.py` maps to ACTION-IO-AC07.
The token is an unredirected header, so urllib never sends it to a
redirect target; a reset, cut-off (`IncompleteRead`, `BadStatusLine`) or
non-JSON reply is `GitHubError(0)`. `create_review` sends `event:
"COMMENT"` (`REVIEW_EVENT`) and has no event parameter.
`update_review_body` is typed `dict | None` and returns None. `bot_account`
falls back to `github-actions[bot]` only when `viewer` is refused (403,
GraphQL `FORBIDDEN` or "Resource not accessible") or has no account; any
other error is raised. Review threads carry `id` (the GraphQL node ID).
`FakeGitHub` keeps pulls, comments, threads, reviews, refs and blobs in
memory, records every write in `writes`, and can be told to fail a call
with a status; it is the "local stand-in" of EVAL-SUITE-AC07.
`_api_request` takes keyword-only `query=` (URL-encoded), `accept=` and
`raw=True` (text reply). The FORK-PUBLISH reads of `FakeGitHub` come from
`commit_pulls`, `pulls`, `compares` (keyed `(base, head)`: JSON and diff
text; a missing key is a 404) and `artifacts` (keyed `(run_id, name)`);
`downloads` records each download. None of them is in `writes`.
REVIEW-PUBLISH adds `pr_reviews` (reviews by pull request number) and
`sarif_uploads`; `create_review` stores the review as the token's account
with `id` and `html_url`, adds one inline comment per item and opens one
thread per comment (`id` `PRRT_<n>`); `reply` adds the account's comment
to the thread; `resolve_thread` sets `resolved_by`. Each is recorded in
`writes` as `(method, args)` after `_check(method)`.

## Publishing (`publish.py`, `sarif.py`, REVIEW-PUBLISH)

```python
# publish.py: pure except `send`
@dataclass(frozen=True)
class Placement: path: str; line: int; start_line: int | None
def place(found, diff, ac_lines) -> Placement | None     # code: end line in a hunk (start_line when
    # the range is in that hunk), else the first line of the range in a hunk; AC-level: first
    # non-blank added line of its AC section in spec.md; None = summary only
def first_sentences(text: str, limit: int = 3) -> str   # `v1.2` does not end a sentence
def inert(text: str) -> str                               # = summary.inert
def comment_body(found: Finding, ac_title: str, reproduce: int) -> str
    # severity, lens, AC ID and title; 3 sentences; evidence in a fence no backtick run can
    # close (code_safe, cut at 2,000 with "(cut)"); "Found by n of m passes" or "a check without
    # LLM"; short ID; how to waive; last the finding marker
@dataclass(frozen=True)
class SummaryReview: review_id: int; html_url: str; summary_marker: str | None; kept: tuple[str, ...]
                    body: str = ""   # as GitHub returned it
@dataclass(frozen=True)
class Posted: fingerprints: frozenset[str]; last_summary: SummaryReview | None
def read_posted(comments, reviews, bot_id) -> Posted   # the action's own comments and review bodies
    # only (trailing markers); summary = newest bot review whose body starts with "## specone-review"
@dataclass(frozen=True)
class Plan: comments; comment_fps; summary_only; update: SummaryReview | None; create: bool
            close: tuple[Thread, ...]; replied: frozenset[str]
def plan(inline, *, posted, diff, ac_lines, titles, threads, statuses, reproduce, bot_login,
         partial=False, needs_review=False) -> Plan   # no new comment: update the last summary;
    # with no summary to update, a partial run (PARTIAL-RUNS-AC01, AC03) or a run with open
    # findings or a failing gate (needs_review, REVIEW-PUBLISH-AC04) creates a review
    # without comments
def review_body(markdown, *, summary_marker, kept, sarif_marker=None) -> str  # cut under
    # 65,536 chars with "(summary truncated)"; then the kept finding markers, the SARIF
    # marker, the summary marker
@dataclass(frozen=True)
class Sent: review_url: str; notes: tuple[str, ...]; stop: Partial | None; read_only: bool
           unchanged: bool = False
def send(github, *, pr, head_sha, plan, markdown, summary_marker, sarif_marker=None,
         reused=False) -> Sent
    # a reused run whose body equals the last summary's sends no update: unchanged=True, and
    # run._publish then skips the SARIF upload too (REVIEW-PUBLISH-AC04, AC06)
    # create_review (a 422 is retried once without comments, keeping their finding markers in
    # the body) or update_review_body in place (a partial run carries the earlier summary
    # marker); then per fixed thread: reply "Fixed in <sha7>" unless the action already did,
    # then resolve_thread. Rate limit: stop (no later write); 403: read_only.

# sarif.py
LEVELS: Mapping[Severity, str]           # blocker, major: error; minor: warning; nit: note
AUTOMATION_ID = "specone-review/"          # category specone-review
MAX_RESULTS = 25_000; MAX_GZIP_BYTES = 10 * 1024 * 1024   # read at call time
def build(findings, *, heading_lines: Mapping[str, int], version: str) -> dict[str, Any]
    # one run, rules sorted, results sorted by (path, line, fingerprint); ruleId <lens>/<rule>;
    # partialFingerprints.primaryLocationLineHash = fingerprint; AC-level at the AC heading
def check(doc) -> list[str]              # the fields we write, by hand (no schema dependency)
def encode(doc) -> tuple[str, int]       # gzip (mtime 0) then base64, and the gzip size
def write(doc, path: Path) -> None
def upload(github, doc, *, commit_sha, ref) -> str | None   # None: uploaded; else why skipped
def digest(doc, commit_sha) -> str       # 16 hex of sha256(commit + canonical JSON); written as
    # markers.sarif_marker(digest) = "<!-- specone-review:sarif=<hex> -->" in the review body
    # (check failed, too many results, too large, 403/404/413/422); raises on a rate limit
    # and on a server error that stays after the retries (`github_error`)
```

`summary.render` adds, for the review body and the job summary: the
`AC | touched | tested | verdict` table on every run (`touched_how`: `code`,
`tests`, `spec`), `Open findings by severity: blocker n, major n, minor n,
nit n.`, `N earlier findings still open, M fixed, K settled.` (fingerprints
with a trusted marker on the pull request, by status after this run), a
"(summary only)" mark on rows with no diff line, and the review line.

## Fork artifact (`fork.py`, FORK-SECURITY-AC02)

`mode: analyze` (fork pull requests, no secrets, `contents: read`) writes
one canonical JSON file, and the action's last step uploads it
(`actions/upload-artifact`, SHA-pinned, `if: always() && inputs.mode ==
'analyze'`, name `specone-review`, `retention-days: 1`,
`if-no-files-found: error`).

- Where: `fork.artifact_dir(env)` = `$RUNNER_TEMP/specone-review-artifact`,
  resolved first in `run.run`, before any fetch. A missing, empty or
  relative `RUNNER_TEMP` is a `ReviewError` naming it. Never under the
  workspace, which holds the fork's files. File `artifact.json`.
- When: on every analyze run, the no-specs exit included (`diff: []`,
  `files: {}`, `specone: null`), after the summary and outputs and before
  the gate returns, so it exists when the gate fails the job.
- Schema `specone-review.artifact/1`, keys: `schema`, `pr_number`,
  `head_sha`, `pull_base_sha` (event base), `merge_base`, `head_repo`,
  `tool_version`; `diff` (each file with only its kept hunks, diff order,
  `diff.file_to_json`); `files` (head text of each kept spec's `spec.md`
  and of each kept-hunk path the head trace lists as a test); `specone` (head
  `validate`, `trace`, `map`; `map` null without `specone map`); `limits`
  (`max_files`, `max_diff_lines`, `max_bytes` as given to `limits.cap`);
  `omitted` (`acs` and `files` = `capped.partial`, `texts` = files not
  copied; sorted lists). No input value other than the limits, no
  environment variable, no key or token: the builder never sees `Inputs`.
- Canonical: `json.dumps(sort_keys=True, ensure_ascii=True,
  separators=(",", ":"))`.
- Size: `limits.cap(..., max_bytes=limits.ARTIFACT_HUNK_BYTES)` in analyze
  only (8 MiB of hunks). `fork.ARTIFACT_MAX_BYTES` (10 MiB, read at call
  time): over it, `files` entries are dropped largest first (ties by path)
  into `omitted.texts`; still over is `ReviewError("analyze artifact over
  10 MiB: specone output too large")`. Non-UTF-8 texts go to
  `omitted.texts` too.
- The summary of every analyze run carries `summary.FORK_GATE_NOTE`: only
  `ac-tested` and `spec-drift` can fail a fork pull request's check; LLM
  findings never do in v1 (FORK-SECURITY-AC03). The example workflows say
  the same in a comment.
- A fork pull request in `mode: both` makes no LLM call (`run.run`,
  `fork_in_both`) and its summary carries `summary.FORK_BOTH_NOTE`
  (FORK-SECURITY-AC08); the analyze job has `pull-requests: read` (brief
  4.2), so the store load reads review threads and waived findings settle.

Since FORK-PUBLISH, `mode: analyze` takes its diff and merge base from
GitHub's compare (`compare`, `compare_diff`; reads allowed with
`contents: read`), and the writer stores `fork.artifact_diff(diff, capped)`:
the whole diff when `Capped.full`, else each file with only its kept hunks,
and a file with none listed in `omitted.files`.

### Publish side (`fork.py`, FORK-PUBLISH)

```python
ARTIFACT_MEMBER = "artifact.json"; ARTIFACT_MAX_BYTES = 10 * 1024 * 1024   # read at call time
Check = Literal["size", "schema", "head_sha", "head_repository", "pull_request",
                "limits", "diff", "trace"]
class ArtifactRejected(ReviewError):   # exit 1; check, field
    # str(): "artifact rejected: <check> check failed on field <field>: <detail>"
def quote(value: object, limit: int = 200) -> str   # json.dumps(ensure_ascii=True), cut
@dataclass(frozen=True)
class RunInfo: run_id: int; head_sha: str; head_repo: str | None; head_owner: str | None; head_branch: str
def run_info(event: Event) -> RunInfo          # plain ReviewError: not a pull_request workflow_run
@dataclass(frozen=True)
class ReceivedArtifact: pr_number: int; head_sha: str; diff: tuple[FileDiff, ...]
                        omitted: tuple[str, ...]; limits: ArtifactLimits; trace: Mapping[str, Any]
def fetch_artifact(github: GitHubClient, run: RunInfo) -> bytes
def parse_artifact(data: bytes) -> ReceivedArtifact
def check_run(artifact: ReceivedArtifact, run: RunInfo) -> None
def find_pull(github: GitHubClient, repo: str, run: RunInfo, artifact: ReceivedArtifact) -> dict[str, Any]
def check_limits(artifact: ReceivedArtifact, inputs: Inputs) -> None
def artifact_diff(diff: Sequence[FileDiff], capped: Capped) -> tuple[tuple[FileDiff, ...], tuple[str, ...]]
def check_diff(artifact: ReceivedArtifact, expected: tuple[FileDiff, ...], omitted: tuple[str, ...]) -> None
def check_trace(artifact: ReceivedArtifact, tested_at_head: Mapping[str, tuple[str, ...]]) -> None
```

- Download: expired listings and listings of another head SHA are
  dropped, the highest `id` is taken; none left is `schema` on
  `artifact.json`. A listed `size_in_bytes` over the limit is `size`
  before any download; the download reads at most limit + 1 bytes.
- Zip and JSON: exactly one member `artifact.json`, read with
  `open().read(limit + 1)`; zip, deflate, encryption, UTF-8, JSON,
  duplicate-key, `NaN`/`Infinity` and recursion errors are all `schema` on
  `artifact.json`. Then every field is type-checked, unknown keys are
  refused (named by their parent path), and the trace's
  `specs[].acs[].id` and `.tests[].file` are checked, so `mapping.links`
  never raises on artifact data.
- `head_sha` must equal `workflow_run.head_sha`; a null
  `head_repository` (deleted fork) is `head_repository`/`head_sha`.
- `find_pull`: `pulls_for_commit`, else `open_pulls("<owner>:<branch>")`;
  a pull request qualifies when open, based on this repository, at the
  artifact's head SHA and from the run's head repository; `pr_number` only
  picks among them (`pull_request`/`pr_number`).
- `check_limits`: `limits.max_files`, `limits.max_diff_lines`,
  `limits.max_bytes` must equal this job's `max-files`, `max-diff-lines`
  and `ARTIFACT_HUNK_BYTES`.
- `check_diff`: the same files in the same order, each with the same
  `path`, `old_path`, `status` and hunks, and `omitted.files` equal to the
  rebuilt list. No subset, no "omitted" allowance.
- `check_trace`: `mapping.links` of the artifact trace, empty sets dropped,
  equals the rebuilt `tested_at_head`; the first differing AC is named.
- Artifact values reach error text only through `quote`; every printed
  line also goes through `errors.log_line`. The artifact's `base_sha`,
  `merge_base`, `files`, `specone.validate` and `specone.map` are checked for
  their type and never read again.

## Flow (`run.py`)

1. `cli.main`: `refuse_unsafe_event` first, then `parse_inputs`,
   `load_event`. `mode: analyze`: `fork.artifact_dir` before any fetch.
2. `mode: both`: `Git.fetch` base and head, `merge_base`, local `git diff`.
   `mode: analyze`: merge base and diff from GitHub's compare, then
   `Git.fetch`. `materialize` head (and base when there are specs).
3. No spec under `specs_path` at head: job summary, outputs, exit 0
   (ACTION-IO-AC06); analyze also writes the bare artifact.
4. `build_map`; deterministic checks (`checks.deterministic`, and `checks.secret_entry_hides` for each head-only `[secrets] files` entry that hides changed files).
5. `mode: analyze`: `limits.cap` with the artifact byte budget; the store
   is read (step 6) so waived findings settle, but never written; no LLM
   call, no GitHub write; summary (with `FORK_GATE_NOTE`) and outputs;
   `fork.write_artifact`; then the gate on deterministic findings.
6. Load the store (`StoreRepo.load`, or, when the ref is missing or
   unreadable, the trusted markers of the action's comments, inline
   comments and review bodies, so the summary marker of a review is read
   too; a rebuild with a pull request state alone is kept).
7. `incremental`: reuse key; same key: carry findings over, `reused=true`.
   Else choose ACs; `limits.cap`; LLM passes under `budget`; `noise`.
8. Findings are made unique by fingerprint (carried LLM findings are
   screened against this diff first); `next_statuses` and
   `incremental.advance` give the new store (not saved yet). Trusted runs
   (`run._trusted`) whose reads were not rate limited then publish
   (`run._publish`): read the action's comments, inline comments and
   review bodies (`publish.read_posted`), `publish.plan`, `publish.send`
   (one review or the in-place summary update, then fixed threads), SARIF
   build (its digest goes into the review body as a marker), file
   (`$RUNNER_TEMP/specone-review.sarif`, the `sarif-file`
   output; without `RUNNER_TEMP` no file and a note) and upload (a refused
   upload is skipped with a "SARIF upload skipped" note; a reused run
   whose body equals the last summary's sends neither the update nor the
   upload). With no summary yet, a run with open findings or a failing
   gate creates one review without inline comments. Only then
   `StoreRepo.save` (three-way merge with the loaded store). A rate limit
   in any write ends the GitHub phase (`github_rate_limit` partial, no
   later write, every finding listed as open); a 403 on a review or thread
   write is read-only (no later write); any other save failure is noted,
   not raised. The summary marker is written only from a complete run's
   `incremental.Done`. Then the job summary (with the review line: the
   review's link, "No review posted: no new findings to post", or in
   analyze runs "No review posted: the publish job posts it") and the
   outputs (`review-url`, `sarif-file`).
9. `gate.exit_code(counted, inputs.fail_on)`; partial runs follow
   PARTIAL-RUNS.

`run.run(..., report=None)`: a keyword-only callback, called once at the
end of a reviewed or reused run (and of a run with no specs) with
`run.RunReport(findings, posted, settled, verdicts, cost, reused,
partials)`: the open findings, the fingerprints the review shows (the
`noise.select` inline selection), the settled fingerprints, the verdicts,
the cost report, whether the run reused the last review and its partial
reasons. It is reporting only, for the evaluation suite (EVAL-SUITE-AC02,
AC03); `cli.main` passes None and nothing changes.

`mode: publish` (FORK-PUBLISH, `run._publish_sources`) replaces steps 2
to 4, and only reads until the checks pass:

1. `fork.run_info` (plain `ReviewError` unless a pull request's
   `workflow_run`).
2. `fork.fetch_artifact`, 3. `fork.parse_artifact`, 4. `fork.check_run`
   and `fork.find_pull`; the `Event` is rebuilt from that pull request with
   `is_fork=True`. 5. `fork.check_limits`.
6. `compare(base.sha, head)` gives the merge base, `compare_diff` the diff
   (406 or 422: plain `ReviewError("compare diff too large")`);
   `Git.fetch(base, merge base, head)`; `is_ancestor(merge base, base)` or a
   plain `ReviewError`; `materialize` merge base and head; `build_map`;
   deterministic checks. `Git.diff` and `Git.merge_base` are never called.
7. `fork.check_diff` against `artifact_diff` of `limits.cap(...,
   max_bytes=ARTIFACT_HUNK_BYTES)`, then `fork.check_trace`.

A rejection writes the job summary (naming the check and field) and empty
outputs, then raises: no GitHub write, store write or LLM call. A read
still rate limited, or still meeting a server error or no reply, in these
steps ends the run in `_stopped_before_review` (the `github_rate_limit` or
`github_error` partial, empty outputs, fail-closed exit). Then steps
6 to 9 run on the trusted path (`_trusted` is true for `mode: publish`).

## Exit codes

0 pass; 1 gate failed, partial run that fails closed, refused event, bad
artifact or unexpected tool output; 2 invalid input (ACTION-IO-AC03).
