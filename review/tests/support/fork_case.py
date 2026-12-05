"""Builders for the FORK-PUBLISH tests: `workflow_run` events, pull requests and artifacts.

The publish job trusts nothing in the analyze artifact (decision 0003), so
its tests need hostile bytes as well as honest ones. This module builds:

- the `workflow_run` payload and the publish `Event` (`workflow_run_event`);
- pull request objects as the REST API returns them (`pull`);
- `compare` payloads, and `seed_compare`, which puts a compare result built
  from a `Git` diff into `FakeGitHub.compares` (analyze and publish runs
  take their diff from GitHub `compare`, FORK-PUBLISH-AC02);
- honest artifact JSON (`artifact_data`), zip files around it
  (`artifact_zip`, `zip_members`), and the zip corruptions `corrupt_deflate`
  and `mark_encrypted` (stdlib `zipfile` and `struct` only);
- `seed_artifact`, which lists an artifact for a run in `FakeGitHub.artifacts`;
- `RecordingGit`, a `FakeGit` that records its calls, takes an explicit
  ancestry relation and can mark head paths executable;
- `FakeHttps`, a replacement for `urllib.request.HTTPSHandler.https_open`,
  so urllib's own redirect and error handling runs in `HttpGitHub` tests.

Fixture AC IDs come from `tests/support/ac.py`; nothing here touches the
network or starts a program.
"""

from __future__ import annotations

import email.message
import io
import json
import struct
import urllib.parse
import urllib.request
import urllib.response
import zipfile
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import specone_review
from specone_review import limits
from specone_review.diff import FileDiff, file_to_json
from specone_review.event import Event
from specone_review.gitcmd import Git
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import DEFAULTS
from tests.support.fake_git import FakeGit
from tests.support.spec_project import BASE_SHA, HEAD_SHA

REPO = "owner/repo"
"""The base repository the publish job runs in."""
FORK_OWNER = "someone"
FORK_REPO = f"{FORK_OWNER}/repo"
"""The fork the pull request comes from."""
BRANCH = "feature"
"""The fork's branch."""
RUN_ID = 4242
"""The analyze run that triggered the `workflow_run`."""
PR = 12
"""The pull request number (differs from the 7 of older tests on purpose)."""
PULL_BASE = "c" * 40
"""The pull request's `base.sha`; the merge base is `BASE_SHA`."""
BASE_BRANCH_SHA = "d" * 40
"""`GITHUB_SHA` of the `workflow_run` job: the base branch tip, never the head."""
ARTIFACT_NAME = "specone-review"
ARTIFACT_MEMBER = "artifact.json"
ARTIFACT_SCHEMA = "specone-review.artifact/1"


# --- events and pull requests ---------------------------------------------


def workflow_run_payload(
    *,
    head_sha: str = HEAD_SHA,
    head_repo: str | None = FORK_REPO,
    event: str = "pull_request",
    branch: str = BRANCH,
    run_id: int = RUN_ID,
) -> dict[str, Any]:
    """Returns the `workflow_run` object of the event payload.

    Args:
        head_sha: `workflow_run.head_sha`.
        head_repo: `head_repository.full_name`; None for a deleted fork
            (`head_repository` is null).
        event: The event that started the analyze run.
        branch: `workflow_run.head_branch`.
        run_id: `workflow_run.id`.

    Returns:
        The payload; `pull_requests` is empty, as GitHub sends it for forks.
    """
    repository = (
        None
        if head_repo is None
        else {"full_name": head_repo, "owner": {"login": head_repo.split("/", 1)[0]}}
    )
    return {
        "id": run_id,
        "name": "specone-review",
        "event": event,
        "status": "completed",
        "conclusion": "success",
        "head_sha": head_sha,
        "head_branch": branch,
        "head_repository": repository,
        "repository": {"full_name": REPO},
        "pull_requests": [],
    }


def workflow_run_event(payload: Mapping[str, Any] | None = None) -> Event:
    """Returns the `Event` `load_event` makes for a `workflow_run` job."""
    return Event(
        name="workflow_run",
        repo=REPO,
        pr_number=None,
        base_sha=None,
        head_sha=BASE_BRANCH_SHA,
        head_repo=REPO,
        is_fork=False,
        workflow_run=dict(payload if payload is not None else workflow_run_payload()),
    )


