"""The evaluation suite: review quality and stability on a labelled corpus (EVAL-SUITE).

It runs the real pipeline (`run.run`) on recorded pull requests (local git
repositories built from `evals/corpus`) against `FakeGitHub`, scores what
each system posts against the labels, and writes `results.json`,
`posts.json` and the published report. Nothing in the action imports it.
Run it with `python -m specone_review.evalsuite check|run|publish`.
"""
