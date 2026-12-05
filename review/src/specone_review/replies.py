"""Schema check of the model's JSON replies (REVIEW-CHECKS-AC02 to AC06).

The check is by hand, with the standard library only. An unreadable reply
gives verdict `unclear` (or no bugs); an item with an unknown hunk ID, an
unknown label or an empty text field is dropped. Every drop is counted, so
the run log can show it (REVIEW-CHECKS-AC06).
"""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Literal, cast

Verdict = Literal["implemented", "partly", "not implemented", "unclear"]
Label = Literal["implements", "unrequested", "no-behavior-change", "contradicts"]

VERDICTS: tuple[Verdict, ...] = ("implemented", "partly", "not implemented", "unclear")
LABELS: tuple[Label, ...] = ("implements", "unrequested", "no-behavior-change", "contradicts")


@dataclass(frozen=True)
class HunkLabel:
    """What the model says one hunk does for the AC under review.

    Attributes:
        hunk: The hunk ID, such as "H1".
        label: The label.
        reason: Why the model chose the label; never blank.
    """

    hunk: str
    label: Label
    reason: str


@dataclass(frozen=True)
class AcReply:
    """The model's reply to one AC prompt.

    Attributes:
        verdict: Whether the change implements the AC.
        evidence_hunk: The hunk ID that shows the verdict; None when the
            model named none or named an unknown hunk.
        reason: Why the model gave the verdict ("" when it gave none).
        hunks: The valid per-hunk labels, in reply order.
    """

    verdict: Verdict
    evidence_hunk: str | None
    reason: str
    hunks: tuple[HunkLabel, ...]


@dataclass(frozen=True)
class Bug:
    """A likely bug the correctness prompt returned.

    Attributes:
        hunk: The hunk ID.
        line: The head-side line number.
        summary: What goes wrong.
        failing_input: An input that makes the code fail; never blank.
    """

    hunk: str
    line: int
    summary: str
    failing_input: str


UNREADABLE = AcReply("unclear", None, "", ())
"""The reply that stands for an unreadable one."""


def loads(text: str) -> Any:
    """Parses reply JSON, after removing one surrounding code fence if there is one.

    Args:
        text: The reply text.

    Returns:
        The parsed JSON value.

    Raises:
        ValueError: The text is not JSON.
    """
    body = text.strip()
    if body.startswith("```") and body.endswith("```") and "\n" in body:
        body = body[body.index("\n") + 1 : -3]
    return json.loads(body)


def _text(value: Any) -> str:
    """Returns a string value stripped, or "" for anything else."""
    return value.strip() if isinstance(value, str) else ""


def _object(text: str) -> dict[str, Any] | None:
    """Returns the reply as a JSON object, or None when it is not one."""
    try:
        data = loads(text)
    except ValueError:
        return None
    return cast(dict[str, Any], data) if isinstance(data, dict) else None


def _items(data: dict[str, Any], key: str) -> list[Any]:
    """Returns the list under `key`; a missing or non-list value gives []."""
    value = data.get(key)
    return value if isinstance(value, list) else []


def _hunk_label(item: Any, hunk_ids: Collection[str]) -> HunkLabel | None:
    """Returns a valid hunk label item, or None."""
    if not isinstance(item, dict):
        return None
    hunk, label, reason = item.get("hunk"), item.get("label"), _text(item.get("reason"))
    if not isinstance(hunk, str) or hunk not in hunk_ids or label not in LABELS or not reason:
        return None
    return HunkLabel(hunk, cast(Label, label), reason)


def parse_ac_reply(text: str, hunk_ids: Collection[str]) -> tuple[AcReply, int]:
    """Parses the reply to one AC prompt.

    Args:
        text: The reply text.
        hunk_ids: The hunk IDs the prompt listed.

    Returns:
        The reply and the number of items dropped. An unreadable reply (not
        a JSON object, or no known verdict) is `UNREADABLE` with one drop.
    """
    data = _object(text)
    if data is None or data.get("verdict") not in VERDICTS:
        return UNREADABLE, 1
    evidence = data.get("evidence_hunk")
    if not isinstance(evidence, str) or evidence not in hunk_ids:
        evidence = None
    labels: list[HunkLabel] = []
    dropped = 0
    for item in _items(data, "hunks"):
        label = _hunk_label(item, hunk_ids)
        if label is None:
            dropped += 1
        else:
            labels.append(label)
    reply = AcReply(
        verdict=cast(Verdict, data["verdict"]),
        evidence_hunk=evidence,
        reason=_text(data.get("reason")),
        hunks=tuple(labels),
    )
    return reply, dropped


def _bug(item: Any, hunk_ids: Collection[str]) -> Bug | None:
    """Returns a valid bug item, or None."""
    if not isinstance(item, dict):
        return None
    hunk, line = item.get("hunk"), item.get("line")
    summary, failing = _text(item.get("summary")), _text(item.get("failing_input"))
    if not isinstance(hunk, str) or hunk not in hunk_ids or not summary or not failing:
        return None
    if not isinstance(line, int) or isinstance(line, bool):
        return None
    return Bug(hunk, line, summary, failing)


def parse_bugs(text: str, hunk_ids: Collection[str]) -> tuple[list[Bug], int]:
    """Parses the reply to a correctness prompt.

    Args:
        text: The reply text.
        hunk_ids: The hunk IDs the prompt listed.

    Returns:
        The valid bugs and the number of items dropped. An unreadable reply
        gives no bugs and one drop; a bug without a failing input is dropped.
    """
    data = _object(text)
    if data is None:
        return [], 1
    bugs: list[Bug] = []
    dropped = 0
    for item in _items(data, "bugs"):
        found = _bug(item, hunk_ids)
        if found is None:
            dropped += 1
        else:
            bugs.append(found)
    return bugs, dropped
