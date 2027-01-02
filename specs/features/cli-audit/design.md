# Design: specone audit, dependency vulnerabilities and the security report (CLI-AUDIT)

Scope: the `specone audit` command in `plugin/cli/src/specone/audit.py`
(CLI-AUDIT-AC01, CLI-AUDIT-AC02). It is the deterministic half of
`/specone:secure` (SKILL-SECURE-AC03, AC04, AC05): the skill never makes up
an advisory and never writes SARIF itself (brief section 4, D0019
amendment).

Sources checked on 2026-12-01: the spec and its `depends_on` specs
(CLI-STACK, CLI-FINDINGS), D0003, D0015, D0019 (amendment),
`docs/research/alongside.md` (F12, F13: no host tool does the OSV check,
so specone owns it), `docs/research/plugin-formats.md` (no plugin file is
written by this spec), the `/specone:secure` draft
(`plugin/skills/secure/SKILL.md`) and `evals/secure/`. The OSV API shape
(`POST /v1/querybatch`, `GET /v1/vulns/{id}`, the OSV schema fields
`affected[].ranges[].events[].fixed`, `severity[]`,
`database_specific.severity`, `database_specific.cwe_ids`, `aliases`,
`withdrawn`) must be re-read at https://google.github.io/osv.dev/api/ and
https://ossf.github.io/osv-schema/ right before task 2.1; the design
follows them, not memory.

Accepted items (`accepted-for-1-6.md`, owner 2026-12-01): none targets
CLI-AUDIT. Related, already built: P14-23 moved the full dependency list
to `stack-deps.md`; `specone audit` reads dependencies from detection
(`specone.stack.detect`), never from `stack.md` or `stack-deps.md`, so it is
not affected. P14-14 (open blockers at done) is about `review.sarif` per
spec; the secure report is project-wide and has no blocker guard.

## Approach

`audit.py` is one command with two modes. Everything is computed; nothing
is asked.

1. **Dependencies** (AC01). `specone.stack.detect.detect(root, refs)` gives
   every app's direct dependencies (config apps when `.specone/config.toml`
   exists, else detected apps, as in `specone stack detect`). The walker is
   CLI-PROJECT's, so secret files are never opened (CLI-PROJECT-AC03).
   A dependency with `resolved: null` goes to `not_checkable` with
   `reason: "no resolved version"`. The rest become OSV queries
   `{package: {name, ecosystem}, version}` with ecosystem `PyPI` for
   `python` and `npm` for `node`; the Python name is already PEP 503
   normalized. Identical `(ecosystem, name, version)` queries from
   several apps are sent once and fanned back out.
2. **OSV lookup** (AC01). `POST https://api.osv.dev/v1/querybatch` in
   chunks of at most 1,000 queries; a result with `next_page_token` is
   re-queried for that one package until the token is gone. The batch
   answer has only IDs, so each unique ID is fetched once with
   `GET /v1/vulns/{id}` (at most 8 at a time, `concurrent.futures`
   thread pool; output order never depends on timing). Withdrawn
   records are dropped.
3. **Advisory fields** (AC01), all deterministic:
   - `fixed`: every `fixed` event of `ECOSYSTEM` and `SEMVER` ranges in
     the `affected` entries whose package matches (ecosystem, and name
     after PEP 503 for PyPI), deduplicated, sorted by the version key
     below. `GIT` ranges are ignored (commits, not versions).
   - `upgrade_to`: the lowest `fixed` version greater than the installed
     version, or `null` (no fix published, or a version the key cannot
     parse). This is the "lowest fixed version" SKILL-SECURE-AC05 needs,
     so the skill does not compare versions itself (rule 7).
   - `severity.level`: `critical | high | medium | low | unknown`. Taken
     from `database_specific.severity` when present (`MODERATE` becomes
     `medium`), else from a `CVSS_V3` vector's base score computed in
     code (CVSS 3.x rating bands: 9.0 critical, 7.0 high, 4.0 medium,
     0.1 low), else `unknown`. `severity.source` says which
     (`database`, `cvss_v3`, `null`); `severity.vectors` keeps every raw
     vector (v2 and v4 vectors are kept, not scored).
   - `cwe`: `database_specific.cwe_ids` when present, else `[]`.
   - Alias pairs: when two IDs found for the same package and version
     name each other in `aliases`, only one is listed: the one with a
     severity, then a `GHSA-` ID, then the lowest ID; the other goes to
     its `aliases`. This keeps PYSEC and GHSA copies of one issue from
     showing twice.
   - Version key: the leading release numbers (`1.2.10` > `1.2.9`), then
     a pre-release (`a`, `b`, `rc`, `-alpha`) sorts before the release;
     anything else falls back to text order. Stdlib only, no
     `packaging`.
