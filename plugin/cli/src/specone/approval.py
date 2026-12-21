"""A GitHub review of the spec pull request as the approval (specs: SPEC-PR-SYNC, APPROVE-PR).

`specone approve <ID> --pr <n>` (approve.py) calls `pr_approver`, which reads
the pull request through `gh` and returns the approver and the review URL.
Everything `gh` prints is untrusted data: it is parsed as JSON,
shape-checked and never run. Each refusal raises `PrRefusedError` before any
write; `approve` reports its `Refusal` in `refusals` with exit 1
(APPROVE-PR-AC02). This module adds no command.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from typing import Any
from urllib.parse import quote

from specone import approve, secrets
from specone.command import SpeconeError
from specone.project import Project
from specone.spec import Spec, parse_spec
from specone.state import Refusal

REPO = "repos/{owner}/{repo}"
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LOGIN_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")
WRITE_ROLES = frozenset({"admin", "maintain", "write"})


class PrRefusedError(SpeconeError):
    """A refusal of `approve --pr` (APPROVE-PR-AC02).

    Attributes:
        refusal: The refusal to report, never forceable.
    """

    def __init__(self, code: str, why: str) -> None:
        """Builds the refusal.

        Args:
            code: The reason code.
            why: A short explanation.
        """
        super().__init__(f"{code}: {why}", exit_code=1)
        self.refusal = Refusal(code, why, False)


def _refuse(code: str, why: str) -> PrRefusedError:
    """Builds a refusal (SPEC-PR-SYNC-AC02, APPROVE-PR-AC02).

    Args:
        code: The reason code.
        why: A short explanation.

    Returns:
        The refusal to raise.
    """
    return PrRefusedError(code, why)


def pr_approver(project: Project, spec: Spec, pr: int) -> tuple[str, str]:
    """Checks the pull request and finds its approver (SPEC-PR-SYNC-AC01, APPROVE-PR-AC05).

    Args:
        project: The project.
        spec: The spec to approve.
        pr: The pull request number.

    Returns:
        The approver's login and the review URL.

    Raises:
        PrRefusedError: For every refusal, before anything is written.
    """
    gh = _Gh(project)
    # FIX-BATCH-FOUR-AC05: pull request paths start at the git root, not the project.
    path = (secrets.git_text(project.root, "rev-parse", "--show-prefix") or "") + spec.rel_path
    head, author = _pull(gh, pr)
    _check_spec_folder(gh, path, pr)
    login, url = _approver(gh, pr, head, author)
    _check_head_spec(gh, project, spec, path, head)
    return login, url


class _Gh:
    """Runs `gh` with an argv list, never a shell (SPEC-PR-SYNC-AC02)."""

    def __init__(self, project: Project) -> None:
        """Finds `gh` and checks that it is logged in.

        Args:
            project: The project; `gh` runs in its root.

        Raises:
            PrRefusedError: `gh_missing` or `gh_not_logged_in`.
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
            PrRefusedError: `gh_bad_output` when the call fails or prints no JSON.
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
        PrRefusedError: `gh_bad_output` for a bad shape, sha or login.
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
        PrRefusedError: `gh_bad_output` when a page is not a list.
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
        PrRefusedError: `no_approving_review` or `reviewer_not_allowed`.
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
    except PrRefusedError:
        return False
    data = values[0] if len(values) == 1 else None
    if not isinstance(data, dict):
        return False
    role = data.get("role_name") or data.get("permission")
    return isinstance(role, str) and role in WRITE_ROLES


def _check_head_spec(gh: _Gh, project: Project, spec: Spec, path: str, head: str) -> None:
    """Checks that the head commit's spec has the local AC hash (SPEC-PR-SYNC-AC01).

    Args:
        gh: The runner.
        project: The project.
        spec: The local spec.
        path: Its `spec.md` path from the git root.
        head: The head commit sha.

    Raises:
        PrRefusedError: `gh_bad_output` for unreadable content, `head_differs`
            when the AC hash differs.
    """
    values = gh.api(f"{REPO}/contents/{quote(path, safe='/')}?ref={head}")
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


def _check_spec_folder(gh: _Gh, path: str, pr: int) -> None:
    """Checks that the pull request changes a file in the spec's folder (APPROVE-PR-AC05).

    A renamed file counts by its old name too.

    Args:
        gh: The runner.
        path: The spec's `spec.md` path from the git root.
        pr: The pull request number.

    Raises:
        PrRefusedError: `gh_bad_output` for a page that is not a list of files,
            `pr_not_for_spec` when no file is in the folder.
    """
    folder = path.rsplit("/", 1)[0] + "/"
    found = False
    for page in gh.api(f"{REPO}/pulls/{pr}/files", paginate=True):
        if not isinstance(page, list):
            raise _refuse("gh_bad_output", f"the files of pull request {pr} are not a list")
        for item in page:
            name = item.get("filename") if isinstance(item, dict) else None
            if not isinstance(name, str):
                raise _refuse("gh_bad_output", f"pull request {pr} lists a file without a name")
            old = item.get("previous_filename")
            renamed = isinstance(old, str) and old.startswith(folder)
            found = found or name.startswith(folder) or renamed
    if not found:
        raise _refuse(
            "pr_not_for_spec", f"pull request {pr} changes no file in {folder.rstrip('/')}"
        )
