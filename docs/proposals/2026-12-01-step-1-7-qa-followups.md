# Step 1.7 QA-MASS follow-ups

Status: decided 2026-12-01 at the Phase 1 exit checkpoint. The owner
accepted every recommendation ("accept recommendations and continue with
workflow"); each item ends with a bold **Outcome** line. Spec text changes
carry a History line "Changed by owner-accepted recommendation"; the code
items are built in Step 1.7b. Found while building
QA-MASS AC02 to AC06 and the per-tool check (2026-12-01).

1. **Speed (D0023, QA-MASS-AC05).** On the generated 200-spec project
   (7 ACs each, 2,000 test files) the medians on this Mac (Python 3.15) are
   `validate` 475 ms, `status` 483 ms, `context` 481 ms (all over 300 ms;
   `next` 113 ms). The AC makes this a warning, not a failure.
   Recommendation: a Phase 2 task to profile the shared spec load and the
   test-file scan (likely read once per run and cache the parsed specs per
   command), target under 300 ms on `ubuntu-latest`.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint), brought forward from Phase 2 into Step 1.7b: profile, then load specs and scan test files once per run. Baseline about 480 ms (`validate`, `status`, `context`), target under 300 ms. Text: QA-MASS Constraints note; code to build.**
2. **Network corpus run (QA-MASS-AC02).** Not run: it needs the owner's
   approval each time. Command: `python3 evals/corpus/runner.py --yes`
   (65 repos, about the summed `size_mb` of full history; depth-1 clones
   are smaller). Recommendation: run once before the Phase 1 exit.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint): the lead runs it once after this workflow (`python3 evals/corpus/runner.py --yes`, free).**
3. **Live agent evals (QA-MASS-AC04).** Not run (paid). `--dry-run` over the
   17 skill folders: 133 agent scenarios, 665 runs, at least 710 `claude -p`
   calls. Recommendation: start with one folder per skill at `--runs 1` to
   find broken scenarios cheaply (133 runs), then the full 5-run pass.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint): the lead runs `--runs 1` per scenario first (133 runs), then the full repeated set, after this workflow (paid; not in this workflow).**
4. **A/B benchmark (QA-MASS-AC06).** Not run (paid). Plan: 10 tasks x 2
   sides x 5 runs = 100 agent runs, at least 150 calls. Recommendation:
   one task per app at `--runs 1` first (4 runs) to check the setup.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint): the lead runs it after the agent evals (100 runs), with the 4-run setup check first (paid; not in this workflow).**
5. **External spec corpus (QA-MASS-AC03).** The SpecMine corpus named in
   the AC needs a download; the fuzz uses this repo's 32 specs, 30 files
   from `evals/seeds/` (Spec Kit, Superpowers and specone shapes) and any
   `--corpus` folder. Recommendation: add a pinned download step behind the
   same approval as the corpus clones, or accept the local seeds.
   **Outcome: Accepted 2026-12-01 (Phase 1 exit checkpoint); lead's pick of the two options: add the pinned download step behind the same approval (QA-MASS Constraints). If no stable pinned source exists, the local seeds stand (AC03 says "for example"). Code to build.**
