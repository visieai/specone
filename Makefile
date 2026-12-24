# Development commands. Python 3.11+ is the only requirement for `make test`.
PY ?= python3
VENV := .venv
CLI := plugin/cli
# The spec-aware PR review Action (D0038): its own package, tests and floors.
REVIEW := review
# Where the dev tools live. CI installs them on PATH and runs `make ... BIN=`.
BIN ?= $(CURDIR)/$(VENV)/bin/

.PHONY: help setup test test-spec lint format typecheck coverage check validate-specs dist skills skill-releases release plugin-check mass bench tool-check release-check release-eval tool-live security-bench security-bench-audit

help:             ## List the make targets with one line each
	@grep -E '^[a-z][a-z-]*:.*## ' $(firstword $(MAKEFILE_LIST)) | sed 's/:[^#]*## /\t/' | expand -t 22

setup:            ## Create .venv with the approved dev tools
	$(PY) -m venv $(VENV)
	$(VENV)/bin/pip install --quiet --require-hashes -r requirements-dev.txt

# Both suites run through scripts/par_tests.py (TEST-FAST): one worker process per test
# file, each through scripts/strict_tests.py, so a leaked resource fails its test (TEST-HYGIENE-AC04).
test:             ## Run the CLI and review unit tests in parallel (stdlib unittest)
	$(PY) scripts/par_tests.py $(CLI) $(REVIEW)

test-spec:        ## Run only the test files that name one spec's ACs: make test-spec SPEC=<ID>
	@test -n "$(SPEC)" || { echo "usage: make test-spec SPEC=<ID>" >&2; exit 2; }
	$(PY) scripts/test_spec.py "$(SPEC)"

# scripts/ (dev tooling, not shipped) uses the CLI's ruff settings.
RUFF_SCRIPTS := --config $(CLI)/pyproject.toml scripts
# evals/ (eval tools, not shipped): CLI settings, errors only (E,F); seeds and fixtures are test data.
RUFF_EVALS := --config $(CLI)/pyproject.toml --extend-exclude evals/seeds,evals/mass/fixtures evals

lint:             ## Lint and check formatting
	$(BIN)ruff check $(CLI) $(REVIEW)
	$(BIN)ruff format --check $(CLI) $(REVIEW)
	$(BIN)ruff check $(RUFF_SCRIPTS)
	$(BIN)ruff format --check $(RUFF_SCRIPTS)
	$(BIN)ruff check --select E,F $(RUFF_EVALS)
	$(BIN)ruff format --check $(RUFF_EVALS)

format:           ## Apply formatting
	$(BIN)ruff format $(CLI) $(REVIEW)
	$(BIN)ruff check --fix $(CLI) $(REVIEW)
	$(BIN)ruff format $(RUFF_SCRIPTS)
	$(BIN)ruff check --fix $(RUFF_SCRIPTS)
	$(BIN)ruff format $(RUFF_EVALS)
	$(BIN)ruff check --fix --select E,F $(RUFF_EVALS)

typecheck:        ## Strict type check
	cd $(CLI) && $(BIN)mypy
	cd $(REVIEW) && $(BIN)mypy

# PARALLEL-CHECK: one shell command. Each run keeps its coverage data in its own
# `mktemp -d` folder, which the trap deletes on every exit (INT and TERM included),
# so two runs in one folder do not touch each other. The `&&` chain stops at the
# first failing step, whose status is the target's. GUARD-COVERAGE: the CLI run also
# measures child `specone` processes (patch = ["subprocess"]); they find the config
# and data file through absolute paths, `combine` merges (and deletes) their
# .coverage.* files, and guard.py has its own floor.
CLI_COV = COVERAGE_RCFILE=$(abspath $(CLI))/pyproject.toml COVERAGE_FILE="$$dir/cli/.coverage"
REVIEW_COV = COVERAGE_FILE="$$dir/review/.coverage"

coverage:         ## Tests with branch coverage; a 90% floor in each pyproject.toml (D0025)
	@dir=$$(mktemp -d "$${TMPDIR:-/tmp}/specone-coverage.XXXXXX") || exit 1; \
	trap 'rm -rf "$$dir"' EXIT; trap 'rm -rf "$$dir"; exit 130' INT; trap 'rm -rf "$$dir"; exit 143' TERM; \
	mkdir "$$dir/cli" "$$dir/review" && \
	cd $(abspath $(CLI)) && \
	$(CLI_COV) $(BIN)coverage erase && \
	$(CLI_COV) $(BIN)python $(CURDIR)/scripts/par_tests.py --coverage . && \
	$(CLI_COV) $(BIN)coverage combine -q && \
	$(CLI_COV) $(BIN)coverage report && \
	$(CLI_COV) $(BIN)coverage report --include=*/guard.py --fail-under=90 && \
	cd $(abspath $(REVIEW)) && \
	$(REVIEW_COV) $(BIN)coverage erase && \
	$(REVIEW_COV) $(BIN)python $(CURDIR)/scripts/par_tests.py --coverage . && \
	$(REVIEW_COV) $(BIN)coverage combine -q && \
	$(REVIEW_COV) $(BIN)coverage report

