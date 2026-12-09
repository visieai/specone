"""The GitHub seam: `GitHubClient`, `GitHubError` and `HttpGitHub`.

R1 holds the calls the findings store needs: git data for the state ref,
the action's account, permissions, comments and review threads. Later
releases add the pull request and review writes (review/ARCHITECTURE.md,
GitHub client). Tests use `github_fake.FakeGitHub`.
"""

from __future__ import annotations

import base64
import http.client
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Protocol

TIMEOUT_S = 30.0
RATE_LIMIT_RETRIES = 3
"""Retries of a rate-limited call (PARTIAL-RUNS-AC02)."""
RATE_LIMIT_WAIT_S = 60.0
"""Wait before a retry when a rate-limited reply has no `retry-after`."""
MAX_RETRY_AFTER_S = 300.0
"""The longest wait before a retry, whatever `retry-after` says (PARTIAL-RUNS-AC02)."""
PER_PAGE = 100
ERROR_BODY_BYTES = 64 * 1024
DIFF_MEDIA_TYPE = "application/vnd.github.diff"
"""`Accept` for the unified diff of a compare (FORK-PUBLISH-AC02)."""
_JSON_MEDIA_TYPE = "application/vnd.github+json"
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
"""Error body read to spot a secondary rate limit; the rest is ignored."""
_SECONDARY = "secondary rate limit"
# Used only when GraphQL `viewer` cannot be read: the job token posts as github-actions[bot].
JOB_TOKEN_ACCOUNT = (41898282, "github-actions[bot]")
_VIEWER_QUERY = "query { viewer { databaseId login } }"
_RESOLVE_QUERY = """
mutation($id: ID!) {
  resolveReviewThread(input: {threadId: $id}) { thread { id isResolved } }
}
"""
REVIEW_EVENT = "COMMENT"
"""The only review event the action sends (REVIEW-PUBLISH-AC01, FORK-SECURITY-AC06)."""
_REFUSED_LOWER = ("forbidden", "resource not accessible")
"""How a GraphQL refusal of `viewer` reads; any other GraphQL error is raised."""
_THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id
          isResolved
          resolvedBy { login }
          comments(first: 100) {
            nodes {
              databaseId body createdAt
              author { login ... on User { databaseId } ... on Bot { databaseId } }
            }
          }
        }
      }
    }
  }
}
"""


class GitHubError(Exception):
    """A GitHub API call failed.

    Attributes:
        status: The HTTP status.
        rate_limited: Whether a 403 or 429 was a rate limit (PARTIAL-RUNS), not
            a token without access (ACTION-IO-AC07).
        call: The failed call as `<METHOD> <path>`, the path relative to the
            repository, such as `POST /git/commits`; empty when unknown.
    """

    def __init__(self, status: int, message: str, *, rate_limited: bool, call: str = "") -> None:
        """Creates the error."""
        super().__init__(message)
        self.status = status
        self.rate_limited = rate_limited
        self.call = call

    @property
    def is_forbidden(self) -> bool:
        """Whether the token may not do this (a 403 that is not a rate limit)."""
        return self.status == 403 and not self.rate_limited


class GitHubClient(Protocol):
    """The GitHub calls specone-review makes; every write is one call at a time.

    Comments are GitHub comment objects with at least `id`, `user.id`,
    `user.login`, `body` and `created_at`.
    """

    def bot_account(self) -> tuple[int, str]:
        """Returns the user ID and login of the account the token posts as."""

    def permission(self, user: str) -> str:
        """Returns a user's permission on the repository ("none" when they have none)."""

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the conversation comments of a pull request."""

    def review_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the inline review comments of a pull request."""

    def review_threads(self, number: int) -> list[dict[str, Any]]:
        """Returns the review threads of a pull request.

        Each is `{"id": node ID, "resolved_by": login or None, "comments":
        [comment, ...]}`, the first comment being the one that opened the thread.
        """

    def reviews(self, number: int) -> list[dict[str, Any]]:
        """Returns the reviews of a pull request, oldest first (REVIEW-PUBLISH-AC04)."""

    def create_review(
        self, number: int, commit_id: str, body: str, comments: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        """Creates one review with event `COMMENT` and its inline comments (REVIEW-PUBLISH-AC01).

        There is no event parameter: the action never approves or requests
        changes. Returns the review (`id`, `html_url`).
        """

    def update_review_body(self, number: int, review_id: int, body: str) -> dict[str, Any] | None:
        """Replaces the body of a review (REVIEW-PUBLISH-AC04); returns nothing to rely on.

        The type allows a client to return the updated review; callers use
        the link they already have.
        """

    def reply(self, number: int, comment_id: int, body: str) -> None:
        """Replies to the review thread of an inline comment (REVIEW-PUBLISH-AC05)."""

    def resolve_thread(self, thread_id: str) -> None:
        """Resolves a review thread (REVIEW-PUBLISH-AC05)."""

    def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None:
        """Uploads a gzipped, base64 SARIF file to code scanning (REVIEW-PUBLISH-AC06)."""

    def get_ref(self, ref: str) -> str | None:
        """Returns the commit a ref points at, or None when it does not exist."""

    def read_blob_at(self, commit_sha: str, path: str) -> bytes | None:
        """Returns a file's content at a commit, or None when it is missing."""

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        """Creates a commit whose tree holds only `path`; returns its SHA."""

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        """Points a ref at `sha`, fast-forward only; False when the ref moved."""

    def pulls_for_commit(self, sha: str) -> list[dict[str, Any]]:
        """Returns the pull requests whose head includes a commit (FORK-PUBLISH-AC01)."""

    def open_pulls(self, head: str) -> list[dict[str, Any]]:
        """Returns the open pull requests whose head is `owner:branch` (FORK-PUBLISH-AC01)."""

    def compare(self, base: str, head: str) -> dict[str, Any]:
        """Returns the three-dot compare of two commits (FORK-PUBLISH-AC02)."""

    def compare_diff(self, base: str, head: str) -> str:
        """Returns the unified diff of the three-dot compare (FORK-PUBLISH-AC02)."""

    def run_artifacts(self, run_id: int, name: str) -> list[dict[str, Any]]:
        """Returns a workflow run's artifacts with a name (FORK-PUBLISH-AC03)."""

    def download_artifact(self, artifact_id: int, max_bytes: int) -> bytes:
        """Returns an artifact's zip, read up to `max_bytes + 1` bytes (FORK-PUBLISH-AC03)."""


class HttpGitHub:
    """`GitHubClient` over the REST API with `urllib`.

    A rate-limited call is retried up to 3 times after `retry-after` seconds
    (60 when absent, at most 300); calls are made one at a time (PARTIAL-RUNS-AC02).
    """

    def __init__(
        self,
        token: str,
        repo: str,
        api_url: str = "https://api.github.com",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Creates the client.

        Args:
            token: The `github-token` input.
            repo: `owner/name`.
            api_url: `GITHUB_API_URL` (differs on GitHub Enterprise Server).
            sleep: Waits the given seconds (injected in tests).
        """
        self._token = token
        self._api = api_url.rstrip("/")
        self._repo = repo
        self._sleep = sleep

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        query: Mapping[str, str] | None = None,
        accept: str = _JSON_MEDIA_TYPE,
        raw: bool = False,
    ) -> Any:
        return self._api_request(
            method, f"/repos/{self._repo}{path}", body, query=query, accept=accept, raw=raw
        )

    def _api_request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        query: Mapping[str, str] | None = None,
        accept: str = _JSON_MEDIA_TYPE,
        raw: bool = False,
    ) -> Any:
        """Sends one API call, retrying a rate limit.

        Args:
            method: The HTTP method.
            path: The path under the API URL; may hold a query already.
            body: The JSON body, if any.
            query: Query parameters, URL-encoded and added to `path`.
            accept: The `Accept` media type.
            raw: Return the body as text instead of parsed JSON.

        Returns:
            The parsed JSON reply, or its text with `raw`.

        Raises:
            GitHubError: The call failed, or is still rate limited after the retries.
        """
        call = f"{method} {path.removeprefix(f'/repos/{self._repo}').split('?', 1)[0]}"
        url = self._api + urllib.parse.quote(path, safe="/?=&")
        if query:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
        request = self._authorized(
            urllib.request.Request(  # noqa: S310 - https URL from GITHUB_API_URL
                url,
                data=None if body is None else json.dumps(body).encode(),
                method=method,
                headers={**self._headers(), "Accept": accept},
            )
        )
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
                    data = response.read()
                    return data.decode("utf-8", "replace") if raw else json.loads(data or b"null")
            except urllib.error.HTTPError as err:
                limited = _rate_limited(err)
                retry_after = err.headers.get("retry-after") if limited else None
                err.close()
                if not limited or attempt == RATE_LIMIT_RETRIES:
                    message = f"GitHub {method} {path}: {err.code} {err.reason}"
                    raise GitHubError(err.code, message, rate_limited=limited, call=call) from None
                self._sleep(_wait(retry_after))
            except (OSError, http.client.HTTPException) as err:
                # URLError and TimeoutError are OSErrors; a connection reset or
                # cut off while the body is read is an OSError or an
                # `IncompleteRead`/`BadStatusLine` (HTTPException).
                message = f"GitHub {method} {path}: no response ({err!r})"
                raise GitHubError(0, message, rate_limited=False, call=call) from None
            except ValueError:
                message = f"GitHub {method} {path}: the reply is not JSON"
                raise GitHubError(0, message, rate_limited=False, call=call) from None
        raise AssertionError("unreachable")  # pragma: no cover

    def _headers(self) -> dict[str, str]:
        """Returns the headers of every call except `Authorization` (`_authorized`)."""
        return {
            "Accept": _JSON_MEDIA_TYPE,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "specone-review",
        }

    def _authorized(self, request: urllib.request.Request) -> urllib.request.Request:
        """Adds the token as an unredirected header: urllib never sends it to a redirect target."""
        request.add_unredirected_header("Authorization", f"Bearer {self._token}")
        return request

    def _graphql(self, query: str, variables: dict[str, Any] | None = None) -> Any:
        """Runs a GraphQL query; a `RATE_LIMITED` error is retried like a REST rate limit."""
        body = {"query": query, "variables": variables or {}}
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            data = self._api_request("POST", "/graphql", body)
            if isinstance(data, dict) and not data.get("errors") and data.get("data"):
                return data["data"]
            errors = data.get("errors") if isinstance(data, dict) else data
            limited = isinstance(errors, list) and any(
                isinstance(e, dict) and e.get("type") == "RATE_LIMITED" for e in errors
            )
            if not limited or attempt == RATE_LIMIT_RETRIES:
                message = f"GitHub GraphQL: {errors}"
                raise GitHubError(200, message, rate_limited=limited, call="POST /graphql")
            self._sleep(RATE_LIMIT_WAIT_S)
        raise AssertionError("unreachable")  # pragma: no cover

    def get_ref(self, ref: str) -> str | None:
        """Returns the commit a ref points at, or None when it does not exist."""
        try:
            data = self._request("GET", f"/git/ref/{ref.removeprefix('refs/')}")
        except GitHubError as err:
            if err.status == 404:
                return None
            raise
        return str(data["object"]["sha"])

    def read_blob_at(self, commit_sha: str, path: str) -> bytes | None:
        """Returns a file's content at a commit, or None when it is missing.

        Reads git objects (commit, tree, blob), which work up to 100 MB; the
        contents API returns no content for files over 1 MB.
        """
        try:
            commit = self._request("GET", f"/git/commits/{commit_sha}")
            tree = self._request("GET", f"/git/trees/{commit['tree']['sha']}?recursive=1")
        except GitHubError as err:
            if err.status == 404:
                return None
            raise
        for entry in tree["tree"]:
            if entry["path"] == path and entry["type"] == "blob":
                blob = self._request("GET", f"/git/blobs/{entry['sha']}")
                return base64.b64decode(blob["content"])
        return None

    def create_commit(self, parent: str | None, path: str, content: bytes, message: str) -> str:
        """Creates a commit whose tree holds only `path`; returns its SHA."""
        blob = self._request(
            "POST",
            "/git/blobs",
            {"content": base64.b64encode(content).decode(), "encoding": "base64"},
        )
        entry = {"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]}
        tree = self._request("POST", "/git/trees", {"tree": [entry]})
        parents = [] if parent is None else [parent]
        commit = self._request(
            "POST", "/git/commits", {"message": message, "tree": tree["sha"], "parents": parents}
        )
        return str(commit["sha"])

    def set_ref(self, ref: str, sha: str, create: bool) -> bool:
        """Points a ref at `sha`, fast-forward only; False when the ref moved."""
        try:
            if create:
                self._request("POST", "/git/refs", {"ref": ref, "sha": sha})
            else:
                path = f"/git/refs/{ref.removeprefix('refs/')}"
                self._request("PATCH", path, {"sha": sha, "force": False})
        except GitHubError as err:
            if err.status in (409, 422):
                return False
            raise
        return True

    def bot_account(self) -> tuple[int, str]:
        """Returns the user ID and login of the account the token posts as.

        GraphQL `viewer` answers for a personal token, a GitHub App
        installation token and the job token alike. Only when it is refused
        (a 403, a GraphQL `FORBIDDEN` or "Resource not accessible" error) or
        answers without an account is the job token's account
        `github-actions[bot]` assumed. Every other error is raised, so a
        passing outage never widens whose markers are trusted to every
        workflow that posts as `github-actions[bot]` (FINDINGS-STORE-AC06).
        """
        try:
            viewer = self._graphql(_VIEWER_QUERY)["viewer"]
            return int(viewer["databaseId"]), str(viewer["login"])
        except GitHubError as err:
            refused = err.status == 403 or (
                err.status == 200 and any(word in str(err).lower() for word in _REFUSED_LOWER)
            )
            if err.rate_limited or not refused:
                raise
        except (KeyError, TypeError, ValueError):
            pass
        return JOB_TOKEN_ACCOUNT

    def permission(self, user: str) -> str:
        """Returns a user's permission on the repository ("none" when they have none)."""
        try:
            data = self._request("GET", f"/collaborators/{user}/permission")
        except GitHubError as err:
            if err.status == 404:
                return "none"
            raise
        return str(data["permission"])

    def _paged(self, path: str, query: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            pages = {**(query or {}), "per_page": str(PER_PAGE), "page": str(page)}
            batch = self._request("GET", path, query=pages)
            items += batch
            if len(batch) < PER_PAGE:
                return items
            page += 1

    def issue_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the conversation comments of a pull request."""
        return self._paged(f"/issues/{number}/comments")

    def review_comments(self, number: int) -> list[dict[str, Any]]:
        """Returns the inline review comments of a pull request."""
        return self._paged(f"/pulls/{number}/comments")

    def review_threads(self, number: int) -> list[dict[str, Any]]:
        """Returns the review threads of a pull request (GraphQL)."""
        owner, name = self._repo.split("/", 1)
        threads: list[dict[str, Any]] = []
        after: str | None = None
        while True:
            variables = {"owner": owner, "name": name, "number": number, "after": after}
            data = self._graphql(_THREADS_QUERY, variables)
            page = data["repository"]["pullRequest"]["reviewThreads"]
            threads += [_thread(node) for node in page["nodes"]]
            if not page["pageInfo"]["hasNextPage"]:
                return threads
            after = page["pageInfo"]["endCursor"]

    def reviews(self, number: int) -> list[dict[str, Any]]:
        """Returns the reviews of a pull request, oldest first (all pages)."""
        return self._paged(f"/pulls/{number}/reviews")

    def create_review(
        self, number: int, commit_id: str, body: str, comments: Sequence[dict[str, Any]]
    ) -> dict[str, Any]:
        """Creates one review with event `COMMENT`; the event is fixed here, never passed."""
        review = {
            "commit_id": commit_id,
            "body": body,
            "event": REVIEW_EVENT,
            "comments": list(comments),
        }
        data: dict[str, Any] = self._request("POST", f"/pulls/{number}/reviews", review)
        return data

    def update_review_body(self, number: int, review_id: int, body: str) -> dict[str, Any] | None:
        """Replaces the body of a review (`PUT /pulls/{n}/reviews/{id}`); returns None."""
        self._request("PUT", f"/pulls/{number}/reviews/{review_id}", {"body": body})
        return None

    def reply(self, number: int, comment_id: int, body: str) -> None:
        """Replies to an inline comment's thread (`POST .../comments/{id}/replies`)."""
        self._request("POST", f"/pulls/{number}/comments/{comment_id}/replies", {"body": body})

    def resolve_thread(self, thread_id: str) -> None:
        """Resolves a review thread (GraphQL `resolveReviewThread`)."""
        self._graphql(_RESOLVE_QUERY, {"id": thread_id})

    def upload_sarif(self, commit_sha: str, ref: str, gz_b64: str) -> None:
        """Uploads a SARIF file to code scanning (`POST /code-scanning/sarifs`)."""
        self._request(
            "POST", "/code-scanning/sarifs", {"commit_sha": commit_sha, "ref": ref, "sarif": gz_b64}
        )

    def pulls_for_commit(self, sha: str) -> list[dict[str, Any]]:
        """Returns the pull requests whose head includes a commit (all pages)."""
        return self._paged(f"/commits/{sha}/pulls")

    def open_pulls(self, head: str) -> list[dict[str, Any]]:
        """Returns the open pull requests whose head is `owner:branch` (all pages)."""
        return self._paged("/pulls", {"state": "open", "head": head})

    def compare(self, base: str, head: str) -> dict[str, Any]:
        """Returns the three-dot compare of two commits (merge base, commits)."""
        data: dict[str, Any] = self._request("GET", f"/compare/{base}...{head}")
        return data

    def compare_diff(self, base: str, head: str) -> str:
        """Returns the unified diff of the three-dot compare.

        GitHub refuses a diff over its size limit; the caller turns a 406 or
        422 into "compare diff too large" (FORK-PUBLISH-AC02).
        """
        text: str = self._request(
            "GET", f"/compare/{base}...{head}", accept=DIFF_MEDIA_TYPE, raw=True
        )
        return text

    def run_artifacts(self, run_id: int, name: str) -> list[dict[str, Any]]:
        """Returns a workflow run's artifacts with a name (the listing's `artifacts`)."""
        data = self._request(
            "GET",
            f"/actions/runs/{run_id}/artifacts",
            query={"name": name, "per_page": str(PER_PAGE)},
        )
        items = data.get("artifacts") if isinstance(data, dict) else None
        return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []

    def download_artifact(self, artifact_id: int, max_bytes: int) -> bytes:
        """Returns an artifact's zip, read up to `max_bytes + 1` bytes.

        The API answers with a 302 to a signed storage URL. Redirects are
        not followed by urllib: the `Location` must be `https://` and is
        fetched without the `Authorization` header, so the token never
        leaves the API host (FORK-PUBLISH-AC03). A rate limit is retried
        and marked like every other call.

        Raises:
            GitHubError: The call failed, the `Location` is not `https://`,
                or the call is still rate limited after the retries.
        """
        path = f"/repos/{self._repo}/actions/artifacts/{artifact_id}/zip"
        call = f"GET /actions/artifacts/{artifact_id}/zip"
        request = self._authorized(
            urllib.request.Request(  # noqa: S310 - https URL from GITHUB_API_URL
                self._api + urllib.parse.quote(path), method="GET", headers=self._headers()
            )
        )
        opener = urllib.request.build_opener(_NoRedirect)
        for attempt in range(RATE_LIMIT_RETRIES + 1):
            try:
                with opener.open(request, timeout=TIMEOUT_S) as response:
                    return bytes(response.read(max_bytes + 1))
            except urllib.error.HTTPError as err:
                redirect = err.code in _REDIRECTS
                location = err.headers.get("Location") if redirect else None
                limited = not redirect and _rate_limited(err)
                retry_after = err.headers.get("retry-after") if limited else None
                err.close()
                if redirect:
                    return self._download_location(location, max_bytes, call)
                if not limited or attempt == RATE_LIMIT_RETRIES:
                    message = f"GitHub GET {path}: {err.code} {err.reason}"
                    raise GitHubError(err.code, message, rate_limited=limited, call=call) from None
                self._sleep(_wait(retry_after))
            except (urllib.error.URLError, TimeoutError) as err:
                message = f"GitHub GET {path}: no response ({err})"
                raise GitHubError(0, message, rate_limited=False, call=call) from None
        raise AssertionError("unreachable")  # pragma: no cover

    def _download_location(self, location: str | None, max_bytes: int, call: str) -> bytes:
        """Fetches a redirect target without the token; only `https://` is allowed."""
        if not location or urllib.parse.urlsplit(location).scheme != "https":
            message = "GitHub artifact download: redirect to a non-https URL refused"
            raise GitHubError(0, message, rate_limited=False, call=call)
        request = urllib.request.Request(  # noqa: S310 - scheme checked above
            location, method="GET", headers={"User-Agent": "specone-review"}
        )
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=TIMEOUT_S) as response:
                return bytes(response.read(max_bytes + 1))
        except urllib.error.HTTPError as err:
            err.close()
            message = f"GitHub artifact download: {err.code} {err.reason}"
            raise GitHubError(err.code, message, rate_limited=False, call=call) from None
        except (urllib.error.URLError, TimeoutError) as err:
            message = f"GitHub artifact download: no response ({err})"
            raise GitHubError(0, message, rate_limited=False, call=call) from None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Makes urllib raise `HTTPError` for a redirect instead of following it."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        """Follows nothing: the caller checks and fetches the `Location` itself."""
        return None


def _rate_limited(err: urllib.error.HTTPError) -> bool:
    """Whether a 403 or 429 is a rate limit rather than a refusal (PARTIAL-RUNS-AC02)."""
    return err.code in (403, 429) and (
        err.headers.get("x-ratelimit-remaining") == "0"
        or "retry-after" in err.headers
        or _SECONDARY in _error_body(err)
    )


def _wait(retry_after: str | None) -> float:
    """Returns `retry-after` as seconds, at most 300.

    60 when absent, not a number, not finite or negative.
    """
    try:
        seconds = float(retry_after) if retry_after is not None else RATE_LIMIT_WAIT_S
    except ValueError:
        return RATE_LIMIT_WAIT_S
    if not math.isfinite(seconds) or seconds < 0:
        return RATE_LIMIT_WAIT_S
    return min(seconds, MAX_RETRY_AFTER_S)


def _error_body(err: urllib.error.HTTPError) -> str:
    """Returns the start of an error reply's body, lower case; "" when it cannot be read.

    A secondary rate limit may come without `retry-after` and without
    `x-ratelimit-remaining: 0`; its body names it (PARTIAL-RUNS-AC02).
    """
    try:
        return err.read(ERROR_BODY_BYTES).decode("utf-8", "replace").lower()
    except (OSError, ValueError, AttributeError):
        return ""


def _thread(node: dict[str, Any]) -> dict[str, Any]:
    """Turns a GraphQL review thread into the `review_threads` item shape."""
    resolver = node.get("resolvedBy") if node.get("isResolved") else None
    comments = [
        {
            "id": comment["databaseId"],
            "user": {
                "id": (comment.get("author") or {}).get("databaseId"),
                "login": (comment.get("author") or {}).get("login"),
            },
            "body": comment["body"],
            "created_at": comment["createdAt"],
        }
        for comment in node["comments"]["nodes"]
    ]
    return {
        "id": node.get("id"),
        "resolved_by": resolver["login"] if resolver else None,
        "comments": comments,
    }
