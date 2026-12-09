"""Import an approving GitHub review as a spec's approval (spec: SPEC-PR-SYNC).

Adds `specone approval import <ID> --pr <n>`. The command reads the pull
request through `gh` and records the approval through `approve.record`, the
same path as `specone approve`. Everything `gh` prints is untrusted data: it
is parsed as JSON, shape-checked and never run. Each refusal is a
`SpeconeError("<code>: <why>", exit_code=2)` raised before any write
(`specone.error/1` has no `code` field, so the reason code leads the message).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import re
from typing import Any, cast
from urllib.parse import quote

from specone import approve, secrets
from specone.command import Result, SpeconeError, Subparsers, add_command, global_flags
from specone.project import Project
from specone.spec import Spec, parse_spec
from specone.state import find_spec, load_state

REPO = "repos/{owner}/{repo}"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")
SCHEMA = "specone.approval/1"
WRITE_ROLES = frozenset({"admin", "maintain", "write"})


def register(subparsers: Subparsers) -> None:
    """Registers `specone approval import <ID> --pr <n>` (SPEC-PR-SYNC-AC01).

    Args:
        subparsers: The top-level subparsers object.
    """
    parser = add_command(subparsers, "approval", "import a spec approval from GitHub")
    actions = parser.add_subparsers(dest="approval_action", metavar="<action>", required=True)
    imported = actions.add_parser(
        "import",
        parents=[global_flags()],
        help="approve a spec from an approving GitHub review of its pull request (needs gh)",
    )
    imported.add_argument("id", metavar="ID", help="spec ID or folder name")
    imported.add_argument(
        "--pr", required=True, type=_positive_int, metavar="N", help="pull request number"
    )
    parser.set_defaults(run=run)


def _positive_int(text: str) -> int:
    """Parses a pull request number.

    Args:
        text: The argument text.

    Returns:
        The number.

    Raises:
        ArgumentTypeError: When it is not a positive whole number.
    """
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"not a positive number: {text!r}")
    return int(text)


def _refuse(code: str, why: str) -> SpeconeError:
    """Builds a refusal (SPEC-PR-SYNC-AC02).

    Args:
        code: The reason code.
        why: A short explanation.

    Returns:
        The error to raise: exit 2, message `<code>: <why>`.
    """
    return SpeconeError(f"{code}: {why}", exit_code=2)


def run(args: argparse.Namespace, project: Project) -> Result:
    """Runs `specone approval import` (SPEC-PR-SYNC-AC01, SPEC-PR-SYNC-AC02).

    Args:
        args: The parsed arguments.
        project: The project.

    Returns:
        The `specone.approve/1` result.

    Raises:
        SpeconeError: With exit code 2 and a reason code for every refusal.
    """
    spec = find_spec(project, args.id)
    state = load_state(project, cast(str, spec.id))
    refusals = approve._refusals(project, spec, state)
    if refusals:
        raise _refuse(refusals[0].code, refusals[0].message)
    gh = _Gh(project)
    pr: int = args.pr
    head, author = _pull(gh, pr)
    login, url = _approver(gh, pr, head, author)
    _check_head_spec(gh, project, spec, head)
    result = approve.record(project, spec, by=login, note=f"approved in GitHub review {url}")
    refused = result.data.get("refusals") or []
    if result.exit_code != 0 and refused:
        raise _refuse(str(refused[0]["code"]), str(refused[0]["message"]))
    return Result(SCHEMA, result.data, result.exit_code, result.text)


class _Gh:
    """Runs `gh` with an argv list, never a shell (SPEC-PR-SYNC-AC02)."""

    def __init__(self, project: Project) -> None:
        """Finds `gh` and checks that it is logged in.

        Args:
            project: The project; `gh` runs in its root.

        Raises:
            SpeconeError: `gh_missing` or `gh_not_logged_in`.
        """
        program = secrets.find_program("gh")
        if program is None:
            raise _refuse("gh_missing", "install the GitHub CLI `gh` and run `gh auth login`")
        self.program = program
        self.root = project.root
        result = secrets.run_quietly([program, "auth", "status"], self.root)
        if result is None or result[0] != 0:
            raise _refuse("gh_not_logged_in", "run `gh auth login` first")

    def api(self, endpoint: str, *, paginate: bool = False) -> list[Any]:
        """Calls `gh api` and parses its output as JSON.

        `--paginate` prints one JSON value per page, back to back, so every
        value is read.

        Args:
            endpoint: The endpoint, starting with `repos/{owner}/{repo}/`.
            paginate: Whether to read every page.

        Returns:
            The JSON values printed, at least one.

        Raises:
            SpeconeError: `gh_bad_output` when the call fails or prints no JSON.
        """
        argv = [self.program, "api", *(["--paginate"] if paginate else []), endpoint]
        result = secrets.run_quietly(argv, self.root)
        if result is None or result[0] != 0:
            raise _refuse("gh_bad_output", "a `gh api` call failed")
        try:
            return _json_values(result[1].decode("utf-8"))
        except ValueError:
            raise _refuse("gh_bad_output", "`gh api` printed no valid JSON") from None


def _json_values(text: str) -> list[Any]:
    """Parses one or more JSON values printed back to back.

    Args:
        text: The output.

    Returns:
        The values, at least one.

    Raises:
        ValueError: When the text is empty or not JSON (JSONDecodeError is one).
    """
    decoder = json.JSONDecoder()
    values: list[Any] = []
    index = 0
    text = text.strip()
    while index < len(text):
        value, index = decoder.raw_decode(text, index)
        values.append(value)
        while index < len(text) and text[index].isspace():
            index += 1
    if not values:
        raise ValueError("no JSON")
    return values


def _pull(gh: _Gh, pr: int) -> tuple[str, str]:
    """Reads the pull request's head commit and author (SPEC-PR-SYNC-AC01).

    Args:
        gh: The runner.
        pr: The pull request number.

    Returns:
        The head sha and the author login.

    Raises:
        SpeconeError: `gh_bad_output` for a bad shape, sha or login.
    """
    values = gh.api(f"{REPO}/pulls/{pr}")
    data = values[0] if len(values) == 1 else None
    head = data.get("head") if isinstance(data, dict) else None
    user = data.get("user") if isinstance(data, dict) else None
    sha = head.get("sha") if isinstance(head, dict) else None
    author = user.get("login") if isinstance(user, dict) else None
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        raise _refuse("gh_bad_output", f"pull request {pr} has no valid head commit")
    if not isinstance(author, str) or not LOGIN_RE.fullmatch(author):
        raise _refuse("gh_bad_output", f"pull request {pr} has no valid author")
    return sha, author


def _reviews(gh: _Gh, pr: int) -> list[dict[str, Any]]:
    """Reads every review of the pull request, oldest first.

    Args:
        gh: The runner.
        pr: The pull request number.

    Returns:
        The review objects.

    Raises:
        SpeconeError: `gh_bad_output` when a page is not a list.
    """
    reviews: list[dict[str, Any]] = []
    for page in gh.api(f"{REPO}/pulls/{pr}/reviews", paginate=True):
        if not isinstance(page, list):
            raise _refuse("gh_bad_output", f"the reviews of pull request {pr} are not a list")
        reviews.extend(item for item in page if isinstance(item, dict))
    return reviews


def _usable(review: dict[str, Any], pr: int) -> tuple[str, str, str, str] | None:
    """Reads one review's login, state, commit and URL, if well formed.

    Args:
        review: A review object from `gh`.
        pr: The pull request number.

    Returns:
        `(login, state, commit, url)`, or None for a review never to use.
    """
    user = review.get("user")
    login = user.get("login") if isinstance(user, dict) else None
    state, commit, url = review.get("state"), review.get("commit_id"), review.get("html_url")
    url_re = rf"^https://[^/\s]+/[^/\s]+/[^/\s]+/pull/{pr}#pullrequestreview-\d+$"
    if not (isinstance(login, str) and LOGIN_RE.fullmatch(login)):
        return None
    if not (isinstance(url, str) and re.fullmatch(url_re, url, flags=re.ASCII)):
        return None
    if not isinstance(state, str) or not isinstance(commit, str):
        return None
    return login, state, commit, url


def _latest_per_user(reviews: list[dict[str, Any]], pr: int) -> list[tuple[str, str, str, str]]:
    """Keeps each user's latest review that is not `COMMENTED`, newest first.

    Args:
        reviews: The review objects, oldest first.
        pr: The pull request number.

    Returns:
        `(login, state, commit, url)` per user, newest first.
    """
    ordered = sorted(
        enumerate(reviews),
        key=lambda pair: (str(pair[1].get("submitted_at") or ""), pair[0]),
        reverse=True,
    )
    latest: dict[str, tuple[str, str, str, str] | None] = {}
    for _index, review in ordered:
        user = review.get("user")
        login = user.get("login") if isinstance(user, dict) else None
        if not isinstance(login, str) or review.get("state") == "COMMENTED" or login in latest:
            continue
        # A malformed latest review still takes the user's slot, so an older
        # approval by the same user never comes back.
        latest[login] = _usable(review, pr)
    return [usable for usable in latest.values() if usable is not None]


def _approver(gh: _Gh, pr: int, head: str, author: str) -> tuple[str, str]:
    """Picks the latest approval of the head commit by a writer (SPEC-PR-SYNC-AC01).

    Args:
        gh: The runner.
        pr: The pull request number.
        head: The head commit sha.
        author: The pull request's author.

    Returns:
        The approver's login and the review URL.

    Raises:
        SpeconeError: `no_approving_review` or `reviewer_not_allowed`.
    """
    approvals = [
        (login, url)
        for login, state, commit, url in _latest_per_user(_reviews(gh, pr), pr)
        if state == "APPROVED" and commit == head
    ]
    if not approvals:
        raise _refuse("no_approving_review", f"no approving review of the head of PR {pr}")
    for login, url in approvals:
        if login != author and _can_write(gh, login):
            return login, url
    raise _refuse(
        "reviewer_not_allowed",
        f"PR {pr} is approved only by its author or by users without write access",
    )


def _can_write(gh: _Gh, login: str) -> bool:
    """Tells whether a user has write, maintain or admin access.

    Args:
        gh: The runner.
        login: A validated login.

    Returns:
        True for `role_name` (else `permission`) admin, maintain or write;
        False when the lookup fails (GitHub answers 404 for a user who is
        not a collaborator), so that user counts as one without write access.
    """
    try:
        values = gh.api(f"{REPO}/collaborators/{login}/permission")
    except SpeconeError:
        return False
    data = values[0] if len(values) == 1 else None
    if not isinstance(data, dict):
        return False
    role = data.get("role_name") or data.get("permission")
    return isinstance(role, str) and role in WRITE_ROLES


def _check_head_spec(gh: _Gh, project: Project, spec: Spec, head: str) -> None:
    """Checks that the head commit's spec has the local AC hash (SPEC-PR-SYNC-AC01).

    Args:
        gh: The runner.
        project: The project.
        spec: The local spec.
        head: The head commit sha.

    Raises:
        SpeconeError: `gh_bad_output` for unreadable content, `head_differs`
            when the AC hash differs.
    """
    values = gh.api(f"{REPO}/contents/{quote(spec.rel_path, safe='/')}?ref={head}")
    data = values[0] if len(values) == 1 else None
    content = data.get("content") if isinstance(data, dict) else None
    if not isinstance(content, str):
        raise _refuse("gh_bad_output", f"no {spec.rel_path} at the head commit")
    try:
        text = base64.b64decode("".join(content.split()), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise _refuse("gh_bad_output", f"{spec.rel_path} at the head is not readable") from None
    remote = parse_spec(text, spec.path, project.root)
    if approve.spec_hash(remote) != approve.spec_hash(spec):
        raise _refuse(
            "head_differs",
            f"the acceptance criteria in {spec.rel_path} at the head commit differ from yours",
        )
