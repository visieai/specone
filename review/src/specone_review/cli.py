"""The `specone-review` command: build the clients, run, map errors to exit codes.

Exit codes: 0 pass, 1 gate failed or `ReviewError`, 2 invalid input
(ACTION-IO-AC03). `pull_request_target` is refused first, before anything
else is read (FORK-SECURITY-AC04). Inputs and the event are checked before
any client is built, so an invalid input stops before any LLM call or GitHub
write. Every printed line starts with `specone-review: ` and holds no line
break (`errors.log_line`, FORK-SECURITY-AC06).
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from specone_review import __version__, run
from specone_review.errors import ReviewError, log_line
from specone_review.event import load_event, refuse_unsafe_event
from specone_review.gitcmd import Git
from specone_review.github import GitHubError, HttpGitHub
from specone_review.inputs import Inputs, config_specs_dir, parse_inputs
from specone_review.llm import AnthropicClient, LlmClient, OpenAICompatibleClient, RetryingClient
from specone_review.specone_cli import SpeconeCli


def main(argv: Sequence[str] | None = None) -> int:
    """Runs one review with inputs from `SPECONE_REVIEW_*` variables.

    Args:
        argv: Command-line arguments (only `--version`); None means `sys.argv`.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(
        prog="specone-review", description="Review a pull request against specone specs."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)
    try:
        # First: nothing else of the environment, no input, secret or pull
        # request file is read before `pull_request_target` is refused
        # (FORK-SECURITY-AC04).
        refuse_unsafe_event(os.environ.get("GITHUB_EVENT_NAME"))
        env = dict(os.environ)
        repo = Path(env.get("GITHUB_WORKSPACE") or Path.cwd())
        inputs = parse_inputs(env, config_specs_dir(repo))
        event = load_event(env)
        api_url = env.get("GITHUB_API_URL") or "https://api.github.com"
        github = HttpGitHub(inputs.github_token, event.repo, api_url)
        with tempfile.TemporaryDirectory(prefix="specone-review-") as tmp:
            return run.run(
                inputs,
                event,
                env,
                git=Git(repo),
                specone=SpeconeCli(["specone"]),
                github=github,
                llm=build_llm(inputs),
                workdir=Path(tmp),
            )
    except ReviewError as err:
        # Messages can hold pull request text; one line each (FORK-SECURITY-AC06).
        print(f"specone-review: error: {log_line(str(err))}", file=sys.stderr)
        return err.exit_code
    except GitHubError as err:
        print(f"specone-review: error: {log_line(str(err))}", file=sys.stderr)
        return 1


def build_llm(inputs: Inputs) -> LlmClient | None:
    """Returns the provider client wrapped in `RetryingClient`, or None without an LLM step.

    The LLM step runs only in `mode: both` and `mode: publish` with an
    `api-key` and a model (ACTION-IO-AC02, AC07; PARTIAL-RUNS-AC01;
    FORK-PUBLISH-AC02). `mode: analyze` never gets a client.
    """
    if inputs.mode not in run.LLM_MODES or not inputs.api_key or not inputs.llm_model:
        return None
    provider = AnthropicClient if inputs.llm_provider == "anthropic" else OpenAICompatibleClient
    return RetryingClient(provider(inputs.api_key, inputs.llm_base_url, inputs.llm_model))


if __name__ == "__main__":  # INPUT-ROBUST-AC09: `python3 -m specone_review.cli`
    sys.exit(main())