def pull_request_event(*, fork: bool = True) -> Event:
    """Returns a `pull_request` event for `PR` (publish mode refuses it)."""
    return Event(
        name="pull_request",
        repo=REPO,
        pr_number=PR,
        base_sha=PULL_BASE,
        head_sha=HEAD_SHA,
        head_repo=FORK_REPO if fork else REPO,
        is_fork=fork,
        workflow_run=None,
    )


def pull(
    number: int = PR,
    *,
    state: str = "open",
    base_repo: str = REPO,
    base_sha: str = PULL_BASE,
    head_sha: str = HEAD_SHA,
    head_repo: str | None = FORK_REPO,
    branch: str = BRANCH,
) -> dict[str, Any]:
    """Returns a pull request object as `GET /pulls` and `/commits/{sha}/pulls` give it."""
    owner = head_repo.split("/", 1)[0] if head_repo else FORK_OWNER
    return {
        "number": number,
        "state": state,
        "html_url": f"https://github.example.test/{base_repo}/pull/{number}",
        "title": "A change",
        "base": {"sha": base_sha, "ref": "main", "repo": {"full_name": base_repo}},
        "head": {
            "sha": head_sha,
            "ref": branch,
            "label": f"{owner}:{branch}",
            "repo": None if head_repo is None else {"full_name": head_repo},
        },
    }


# --- compare ---------------------------------------------------------------


def compare_payload(base: str, head: str, merge_base: str) -> dict[str, Any]:
    """Returns the JSON of `GET /compare/{base}...{head}` (the fields the action reads)."""
    return {
        "status": "ahead",
        "base_commit": {"sha": base},
        "merge_base_commit": {"sha": merge_base},
        "commits": [{"sha": head}],
    }


def seed_compare(
    gh: FakeGitHub, git: Git, base: str, head: str, *, merge_base: str | None = None
) -> None:
    """Puts the compare result of `base...head` into `gh.compares`.

    The diff is `git.diff(merge_base, head)`, as GitHub's three-dot compare
    gives it. Older analyze-run tests call this so their runs read the same
    diff as before (FORK-PUBLISH design, Older tests to update).

    Args:
        gh: The fake GitHub.
        git: The repository whose diff GitHub would show.
        base: The compare base (the pull request's `base.sha`).
        head: The head commit.
        merge_base: The merge base; None asks `git`.
    """
    common = merge_base if merge_base is not None else git.merge_base(base, head)
    gh.compares[(base, head)] = (compare_payload(base, head, common), git.diff(common, head))


# --- artifacts -------------------------------------------------------------


def default_limits(**overrides: int) -> dict[str, int]:
    """Returns the artifact `limits` an analyze run with default inputs writes."""
    values = {
        "max_files": int(DEFAULTS["max-files"]),
        "max_diff_lines": int(DEFAULTS["max-diff-lines"]),
        "max_bytes": limits.ARTIFACT_HUNK_BYTES,
    }
    values.update(overrides)
    return values