4. **No network** (AC01). Any `URLError`, `TimeoutError`, `OSError`,
   HTTP status other than 200, body over 16 MB or body that is not the
   expected JSON stops the run: exit 1, `specone.error/1`, message
   `cannot reach the OSV database at https://api.osv.dev (<reason>);
   check the network and run again`. No traceback, no partial list.
5. **Report** (AC02). `--sarif <path> --input <file>` reads
   `{"findings": [...], "waivers": [...]}` (a bare list is findings with
   no waivers). Findings are checked by `findings.check_findings(items,
   lens="security", ac_ids=())`: same fields, same errors and the same
   secret masking as CLI-FINDINGS-AC01; `ac_ids=()` means a secure finding
   names no AC, so `file` and `line` are required. Then waivers are
   checked (below). Any error: exit 1, every failing field named, nothing
   written and no OSV call made. Only then the AC01 lookup runs, and the
   report is built with `findings.sarif_log` / `sarif_result` (the
   CLI-FINDINGS-AC02 mapping; no copy here).
6. **Waivers** (AC02). Code findings get IDs by input position: `F1` is
   the first finding, as the skill numbers them for the user. A waiver
   is `{"id", "by", "reason"}`: `id` is `F<n>` within range, or an
   advisory ID (or one of its aliases) that the lookup returned;
   `by` and `reason` are non-empty strings. A waived item gets
   `status: "waived"` and `waiver: {by, reason, at}` with `at` the UTC
   date (`YYYY-MM-DD`), so `sarif_result` adds the SARIF `suppressions`
   entry. Unknown IDs, duplicates and extra keys are field errors. A
   waiver of an advisory is checked after the lookup; if it fails, still
   nothing is written.
7. **Advisory as a finding** (AC02): one result per advisory and app
   manifest, as a stored finding with `lens: "dependencies"`,
   `slug` = the advisory ID lowercased (`ghsa-xxxx-xxxx-xxxx`, cut to 64
   characters), severity `critical`→`blocker`, `high`→`major`,
   `medium`→`minor`, `low`→`nit`, `unknown`→`major` (owner question 1),
   `file`/`line` = the manifest line from CLI-STACK (root-relative),
   `summary` = `<package> <version>: <OSV summary or ID>`, `evidence` =
   `OSV <id> affects <package> <version>; fixed in <list or "no fixed
   version">`, `cwe` = first CWE ID or `null`, `fix` = `upgrade
   <package> to <upgrade_to>` or `no fixed version published`, and the
   whole advisory under `properties.advisory`. `verified: false` as for
   every Phase 1 finding.

Rejected: `POST /v1/query` per package (one request per dependency even
when nothing is found; the batch call answers most projects in one
request); trusting the skill's advisory list in `--input` (the AC forbids
it); a URL override by environment variable for tests (it would let the
CLI send dependency names to another host; tests patch the transport
function instead); `packaging` for version order (new dependency, D0003);
CVSS v4 scoring (long formula, few records need it; `unknown` is
explicit).

## Architecture

