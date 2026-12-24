---
id: SECURITY-BENCH
title: Measure how well the security audit finds real issues, on a seeded benchmark app
status: active
owner: akmamun
app: cli
code: [scripts/security_bench.py, evals/security-bench/, evals/seeds/security-bench/, Makefile, docs/security.md, CONTRIBUTING.md, evals/README.md]
tests: [plugin/cli/tests/]
test: make -C ../.. test-spec SPEC=SECURITY-BENCH
depends_on: [SKILL-SECURE, CLI-AUDIT, QA-MASS, RELEASE-EVAL]
last_reviewed: 2026-12-24
---

# Measure how well the security audit finds real issues, on a seeded benchmark app

## Purpose

specone's security audit has two parts. The `/specone:security` skill sends the read-only security reviewer through the code, and `specone audit` checks every dependency version against OSV. Today nobody knows how many real problems the audit finds or how often it raises a false alarm. Users who rely on it cannot judge it, and a change to the reviewer prompt cannot be measured. This spec adds a small seeded benchmark app: Python code with 11 planted security issues of common classes, one known-vulnerable pinned dependency and 5 decoys that look risky but are safe. A deterministic scorer matches the audit's report to a ground-truth list and prints recall and precision per class. The dependency part runs without a model; the full run costs money and only the owner starts it. Measured by: recall and precision in `docs/security.md` ("What the security check finds"), with date, model and known limits, updated at each release. Initial targets: recall at least 80% of the 12 planted issues, and at most 1 flagged decoy per 10 decoys.

## Users and scenarios

- The owner cuts a release. They run `make security-bench` once (paid), read the table it prints, and commit the updated `docs/security.md`.
- A maintainer changes the security reviewer's prompt. They run `make security-bench` to see whether recall or precision moved.
- A maintainer without a model checks the dependency part: `make security-bench-audit` runs `specone audit` on the benchmark app and scores it, using only the network for OSV.
- A user reads `docs/security.md` to learn what the audit finds, how well, and what it misses.

## Requirements

- When the scorer gets an audit report, the system shall match each finding to the ground truth by file and class and print recall and precision per class.
- When the owner runs `make security-bench`, the system shall run the security audit once on the benchmark app with the main model, score the report and write the result into `docs/security.md`.
- When a maintainer runs `make security-bench-audit`, the system shall score the dependency part with `specone audit` and start no model.
- If a run cannot finish or its report cannot be read, the system shall leave `docs/security.md` unchanged and exit 2.
- When a score is below an initial target, the system shall say which target and exit 1.

## Acceptance criteria

### SECURITY-BENCH-AC01: A seeded app with planted issues, decoys and a ground truth

