"""Tests for the outside-world clients: `HttpGitHub`, `Git` and the program runners.

Every test names the AC it covers. `HttpGitHub` runs against a replaced
`urllib.request.urlopen` that answers from a script of canned responses and
records each request; `Git` runs on fake runners. No test touches the
network or starts a program.
"""

from __future__ import annotations

import base64
import email.message
import http.client
import io
import json
import os
import subprocess
import unittest
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from specone_review import specone_cli
from specone_review.errors import ReviewError
from specone_review.gitcmd import Git
from specone_review.github import (
    JOB_TOKEN_ACCOUNT,
    PER_PAGE,
    RATE_LIMIT_RETRIES,
    GitHubError,
    HttpGitHub,
)
from specone_review.specone_cli import (
    ENV_ALLOWLIST,
    Completed,
    subprocess_bytes_runner,
    subprocess_runner,
)

API = "https://api.example.test"
REPO = "owner/repo"
SHA = "c" * 40


# --- helpers -------------------------------------------------------------


def http_error(status: int, **headers: str) -> urllib.error.HTTPError:
    message = email.message.Message()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    return urllib.error.HTTPError(f"{API}/x", status, "Error", message, io.BytesIO(b"{}"))


class FakeResponse:
    def __init__(self, body: Any) -> None:
        self._data = json.dumps(body).encode()

    def __enter__(self) -> FakeResponse:  # noqa: D105
        return self

    def __exit__(self, *exc: object) -> None:  # noqa: D105
        return None

    def read(self) -> bytes:
        return self._data


