"""Builders for model reply JSON (REVIEW-CHECKS design, Replies).

The REVIEW-CHECKS prompts ask the model for one JSON object. Tests script a
stubbed model with these builders instead of writing JSON by hand, so the
reply shape lives in one place.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence


def hunk_label(hunk: str, label: str, reason: str = "the model's reason") -> dict[str, str]:
    """Returns one item of an AC reply's `hunks` list.

    Args:
        hunk: The hunk ID, such as "H1".
        label: "implements", "unrequested", "no-behavior-change" or "contradicts".
        reason: Why the model chose the label.

    Returns:
        The item.
    """
    return {"hunk": hunk, "label": label, "reason": reason}


def ac_reply(
    verdict: str,
    *,
    evidence_hunk: str | None = None,
    reason: str = "the model's reason",
    hunks: Sequence[Mapping[str, str]] = (),
) -> str:
    """Returns the JSON text of a reply to one AC prompt.

    Args:
        verdict: "implemented", "partly", "not implemented" or "unclear".
        evidence_hunk: The hunk ID that shows the verdict, or None.
        reason: Why the model gave the verdict.
        hunks: The per-hunk labels (`hunk_label`).

    Returns:
        The reply text.
    """
    return json.dumps(
        {
            "verdict": verdict,
            "evidence_hunk": evidence_hunk,
            "reason": reason,
            "hunks": [dict(h) for h in hunks],
        }
    )


def bug(hunk: str, line: int, summary: str, failing_input: str) -> dict[str, str | int]:
    """Returns one item of a correctness reply's `bugs` list.

    Args:
        hunk: The hunk ID.
        line: The head-side line number of the bug.
        summary: What goes wrong.
        failing_input: An input that makes the code fail.

    Returns:
        The item.
    """
    return {"hunk": hunk, "line": line, "summary": summary, "failing_input": failing_input}


def bugs_reply(bugs: Sequence[Mapping[str, str | int]] = ()) -> str:
    """Returns the JSON text of a reply to a correctness prompt."""
    return json.dumps({"bugs": [dict(b) for b in bugs]})


def fenced(text: str) -> str:
    """Returns a reply wrapped in one json code fence, as models sometimes send it."""
    return f"```json\n{text}\n```"
