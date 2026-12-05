# Design: Mass testing (QA-MASS), Step 1.3 part: fixture matrix (AC01)

Scope of this design: QA-MASS-AC01 (Step 1.3, sections Approach to Test
plan) and AC02 to AC06 plus the per-tool check (Step 1.7, section "Step
1.7"). Task 2.8 (live paid runs) waits for the owner.

## Approach

`evals/mass/runner.py` is a stdlib script. For each fixture in
`evals/mass/fixtures/` it copies the fixture (without `expected.json`) into a
temporary folder named after the fixture, then runs every command the CLI
has in this version, each in a subprocess `python -m specone`, and checks
each run for a crash: a traceback, an `internal error`, stdout that is not
exactly one JSON document, a payload whose schema file is missing, or a
payload that does not match its schema. It also compares `specone stack
detect` and `specone init` output with `expected.json` (keys present in the
expected file only). It prints one line per failure naming the command and
the fixture, and exits 1 when there is any.

Commands are discovered at run time (`specone.cli.command_names()` in a
subprocess), so the matrix grows as commands ship (spec constraint). A
subprocess per run gives a real process exit and real stderr, so a
traceback that escapes `main` is seen.

Rejected: running in-process (a crash in one run could leak state into the
next; `main` already turns exceptions into exit 1, hiding tracebacks); a
pytest parametrization (stdlib only, D0003).

## Architecture

- **Components:** `evals/mass/runner.py` (AC01); `evals/mass/tests/test_runner.py` (AC01).
- **Flow per fixture:** copy -> `stack detect` -> `init --dry-run` (tree
  snapshot before and after must be equal) -> `init` -> every other command
  with its argument sets (sorted by name) -> `init` again (must create
  nothing). Each run: crash checks; then expected checks for `stack
  detect` and `init`; then the secret-marker check when `expected.json` has
  `secret_marker`.
- **Interfaces:**

  ```python
  REPO = Path(__file__).resolve().parents[2]
  FIXTURES = REPO / "evals" / "mass" / "fixtures"
  CLI_SRC = REPO / "plugin" / "cli" / "src"
  SCHEMAS = REPO / "docs" / "schemas"
  TIMEOUT_S = 60
  # Argument sets per command; a command not listed runs once with no arguments.
  COMMAND_ARGS: dict[str, list[list[str]]] = {
      "stack": [["detect"]],
      "init": [["--dry-run"], []],
  }

  @dataclass(frozen=True)
  class Run:
      fixture: str; argv: tuple[str, ...]; exit_code: int
      stdout: str; stderr: str; seconds: float
      @property label -> str          # "specone " + " ".join(argv)

  @dataclass(frozen=True)
  class Failure:
      fixture: str; command: str; reason: str
      def line(self) -> str           # f"FAIL {fixture}: {command}: {reason}"

  def list_fixtures(names: Sequence[str] = ()) -> list[str]
      # sorted folder names in FIXTURES holding expected.json; unknown name -> ValueError
  def prepare(fixture: str, tmp: Path) -> Path
      # shutil.copytree(FIXTURES/fixture, tmp/fixture, ignore=ignore_patterns("expected.json"),
      #                 symlinks=True); returns the copy
  def command_names(cli_src: Path = CLI_SRC) -> list[str]
      # subprocess: [sys.executable, "-c", "import json; from specone.cli import command_names;
      #   print(json.dumps(command_names()))"], env PYTHONPATH=cli_src
  def run_specone(project: Path, argv: Sequence[str], fixture: str,
                cli_src: Path = CLI_SRC) -> Run
      # [sys.executable, "-m", "specone", *argv, "--json", "--root", str(project)],
      # cwd=project, env = os.environ + PYTHONPATH=cli_src, timeout TIMEOUT_S
      # (a timeout becomes a Run with exit_code -1 and stderr "timeout")
  def schema_errors(payload: dict[str, Any]) -> list[str]
      # "specone.<name>/<n>" -> SCHEMAS/"<name>-<n>.schema.json"; missing file -> error;
      # checked with plugin/cli/tests/schema_check.py loaded through
      # importlib.util.spec_from_file_location (no package import of "tests")
  def crash_reasons(run: Run) -> list[str]
      # "Traceback" in stderr; exit code not in {0, 1, 2}; stdout not one JSON
      # object (json.loads on the stripped stdout); payload without "schema";
      # an error payload whose "error" starts with "internal error"; schema_errors
  def expected_reasons(command: str, payload: dict[str, Any],
                       expected: dict[str, Any]) -> list[str]
  def run_fixture(fixture: str, tmp: Path, names: Sequence[str],
                  cli_src: Path = CLI_SRC) -> list[Failure]
  def run_matrix(fixtures: Sequence[str], cli_src: Path = CLI_SRC) -> list[Failure]
  def main(argv: Sequence[str] | None = None) -> int
      # python3 evals/mass/runner.py [--fixture NAME]... [--json]
      # text: failure lines, then "matrix: <runs> runs on <n> fixtures, <f> failures";
      # --json: {"schema": "specone.mass-run/1", "ok", "runs", "failures": [{fixture, command, reason}]}
      # exit 0 / 1; unknown fixture -> exit 2
  ```

- **Expected checks (`expected_reasons`):**
  - `stack detect`: apps compared by `name` (same set of names). For each
    expected app, each key present (`path`, `language`, `kind`, `runtime`,
    `runtime_candidates`, `package_manager`, `frameworks`, `dependencies`,
    `commands`) is compared with `subset(expected, actual)`: dicts compare
    only the expected keys; lists compare element by element in order with
    equal length; scalars with `==`. `not_direct` names must not appear in
    `dependencies`. Warnings: the multiset of `(code, app)` must be equal;
    when an expected warning has `files`, the matching actual warning has
    those files. `exit_code` when given.
  - `init`: app names, `kind` and `commands` per app as above; warnings
    compared as for stack.
  - A fixture whose `expected.json` has `spec_gap` gets crash checks only
    (follow-up: the fixer replaces `python-pipfile/expected.json` with the
    `spec_gap` result, then removes the key).
  - `secret_marker`: the marker must not appear in any run's stdout or
    stderr, nor in any file `init` wrote (the files listed in `created`).
- **Errors and limits:** each fixture runs in its own
  `tempfile.TemporaryDirectory`; the fixture folders are never written.
  A failure never stops the matrix; all failures are reported.

## Files to change

| File | Change | ACs |
|---|---|---|
| `evals/mass/runner.py` | new | QA-MASS-AC01 |
| `evals/mass/tests/test_runner.py` | new | QA-MASS-AC01 |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| `subprocess.run(..., capture_output=True, text=True, timeout=...)` | stdlib 3.11 | Python docs |
| `shutil.copytree(..., ignore=shutil.ignore_patterns(...), symlinks=True)` | stdlib | Python docs |
| `importlib.util.spec_from_file_location` | stdlib | Python docs |
| `plugin/cli/tests/schema_check.py` `check`, `load_schema` | this repo | read in this step |
| `specone.cli.command_names` | this repo | `plugin/cli/src/specone/cli.py` |

## New dependencies

None.

## Tasks

### Phase 1: Fixture matrix (Step 1.3)

- [x] 1.1 Failing tests for crash detection: a fake `specone` package in a temp folder whose command raises past `main` (traceback), prints two JSON documents, prints a payload breaking its schema, and one with no schema file; each gives a failure naming the command and fixture, exit 1 (covers: QA-MASS-AC01)
- [x] 1.2 Failing tests for `subset` and `expected_reasons`, and that fixtures are copied without `expected.json` into a folder named after the fixture and never changed (covers: QA-MASS-AC01)
- [x] 1.3 `runner.py` (covers: QA-MASS-AC01)
- [x] 1.4 Integration test: `run_matrix(list_fixtures())` against the real CLI has no failures (runs once CLI-STACK and CLI-INIT are in) (covers: QA-MASS-AC01)

### Phase 2: Step 1.7 (AC02 to AC06, design below in "Step 1.7")

- [x] 2.1 Failing tests, then `evals/corpus/runner.py`: approval gate, shallow clone at the pin (local git origin in tests), `--local` copies, stat snapshot, crash and change report, `specone.corpus-run/1` (covers: QA-MASS-AC02)
- [x] 2.2 Failing tests, then `evals/mass/fuzz.py`: seeded broken and real specs, one project per case, `specone.fuzz-run/1` (covers: QA-MASS-AC03)
- [x] 2.3 Failing tests, then `--dry-run` for `evals/agent/runner.py` and a test with a fake agent program (covers: QA-MASS-AC04)
- [x] 2.4 Failing tests, then `evals/mass/bench.py`: generated project, medians, slow marks, `specone.bench-run/1` (covers: QA-MASS-AC05)
- [x] 2.5 Failing tests, then `evals/ab/runner.py`: dry-run plan, `--yes` gate, workspace, answers, scoring, report, gate; end to end with a fake agent program (covers: QA-MASS-AC06)
- [x] 2.6 Failing tests, then `scripts/tool_check.py`: per-tool init, documented skills folder, hand-written spec, validate (covers: INSTALL-ANY-TOOL-AC02)
- [x] 2.7 Runs: corpus `--local` on the pilot repos, fuzz, bench, tool check; CI job `mass`; docs (covers: QA-MASS-AC02, QA-MASS-AC03, QA-MASS-AC05)
- [ ] 2.8 Live runs that cost money: agent evals (AC04) and A/B (AC06), only after the owner approves (covers: QA-MASS-AC04, QA-MASS-AC06)

## Step 1.7: AC02 to AC06 and the per-tool check

All scripts are stdlib only, never start a model unless the caller asks for
a live run, and write only into temporary folders (plus `--report` paths).
Each JSON output has a schema in `docs/schemas/` (checked by the tests with
`plugin/cli/tests/schema_check.py`).

### AC02: corpus run (`evals/corpus/runner.py`)

```
python3 evals/corpus/runner.py [--repo NAME]... [--yes] [--keep] [--json]
python3 evals/corpus/runner.py --local PATH [--local PATH]... [--json]
```

- **Network mode:** reads `repos.toml`; prints the list and the summed
  `size_mb`; clones only after `--yes` or a typed `yes` on a terminal (a
  pipe without `--yes` exits 2, nothing cloned). Clone per repo: `git init`,
  `git fetch --depth 1 --no-tags origin <sha>`, `git checkout FETCH_HEAD`,
  with `core.hooksPath` set to an empty folder, `GIT_TERMINAL_PROMPT=0`,
  `GIT_LFS_SKIP_SMUDGE=1`, no submodules. A clone failure is recorded as
  `clone_failed` (not a crash).
- **Local mode** (`--local`, no network, no approval): each folder is copied
  into the temp folder without `.git`, dependency and build folders
  (`node_modules`, `.venv`, `venv`, `__pycache__`, `.next`, `dist`, `build`),
  files over 5 MB and every secret-file pattern (the CLI denylist), so a
  secret file is never opened and the source folder is never written.
- **Per repo:** stat snapshot (path, size, mtime, mode via `os.lstat`; no
  file is opened) before and after; `specone stack detect`, `specone init
  --dry-run`, `specone validate`, each `--json --root <copy>` in a subprocess
  (`run_specone` and `crash_reasons` from `evals/mass/runner.py`); seconds per
  command; detected ecosystem and kind compared with `ecosystem` / `kind`
  from `repos.toml` (`mismatches`, never a failure).
- **Pass:** zero crashes and zero changed trees; exit 0, else 1; usage 2.
- **Output:** `specone.corpus-run/1` {schema, ok, repos: [{name, source,
  clone_failed, commands: [{command, exit_code, seconds, crash}], changed,
  detected, mismatches}], crashes, changed}.

### AC03: spec parser fuzz (`evals/mass/fuzz.py`)

```
python3 evals/mass/fuzz.py [--seed 1] [--cases 300] [--corpus DIR]... [--jobs N] [--save DIR] [--json]
```

- **Cases** (`make_cases(seed, count, corpus)`, deterministic for a seed):
  fixed broken files (empty, whitespace only, `---` only, front matter
  never closed, invalid UTF-8, BOM, CRLF, NUL bytes, 5 MB body, 1 MB single
  line, 3,000 ACs, YAML-like junk values, duplicate keys, a lone surrogate
  escape) plus seeded mutations of real specs (this repo's
  `specs/features/*/spec.md` and `--corpus` folders, `*.md` under any
  `specs` folder, secret patterns skipped): truncate at a random byte,
  flip/insert/delete bytes, shuffle or duplicate lines, drop a line, insert
  random Unicode.
- **Run:** each case in its own temp project (a minimal
  `.specone/config.toml`, the file as `specs/features/fuzz/spec.md`);
  `specone validate --json` in a subprocess; a thread pool runs cases in
  parallel. A case fails on any `crash_reasons`, an exit code other than 0
  or 1, or a schema other than `specone.validate/1`.
- **Output:** `specone.fuzz-run/1` {schema, ok, seed, cases, failures:
  [{case, sha256, reason}], seconds}; `--save` writes failing inputs.
  Exit 1 on any failure.

### AC04: repeated agent evals (`evals/agent/runner.py`)

The runner (N runs, pass rate, exit 1 naming the scenario) exists since Step
1.4. New: `--dry-run` starts no agent and prints, per scenario, the runs,
the scripted messages and the minimum agent calls (`runs x say`), the
totals and the exact agent command; scenarios with `say = []` are marked
deterministic. A test drives `main` with `--agent-cmd <fake program>` that
prints `stream-json`, so the real subprocess path runs without a model.

### AC05: speed benchmark (`evals/mass/bench.py`)

```
python3 evals/mass/bench.py [--specs 200] [--acs 7] [--tests 2000] [--repeat 5] [--limit-ms 300] [--json]
```

- `generate(root, specs, acs, tests)`: config, `specs/features/bench-NNN/`
  with `BENCH-NNN-ACnn` (approved-shape text, `tests: [tests/bench_NNN/]`),
  `tests/bench_NNN/test_*.py` naming the ACs; same bytes for the same
  arguments.
- Runs `validate`, `status`, `context BENCH-001`, `next` `--repeat` times
  each (`--json`, subprocess), median per command; `slow` when the median
  is at or over `--limit-ms` (D0023). Slow prints a warning and still exits
  0; a crash exits 1.
- **Output:** `specone.bench-run/1` {schema, ok, limit_ms, project:
  {specs, acs, tests}, commands: [{command, runs, median_ms, slow}]}.
- CI: a `mass` job on `ubuntu-latest` runs the matrix, the eval tests, the
  fuzz and the benchmark.

### AC06: A/B benchmark (`evals/ab/runner.py`)

```
python3 evals/ab/runner.py [--task APP/NN-SLUG]... [--runs 5] [--side a|b]... [--agent-cmd claude] [--yes] [--report PATH] [--json]
```

- Without `--yes` it is a dry run: the plan (tasks x sides x runs, minimum
  agent calls, the commands) and exit 0; nothing starts.
- **Per run:** copy `apps/<app>/` into a temp workspace (never `tasks/`),
  git with one commit; side B runs `specone init` first. Side A: `claude -p
  <task.md>` without the plugin; questions get the A default answer. Side
  B: `/specone:spec <task.md>` with the plugin, questions answered from
  `answers.toml` (first matching `pattern`, else `default`), then
  `/specone:build`. At most `--max-turns` (8) answers per side. Tokens come
  from the `result` event's `usage`.
- **Score** (in a copy of the workspace): put back the app's original test
  files, add `hidden/`, run the hidden tests (pass count) and the original
  tests (failures = regressions); changed files versus the base app outside
  `expected` and `allowed` of `scope.toml` are out of scope (tool files
  `.specone/`, `specs/`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.agents/`,
  `docs/` excepted); rework loops = edits followed by another test run after
  the first test run; questions = question lines in the agent's replies.
- **Report:** `specone.ab-run/2` JSON and the markdown for
  `docs/research/ab-results.md` (per side and per task, losses included).
  Gate (D0030): B's hidden pass rate higher than A's, B regressions and
  out-of-scope changes no more than A's; exit 0 when met, else 1.

### Per-tool check (`scripts/tool_check.py`, ROADMAP 1.7, easy-on-every-platform item 5)

```
python3 scripts/tool_check.py [--tools claude,codex,cursor,gemini,copilot,antigravity] [--json]
```

For each tool: a temp project (git, a `package.json`), `specone init --tools
<tool> --json`; each placed `specone-*` skill must sit in a folder that the
tool's docs name (its own table here, from the research note sections 5 and
5c, independent of `tools.py`), hold `SKILL.md` whose `name` equals the
folder name, and the count must equal the plugin's skills; then a spec is
written by hand from `plugin/templates/feature-spec.md` and `specone validate
--json` must exit 0 with no errors. No model is called. Output
`specone.tool-check/1` {schema, ok, tools: [{tool, folder, skills, problems}]}.

### Test plan (Step 1.7)

| AC | Test file | Kind |
|---|---|---|
| QA-MASS-AC02 | evals/corpus/tests/test_runner.py | unit + local git origin |
| QA-MASS-AC03 | evals/mass/tests/test_fuzz.py | unit + small real run |
| QA-MASS-AC04 | evals/agent/tests/test_runner.py | unit (dry run, fake agent program) |
| QA-MASS-AC05 | evals/mass/tests/test_bench.py | unit + small real run |
| QA-MASS-AC06 | evals/ab/tests/test_runner.py | unit + end to end with a fake agent program |
| INSTALL-ANY-TOOL-AC02 | plugin/cli/tests/test_tool_check.py | integration (real CLI) |

### Build notes (Step 1.7, 2026-12-01)

- Corpus: network mode not run (needs the owner's approval each run).
  `--local` on the 14 folders under `/Users/mamun/dev/me/` (read-only
  copies): 0 crashes, 0 changed files, about 13 s. `validate` exits 2 in
  the 12 folders without `.specone/` (not set up; not a crash).
- Fuzz: seed 1, 500 seeded + 21 fixed cases with the pilot repos as
  `--corpus` (they hold no spec files yet): 0 failures, about 10 s.
  62 seed files (32 repo specs, 30 from `evals/seeds/`).
- Bench (this Mac, Python 3.15): validate 475 ms, status 483 ms, context
  481 ms (all SLOW, warning), next 113 ms. Follow-up proposal: profile
  validate/status/context on 200 specs (D0023 target 300 ms).
- Tool check: all six tools pass (14 skills each; claude in
  `.claude/skills`, the rest in `.agents/skills`).
- Agent evals: `--dry-run` over the 17 skill folders: 144 scenarios, 133
  need an agent, 665 runs, at least 710 `claude -p` calls. The 11
  deterministic ones ran: 4 pass, 7 skip (need a `dist` branch).
- A/B: not run live; the plan is 100 agent runs, at least 150 calls.

## Risks

- Commands from other tracks may need arguments (for example `state set`);
  they exit 2 without them, which is not a crash. Their argument sets are
  added to `COMMAND_ARGS` as they ship.
- `ci.yml` is not owned by this track. Follow-up for the fixer: add a CI
  step `python3 evals/mass/runner.py` and
  `python3 -m unittest discover -s evals/mass/tests -t .`, and extend
  `ruff check`/`mypy` to `evals/mass` (use `--config plugin/cli/pyproject.toml`;
  its `tests/*` per-file ignores do not match `evals/mass/tests`, so test
  code there carries docstrings).
- About 14 fixtures x 10 runs x ~100 ms subprocess start = under a minute.

## Test plan (QA)

| AC | Test file | Test name | Kind |
|---|---|---|---|
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_traceback_is_a_crash_naming_command_and_fixture | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_bad_json_and_schema_mismatch_are_crashes | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_missing_schema_file_is_a_crash | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_main_exits_1_on_failure | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_subset_and_expected_checks | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_fixtures_copied_not_changed | unit |
| QA-MASS-AC01 | evals/mass/tests/test_runner.py | test_QA_MASS_AC01_full_matrix_passes | integration |

Edge and failure cases covered beyond the ACs' main path:

- A run that hangs (timeout) is a failure, not a hang of the matrix.
- Unknown `--fixture` name exits 2.
- The secret marker check over stdout, stderr and files written by init.
