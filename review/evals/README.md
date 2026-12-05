# Evaluation corpus (EVAL-SUITE)

This folder holds the labelled corpus the evaluation suite runs on. The
runner is the package `specone_review.evalsuite` (`src/specone_review/evalsuite/`);
nothing in the action imports it. Run the commands from the `review/`
folder with `PYTHONPATH=src`; `--specone ../specone` is this repo's CLI.

```
python -m specone_review.evalsuite check evals/corpus --v1
python -m specone_review.evalsuite run --corpus evals/corpus --provider anthropic \
    --model <model> --specone ../specone [--pr-agent "<command>"] \
    --max-total-usd 50 --out <folder>
python -m specone_review.evalsuite publish <folder>/results.json \
    --out ../docs/research/eval-results.md
```

## The v1 corpus

30 synthetic pull requests on five small fictional Python projects
(temperature conversion, greetings, stock keeping, URL slugs, shopping cart).
No customer code. Per project there is one case of each defect kind
(`ac-test-deleted`, `ac-implemented-wrongly`, `unrequested-behavior`,
`approved-ac-changed`) and two clean cases, so the corpus has 5 cases per
defect kind and 10 clean ones: 4 `rename`, 4 `reformat` and 2 `feature`
(a new AC with its code and test). `check --v1` enforces that shape.

## Format

One folder per case, `corpus/<case-id>/`. The case ID matches
`[a-z0-9][a-z0-9-]{0,63}`.

- `case.json`:
  - `id`: the folder name.
  - `kind`: `ac-test-deleted`, `ac-implemented-wrongly`,
    `unrequested-behavior`, `approved-ac-changed` or `clean`.
  - `clean_kind`: `rename`, `reformat` or `feature` for a clean case;
    `null` otherwise.
  - `title`, `pr_number`.
  - `deleted`: paths deleted at head.
  - `pushes`: extra pushes for the stability check, by name (`unrelated`,
    `moved`), each a map of path to new text or `null`. Without them the
    suite pushes `docs/notes-<pr>.txt` as the unrelated change and three
    blank lines at the top of each changed code file as the move.
- `labels.json`:
  - `findings`: each `{"ac", "lens", "path", "start_line", "end_line",
    "note"}`. `ac` is `null` for `unrequested-change`. A clean case has
    none; a defect case has at least one.
  - `verdicts`: AC ID to `implemented`, `partly`, `not implemented` or
    `unclear`.
- `base/**`: the whole base tree. `head/**`: only the files that change at
  head. **Every file under `base/` and `head/` ends in `.fixture`**; the
  suite strips the suffix when it builds the git repository. Without it,
  this repository's own `specone`, ruff, mypy and unittest would read the
  corpus `spec.md` and `test_*.py` files as ours. No symlinks, no file over
  256 KiB.
- The approval of a spec is specone's state file
  `specs/features/<id>/state.json` in the base tree (per-AC hashes), as in a real
  repository.

## Labelling guide

- **Match rule (AC02).** A posted comment is correct when its AC, lens and
  file equal a label's and its lines overlap the label's range. Label the
  range a reviewer would point at: the whole changed block (for example a
  whole added function), not only the line the tool happens to use.
- **Where specone-review anchors.** A hunk finding spans its hunk's first
  to last non-blank added line. An AC-level finding (`ac-tested`, the
  `spec-drift` blocker) has no code location; it is matched at the AC's
  heading line in the head `spec.md`, so label those with the spec path
  and the heading line (base heading for a deleted test, head heading for a
  changed AC).
- **Lens per kind.** `ac-test-deleted`: `ac-tested` on the AC whose last
  test is gone. `ac-implemented-wrongly`: `ac-implemented` on the AC and
  the changed lines. `unrequested-behavior`: `unrequested-change`, `ac`
  null, on the added code. `approved-ac-changed`: `spec-drift` on the
  approved AC that changed.
- **Verdicts.** Label only the verdicts the pipeline is asked for: the ACs
  whose code or tests the pull request touches. An AC the model is not
  asked about shows no verdict and would count as wrong.