- **Components:** new `audit.py` (AC01, AC02); new
  `docs/schemas/audit-1.schema.json`; `findings.py` gets one public alias
  `read_input = _read_input` (no behaviour change) so `audit.py` reuses
  it. The command is found by `cli._commands()` because the module
  defines `register` (D0028); `cli.py` does not change.
- **Command:**

```text
specone audit [--sarif PATH --input FILE] [--json] [--root PATH]
```

  `--sarif` without `--input`, or `--input` without `--sarif` →
  `UsageError` (exit 2). `needs_config=False` (works before `specone init`,
  like `stack detect`). `--input -` reads stdin.
- **Paths:** `--sarif PATH` is joined to the current folder, normalized
  by text and must be inside the project root and not match the secret
  denylist (`secrets.is_secret`); otherwise exit 1 naming the path.
  Parent folders are created; the file is written with
  `state.write_json_atomic` (an existing file is replaced). `--input`
  that matches the denylist is refused before it is opened.
- **Payload `specone.audit/1`:**

```json
{
  "checked": 42,
  "advisories": [{
    "id": "GHSA-...", "aliases": ["CVE-..."], "summary": "...",
    "package": "lodash", "ecosystem": "npm", "version": "4.17.20",
    "apps": [{"app": "web", "source": "web/package.json", "line": 12}],
    "severity": {"level": "high", "source": "database", "vectors": ["CVSS:3.1/..."]},
    "cwe": ["CWE-1321"], "fixed": ["4.17.21"], "upgrade_to": "4.17.21",
    "url": "https://osv.dev/vulnerability/GHSA-..."
  }],
  "not_checkable": [{"app": "api", "name": "fastapi", "ecosystem": "python",
                     "constraint": ">=0.110", "source": "api/requirements.txt",
                     "line": 3, "reason": "no resolved version"}],
  "warnings": [{"code": "manifest_invalid", "message": "..."}],
  "report": null
}
```

  With `--sarif`, `report` is `{"path", "results", "code_findings",
  "advisories", "waived"}`. Advisories are sorted by severity
  (critical first), then package, then ID; `not_checkable` by app and
  name. Stack warnings are passed through unchanged. Exit 0 whether or
  not advisories exist (the skill decides what to do).
- **Text output:** one line per advisory
  `<level> <package> <version> <id> fixed: <list>`; one line per not
  checkable dependency; then `report: <path>` when written.
- **Interfaces:**

```python
OSV_API = "https://api.osv.dev/v1"
ECOSYSTEMS: dict[str, str] = {"python": "PyPI", "node": "npm"}
def register(subparsers: Subparsers) -> None
def run(args: argparse.Namespace, project: Project) -> Result
def collect(detection: Detection) -> tuple[list[Query], list[dict[str, Any]]]  # queries, not_checkable
def lookup(queries: Sequence[Query], fetch: Fetch = http_fetch) -> dict[Query, list[dict[str, Any]]]
def http_fetch(method: str, path: str, body: object | None) -> object  # only caller of urllib
def advisory(record: dict[str, Any], query: Query) -> dict[str, Any]       # pure
def version_key(version: str) -> tuple[Any, ...] | None                     # pure
def cvss3_score(vector: str) -> float | None                                # pure
def check_waivers(raw: object, n_findings: int, advisory_ids: Mapping[str, str] | None) -> list[FieldError]
def report(findings: Sequence[dict[str, Any]], advisories: Sequence[dict[str, Any]], waivers: Sequence[dict[str, Any]]) -> dict[str, Any]
```

  `Query` is a frozen dataclass `(ecosystem, name, version)`. `Fetch` is
  the transport type; tests pass a fake, so no test touches the network.
  `http_fetch` uses `urllib.request` with a 30 s timeout, a
  `User-Agent: specone/<version>` header (no user or project data), and
  only ever builds URLs under `OSV_API` (D0003, D0019 amendment).

## Files to change