class ScriptedApi:
    """A `urlopen` replacement: answers each request from `script` in order.

    Each script item is a JSON body or an exception to raise. Requests are
    recorded as (method, path after the API URL, JSON body or None).
    """

    def __init__(self, script: Sequence[Any]) -> None:
        self.script = list(script)
        self.requests: list[tuple[str, str, Any]] = []
        self.headers: list[dict[str, str]] = []

    def __call__(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
        data = request.data
        body = json.loads(data) if isinstance(data, bytes) else None
        self.requests.append((request.get_method(), request.full_url.removeprefix(API), body))
        self.headers.append(dict(request.header_items()))
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return FakeResponse(item)


class HttpCase(unittest.TestCase):
    def api(self, *script: Any) -> ScriptedApi:
        fake = ScriptedApi(script)
        self.enterContext(mock.patch("urllib.request.urlopen", fake))
        return fake

    def setUp(self) -> None:
        self.sleeps: list[float] = []

    def client(self) -> HttpGitHub:
        return HttpGitHub("tok", REPO, API + "/", sleep=self.sleeps.append)


# --- HttpGitHub: the state ref (FINDINGS-STORE-AC03, AC07) ---------------


class HttpStateRefTest(HttpCase):
    def test_FINDINGS_STORE_AC03_get_ref_returns_commit(self) -> None:
        api = self.api({"object": {"sha": SHA}})
        self.assertEqual(self.client().get_ref("refs/specone-review/state"), SHA)
        self.assertEqual(
            api.requests, [("GET", f"/repos/{REPO}/git/ref/specone-review/state", None)]
        )
        self.assertEqual(api.headers[0]["Authorization"], "Bearer tok")

    def test_FINDINGS_STORE_AC03_get_ref_missing_is_none(self) -> None:
        self.api(http_error(404))
        self.assertIsNone(self.client().get_ref("refs/specone-review/state"))

    def test_FINDINGS_STORE_AC03_get_ref_server_error_raises(self) -> None:
        self.api(*[http_error(500)] * 4)  # retried 3 times first (REVIEW-HARDEN-AC02)
        with self.assertRaises(GitHubError) as caught:
            self.client().get_ref("refs/specone-review/state")
        self.assertEqual(caught.exception.status, 500)

    def test_FINDINGS_STORE_AC03_read_blob_at_reads_git_objects(self) -> None:
        # Commit, tree and blob reads work for files over 1 MB (the contents
        # API returns no content for them).
        content = b"x" * (2 * 1024 * 1024)
        api = self.api(
            {"tree": {"sha": "t" * 40}},
            {"tree": [{"path": "other.json", "type": "blob", "sha": "o" * 40},
                      {"path": "store.json", "type": "blob", "sha": "b" * 40}]},
            {"content": base64.b64encode(content).decode(), "encoding": "base64"},
        )  # fmt: skip
        self.assertEqual(self.client().read_blob_at(SHA, "store.json"), content)
        self.assertEqual(
            [path for _method, path, _body in api.requests],
            [
                f"/repos/{REPO}/git/commits/{SHA}",
                f"/repos/{REPO}/git/trees/{'t' * 40}?recursive=1",
                f"/repos/{REPO}/git/blobs/{'b' * 40}",
            ],
        )
        self.assertNotIn("/contents/", "".join(path for _m, path, _b in api.requests))

    def test_FINDINGS_STORE_AC03_read_blob_at_missing_file_is_none(self) -> None:
        self.api({"tree": {"sha": "t" * 40}}, {"tree": []})
        self.assertIsNone(self.client().read_blob_at(SHA, "store.json"))

    def test_FINDINGS_STORE_AC03_read_blob_at_missing_commit_is_none(self) -> None:
        self.api(http_error(404))
        self.assertIsNone(self.client().read_blob_at(SHA, "store.json"))

    def test_FINDINGS_STORE_AC03_read_blob_at_server_error_raises(self) -> None:
        self.api(*[http_error(502)] * 4)  # retried 3 times first (REVIEW-HARDEN-AC02)
        with self.assertRaises(GitHubError):
            self.client().read_blob_at(SHA, "store.json")

    def test_FINDINGS_STORE_AC03_create_commit_holds_only_the_store_file(self) -> None:
        api = self.api({"sha": "b" * 40}, {"sha": "t" * 40}, {"sha": "n" * 40})
        got = self.client().create_commit(SHA, "store.json", b"{}\n", "update")
        self.assertEqual(got, "n" * 40)
        blob, tree, commit = (body for _m, _p, body in api.requests)
        self.assertEqual(base64.b64decode(blob["content"]), b"{}\n")
        self.assertEqual(
            tree,
            {"tree": [{"path": "store.json", "mode": "100644", "type": "blob", "sha": "b" * 40}]},
        )
        self.assertEqual(commit, {"message": "update", "tree": "t" * 40, "parents": [SHA]})

    def test_FINDINGS_STORE_AC03_first_commit_has_no_parent(self) -> None:
        api = self.api({"sha": "b" * 40}, {"sha": "t" * 40}, {"sha": "n" * 40})
        self.client().create_commit(None, "store.json", b"{}\n", "first")
        self.assertEqual(api.requests[2][2]["parents"], [])

    def test_FINDINGS_STORE_AC07_set_ref_creates_or_fast_forwards_never_forces(self) -> None:
        api = self.api({}, {})
        self.assertTrue(self.client().set_ref("refs/specone-review/state", SHA, create=True))
        self.assertTrue(self.client().set_ref("refs/specone-review/state", SHA, create=False))
        self.assertEqual(
            api.requests,
            [
                (
                    "POST",
                    f"/repos/{REPO}/git/refs",
                    {"ref": "refs/specone-review/state", "sha": SHA},
                ),
                (
                    "PATCH",
                    f"/repos/{REPO}/git/refs/specone-review/state",
                    {"sha": SHA, "force": False},
                ),
            ],
        )

    def test_FINDINGS_STORE_AC07_set_ref_moved_ref_is_false(self) -> None:
        for status in (409, 422):
            with self.subTest(status=status):
                self.api(http_error(status))
                self.assertFalse(self.client().set_ref("refs/x", SHA, create=False))

    def test_FINDINGS_STORE_AC07_set_ref_other_error_raises(self) -> None:
        self.api(http_error(500))
        with self.assertRaises(GitHubError):
            self.client().set_ref("refs/x", SHA, create=True)


# --- HttpGitHub: the action's account and markers (FINDINGS-STORE-AC06) --


class HttpAccountTest(HttpCase):
    def test_FINDINGS_STORE_AC06_bot_account_from_graphql_viewer(self) -> None:
        # A GitHub App installation token posts as the App: its account comes
        # from `viewer`, not from the job token's hard-coded account.
        api = self.api({"data": {"viewer": {"databaseId": 555, "login": "my-app[bot]"}}})
        self.assertEqual(self.client().bot_account(), (555, "my-app[bot]"))
        method, path, body = api.requests[0]
        self.assertEqual((method, path), ("POST", "/graphql"))
        self.assertIn("viewer", body["query"])

    def test_FINDINGS_STORE_AC06_bot_account_falls_back_to_job_token_account(self) -> None:
        cases = {
            "forbidden": http_error(403),
            "graphql error": {"errors": [{"message": "Resource not accessible"}]},
            "no database id": {"data": {"viewer": {"databaseId": None, "login": "x"}}},
        }
        for name, answer in cases.items():
            with self.subTest(name):
                self.api(answer)
                self.assertEqual(self.client().bot_account(), JOB_TOKEN_ACCOUNT)

    def test_FINDINGS_STORE_AC06_bot_account_rate_limit_or_server_error_raises(self) -> None:
        cases = {
            "rate limit": [http_error(403, x_ratelimit_remaining="0")] * (RATE_LIMIT_RETRIES + 1),
            # A server error is retried 3 times first (REVIEW-HARDEN-AC02).
            "server error": [http_error(500)] * 4,
        }
        for name, errors in cases.items():
            with self.subTest(name):
                self.api(*errors)
                with self.assertRaises(GitHubError):
                    self.client().bot_account()

    def test_FINDINGS_STORE_AC06_comments_read_across_pages(self) -> None:
        first = [{"id": n} for n in range(PER_PAGE)]
        api = self.api(first, [{"id": 999}], [{"id": 1}])
        self.assertEqual(len(self.client().issue_comments(7)), PER_PAGE + 1)
        self.assertEqual(self.client().review_comments(7), [{"id": 1}])
        self.assertEqual(
            [path for _m, path, _b in api.requests],
            [
                f"/repos/{REPO}/issues/7/comments?per_page={PER_PAGE}&page=1",
                f"/repos/{REPO}/issues/7/comments?per_page={PER_PAGE}&page=2",
                f"/repos/{REPO}/pulls/7/comments?per_page={PER_PAGE}&page=1",
            ],
        )


# --- HttpGitHub: threads and permissions (FINDINGS-STORE-AC04) -----------


def thread_node(
    resolved: bool, *, author: dict[str, Any] | None, node_id: str = "PRRT_1"
) -> dict[str, Any]:
    comment = {"databaseId": 11, "body": "b", "createdAt": "2026-12-01T10:00:00Z", "author": author}
    return {
        "id": node_id,
        "isResolved": resolved,
        "resolvedBy": {"login": "wendy"} if resolved else None,
        "comments": {"nodes": [comment]},
    }


def threads_page(nodes: list[dict[str, Any]], cursor: str | None) -> dict[str, Any]:
    info = {"hasNextPage": cursor is not None, "endCursor": cursor}
    page = {"pageInfo": info, "nodes": nodes}
    return {"data": {"repository": {"pullRequest": {"reviewThreads": page}}}}


class HttpThreadsTest(HttpCase):
    def test_FINDINGS_STORE_AC04_review_threads_across_pages(self) -> None:
        api = self.api(
            threads_page([thread_node(True, author={"login": "bot", "databaseId": 9})], "c1"),
            threads_page([thread_node(False, author=None, node_id="PRRT_2")], None),
        )
        got = self.client().review_threads(7)
        self.assertEqual(
            got,
            [
                {
                    "id": "PRRT_1",
                    "resolved_by": "wendy",
                    "comments": [
                        {
                            "id": 11,
                            "user": {"id": 9, "login": "bot"},
                            "body": "b",
                            "created_at": "2026-12-01T10:00:00Z",
                        }
                    ],
                },
                {
                    "id": "PRRT_2",
                    "resolved_by": None,
                    "comments": [
                        {
                            "id": 11,
                            "user": {"id": None, "login": None},
                            "body": "b",
                            "created_at": "2026-12-01T10:00:00Z",
                        }
                    ],
                },
            ],
        )
        variables = [body["variables"] for _m, _p, body in api.requests]
        self.assertEqual([v["after"] for v in variables], [None, "c1"])
        self.assertEqual(variables[0]["owner"], "owner")
        self.assertEqual(variables[0]["name"], "repo")

    def test_FINDINGS_STORE_AC04_review_threads_graphql_error_raises(self) -> None:
        self.api({"errors": [{"message": "bad"}]})
        with self.assertRaises(GitHubError):
            self.client().review_threads(7)

    def test_FINDINGS_STORE_AC04_permission_of_user(self) -> None:
        self.api({"permission": "write"}, http_error(404))
        self.assertEqual(self.client().permission("wendy"), "write")
        self.assertEqual(self.client().permission("nobody"), "none")

    def test_FINDINGS_STORE_AC04_permission_server_error_raises(self) -> None:
        self.api(*[http_error(500)] * 4)  # retried 3 times first (REVIEW-HARDEN-AC02)
        with self.assertRaises(GitHubError):
            self.client().permission("wendy")


# --- HttpGitHub: errors are named, never tracebacks (ACTION-IO-AC07) -----


class HttpErrorTest(HttpCase):
    def test_ACTION_IO_AC07_forbidden_403_is_not_a_rate_limit(self) -> None:
        self.api(http_error(403))
        with self.assertRaises(GitHubError) as caught:
            self.client().get_ref("refs/x")
        self.assertTrue(caught.exception.is_forbidden)

    def test_ACTION_IO_AC07_rate_limited_403_and_429_are_not_forbidden(self) -> None:
        for error in (
            http_error(403, x_ratelimit_remaining="0"),
            http_error(429, retry_after="5"),
        ):
            with self.subTest(status=error.code):
                self.api(*[error] * (RATE_LIMIT_RETRIES + 1))
                with self.assertRaises(GitHubError) as caught:
                    self.client().get_ref("refs/x")
                self.assertTrue(caught.exception.rate_limited)
                self.assertFalse(caught.exception.is_forbidden)

    def test_ACTION_IO_AC07_network_error_and_timeout_are_github_errors(self) -> None:
        for error in (urllib.error.URLError("no route"), TimeoutError("timed out")):
            with self.subTest(error=type(error).__name__):
                self.api(*[error] * 4)  # retried 3 times first (REVIEW-HARDEN-AC02)
                with self.assertRaises(GitHubError) as caught:
                    self.client().get_ref("refs/x")
                self.assertEqual(caught.exception.status, 0)
                self.assertFalse(caught.exception.rate_limited)
                self.assertIn("no response", str(caught.exception))


# --- Git on fake runners (REVIEW-MAP-AC01) -------------------------------


class RecordingRunner:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float) -> Completed:
        self.calls.append(list(argv))
        return Completed(self.returncode, self.stdout, "boom")


