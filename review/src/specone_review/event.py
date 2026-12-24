"""The workflow event the action runs on (ACTION-IO-AC07, FORK-SECURITY-AC04)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from specone_review.errors import ReviewError

REFUSED_EVENT_MESSAGE = (
    "specone-review refuses pull_request_target: it would give pull request code "
    "the secrets; use examples/specone-review.yml and examples/specone-review-publish.yml"
)
"""The refusal; it names both example workflows (FORK-SECURITY-AC04)."""


def refuse_unsafe_event(name: str | None) -> None:
    """Refuses `pull_request_target` before anything else is read (FORK-SECURITY-AC04).

    `cli.main` calls it first, with `GITHUB_EVENT_NAME` only, so no input,
    secret, event file or pull request file is read before the refusal.

    Args:
        name: The event name, or None when it is not set.

    Raises:
        ReviewError: The event is `pull_request_target`.
    """
    if name == "pull_request_target":
        raise ReviewError(REFUSED_EVENT_MESSAGE)


@dataclass(frozen=True)
class Event:
    """What the action needs to know about the triggering event.

    Attributes:
        name: `GITHUB_EVENT_NAME`.
        repo: The base repository, `owner/name`.
        pr_number: The pull request number, if any.
        base_sha: The pull request's base commit, if any.
        head_sha: The commit under review.
        head_repo: Full name of the head repository; differs from `repo` for a fork.
        is_fork: Whether the pull request comes from another repository.
        workflow_run: The `workflow_run` payload (for `mode: publish`).
    """

    name: str
    repo: str
    pr_number: int | None
    base_sha: str | None
    head_sha: str
    head_repo: str
    is_fork: bool
    workflow_run: dict[str, Any] | None


def load_event(env: Mapping[str, str]) -> Event:
    """Reads the event from the runner environment.

    Args:
        env: The process environment (`GITHUB_EVENT_NAME`, `GITHUB_EVENT_PATH`,
            `GITHUB_REPOSITORY`, `GITHUB_SHA`).

    Returns:
        The event.

    Raises:
        ReviewError: The event is `pull_request_target` (refused before any
            file is read), or the payload cannot be read.
    """
    name = env.get("GITHUB_EVENT_NAME", "")
    # A second line of defence: `cli.main` has refused it already.
    refuse_unsafe_event(name)
    repo = env.get("GITHUB_REPOSITORY", "")
    try:
        with open(env.get("GITHUB_EVENT_PATH", ""), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError) as err:
        raise ReviewError(f"cannot read the event payload: {err}") from None
    if not isinstance(payload, dict):  # INPUT-ROBUST-AC09: one error line, no traceback
        raise ReviewError("cannot read the event payload: it is not a JSON object") from None
    pull = payload.get("pull_request")
    if not isinstance(pull, dict):
        head_sha = env.get("GITHUB_SHA", "")
        workflow_run = payload.get("workflow_run") if name == "workflow_run" else None
        return Event(name, repo, None, None, head_sha, repo, False, workflow_run)
    head, base, number = _pull_parts(pull)
    # A deleted fork has no head repository; treat it as a fork.
    head_repo_obj = head.get("repo")
    head_repo = head_repo_obj.get("full_name", "") if isinstance(head_repo_obj, dict) else ""
    return Event(
        name=name,
        repo=repo,
        pr_number=number,
        base_sha=base["sha"],
        head_sha=head["sha"],
        head_repo=head_repo,
        is_fork=head_repo != repo,
        workflow_run=None,
    )


def _pull_parts(pull: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], int]:
    """Checks the `pull_request` fields the review reads (INPUT-ROBUST-AC09).

    Args:
        pull: The payload's `pull_request` object.

    Returns:
        Its `head`, its `base` and its `number`.

    Raises:
        ReviewError: (exit 1) naming what is missing or wrong.
    """
    parts: list[dict[str, Any]] = []
    for side in ("head", "base"):
        value = pull.get(side)
        if not isinstance(value, dict):
            raise ReviewError(f"cannot read the event payload: pull_request has no {side}")
        if not isinstance(value.get("sha"), str) or not value["sha"]:
            raise ReviewError(f"cannot read the event payload: pull_request.{side} has no sha")
        parts.append(value)
    number = pull.get("number")
    if isinstance(number, bool) or not isinstance(number, int) or number < 1:
        raise ReviewError(
            "cannot read the event payload: pull_request.number is not a whole number"
        )
    return parts[0], parts[1], number