| File | Change | ACs |
|---|---|---|
| `plugin/cli/src/specone/audit.py` | New: collect, OSV lookup, advisory fields, CVSS 3.x score, version key, input and waiver checks, report, command | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |
| `plugin/cli/src/specone/findings.py` | Public alias `read_input` (no behaviour change) | CLI-AUDIT-AC02 |
| `plugin/cli/tests/test_audit.py` | New tests, fake transport, made-up OSV records | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |
| `plugin/cli/tests/osv_records.py` | New: made-up OSV records and batch answers used by the tests (no real secrets, no live data) | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |
| `docs/schemas/audit-1.schema.json` | New JSON schema `specone.audit/1` | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |
| `docs/cli-json.md` | Schema table row and an `specone.audit/1` example | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |
| `plugin/cli/ARCHITECTURE.md` | Module map row for `audit.py`; network rule (only `http_fetch`, only `api.osv.dev`) | CLI-AUDIT-AC01 |
| `README.md`, `CHANGELOG.md` | Remove `specone audit` from "Not built yet"; one usage line | CLI-AUDIT-AC01, CLI-AUDIT-AC02 |

Not here: the `/specone:secure` skill text, `evals/secure/` and the
`vulnerable-deps` and `sql-injection` seeds (SKILL-SECURE design); the
`reviewer-security` agent (SKILL-REVIEW).

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `urllib.request`, `urllib.error`, `json`, `concurrent.futures`, `socket` timeouts | Python 3.11+ stdlib | Python docs |
| OSV API `POST /v1/querybatch`, `GET /v1/vulns/{id}` | OSV API v1 | Re-read https://google.github.io/osv.dev/api/ before task 2.1 |
| OSV schema (`affected`, `ranges`, `events.fixed`, `severity`, `aliases`, `withdrawn`, `database_specific`) | OSV schema 1.x | Re-read https://ossf.github.io/osv-schema/ before task 2.1 |
| CVSS 3.1 base score formula | FIRST CVSS v3.1 specification | https://www.first.org/cvss/v3.1/specification-document (section 7) |
| SARIF 2.1.0 `suppressions` | OASIS SARIF 2.1.0 | already used by `findings.sarif_result` |
| `specone.stack.detect.detect`, `apps_from_config`, `Dependency` | this repo | `plugin/cli/src/specone/stack/` |
| `specone.findings.check_findings`, `sarif_log`, `sarif_result`, `FieldError` | this repo | `plugin/cli/src/specone/findings.py` |
| `specone.secrets.is_secret`, `state.write_json_atomic`, `state.now_iso` | this repo | `plugin/cli/ARCHITECTURE.md` |

## New dependencies

None (stdlib only; D0003).

## Tasks

### Phase 1: Dependencies and pure advisory logic

- [x] 1.1 Write failing tests for `collect`: Python and Node apps give `PyPI` and `npm` queries with the resolved version; duplicates across apps are sent once and fanned back out; `resolved: null` goes to `not_checkable` with app, name, constraint, source, line and reason; secret files in the app folder are never opened (patch `open` and `Path.read_bytes` to fail on `.env`, `.npmrc`) (covers: CLI-AUDIT-AC01)
- [x] 1.2 Write failing tests for `version_key` (numeric order, pre-release before release, unparsable gives None) and `cvss3_score` (known vectors and their published scores; malformed vector gives None) (covers: CLI-AUDIT-AC01)
- [x] 1.3 Write failing tests for `advisory`: `fixed` from ECOSYSTEM/SEMVER ranges of the matching package only, sorted; `upgrade_to` is the lowest fix above the installed version, or null; severity from `database_specific` (`MODERATE` → `medium`), else CVSS v3, else `unknown`; `cwe` list; withdrawn records dropped; alias pairs listed once by the preference rule (covers: CLI-AUDIT-AC01)
- [x] 1.4 Implement `Query`, `collect`, `version_key`, `cvss3_score`, `advisory` (covers: CLI-AUDIT-AC01)

### Phase 2: OSV lookup and `specone audit --json`