class BytesRecorder:
    def __init__(self, stdout: bytes, returncode: int = 0, check: bytes = b"") -> None:
        self.stdout = stdout
        self.returncode = returncode
        self.check = check  # the `--batch-check` reply (REVIEW-HARDEN-AC07)
        self.stdin: list[bytes] = []

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout: float, stdin: bytes
    ) -> tuple[int, bytes]:
        self.stdin.append(stdin)
        return self.returncode, self.check if argv[-1] == "--batch-check" else self.stdout


def refuse_bytes(
    argv: Sequence[str], *, cwd: Path, timeout: float, stdin: bytes
) -> tuple[int, bytes]:
    raise AssertionError("no program expected")


class GitTest(unittest.TestCase):
    def git(self, runner: RecordingRunner, bytes_runner: Any = refuse_bytes) -> Git:
        return Git(Path("/repo"), runner=runner, bytes_runner=bytes_runner)

    def test_REVIEW_MAP_AC01_git_commands_print_paths_unquoted(self) -> None:
        runner = RecordingRunner("m" * 40 + "\n")
        diffs: list[list[str]] = []

        def bytes_runner(
            argv: Sequence[str], *, cwd: Path, timeout: float, stdin: bytes
        ) -> tuple[int, bytes]:
            diffs.append(list(argv))
            return 0, b"diff --git a/x b/x\n"

        git = self.git(runner, bytes_runner)
        git.fetch("a" * 40, "b" * 40)
        self.assertEqual(git.merge_base("a", "b"), "m" * 40)
        self.assertEqual(git.diff("a", "b"), "diff --git a/x b/x\n")
        for argv in [*runner.calls, *diffs]:
            self.assertEqual(argv[:3], ["git", "-c", "core.quotePath=false"])
        self.assertEqual(
            runner.calls[0][3:], ["fetch", "--no-tags", "--quiet", "origin", "a" * 40, "b" * 40]
        )
        self.assertEqual(runner.calls[1][3:], ["merge-base", "a", "b"])
        diff = diffs[0][3:]
        for flag in ("--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/"):
            self.assertIn(flag, diff)
        # SECRET-LIST-AC07: the pull request's `.gitattributes` cannot make it binary.
        self.assertIn("--text", diff)

    def test_REVIEW_MAP_AC01_git_failure_is_review_error(self) -> None:
        with self.assertRaisesRegex(ReviewError, "git merge-base failed: boom"):
            self.git(RecordingRunner(returncode=128)).merge_base("a", "b")
        with self.assertRaisesRegex(ReviewError, "git diff failed"):
            self.git(RecordingRunner(), BytesRecorder(b"", returncode=128)).diff("a", "b")

    def test_REVIEW_MAP_AC01_tree_lists_entries_with_any_path(self) -> None:
        out = "100644 blob aaa\tsrc/caf\u00e9 b/x.py\x00120000 blob bbb\tlink\x00"
        got = list(self.git(RecordingRunner(out)).tree("HEAD"))
        self.assertEqual(
            got, [("100644", "aaa", "src/caf\u00e9 b/x.py"), ("120000", "bbb", "link")]
        )

    def test_REVIEW_MAP_AC01_blobs_read_through_injected_runner(self) -> None:
        out = b"s1 blob 3\nabc\ns2 blob 0\n\n"
        runner = BytesRecorder(out, check=b"s1 blob 3\ns2 blob 0\n")
        got = list(self.git(RecordingRunner(), runner).blobs(["s1", "s2"]))
        self.assertEqual(got, [b"abc", b""])
        # Sizes first, then the contents (REVIEW-HARDEN-AC07).
        self.assertEqual(runner.stdin, [b"s1\ns2\n", b"s1\ns2\n"])

    def test_REVIEW_MAP_AC01_blobs_of_nothing_starts_nothing(self) -> None:
        self.assertEqual(list(self.git(RecordingRunner()).blobs([])), [])

    def test_REVIEW_MAP_AC01_blobs_failure_is_review_error(self) -> None:
        git = self.git(RecordingRunner(), BytesRecorder(b"", returncode=1))
        with self.assertRaises(ReviewError):
            list(git.blobs(["s1"]))