# TEST-FAST-AC02: lint, type checks, the tests and the spec check run at the same time
# (portable sh jobs); each log is printed when its job ends and the target fails if any job failed.
check:            ## Everything CI runs (lint, typecheck, coverage and validate-specs at the same time)
	@dir=$$(mktemp -d); status=0; \
	$(MAKE) --no-print-directory lint > $$dir/lint.log 2>&1 & lint=$$!; \
	$(MAKE) --no-print-directory typecheck > $$dir/typecheck.log 2>&1 & types=$$!; \
	$(MAKE) --no-print-directory coverage > $$dir/coverage.log 2>&1 & cov=$$!; \
	$(MAKE) --no-print-directory validate-specs > $$dir/validate-specs.log 2>&1 & specs=$$!; \
	wait $$lint || status=1; wait $$types || status=1; wait $$cov || status=1; wait $$specs || status=1; \
	for name in lint typecheck coverage validate-specs; do echo "== $$name =="; cat $$dir/$$name.log; done; \
	rm -f $$dir/*.log; rmdir $$dir; exit $$status

validate-specs:   ## This repo's own specs, as docs/install.md tells users to check theirs in CI
	PYTHONDONTWRITEBYTECODE=1 $(CLI)/bin/specone validate --require-tests --from-state implementing

dist:             ## Build build/dist/ and the slim dist branch from HEAD (D0029; never pushes)
	PYTHONPATH=$(CLI)/src $(PY) scripts/dist.py releases --check --repo .
	PYTHONPATH=$(CLI)/src $(PY) scripts/dist.py build --repo .

skills:           ## Regenerate the portable specone-* skills from plugin/skills (INSTALL-ANY-TOOL)
	PYTHONPATH=$(CLI)/src $(PY) scripts/dist.py skills --repo .

skill-releases:   ## Write the skill release hashes from the earlier v* tags (SKILL-UPGRADE)
	PYTHONPATH=$(CLI)/src $(PY) scripts/dist.py releases --repo .

release:          ## Prepare a release: make release VERSION=X.Y.Z (no commit, tag or push)
	$(PY) scripts/release.py "$(VERSION)"

plugin-check:     ## Claude Code's own plugin validation (needs `claude`; not in CI)
	claude plugin validate ./plugin --strict
	claude plugin validate . --strict

# QA-MASS (D0022): no network, no model. CI job `mass` runs these.
mass:             ## Fixture matrix, spec fuzz and the eval tools' own tests
	PYTHONDONTWRITEBYTECODE=1 $(PY) evals/mass/runner.py
	PYTHONDONTWRITEBYTECODE=1 $(PY) evals/mass/fuzz.py
	for d in evals/mass/tests evals/agent/tests evals/corpus/tests evals/ab/tests; do \
		PYTHONDONTWRITEBYTECODE=1 $(PY) -m unittest discover -s $$d -t . -q || exit 1; done

bench:            ## Speed benchmark (QA-MASS-AC05); slow medians warn, never fail
	PYTHONDONTWRITEBYTECODE=1 $(PY) evals/mass/bench.py

tool-check:       ## init + hand-written spec + validate for each AI tool (no model)
	PYTHONDONTWRITEBYTECODE=1 $(PY) scripts/tool_check.py

# RELEASE-CHECK: before the release push, run every CI check that can run locally,
# one after another; scripts/release_check.py prints failed logs and a summary.
release-check:    ## check, mass, tool-check, the two stale checks, the changelog and the eval table: make release-check
	$(PY) scripts/release_check.py --bin "$(BIN)" --py "$(PY)"

# RELEASE-EVAL: owner only, after the release commit (a live run costs money; no CI
# job, other target or skill runs it). Builds the dist from HEAD and writes the
# eval table into the version's CHANGELOG.md section.
release-eval:     ## Six eval scenarios once on the built dist; table into CHANGELOG.md (owner)
	$(PY) scripts/release_eval.py --py "$(PY)"

# TOOL-LIVE: owner only, once per release (a live run costs money; no CI job, other
# target, release check or skill runs it). Result rows go into docs/install.md.
tool-live:        ## Live scenario in Gemini CLI, OpenCode, Codex, Antigravity and Copilot CLI; table into docs/install.md (owner)
	PYTHONDONTWRITEBYTECODE=1 $(PY) scripts/tool_live.py

# SECURITY-BENCH: owner only (a live run costs money; no CI job, other target or skill
# runs it) and uses the main model. DRY=1 prints the plan and the cost; MODEL=<name>
# names that main model in the result (a label only).
security-bench:   ## Security audit once on the seeded app; recall and precision into docs/security.md (owner)
	$(PY) scripts/security_bench.py run --py "$(PY)" $(if $(MODEL),--model "$(MODEL)") $(if $(DRY),--dry-run)

# The free part: specone audit on the seeded app, no model; needs the network for OSV.
security-bench-audit: ## Dependency part of the security benchmark (no model, needs OSV)
	$(PY) scripts/security_bench.py audit --py "$(PY)"