- [x] 2.1 Re-read the OSV API and schema pages; write failing tests with a fake `fetch`: one batch call for up to 1,000 queries, a second chunk above that, `next_page_token` followed, each unique ID fetched once, output order stable under a fake that answers out of order (covers: CLI-AUDIT-AC01)
- [x] 2.2 Write failing tests for no network and bad answers: `URLError`, timeout, HTTP 503, body over the limit, invalid JSON each give exit 1, `specone.error/1`, the "cannot reach the OSV database" message, no traceback on stderr (covers: CLI-AUDIT-AC01)
- [x] 2.3 Write failing tests that `http_fetch` builds only `https://api.osv.dev/v1/...` URLs, sends `User-Agent: specone/<version>` and nothing from the project but package names and versions (patch `urllib.request.urlopen` and record the requests) (covers: CLI-AUDIT-AC01)
- [x] 2.4 Write `docs/schemas/audit-1.schema.json`; write failing tests through `main(["audit", "--json"])` on Python and Node fixtures: advisories with ID, severity and fixed versions, `not_checkable`, stack warnings passed through, sort order, exit 0, output matches the schema (covers: CLI-AUDIT-AC01)
- [x] 2.5 Implement `lookup`, `http_fetch`, `register`, `run` (JSON mode) and the text output (covers: CLI-AUDIT-AC01)

### Phase 3: SARIF report

- [x] 3.1 Write failing tests for the input: a code finding with a bad field (severity, slug, missing file, `ac` set, extra key, `cwe` not `CWE-<n>`) gives exit 1 naming the field, writes nothing and makes no OSV call; a non-`security` lens is refused; secret values in `summary` and `evidence` are masked as in CLI-FINDINGS-AC01 (covers: CLI-AUDIT-AC02)
- [x] 3.2 Write failing tests for `check_waivers`: `F<n>` in range, advisory ID or alias returned by the lookup, empty `by` or `reason`, unknown ID, duplicate, extra key each named; an advisory waiver that fails after the lookup still writes nothing (covers: CLI-AUDIT-AC02)
- [x] 3.3 Write failing tests for `report`: valid SARIF 2.1.0 (checked against the required SARIF fields with `tests/schema_check.py`), `tool.driver.name` `specone`, code findings as `security/<slug>`, advisories as `dependencies/<id>` with the severity mapping, `cwe`, location, evidence and `fix`; each waived item has `suppressions` and `properties.waiver` with by, reason and the UTC date (covers: CLI-AUDIT-AC02)
- [x] 3.4 Write failing tests for paths: `--sarif` outside the root or on a denylisted name refused; `--input` on a denylisted name refused before it is opened; parent folders created; `--sarif` without `--input` and the reverse are usage errors (exit 2) (covers: CLI-AUDIT-AC02)
- [x] 3.5 Add `findings.read_input`; implement input parsing, `check_waivers`, the advisory-to-finding mapping, `report` and the `--sarif` branch of `run` (covers: CLI-AUDIT-AC02)

### Phase 4: Docs and checks

- [x] 4.1 Update `docs/cli-json.md`, `plugin/cli/ARCHITECTURE.md`, `README.md`, `CHANGELOG.md` (covers: CLI-AUDIT-AC01, CLI-AUDIT-AC02)
- [x] 4.2 Manual live check once, in the session scratchpad: a fixture with `lodash` 4.17.20 and a pinned old Python package, `specone audit --json` against the real OSV API; record the result (IDs found, time taken) in `docs/PROGRESS.md`. Not part of `make check` (covers: CLI-AUDIT-AC01)
- [x] 4.3 `make check` (branch coverage at least 90%), `specone validate CLI-AUDIT --require-tests` (covers: CLI-AUDIT-AC01, CLI-AUDIT-AC02)
- [x] 4.4 `packages` list with one `upgrade_to` per package: built in `plugin/cli/src/specone/audit.py:2444` (`packages`), proven by `test_CLI_AUDIT_AC03_upgrade_to_fixes_all_advisories` and `test_CLI_AUDIT_AC03_json_packages_and_text_line` in `plugin/cli/tests/test_audit.py` (covers: CLI-AUDIT-AC03)

