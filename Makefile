# Development commands. Python 3.11+ is the only requirement for `make test`.
PY ?= python3
VENV := .venv
CLI := plugin/cli
# The spec-aware PR review Action (D0038): its own package, tests and floors.
REVIEW := review
# Where the dev tools live. CI installs them on PATH and runs `make ... BIN=`.
BIN ?= $(CURDIR)/$(VENV)/bin/

.PHONY: setup test lint format typecheck coverage check validate-specs dist skills skill-releases release plugin-check mass bench tool-check

setup:            ## Create .venv with the approved dev tools
	$(PY) -m venv $(VENV)
	$(VENV)/bin/pip install --quiet --require-hashes -r requirements-dev.txt

# Both suites run through scripts/strict_tests.py: a leaked resource fails its test (TEST-HYGIENE-AC04).
test:             ## Run the CLI and review unit tests (stdlib unittest)
	cd $(CLI) && PYTHONPATH=src $(PY) -X dev -W error::ResourceWarning ../../scripts/strict_tests.py discover -s tests -t . -q
	cd $(REVIEW) && PYTHONPATH=src $(PY) -X dev -W error::ResourceWarning ../scripts/strict_tests.py discover -s tests -t . -q

# scripts/ (dev tooling, not shipped) uses the CLI's ruff settings.
RUFF_SCRIPTS := --config $(CLI)/pyproject.toml scripts

lint:             ## Lint and check formatting
	$(BIN)ruff check $(CLI) $(REVIEW)
	$(BIN)ruff format --check $(CLI) $(REVIEW)
	$(BIN)ruff check $(RUFF_SCRIPTS)
	$(BIN)ruff format --check $(RUFF_SCRIPTS)

format:           ## Apply formatting
	$(BIN)ruff format $(CLI) $(REVIEW)
	$(BIN)ruff check --fix $(CLI) $(REVIEW)
	$(BIN)ruff format $(RUFF_SCRIPTS)
	$(BIN)ruff check --fix $(RUFF_SCRIPTS)

typecheck:        ## Strict type check
	cd $(CLI) && $(BIN)mypy
	cd $(REVIEW) && $(BIN)mypy

# GUARD-COVERAGE: the CLI run also measures child `specone` processes (patch =
# ["subprocess"]); they find the config and data file through absolute paths,
# `combine` merges (and deletes) their .coverage.* files, and guard.py has its own floor.
CLI_COV := COVERAGE_RCFILE=$(CURDIR)/$(CLI)/pyproject.toml COVERAGE_FILE=$(CURDIR)/$(CLI)/.coverage

coverage:         ## Tests with branch coverage; a 90% floor in each pyproject.toml (D0025)
	cd $(CLI) && $(CLI_COV) $(BIN)coverage erase
	cd $(CLI) && PYTHONPATH=src $(CLI_COV) $(BIN)python -X dev -W error::ResourceWarning -m coverage run ../../scripts/strict_tests.py discover -s tests -t . -q
	cd $(CLI) && $(CLI_COV) $(BIN)coverage combine -q
	cd $(CLI) && $(CLI_COV) $(BIN)coverage report
	cd $(CLI) && $(CLI_COV) $(BIN)coverage report --include=*/guard.py --fail-under=90
	cd $(REVIEW) && PYTHONPATH=src $(BIN)python -X dev -W error::ResourceWarning -m coverage run ../scripts/strict_tests.py discover -s tests -t . -q
	cd $(REVIEW) && $(BIN)coverage report

check: lint typecheck coverage validate-specs   ## Everything CI runs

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
