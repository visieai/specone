"""Errors that end a run, with their exit codes (review/ARCHITECTURE.md)."""

from __future__ import annotations

from typing import Literal

StopReason = Literal["budget", "input_tokens", "llm_error", "github_rate_limit", "size_cap"]

LINE_BREAKS = frozenset("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
"""Every character `str.splitlines()` splits on."""


def log_line(text: str) -> str:
    """Returns `text` as one log line: each line break becomes its `repr` escape.

    Values from a pull request, an artifact or the model reach the job log;
    a line break in one could start a line with a workflow command such as
    `::warning` or `::stop-commands::` (FORK-SECURITY-AC06).

    Args:
        text: The text to print.

    Returns:
        The text on a single line.
    """
    return "".join(repr(char)[1:-1] if char in LINE_BREAKS else char for char in text)


class ReviewError(Exception):
    """A run that cannot go on: refused event, bad tool output (exit 1)."""

    exit_code = 1


class InputError(ReviewError):
    """An invalid action input; the message names it and its allowed values (exit 2).

    ACTION-IO-AC03.
    """

    exit_code = 2


class Stopped(Exception):  # noqa: N818 - name set by the COST-NOISE contract
    """A limit refused the next LLM call before it was made (COST-NOISE-AC04).

    Attributes:
        reason: Which limit: "budget" (`budget-usd`) or "input_tokens"
            (`max-input-tokens`).
    """

    def __init__(self, reason: StopReason) -> None:
        """Creates the error.

        Args:
            reason: Which limit stopped the call.
        """
        super().__init__(f"LLM call not made: {reason} limit")
        self.reason: StopReason = reason