## Risks

- **OSV answer shape drifts.** Every field read is optional in the
  parser; a missing field gives an empty value, never a crash. Unknown
  top-level shapes give the "cannot reach" error with the reason
  `unexpected answer`, which is honest but may confuse; the live check
  (task 4.2) catches drift once per release.
- **Severity mapping is a judgement.** `database_specific.severity` is
  GHSA's own rating; other databases may use other words. Unknown words
  give `unknown`. `unknown` maps to `major` in SARIF (owner question 1).
- **Version key is not PEP 440 or semver complete.** Epochs, local
  versions and build metadata fall back to text order, and then
  `upgrade_to` may be `null` when it cannot be decided; the skill then
  shows `fixed` and asks. It never guesses a wrong "lowest fix" because
  an unparsable comparison gives `null`, not a guess.
- **Direct dependencies only.** CLI-STACK lists direct dependencies, so a
  vulnerable transitive package is not checked. This is the AC's scope
  ("every resolved dependency version" from CLI-STACK); transitive
  checks would need lockfile-wide parsing (proposal, not here; D0034).
- **Path-scoped `/specone:secure app/api`.** `specone audit` has no path or
  app filter in the ACs, so the dependency check is always project-wide;
  the skill can filter the list by `apps[].app`. A `--app` flag would be
  a proposal.
- **Two OSV calls per secure run.** `--json` and `--sarif` each query
  OSV; results could differ if OSV changes in between. The waiver check
  names an advisory ID that disappeared, so the skill re-runs; no silent
  mismatch.
- **Network in CI.** All tests use the fake transport; nothing in
  `make check` needs a network. A test asserts `http_fetch` is not
  called in the suite (patched to fail by default in `test_audit.py`).
- **Many advisories.** A large, old project may have hundreds of unique
  IDs; 8 parallel GETs with a 30 s timeout each bound the time. No
  retries (a flaky network gives a clear exit 1, and the user re-runs).
- **Test data.** OSV records in `osv_records.py` are made up (IDs shaped
  like real ones, no real secrets, D0019). Test files build sample AC
  IDs from parts (CLI-TRACE design Risks).

## Test plan (QA)

Deterministic tests (`make check`), all in
`plugin/cli/tests/test_audit.py`:

| AC | Test name | Kind |
|---|---|---|
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_collect_python_and_node_queries` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_same_package_in_two_apps_queried_once` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_unresolved_dependency_not_checkable` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_secret_files_never_opened` | integration |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_version_key_order` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_cvss3_base_score` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_fixed_versions_and_upgrade_to` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_severity_sources` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_withdrawn_and_alias_pairs` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_batch_chunks_and_page_tokens` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_each_id_fetched_once_stable_order` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_no_network_exits_1_with_message` | integration |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_bad_osv_answers_exit_1` | integration |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_only_osv_host_contacted` | unit |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_json_lists_advisories_and_matches_schema` | integration |
| CLI-AUDIT-AC01 | `test_CLI_AUDIT_AC01_text_output` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_invalid_finding_names_field_writes_nothing` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_invalid_input_makes_no_osv_call` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_secret_values_masked` | unit |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_waiver_checks` | unit |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_unknown_advisory_waiver_writes_nothing` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_sarif_holds_findings_and_advisories` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_advisory_severity_mapping` | unit |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_waived_items_record_name_reason_date` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_sarif_and_input_paths_checked` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_flag_pairs_are_usage_errors` | integration |
| CLI-AUDIT-AC02 | `test_CLI_AUDIT_AC02_uses_findings_check_and_mapping` | unit |

`test_CLI_AUDIT_AC02_uses_findings_check_and_mapping` patches
`findings.check_findings` and `findings.sarif_result` to prove `audit.py`
calls them and keeps no copy (spec Constraints).

Scenario evals (agent runner, QA-MASS-AC04; 5 runs, pass rate 0.8;
owned by SKILL-SECURE, listed here because they exercise this command
end to end): `evals/secure/03-deps-from-cli` (advisory IDs in the
transcript all come from `{cli} audit --json`), `04-no-network` (the
CLI's message is shown, no invented ID), `05-sarif-report` (report only
through `specone audit --sarif`, valid 2.1.0, CWE and location),
`07-dependency-upgrade` (waivers with the user's reason in the report). They
need `network = true` (03, 05) and the `vulnerable-deps` seed, which the
SKILL-SECURE build adds. CLI-AUDIT adds no scenario of its own: its
behaviour is fully covered by the deterministic tests.

## Open questions for the owner

Both decided 2026-12-01 with the recommended answer (owner: "accept
recommendations and continue with workflow"); built as recommended.

1. An advisory with no severity anywhere (`unknown`). Recommended: list
   it as `unknown` in `--json` and map it to `major` (SARIF `error`) in
   the report, so an unrated vulnerability is never shown as harmless.
   Alternative: `minor` (`warning`).
2. `specone audit --sarif` when OSV cannot be reached. AC02 needs the
   advisories in the report, and AC01 says no network exits 1.
   Recommended: the same exit 1 and nothing written; the skill shows the
   message and offers to run again later (eval 04 already expects the
   message). Alternative (needs an AC change via proposal, D0034): write
   the code findings with a run property `dependencies: unavailable`.

## Build notes (2026-12-01)

- Built test-first: `plugin/cli/tests/test_audit.py` (27 tests, all 27
  failed first with the module missing; two expected CVSS values in the
  first draft of the test were wrong and were corrected to the FIRST v3.1
  formula: `AV:N/AC:H/PR:N/UI:N/S:C/C:H/I:N/A:N` is 6.8, and the 4.8
  example is `PR:H/UI:R/S:C/C:L/I:L/A:N`). `audit.py` branch coverage 99%.
- OSV API and schema re-read 2026-12-01 (task 2.1): `querybatch` answers
  in input order with only `id`/`modified`; `next_page_token` per query;
  the API page names no batch maximum, so the 1,000 chunk stays as a
  safe bound; schema 1.9.3 fields as used here.
- Interface changes against the sketch above (no AC change): `collect`
  returns `dict[Query, list[usage]]` (the fan-out) instead of a list;
  the payload has `errors` (the field errors of invalid `--sarif` input,
  `field` `waiver.<name>` for a waiver), always present, empty otherwise;
  the real transport is `_http_fetch` and `http_fetch` is the patchable
  name `lookup` uses by default; `report` takes the advisory ID map as a
  fourth argument; `advisory_findings` maps one advisory to its findings.
  The SARIF run has `properties.source = "specone audit"`.
- Live check (task 4.2, once, scratchpad fixture with public packages
  `lodash` 4.17.20 and `requests` 2.19.0): 9 advisories (4 lodash, 5
  requests; PYSEC copies merged into their GHSA IDs), about 2 s.

## Dependencies on other Step 1.6 specs

- **SKILL-SECURE** depends on this command's contract: `specone.audit/1`,
  the input file `{"findings", "waivers"}`, waiver IDs `F<n>` by input
  position or an advisory ID/alias, and `upgrade_to` as the lowest fix.
  Its draft step 6 already matches; its build must number findings
  `F1..Fn` in input order and add the `vulnerable-deps` seed.
- **SKILL-REVIEW** owns `reviewer-security`; its output must stay in the
  CLI-FINDINGS-AC01 format with `cwe` and `fix` (it already is), and
  lens `security`.
- Build order: CLI-AUDIT before SKILL-SECURE. No dependency on SKILL-PLAN,
  SKILL-IMPLEMENT, SKILL-VERIFY, SKILL-DONE, SKILL-BUILD or SKILL-FIX.
