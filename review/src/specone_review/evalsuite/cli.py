"""`python -m specone_review.evalsuite check|run|publish` (EVAL-SUITE-AC01, AC02, AC06, AC07).

- `check CORPUS [--v1]`: exit 0, or 2 with the problems.
- `run --corpus --provider --model [--base-url] --specone PATH [--pr-agent CMD]
  --max-total-usd N --out DIR`: the paid run (an owner step). The key comes
  from `SPECONE_REVIEW_API_KEY` and is never printed. Exit 0 when the gate
  passed, 1 when it failed or the run is incomplete, 2 on a usage error.
- `publish RESULTS [--out PATH]`: renders the report.

Every printed line that holds outside text goes through `errors.log_line`.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Final

from specone_review import __version__, budget
from specone_review.errors import log_line
from specone_review.evalsuite import baselines, corpus, report, suite, systems
from specone_review.inputs import BASE_URLS, PROVIDERS
from specone_review.llm import AnthropicClient, LlmClient, OpenAICompatibleClient, RetryingClient
from specone_review.specone_cli import SpeconeCli, subprocess_runner

DEFAULT_REPORT: Final = Path("docs/research/eval-results.md")
PR_AGENT_KEY_ENV: Final = {"anthropic": "ANTHROPIC__KEY", "openai": "OPENAI__KEY"}
"""PR-Agent's key setting per provider. Unverified: re-check at pinning time (design, Risks)."""
PR_AGENT_MODEL_ENV: Final = "CONFIG__MODEL"
USAGE: Final = 2


def _say(text: str, *, error: bool = False) -> None:
    print(log_line(text), file=sys.stderr if error else sys.stdout)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m specone_review.evalsuite")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check a corpus")
    check.add_argument("corpus", type=Path)
    check.add_argument("--v1", action="store_true", help="also require the v1 shape")
    paid = commands.add_parser("run", help="run the whole suite (paid)")
    paid.add_argument("--corpus", type=Path, required=True)
    paid.add_argument("--provider", choices=PROVIDERS, required=True)
    paid.add_argument("--model", required=True)
    paid.add_argument("--base-url")
    paid.add_argument("--specone", required=True, help="the specone executable")
    paid.add_argument("--pr-agent", help="the PR-Agent command line")
    paid.add_argument("--pr-agent-version", default="unknown")
    paid.add_argument("--max-total-usd")
    paid.add_argument("--out", type=Path, required=True)
    publish = commands.add_parser("publish", help="render the report")
    publish.add_argument("results", type=Path)
    publish.add_argument("--out", type=Path, default=DEFAULT_REPORT)
    return parser


def _check(args: argparse.Namespace) -> int:
    problems = corpus.check(args.corpus, v1=args.v1)
    for problem in problems:
        _say(problem, error=True)
    if problems:
        return USAGE
    _say(f"corpus ok: {len(corpus.load(args.corpus))} cases")
    return 0


def _cap(text: str | None) -> Decimal | None:
    """Returns a positive spend cap, or None when it is missing or not positive."""
    try:
        value = Decimal(text) if text is not None else None
    except InvalidOperation:
        return None
    return value if value is not None and value.is_finite() and value > 0 else None


def _client(provider: str, key: str, base_url: str, model: str) -> LlmClient:
    if provider == "anthropic":
        return RetryingClient(AnthropicClient(key, base_url, model))
    return RetryingClient(OpenAICompatibleClient(key, base_url, model))


def _specone_version(exe: str) -> str:
    done = subprocess_runner([exe, "--version"], cwd=Path.cwd(), timeout=60.0)
    words = done.stdout.split()
    return words[-1] if done.returncode == 0 and words else "unknown"


def _run(args: argparse.Namespace) -> int:
    cap = _cap(args.max_total_usd)
    if cap is None:
        _say("--max-total-usd must be a positive number of US dollars", error=True)
        return USAGE
    if args.base_url is not None and not args.base_url.startswith("https://"):
        # The API key must never travel over plain http (same rule as `llm-base-url`).
        _say("--base-url must be an https:// URL", error=True)
        return USAGE
    if args.model not in budget.PRICES:
        _say(f"model {args.model} has no price in budget.PRICES; add it first", error=True)
        return USAGE
    problems = corpus.check(args.corpus, v1=True)
    if problems:
        for problem in problems:
            _say(problem, error=True)
        return USAGE
    key = os.environ.get(systems.API_KEY_ENV, "")
    if not key:
        _say(f"set {systems.API_KEY_ENV} to the provider's API key", error=True)
        return USAGE
    base_url = args.base_url or BASE_URLS[args.provider]
    llm = _client(args.provider, key, base_url, args.model)
    cases = corpus.load(args.corpus)
    workdir = Path(tempfile.mkdtemp(prefix="specone-review-eval-"))
    try:
        primary = systems.SpeconeReview(
            llm,
            specone=SpeconeCli([args.specone]),
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            workdir=workdir / "specone-review",
            prices=budget.PRICES,
        )
        others: dict[str, systems.Reviewer] = {
            "plain-prompt": baselines.PlainPrompt(llm, model=args.model, prices=budget.PRICES)
        }
        versions = {
            "specone-review": __version__,
            "specone": _specone_version(args.specone),
            "python": platform.python_version(),
        }
        if args.pr_agent:
            env = {PR_AGENT_KEY_ENV[args.provider]: key, PR_AGENT_MODEL_ENV: args.model}
            others["pr-agent"] = baselines.PrAgent(
                shlex.split(args.pr_agent), baselines.subprocess_pr_agent, env=env
            )
            versions["pr-agent"] = args.pr_agent_version
        results = suite.run(
            cases,
            primary,
            baselines=others,
            workdir=workdir / "suite",
            out=args.out,
            corpus_root=args.corpus,
            date=datetime.now(UTC).date().isoformat(),
            provider=args.provider,
            model=args.model,
            versions=versions,
            max_total_usd=cap,
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    _say(f"results written to {args.out / 'results.json'}")
    return suite.exit_code(results)


def _publish(args: argparse.Namespace) -> int:
    try:
        results = json.loads(args.results.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as err:
        _say(f"cannot read the results file: {type(err).__name__}", error=True)
        return USAGE
    if not isinstance(results, dict):
        _say("the results file does not hold a JSON object", error=True)
        return USAGE
    text = report.render(results)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    _say(f"report written to {args.out}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Runs one command and returns its exit code (0, 1 or 2)."""
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else USAGE
    if args.command == "check":
        return _check(args)
    if args.command == "run":
        return _run(args)
    return _publish(args)
