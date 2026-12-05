"""A recorded PR-Agent review and a fake runner for the PR-Agent baseline (EVAL-SUITE-AC05).

The sample follows the YAML shape of PR-Agent's `review` tool
(`review.key_issues_to_review`: `relevant_file`, `issue_header`,
`issue_content`, `start_line`, `end_line`). **Unverified** against the
release the owner will pin (EVAL-SUITE design, Risks): re-check it against
PR-Agent's docs at pinning time and re-record it then.

`FakePrAgentRunner` stands in for the owner-installed PR-Agent CLI. It is
called as `runner(argv, cwd=..., timeout=..., env=...)` and records, for each
call, the argv, the head checkout's files it could see, the timeout and
the environment it was given (the test contract for `baselines.PrAgent`).
"""

from __future__ import annotations

import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from specone_review.specone_cli import Completed

# The unrequested-behavior seed adds `def mul` at head lines 12-13 of
# src/calc.py; the first issue points there, the second at an unchanged line.
SAMPLE_REVIEW = """\
review:
  estimated_effort_to_review_[1-5]: |
    1
  relevant_tests: |
    No
  key_issues_to_review:
    - relevant_file: |
        src/calc.py
      issue_header: |
        New function
      issue_content: |
        `mul` is added but nothing asks for it. <script>alert(1)</script>
        ::warning title=pr-agent::injected
      start_line: 12
      end_line: 13
    - relevant_file: |
        src/calc.py
      issue_header: |
        Naming
      issue_content: |
        `add` could have a docstring.
      start_line: 4
      end_line: 4
  security_concerns: |
    No
"""
SAMPLE_ISSUES = (("src/calc.py", 12, 13), ("src/calc.py", 4, 4))
"""(path, start line, end line) of each issue in `SAMPLE_REVIEW`."""
VERSION = "0.29.0"


@dataclass(frozen=True)
class Call:
    """One call of the fake PR-Agent.

    Attributes:
        argv: The command line.
        cwd: The working folder.
        files: Relative path to text of every file under `cwd` during the call.
        timeout: The timeout in seconds.
        env: The environment given to the process.
    """

    argv: tuple[str, ...]
    cwd: Path
    files: Mapping[str, str]
    timeout: float
    env: Mapping[str, str]


class FakePrAgentRunner:
    """Answers like PR-Agent's local review; can fail, time out or exit non-zero.

    Attributes:
        calls: Every call, in order.
    """

    def __init__(
        self,
        stdout: str = SAMPLE_REVIEW,
        *,
        returncode: int = 0,
        timeout: bool = False,
    ) -> None:
        """Creates the runner.

        Args:
            stdout: What PR-Agent prints.
            returncode: Its exit code.
            timeout: Raise `subprocess.TimeoutExpired` instead of answering.
        """
        self.stdout = stdout
        self.returncode = returncode
        self.timeout = timeout
        self.calls: list[Call] = []

    def __call__(
        self,
        argv: Sequence[str],
        *,
        cwd: Path,
        timeout: float,
        env: Mapping[str, str] | None = None,
    ) -> Completed:
        """Records the call and returns the recorded review."""
        files = {
            path.relative_to(cwd).as_posix(): path.read_text(encoding="utf-8", errors="replace")
            for path in sorted(Path(cwd).rglob("*"))
            if path.is_file() and ".git" not in path.relative_to(cwd).parts
        }
        self.calls.append(Call(tuple(argv), Path(cwd), files, timeout, dict(env or {})))
        if self.timeout:
            raise subprocess.TimeoutExpired(list(argv), timeout)
        return Completed(returncode=self.returncode, stdout=self.stdout, stderr="")