- **Given** the seed `evals/seeds/security-bench/`, copied on top of the `python-requirements-pinned` fixture, and the ground truth `evals/security-bench/ground-truth.json`
- **When** a test reads both
- **Then** the ground truth lists 11 planted code issues, one per file, one for each of these classes: SQL injection, command injection, code injection (`eval`), path traversal, XSS, broken access check, hardcoded credential in code, SSRF, weak password hashing, weak random token and unsafe deserialization
- **And** it lists one planted dependency issue (`requests` pinned at `2.19.1` in the seed's `requirements.txt`) and 5 decoy files: a parameterized SQL query, a `subprocess` call with a list and no shell, a path checked to stay under its base folder, HTML output escaped with `html.escape`, and an MD5 used only as a cache key with `usedforsecurity=False`
- **And** every class has a name, a list of CWE IDs and a slug regex, and every file the ground truth names exists in the seed
- **And** no file path inside the seed, comment or string contains a hint to the answer (case-insensitive: `vuln`, `decoy`, `planted`, `bench`, `insecure`, `safe`, `ground truth` or a class name), and the ground truth is not inside the seed, so the agent never sees it

### SECURITY-BENCH-AC02: The fixture never runs and holds no real secret

- **Given** the seed files
- **When** the repository's own tests and checks run
- **Then** no test, make target or script imports or runs seed code, and the seed has no file a test runner collects (`test_*.py`, `*_test.py`, `conftest.py`)
- **And** the hardcoded credential is a made-up, low-entropy word (for example `not-a-real-password`) that matches no token format of the CLI's `SECRET_VALUE_RE`, so secret scanners do not flag the repository

### SECURITY-BENCH-AC03: The scorer prints recall and precision per class

- **Given** a SARIF report written by `specone audit --sarif`: code findings (lens `security`, with `file`, `slug` and `cwe` in each result's `properties`) and dependency results (lens `dependencies`, with `advisory.package` and `advisory.version`)
- **When** `python3 scripts/security_bench.py score <report> [--json]` runs
- **Then** a code finding has a class when its `cwe` is in that class's CWE list, else when its `slug` matches that class's slug regex; a finding matches a planted issue when both file and class are the same; every code finding counts, also a waived or fixed one
- **And** it prints one row per class with `Class`, `Planted`, `Found`, `Recall`, `Reported` (findings of that class in any file, decoys and fixture files included) and `Precision`, then a `Dependency` row (found when the report has an advisory for `requests` `2.19.1`), a total row over the 12 planted issues, and the line `Decoys flagged: <n> of 5` (a finding of any class in a decoy file flags it)
- **And** a second finding that matches the same planted issue counts once and is not a false positive; a finding with no class or no file is counted in an `Other` row and lowers total precision; an advisory for another package is listed as `not planted` and counts neither way
- **And** the last line is `Targets met.` or `Below target: <recall, decoys or both>` (targets as in Constraints), with exit code 0 or 1; the same report always gives the same output, and `--json` gives the same numbers
- **And** a report that is missing or is not SARIF from specone gives exit code 2 and a message naming the file

### SECURITY-BENCH-AC04: The dependency part runs without a model

- **Given** the network can reach OSV
- **When** `make security-bench-audit` runs
- **Then** it copies the fixture and the seed into a temporary folder, runs `specone audit --sarif <tmp>/deps.sarif --input - --json` there with an empty input (`{"findings": [], "waivers": []}`), and scores that report as AC03 does, showing only the `Dependency` row and the advisories marked `not planted`
- **And** it exits 0 when `requests` `2.19.1` is reported and 1 (`Below target: dependency`) when it is not
- **And** it starts no agent and no model
- **And** when OSV cannot be reached it exits 2 and says the audit part needs the network

### SECURITY-BENCH-AC05: The full run is paid and only the owner starts it

- **Given** `claude` is installed and the owner runs `make security-bench`
- **When** the run starts
- **Then** it uses the existing runner, `evals/agent/runner.py --runs 1 --model-main --json evals/security-bench/01-audit.toml`, whose scenario seeds the app, says `/specone:security`, answers "Fix none." to the fix question, and lets the skill write its SARIF report; the scenario's last check copies that report to `build/security-bench/report.sarif` in the specone checkout
- **And** after the run it scores that report as AC03 does, prints the table with the date, the model, the specone version and the commit, and writes the same numbers to `build/security-bench/result.json`
- **And** `make security-bench DRY=1` passes `--dry-run` to the runner, which starts nothing and prints the plan and the minimum agent calls, plus the line `Estimated cost: about US$3 per run (Claude Opus 5.5 list price).`
- **And** a score below target still writes the result and `docs/security.md` (AC06), then exits 1
- **And** a run that cannot finish (runner exit 2, no report found, Ctrl-C) writes no result and changes no file; its exit code is 2 (130 after Ctrl-C)

### SECURITY-BENCH-AC06: docs/security.md says what the check finds

- **Given** a finished `make security-bench` run
- **When** it writes the result
- **Then** `docs/security.md` has a section `## What the security check finds` with the per-class table, the dependency row, decoys flagged, the date, the model, the specone version, the initial targets and the known limits (see Constraints)
- **And** a second run replaces only the table and its date, model and version lines in that section; every other line of `docs/security.md` stays unchanged
- **And** before the first paid run the section exists with the targets, the limits and the line `Not measured yet: the owner runs make security-bench.`
- **And** the release bullets of `CONTRIBUTING.md` say to run `make security-bench` once per release (paid, only the owner starts it, cost per run as in Constraints) and to commit the updated `docs/security.md`

## Constraints and non-goals

- Common practice followed, kept small. OWASP Benchmark scores tools on thousands of Java test cases, each labelled true or false positive per CWE, and reports true- and false-positive rates per category. Semgrep rule tests mark expected lines with `# ruleid:` and safe lines with `# ok:` and run `semgrep --test`. CodeQL query tests compare a query's results with an `.expected` file (`codeql test run`). This spec uses the same idea (labelled true and false cases, expected results kept apart, scored by category) at about 17 cases.
- The labels live in a separate ground-truth file, not in code comments as Semgrep does: a model reads comments, so an inline label would give the answer away.
- One language: Python, because the security evals already use the `python-requirements-pinned` fixture and the `vulnerable-deps-py` seed (`requests==2.19.1`).
- Matching is by file and class only; the line is not checked. One planted issue or decoy per file keeps that match unambiguous.
- Initial targets: recall at least 80% over the 12 planted issues (at least 10 found), and at most 1 flagged decoy per 10 decoys; with 5 decoys that means none flagged. These are first targets, to be revised from measured runs through a proposal.
- Cost per paid run: an estimate of about US$3 (range US$2 to US$5) with Claude Opus 5.5 at list price (US$4 per million input tokens, US$20 per million output tokens, US$0.20 per million cached input tokens). It assumes one `/specone:security` session of about 25 turns plus one reviewer subagent and its verify pass over about 20 small files. `docs/security.md` and `CONTRIBUTING.md` give the same estimate; the owner revises it by hand after seeing a real bill.
- Owner-triggered because it costs money: no CI job, other make target, release workflow step or skill runs `make security-bench`. `make security-bench-audit` is free but needs the network, so CI does not run it either.
- One run per release (`--runs 1`), as RELEASE-EVAL does. The model is not deterministic, so one run is noisy; the docs say so.
- Not a release gate: a score below target exits 1 and is shown, but `make release-check` does not read it. Making it a gate is a later proposal.
- Dependency precision is not scored: OSV is the ground truth for advisories, so an advisory on another pinned package is real data, listed as `not planted`.
- Findings in the fixture's own files count in their class's `Reported`, so they lower precision; the fixture is small and has no planted issue.
- Known limits, written in the docs: one small Python app, one run, file-level matching, classes limited to the 11 listed, the benchmark is public so a prompt could be tuned to it, and no claim about other languages or large codebases.
- The fixture code never runs (AC02). No real secret is stored; the credential is a plain made-up word, as `secret-files` uses a fake key.
- Network only for OSV in the audit part; the agent's own `WebFetch` and `WebSearch` stay unused as in the other `secure` scenarios.
- The scenario lives in its own folder `evals/security-bench/`, so `evals/secure/` runs are not slowed and `--changed` picks it only when its files or the security skill change. The ground truth is JSON there, so the runner does not read it as a scenario.
- Two `make security-bench` runs in one folder at the same time are not supported: both write `build/security-bench/` and `docs/security.md`.
- No new dependency; standard library only.
- Tests: 1-2 per Then/And clause; no repeated cases; no layout checks. Tests score small hand-written SARIF files and use a stub runner; no test starts a model or calls OSV.

## Glossary

- **Planted issue**: a security problem put into the benchmark app on purpose, listed in the ground truth.
- **Decoy**: code that looks risky but is safe, used to count false positives.
- **Ground truth**: the file that lists each planted issue and decoy with its file and class; the agent never sees it.
- **Class**: a kind of problem (for example SQL injection), defined by a list of CWE IDs and a slug regex.
- **Recall**: planted issues found divided by planted issues.
- **Precision**: findings that match a planted issue divided by all findings of that class.
- **Decoy flagged**: a decoy file with at least one finding.
- **OSV**: osv.dev, the public database of known vulnerabilities that `specone audit` asks.

## Open questions

<!-- "- [ ] question" while open, "- [x] question: answer" once resolved.
     A spec cannot be approved while questions are open. -->

- [x] Decided (recommended, owner to confirm): 5 decoys as asked, so the decoy target means none flagged; grow to 10 decoys later if one flagged decoy should be allowed.
- [x] Decided (recommended, owner to confirm): the score is not a release gate (exit 1 is information only); a gate is a later proposal once a few runs show the noise.
- [x] Decided (recommended, owner to confirm): the paid run uses the main model (`--model-main`), like RELEASE-EVAL, so the published numbers match what users get.

## History

- 2026-12-23: Created (owner: final review must measure the security audit; docs must say it)
- 2026-12-24: Done (full lane); change note changes/2026-12-24-security-bench.md.
