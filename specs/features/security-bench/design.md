# Design: Measure how well the security audit finds real issues, on a seeded benchmark app (SECURITY-BENCH)

## Host plan

None.

## Approach

A seed `evals/seeds/security-bench/` (copied on top of the
`python-requirements-pinned` fixture, like every other seed) holds 16 small
stdlib Python files under `app/`, one planted issue or decoy per file, plus a
`requirements.txt` equal to the `vulnerable-deps-py` one (`requests==2.19.1`).
File names, comments and strings give no hint. The ground truth
`evals/security-bench/ground-truth.json` (outside the seed) lists the 11
classes (name, CWE IDs, slug regex, in match order), the 11 planted files with
their class, the planted dependency and the 5 decoy files. The credential is a
plain low-entropy word.

The scenario `evals/security-bench/01-audit.toml` uses the existing runner
and format (`skill = "secure"`, `init = true`, `seeds = ["security-bench"]`,
`network = true`, say `/specone:security`, answer "Fix none."). Its last check
is a `command` that runs `scripts/security_bench.py collect` in the temp
project: it copies the newest `.specone/reports/secure-*.sarif` to
`build/security-bench/report.sarif` in the specone checkout (found from the
script's own path). No runner change.

`scripts/security_bench.py` (standard library) has four subcommands:

- `score <report> [--json]`: reads the ground truth and a specone SARIF file
  (`runs[].tool.driver.name == "specone"`, each result has `properties`);
  anything else exits 2 naming the file. Code findings (lens other than
  `dependencies`) get a class by CWE, else by the first slug regex that
  matches; they match a planted issue by file and class. Per class: Planted,
  Found (distinct planted issues), Recall, Reported, Precision (matching
  findings / Reported, duplicates included as true). `Other` holds findings
  without class or file. `Dependency` is found when an advisory names
  `requests` `2.19.1`; other advisories are listed `not planted`. Total over
  12 planted issues (precision over code findings), `Decoys flagged: n of 5`,
  then `Targets met.` (exit 0) or `Below target: ...` (exit 1).
- `audit [--py]`: copies fixture and seed into a temp folder, runs
  `specone --root <tmp> audit --sarif <tmp>/deps.sarif --input - --json` with
  empty input, scores only the Dependency part (exit 0/1); an OSV error exits
  2 saying the audit part needs the network. No agent.
- `run [--py] [--model NAME] [--dry-run]`: runs the runner
  (`--runs 1 --model-main --json evals/security-bench/01-audit.toml`); with
  `--dry-run` passes it on and prints the fixed cost line. Then reads
  `build/security-bench/report.sarif` (must be newer than the run start),
  scores it, prints the table with date, model, version and commit, writes
  `build/security-bench/result.json` and replaces only the block between the
  `security-bench` markers in `docs/security.md`. Runner exit 2, no fresh
  report or a missing docs block: exit 2, nothing written; Ctrl-C: 130.
  Reuses `run`, `write_atomic`, `head_commit`, `current_version` and
  `EvalError` from `scripts/release_eval.py`.
- `collect`: the copy step above.

`make security-bench` (`DRY=1` adds `--dry-run`, `MODEL=` names a model) and
`make security-bench-audit` call it. Not in CI or `release-check`.

## Files to change

| File | Change | ACs |
|---|---|---|
| `evals/seeds/security-bench/` | New seed: 16 app files and `requirements.txt` | SECURITY-BENCH-AC01, SECURITY-BENCH-AC02 |
| `evals/security-bench/ground-truth.json` | New ground truth | SECURITY-BENCH-AC01 |
| `evals/security-bench/01-audit.toml` | New paid scenario | SECURITY-BENCH-AC05 |
| `scripts/security_bench.py` | New: score, audit, run, collect | SECURITY-BENCH-AC03, SECURITY-BENCH-AC04, SECURITY-BENCH-AC05, SECURITY-BENCH-AC06 |
| `Makefile` | `security-bench`, `security-bench-audit` targets | SECURITY-BENCH-AC04, SECURITY-BENCH-AC05 |
| `docs/security.md` | Section "What the security check finds" | SECURITY-BENCH-AC06 |
| `CONTRIBUTING.md` | Release bullet for `make security-bench` | SECURITY-BENCH-AC06 |
| `evals/README.md` | Seed row and folder row | SECURITY-BENCH-AC01 |
| `plugin/cli/tests/test_security_bench.py` | New tests | all |

## Stack check

| Library or API | Version in use | How it was verified |
|---|---|---|
| Python standard library (`argparse`, `json`, `re`, `shutil`, `subprocess`, `tempfile`) | 3.11+ | already used by `scripts/release_eval.py` |
| `specone audit --sarif --input -` | this checkout | `plugin/cli/src/specone/audit.py:2748` |

## New dependencies

None.

## Tasks

- [x] 1.1 Write failing tests for SECURITY-BENCH-AC01 to SECURITY-BENCH-AC06 (covers: SECURITY-BENCH-AC01, SECURITY-BENCH-AC02, SECURITY-BENCH-AC03, SECURITY-BENCH-AC04, SECURITY-BENCH-AC05, SECURITY-BENCH-AC06)
- [x] 1.2 Seed, ground truth and scenario (covers: SECURITY-BENCH-AC01, SECURITY-BENCH-AC02, SECURITY-BENCH-AC05; reuse: seed `vulnerable-deps-py` (evals/seeds/vulnerable-deps-py/requirements.txt:8))
- [x] 1.3 `scripts/security_bench.py`, make targets and docs (covers: SECURITY-BENCH-AC03, SECURITY-BENCH-AC04, SECURITY-BENCH-AC05, SECURITY-BENCH-AC06; reuse: `run_eval` (scripts/release_eval.py:277), `dry_run_plan` (evals/agent/runner.py:1505))
