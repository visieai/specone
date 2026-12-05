"""Hidden markers in the action's comments (FINDINGS-STORE-AC06).

A finding comment carries `<!-- specone-review:fp=<hex> -->`; the summary
carries `<!-- specone-review:summary sha=<sha> key=<hex> -->` and, when the
run uploads SARIF, `<!-- specone-review:sarif=<hex> -->`. Markers are
read only from comments whose author ID is the account the action posts as,
so a user comment that holds a valid marker is ignored. They are also read
only from the trailing marker lines of a body (`trailing`), where the action
writes them: a marker-like text quoted inside the body (a file name, model
text) never counts, even in the action's own comment.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

_FP_RE = re.compile(r"<!-- specone-review:fp=([0-9a-f]{64}) -->")
_SUMMARY_RE = re.compile(r"<!-- specone-review:summary sha=([0-9a-f]{40,64}) key=([0-9a-f]*) -->")
_MENTION_RE = re.compile(r"@(?=[A-Za-z0-9])")
_MARKER_LINE_RE = re.compile(r"^(?:\s*<!-- specone-review:[^<>]* -->)+\s*$")


@dataclass(frozen=True)
class Marker:
    """The markers of one trusted comment.

    Attributes:
        comment_id: The comment's ID.
        fingerprint: The finding marker's fingerprint, or None.
        sha: The summary marker's last reviewed SHA, or None.
        key: The summary marker's reuse key, or None.
    """

    comment_id: int
    fingerprint: str | None
    sha: str | None
    key: str | None


def finding_marker(fp: str) -> str:
    """Returns the hidden marker of a finding comment."""
    return f"<!-- specone-review:fp={fp} -->"


def summary_marker(sha: str, key: str) -> str:
    """Returns the hidden marker of the summary comment."""
    return f"<!-- specone-review:summary sha={sha} key={key} -->"


def sarif_marker(digest: str) -> str:
    """Returns the hidden marker of the SARIF a run uploaded (REVIEW-PUBLISH-AC06)."""
    return f"<!-- specone-review:sarif={digest} -->"


def escape(text: str) -> str:
    """Returns user or LLM text that cannot form a marker or mention anyone.

    `<!--` and `-->` become `&lt;!--` and `--&gt;`; `@name` gets a zero-width
    space after the `@`.
    """
    text = text.replace("<!--", "&lt;!--").replace("-->", "--&gt;")
    return _MENTION_RE.sub("@​", text)


def trailing(body: str) -> str:
    """Returns the marker lines at the end of a body, where the action writes them.

    Lines are taken from the end while each holds nothing but markers; the
    first other line ends the block. Text above it is never read for markers.

    Args:
        body: A comment or review body.

    Returns:
        The trailing marker lines, joined by newlines; empty when there are none.
    """
    lines = body.rstrip().splitlines()
    block: list[str] = []
    for line in reversed(lines):
        if not _MARKER_LINE_RE.match(line):
            break
        block.append(line)
    return "\n".join(reversed(block))


def fingerprints(body: str) -> list[str]:
    """Returns the fingerprint of every finding marker in `body`, in order.

    Callers that trust the result pass `trailing(body)`, not the whole body.
    """
    return _FP_RE.findall(body)


def summary_markers(body: str) -> list[str]:
    """Returns every summary marker in `body` as written, in order."""
    return [match.group(0) for match in _SUMMARY_RE.finditer(body)]


def read_markers(comments: Iterable[Mapping[str, Any]], bot_id: int) -> list[Marker]:
    """Returns the markers of the comments the action's account wrote.

    Args:
        comments: GitHub comment objects (`id`, `user.id`, `body`).
        bot_id: The user ID of the account the action posts as.

    Returns:
        One marker per trusted comment that holds one, in input order.
    """
    found: list[Marker] = []
    for item in comments:
        if (item.get("user") or {}).get("id") != bot_id:
            continue
        body = trailing(str(item.get("body") or ""))
        fp = _FP_RE.search(body)
        summary = _SUMMARY_RE.search(body)
        if fp is None and summary is None:
            continue
        found.append(
            Marker(
                comment_id=int(item["id"]),
                fingerprint=fp.group(1) if fp else None,
                sha=summary.group(1) if summary else None,
                key=summary.group(2) if summary else None,
            )
        )
    return found