- **Never fit labels to the tool.** Draw labels from the seeded defect, not
  from what a run posted. The owner spot-checks 6 cases (one per defect
  kind plus one rename and one reformat) before the paid run.

## Offline run (no API key, no cost)

To check the whole pipeline end to end without a provider, run the suite
with the label oracle from the tests (`tests/support/eval_llm.OracleLlm`)
as the LLM. It answers every prompt from `labels.json`, so it should pass
the gate; a failure points at the pipeline, the corpus or specone, not at a
model. From the repository root, with specone on `PATH` or named below:

```
PYTHONPATH=src:. python - <<'PY'
import shutil, sys
from decimal import Decimal
from pathlib import Path
from specone_review import budget
from specone_review.evalsuite import baselines, corpus, report, suite, systems
from specone_review.specone_cli import SpeconeCli
from tests.support.eval_llm import OracleLlm

root, out, work = Path("evals/corpus"), Path("/tmp/fr-eval/out"), Path("/tmp/fr-eval/work")
shutil.rmtree(work, ignore_errors=True)
model = "model-x"
prices = {model: budget.Price(Decimal(1), Decimal(2), Decimal(0), Decimal(0))}
primary = systems.SpeconeReview(
    OracleLlm(root), specone=SpeconeCli(["specone"]), provider="anthropic", model=model,
    base_url=None, workdir=work / "fr", prices=prices,
    api_key="offline",  # any value: it only turns the LLM step on
)
results = suite.run(
    corpus.load(root), primary,
    baselines={"plain-prompt": baselines.PlainPrompt(OracleLlm(root), model=model, prices=prices)},
    workdir=work / "suite", out=out, corpus_root=root, date="2026-12-01",
    provider="anthropic", model=model, versions={"specone-review": "dev"},
    max_total_usd=Decimal(5))
(out / "report.md").write_text(report.render(results))
sys.exit(suite.exit_code(results))
PY
```

**No key means no LLM step.** Like the action (ACTION-IO-AC07),
`systems.SpeconeReview` makes no LLM call when its `api-key` is empty: pass
`api_key=` or set `SPECONE_REVIEW_API_KEY`. Each review without a key prints
`note: SPECONE_REVIEW_API_KEY is empty, so specone-review runs without its LLM
step ...`, and the LLM lenses then score 0 (recall 0.00 for
`ac-implemented-wrongly` and `unrequested-behavior`). The `run` command
refuses to start without the variable.

## Corpus generation

The v1 corpus is generated by `evals/make_corpus.py` and was reviewed by
hand. To rebuild it, remove `evals/corpus` by hand, then run
`PYTHONPATH=src python evals/make_corpus.py` from the `review/` folder and
review the diff. The output is fixed:
`test_EVAL_SUITE_AC01_generator_rebuilds_the_shipped_corpus_exactly` checks
that the script gives the committed corpus byte for byte, so a change to
the corpus is a change to the script.

Every `spec.md` has the sections specone requires
(`## Purpose`, `## Constraints and non-goals`), each spec folder is named
after its spec ID in lower case, and each spec folder's `state.json` holds
`"schema_version": 1` and specone's real approval `hash` and `ac_hashes`, so
the real specone reads the approval and reports `approval_stale` only for
the changed AC. `RealSpeconeContractTest` (run with `SPECONE_EXE` set) checks
the shipped corpus against the real specone.

## Paid run (owner step)

1. Fill `budget.PRICES` for the model from the provider's pricing page.
2. Install PR-Agent at a pinned release in its own virtual environment
   outside this repository (it is never imported). Check its local review
   mode and output against its docs for that release and re-record
   `tests/support/eval_pr_agent.py` if the format differs. If it cannot run
   without the GitHub API, leave `--pr-agent` out (the report then lists
   only specone-review and the plain prompt) and tell the owner.
3. `export SPECONE_REVIEW_API_KEY=...` and run the `run` command above with a
   spend cap. The suite stops before passing the cap and marks the results
   incomplete (exit 1).
4. `publish` the results to `../docs/research/eval-results.md` and commit the
   raw `results.json` and `posts.json` under `evals/results/<date>/`.