def artifact_data(
    *,
    diff: Sequence[FileDiff],
    trace: Mapping[str, Any],
    pr_number: int = PR,
    head_sha: str = HEAD_SHA,
    limits_used: Mapping[str, int] | None = None,
    omitted_files: Sequence[str] = (),
    omitted_acs: Sequence[str] = (),
    files: Mapping[str, str] | None = None,
    validate: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Returns honest artifact JSON data in FORK-SECURITY's format.

    Args:
        diff: The files and hunks an honest analyze run holds.
        trace: The head `specone trace` payload.
        pr_number: The pull request number.
        head_sha: The head commit.
        limits_used: The limits; None means the input defaults.
        omitted_files: `omitted.files`.
        omitted_acs: `omitted.acs`.
        files: `files` (head texts); a hint only.
        validate: The head `specone validate` payload; a hint only.

    Returns:
        The data, ready for `artifact_zip`.
    """
    return {
        "schema": ARTIFACT_SCHEMA,
        "pr_number": pr_number,
        "head_sha": head_sha,
        "pull_base_sha": PULL_BASE,
        "merge_base": BASE_SHA,
        "head_repo": FORK_REPO,
        "tool_version": specone_review.__version__,
        "diff": [file_to_json(d) for d in diff],
        "files": dict(files or {}),
        "specone": {
            "validate": dict(validate)
            if validate is not None
            else {
                "schema": "specone.validate/1",
                "ok": True,
                "issues": [],
                "counts": {"errors": 0, "warnings": 0, "specs": 1},
            },
            "trace": json.loads(json.dumps(trace)),
            "map": None,
        },
        "limits": dict(limits_used if limits_used is not None else default_limits()),
        "omitted": {
            "acs": sorted(omitted_acs),
            "files": sorted(omitted_files),
            "texts": [],
        },
    }


def canonical(data: Any) -> bytes:
    """Returns JSON bytes the way the analyze writer writes them."""
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def zip_members(members: Sequence[tuple[str, bytes]]) -> bytes:
    """Returns a deflated zip with the given members, in order (duplicates allowed)."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in members:
            zf.writestr(name, data)
    return out.getvalue()


def artifact_zip(data: Any) -> bytes:
    """Returns the artifact zip `actions/upload-artifact` makes of `artifact.json`."""
    return zip_members([(ARTIFACT_MEMBER, canonical(data))])


def _local_header(data: bytes) -> int:
    at = data.find(b"PK\x03\x04")
    if at < 0:
        raise ValueError("no local file header")
    return at


def corrupt_deflate(data: bytes) -> bytes:
    """Returns the zip with its first member's deflate stream replaced by invalid bytes.

    Inflating it raises `zlib.error` (a reserved block type) or, at the
    latest, a CRC mismatch.
    """
    at = _local_header(data)
    name_len, extra_len = struct.unpack("<HH", data[at + 26 : at + 30])
    size: int = struct.unpack("<I", data[at + 18 : at + 22])[0]
    start = at + 30 + name_len + extra_len
    return data[:start] + b"\xff" * size + data[start + size :]


def mark_encrypted(data: bytes) -> bytes:
    """Returns the zip with the "encrypted" flag set on every member header.

    `zipfile` then refuses to read the member without a password
    (`RuntimeError`).
    """
    out = bytearray(data)
    for signature, flag_at in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        at = out.find(signature)
        while at >= 0:
            (flags,) = struct.unpack("<H", out[at + flag_at : at + flag_at + 2])
            out[at + flag_at : at + flag_at + 2] = struct.pack("<H", flags | 0x1)
            at = out.find(signature, at + 4)
    return bytes(out)


def listing(
    artifact_id: int,
    size: int,
    *,
    head_sha: str = HEAD_SHA,
    expired: bool = False,
    name: str = ARTIFACT_NAME,
    run_id: int = RUN_ID,
) -> dict[str, Any]:
    """Returns one item of `GET /actions/runs/{id}/artifacts` (its `artifacts` list)."""
    return {
        "id": artifact_id,
        "name": name,
        "size_in_bytes": size,
        "expired": expired,
        "archive_download_url": f"https://api.example.test/actions/artifacts/{artifact_id}/zip",
        "workflow_run": {"id": run_id, "head_sha": head_sha},
    }


def seed_artifact(
    gh: FakeGitHub,
    data: bytes,
    *,
    artifact_id: int = 900,
    size: int | None = None,
    head_sha: str = HEAD_SHA,
    expired: bool = False,
    run_id: int = RUN_ID,
) -> None:
    """Lists an artifact of `run_id` in `gh.artifacts` with `data` as its zip.

    Args:
        gh: The fake GitHub.
        data: The zip bytes a download returns.
        artifact_id: The artifact ID.
        size: The listed `size_in_bytes`; None means `len(data)`.
        head_sha: The listed `workflow_run.head_sha`.
        expired: The listed `expired`.
        run_id: The run the artifact belongs to.
    """
    item = listing(
        artifact_id,
        len(data) if size is None else size,
        head_sha=head_sha,
        expired=expired,
        run_id=run_id,
    )
    gh.artifacts.setdefault((run_id, ARTIFACT_NAME), []).append((item, data))


# --- git -------------------------------------------------------------------


class RecordingGit(FakeGit):
    """A `FakeGit` that records every call it gets.

    `merge_base` answers with `merge_base` as `FakeGit` does; publish tests
    pass a SHA that is not a commit, so a run that asks git instead of
    GitHub's compare for the merge base fails.

    Attributes:
        calls: (method name, arguments) of every call, in order.
    """

    def __init__(
        self,
        commits: Mapping[str, Mapping[str, bytes]],
        merge_base: str,
        *,
        ancestors: Collection[tuple[str, str]] | None = None,
        executable: Collection[str] = (),
    ) -> None:
        """Creates the fake.

        Args:
            commits: Commit SHA to its files.
            merge_base: What `merge_base` returns.
            ancestors: (a, b) pairs for which `is_ancestor(a, b)` holds (and
                a == b); None keeps `FakeGit`'s rule.
            executable: Paths listed with mode 100755 in every tree.
        """
        super().__init__(commits, merge_base)
        self._ancestors = None if ancestors is None else set(ancestors)
        self._executable = frozenset(executable)
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def named(self, method: str) -> list[tuple[str, ...]]:
        """Returns the arguments of every call of `method`."""
        return [args for name, args in self.calls if name == method]

    def fetch(self, *refs: str) -> None:
        """Records the fetch."""
        self.calls.append(("fetch", refs))
        super().fetch(*refs)

    def merge_base(self, a: str, b: str) -> str:
        """Records the call and returns the configured merge base."""
        self.calls.append(("merge_base", (a, b)))
        return super().merge_base(a, b)

    def is_ancestor(self, a: str, b: str) -> bool:
        """Records the call and answers from `ancestors`."""
        self.calls.append(("is_ancestor", (a, b)))
        if self._ancestors is None:
            return super().is_ancestor(a, b)
        return a == b or (a, b) in self._ancestors

    def diff(self, a: str, b: str) -> str:
        """Records the call and returns the diff."""
        self.calls.append(("diff", (a, b)))
        return super().diff(a, b)

    def tree(self, sha: str) -> Iterator[tuple[str, str, str]]:
        """Yields the tree; paths in `executable` have mode 100755."""
        self.calls.append(("tree", (sha,)))
        for mode, blob, path in super().tree(sha):
            yield ("100755" if path in self._executable else mode), blob, path


# --- HTTPS ----------------------------------------------------------------


@dataclass
class Answer:
    """One scripted HTTPS answer.

    Attributes:
        status: The HTTP status.
        body: The body bytes.
        headers: Response headers.
    """

    status: int = 200
    body: bytes = b"null"
    headers: dict[str, str] = field(default_factory=dict)


def json_answer(data: Any, status: int = 200, **headers: str) -> Answer:
    """Returns a JSON answer."""
    return Answer(
        status, json.dumps(data).encode(), {"Content-Type": "application/json", **headers}
    )


@dataclass
class Seen:
    """One request `FakeHttps` received.

    Attributes:
        method: The HTTP method.
        url: The full URL.
        headers: Every header, names lower case.
    """

    method: str
    url: str
    headers: dict[str, str]

    @property
    def path(self) -> str:
        """The URL path, without the query."""
        return urllib.parse.urlsplit(self.url).path

    @property
    def query(self) -> dict[str, list[str]]:
        """The decoded query parameters."""
        return urllib.parse.parse_qs(urllib.parse.urlsplit(self.url).query)


class CountingBytes(io.BytesIO):
    """A body that records how many bytes were read from it."""

    def __init__(self, data: bytes) -> None:
        """Creates the body."""
        super().__init__(data)
        self.bytes_read = 0

    def read(self, size: int | None = -1) -> bytes:
        """Reads and counts."""
        chunk = super().read(size)
        self.bytes_read += len(chunk)
        return chunk


class _Response(urllib.response.addinfourl):
    """A response with the `msg` that urllib's error processor reads."""

    msg = "OK"


class FakeHttps:
    """Stands in for `HTTPSHandler.https_open`: answers from a script, records requests.

    Use it with `mock.patch.object(urllib.request.HTTPSHandler, "https_open",
    fake.handler())`. Answers are matched to requests in order. A 3xx or
    4xx answer goes through urllib's own processors, so redirects and
    `HTTPError` behave as on the network.

    Attributes:
        seen: Every request, in order.
        bodies: The body of every answer given, in order.
    """

    def __init__(self, answers: Sequence[Answer]) -> None:
        """Creates the fake with its answers."""
        self._answers = list(answers)
        self.seen: list[Seen] = []
        self.bodies: list[CountingBytes] = []

    def handler(self) -> Any:
        """Returns the function to patch in as `HTTPSHandler.https_open`."""

        def https_open(_handler: Any, request: urllib.request.Request) -> Any:
            headers = {name.lower(): value for name, value in request.header_items()}
            self.seen.append(Seen(request.get_method(), request.full_url, headers))
            if not self._answers:
                raise AssertionError(f"FakeHttps: unexpected request {request.full_url}")
            answer = self._answers.pop(0)
            message = email.message.Message()
            for name, value in answer.headers.items():
                message[name] = value
            body = CountingBytes(answer.body)
            self.bodies.append(body)
            response = _Response(body, message, request.full_url, answer.status)
            response.msg = "OK" if answer.status < 300 else "Error"
            return response

        return https_open