# --- Program runners: no secret reaches specone or git (ACTION-IO-AC01) ----


SECRETS = {
    "SPECONE_REVIEW_API_KEY": "sk-secret",
    "SPECONE_REVIEW_GITHUB_TOKEN": "ghs-secret",
    "GITHUB_TOKEN": "ghs-job",
}
ALLOWED = {
    "PATH": "/bin",
    "HOME": "/home/u",
    "SYSTEMROOT": "C:\\Windows",
    "TEMP": "C:\\Temp",
    "TMP": "C:\\Temp",
    "USERPROFILE": "C:\\Users\\u",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
}


class RunnerEnvTest(unittest.TestCase):
    def run_with(self, call: Any) -> dict[str, str]:
        done = subprocess.CompletedProcess(["x"], 0, stdout="", stderr="")
        fake_run = mock.Mock(return_value=done)
        with (
            mock.patch.dict(os.environ, {**SECRETS, **ALLOWED}, clear=True),
            mock.patch("subprocess.run", fake_run),
            # Program lookup has its own tests (resolve_exe); these check the env.
            mock.patch.object(specone_cli, "WINDOWS", False),
        ):
            call()
        env: dict[str, str] = fake_run.call_args.kwargs["env"]
        return env

    def test_ACTION_IO_AC01_runner_passes_windows_vars_and_no_secret(self) -> None:
        env = self.run_with(lambda: subprocess_runner(["git"], cwd=Path("."), timeout=1))
        # FORK-SECURITY-AC05 adds the constant that keeps a Python specone from writing caches.
        self.assertEqual(env, {**ALLOWED, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(set(ENV_ALLOWLIST), set(ALLOWED))

    def test_ACTION_IO_AC01_bytes_runner_passes_no_secret(self) -> None:
        env = self.run_with(
            lambda: subprocess_bytes_runner(["git"], cwd=Path("."), timeout=1, stdin=b"")
        )
        self.assertEqual(env, {**ALLOWED, "PYTHONDONTWRITEBYTECODE": "1"})
        for value in SECRETS.values():
            self.assertNotIn(value, env.values())


if __name__ == "__main__":
    unittest.main()


# --- HttpGitHub: refusals, cut-off replies (FINDINGS-STORE-AC06, PARTIAL-RUNS-AC02) ---


class HttpAccountRefusalTest(HttpCase):
    def test_FINDINGS_STORE_AC06_bot_account_other_graphql_error_raises(self) -> None:
        # Only a refusal falls back to github-actions[bot]; an outage must not
        # widen whose markers are trusted.
        self.api({"errors": [{"type": "INTERNAL", "message": "Something went wrong"}]})
        with self.assertRaises(GitHubError):
            self.client().bot_account()

    def test_FINDINGS_STORE_AC06_bot_account_forbidden_type_falls_back(self) -> None:
        self.api({"errors": [{"type": "FORBIDDEN", "message": "no"}]})
        self.assertEqual(self.client().bot_account(), JOB_TOKEN_ACCOUNT)


class RawResponse(FakeResponse):
    def __init__(self, data: bytes) -> None:
        self._data = data


class HttpCutOffTest(unittest.TestCase):
    def call(self, outcome: Any) -> GitHubError:
        def urlopen(request: urllib.request.Request, timeout: float) -> Any:
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        self.enterContext(mock.patch("urllib.request.urlopen", urlopen))
        with self.assertRaises(GitHubError) as caught:
            HttpGitHub("tok", REPO, API, sleep=lambda _s: None).get_ref("refs/x")
        return caught.exception

    def test_PARTIAL_RUNS_AC02_cut_off_or_bad_reply_is_a_github_error(self) -> None:
        cases: dict[str, Any] = {
            "incomplete read": http.client.IncompleteRead(b"{"),
            "bad status line": http.client.BadStatusLine("x"),
            "reset": ConnectionResetError("reset"),
            "not json": RawResponse(b"<html>"),
        }
        for name, outcome in cases.items():
            with self.subTest(name):
                err = self.call(outcome)
                self.assertEqual(err.status, 0)
                self.assertFalse(err.rate_limited)
                self.assertEqual(err.call, "GET /git/ref/x")
