"""`FakeGitHub`: an in-memory GitHub that records every write.

Used by the tests and as the local stand-in of EVAL-SUITE-AC07, so it lives
in the package. Refs only move fast-forward, as on GitHub.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Sequence
from typing import Any

from specone_review.github import GitHubError


class FakeGitHub:
    """In-memory `GitHubClient`.

    Attributes:
        account: The user ID and login the token posts as.
        permissions: Permission by login; a missing login has "none".
        comments: Conversation comments by pull request number.
        inline_comments: Inline review comments by pull request number.
        threads: Review threads (`review_threads` shape) by pull request number.
        refs: Ref name to commit SHA.
        commits: Commit SHA to (parent, files).
        writes: Every write call as (method name, arguments), in call order.
        failures: Method name to the errors its next calls raise (`fail`).
        commit_pulls: Commit SHA to the pull requests `pulls_for_commit` returns.
        pulls: The pull requests `open_pulls` filters (open, by `head.label`).
        compares: (base, head) to (compare JSON, diff text); a missing pair is a 404.
        artifacts: (run ID, name) to (listing item, zip bytes) of each artifact.
        downloads: (artifact ID, max bytes) of each download, in order.
        pr_reviews: Reviews by pull request number, oldest first.
        sarif_uploads: (commit SHA, ref, gzip base64) of each SARIF upload.

    The FORK-PUBLISH reads are never recorded in `writes`. The
    REVIEW-PUBLISH writes are: `create_review` (stores the review as the
    token's account with `id` and `html_url`, adds one inline comment per
    item and opens one thread per comment with a string `id`),
    `update_review_body`, `reply` (adds the account's comment to the
    thread), `resolve_thread` (sets `resolved_by` to the account's login)
    and `upload_sarif`.
    """

    def __init__(self) -> None:
        """Creates an empty repository whose token posts as github-actions[bot]."""
        self.account: tuple[int, str] = (41898282, "github-actions[bot]")
        self.permissions: dict[str, str] = {}
        self.comments: dict[int, list[dict[str, Any]]] = {}
        self.inline_comments: dict[int, list[dict[str, Any]]] = {}
        self.threads: dict[int, list[dict[str, Any]]] = {}
        self.refs: dict[str, str] = {}
        self.commits: dict[str, tuple[str | None, dict[str, bytes]]] = {}
        self.writes: list[tuple[str, tuple[Any, ...]]] = []
        self.failures: dict[str, list[GitHubError]] = {}
        self.commit_pulls: dict[str, list[dict[str, Any]]] = {}
        self.pulls: list[dict[str, Any]] = []
        self.compares: dict[tuple[str, str], tuple[dict[str, Any], str]] = {}
        self.artifacts: dict[tuple[int, str], list[tuple[dict[str, Any], bytes]]] = {}
        self.downloads: list[tuple[int, int]] = []
        self.pr_reviews: dict[int, list[dict[str, Any]]] = {}
        self.sarif_uploads: list[tuple[str, str, str]] = []
        self._next_id = 1000

    def fail(self, method: str, status: int, *, rate_limited: bool = False, times: int = 1) -> None:
        """Makes the next `times` calls of `method` raise a `GitHubError` with `status`.

        The error's `call` is the method name; a failed write is not recorded.
        """
        error = GitHubError(
            status, f"FakeGitHub {method}: {status}", rate_limited=rate_limited, call=method
        )
        self.failures.setdefault(method, []).extend([error] * times)

    def _check(self, method: str) -> None:
        """Raises the next scripted failure of `method`, if any."""
        if self.failures.get(method):
            raise self.failures[method].pop(0)

    def bot_account(self) -> tuple[int, str]:
        """Returns the user ID and login of the account the token posts as."""
        self._check("bot_account")
        return self.account

    def permission(self, user: str) -> str:
        """Returns a user's permission on the repository ("none" when they have none)."""
        self._check("permission")
        return self.permissions.get(user, "none")

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the conversation comments of a pull request."""
        self._check("issue_comments")
        return list(self.comments.get(number, []))

    def review_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the inline review comments of a pull request."""
        self._check("review_comments")
        return list(self.inline_comments.get(number, []))

    def review_threads(self, number: int) -> list[dict[str, Any]]:
        """Returns the review threads of a pull request."""
        self._check("review_threads")
        return list(self.threads.get(number, []))

    def reviews(self, number: int) -> list[dict[str, Any]]:
        """Returns the reviews of a pull request, oldest first."""
        self._check("reviews")
        return copy.deepcopy(self.pr_reviews.get(number, []))

    def _id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _user(self) -> dict[str, Any]:
        return {"id": self.account[0], "login": self.account[1]}

    def create_review(
        self, number: int, commit_id: str, body: str, comments: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        """Stores one `COMMENT` review with its inline comments and threads; returns it."""
        self._check("create_review")
        self.writes.append(("create_review", (number, commit_id, body, list(comments))))
        review_id = self._id()
        review = {
            "id": review_id,
            "user": self._user(),
            "body": body,
            "state": "COMMENTED",
            "commit_id": commit_id,
            "html_url": f"https://github.test/pull/{number}#pullrequestreview-{review_id}",
            "submitted_at": f"2026-12-01T12:00:{len(self.pr_reviews.get(number, [])):02d}Z",
        }
        self.pr_reviews.setdefault(number, []).append(review)
        for item in comments:
            comment = {
                **copy.deepcopy(item),
                "id": self._id(),
                "user": self._user(),
                "created_at": "2026-12-01T12:00:00Z",
            }
            self.inline_comments.setdefault(number, []).append(comment)
            self.threads.setdefault(number, []).append(
                {"id": f"PRRT_{comment['id']}", "resolved_by": None, "comments": [comment]}
            )
        return copy.deepcopy(review)

    def update_review_body(self, number: int, review_id: int, body: str) -> dict[str, Any] | None:
        """Replaces the body of a stored review."""
        self._check("update_review_body")
        self.writes.append(("update_review_body", (number, review_id, body)))
        for review in self.pr_reviews.get(number, []):
            if review["id"] == review_id:
                review["body"] = body
        return None

    def reply(self, number: int, comment_id: int, body: str) -> None:
        """Adds the account's reply to the thread whose first comment is `comment_id`."""
        self._check("reply")
        self.writes.append(("reply", (number, comment_id, body)))
        comment = {
            "id": self._id(),
            "user": self._user(),
            "body": body,
            "created_at": "2026-12-01T12:00:00Z",
            "in_reply_to_id": comment_id,
        }
        self.inline_comments.setdefault(number, []).append(comment)
        for item in self.threads.get(number, []):
            if item["comments"] and item["comments"][0].get("id") == comment_id:
                item["comments"].append(comment)

    def resolve_thread(self, thread_id: str) -> None:
        """Marks a thread resolved by the account."""
        self._check("resolve_thread")
        self.writes.append(("resolve_thread", (thread_id,)))
        for items in self.threads.values():
            for item in items:
                if item.get("id") == thread_id:
                    item["resolved_by"] = self.account[1]

    def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None:
        """Records a SARIF upload."""
        self._check("upload_sarif")
        self.writes.append(("upload_sarif", (commit_sha, ref, gz_b64)))
        self.sarif_uploads.append((commit_sha, ref, gz_b64))

    def get_ref(self, ref: str) -> str | None:
        """Returns the commit a ref points at, or None when it does not exist."""
        self._check("get_ref")
        return self.refs.get(ref)

    def read_blob_at(self, commit_sha: str, path: str) -> bytes | None:
        """Returns a file's content at a commit, or None when it is missing."""
        self._check("read_blob_at")
        return self.commits.get(commit_sha, (None, {}))[1].get(path)

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        """Creates a commit whose tree holds only `path`; returns its SHA."""
        self._check("create_commit")
        self.writes.append(("create_commit", (parent, path, content, message)))
        seed = f"{parent}\0{path}\0{len(self.commits)}\0".encode() + content
        sha = hashlib.sha1(seed, usedforsecurity=False).hexdigest()
        self.commits[sha] = (parent, {path: content})
        return sha

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        """Points a ref at `sha`, fast-forward only; False when the ref moved."""
        self._check("set_ref")
        self.writes.append(("set_ref", (ref, sha, create)))
        if (ref in self.refs) == create or self.commits[sha][0] != self.refs.get(ref):
            return False
        self.refs[ref] = sha
        return True

    def pulls_for_commit(self, sha: str) -> list[dict[str, Any]]:
        """Returns the pull requests listed for a commit in `commit_pulls`."""
        self._check("pulls_for_commit")
        return copy.deepcopy(self.commit_pulls.get(sha, []))

    def open_pulls(self, head: str) -> list[dict[str, Any]]:
        """Returns the open pull requests of `pulls` whose `head.label` is `head`."""
        self._check("open_pulls")
        return [
            copy.deepcopy(p)
            for p in self.pulls
            if p.get("state") == "open" and (p.get("head") or {}).get("label") == head
        ]

    def compare(self, base: str, head: str) -> dict[str, Any]:
        """Returns the compare JSON of `base...head`."""
        self._check("compare")
        return copy.deepcopy(self._compared(base, head, "compare")[0])

    def compare_diff(self, base: str, head: str) -> str:
        """Returns the diff text of `base...head`."""
        self._check("compare_diff")
        return self._compared(base, head, "compare_diff")[1]

    def _compared(self, base: str, head: str, method: str) -> tuple[dict[str, Any], str]:
        if (base, head) not in self.compares:
            message = f"FakeGitHub {method}: 404 no compare {base}...{head}"
            raise GitHubError(404, message, rate_limited=False, call=method)
        return self.compares[(base, head)]

    def run_artifacts(self, run_id: int, name: str) -> list[dict[str, Any]]:
        """Returns the listing items of a run's artifacts with `name`."""
        self._check("run_artifacts")
        return [copy.deepcopy(item) for item, _data in self.artifacts.get((run_id, name), [])]

    def download_artifact(self, artifact_id: int, max_bytes: int) -> bytes:
        """Returns at most `max_bytes + 1` bytes of an artifact's zip and records the call."""
        self._check("download_artifact")
        self.downloads.append((artifact_id, max_bytes))
        for items in self.artifacts.values():
            for item, data in items:
                if item.get("id") == artifact_id:
                    return data[: max_bytes + 1]
        message = f"FakeGitHub download_artifact: 404 no artifact {artifact_id}"
        raise GitHubError(404, message, rate_limited=False, call="download_artifact")
