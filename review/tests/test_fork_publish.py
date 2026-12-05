"""Tests for the trusted publish job of fork pull requests (spec: FORK-PUBLISH).

Every test names the AC it covers. Outside effects go through fakes:
`FakeGitHub`, `RecordingGit`, the fake specone runners, `StubLlm` behind a
scripted reviewer, and `FakeHttps` in place of `HTTPSHandler.https_open`
for `HttpGitHub` (so urllib's own redirect handling runs). The end-to-end
tests are the one exception: they run the real `git` on a local bare
`origin` (no network) inside a `tempfile.mkdtemp()` folder, where the
fork's commit is reachable only through `refs/pull/1/head`. Fixture AC IDs
come from `tests/support/ac.py`; builders live in `tests/support/fork_case.py`.

Contract these tests fix, from the FORK-PUBLISH design (Interfaces). Where
FORK-SECURITY already named an artifact field, its name is used (`diff` is
a list of `diff.file_to_json` items, `pull_base_sha`, `omitted.files`):

- `fork.ArtifactRejected(ReviewError)` with `check` and `field`; `str()` is
  `"artifact rejected: <check> check failed on field <field>: <detail>"`,
  exit code 1. Checks: `size`, `schema`, `head_sha`, `head_repository`,
  `pull_request`, `limits`, `diff`, `trace`.
- `fork.run_info(event) -> RunInfo(run_id, head_sha, head_repo, head_owner,
  head_branch)`; a non-`pull_request` `workflow_run`, and `mode: publish` on
  any other event, raise a plain `ReviewError`.
- `fork.fetch_artifact(github, run) -> bytes` (reads
  `fork.ARTIFACT_MAX_BYTES` at call time), `fork.parse_artifact(data) ->
  ReceivedArtifact`, `fork.check_limits(artifact, inputs)`,
  `fork.artifact_diff(diff, capped) -> (files, omitted)`,
  `fork.check_diff(artifact, expected, omitted)`, `fork.check_trace(artifact,
  tested_at_head)`; `limits.Capped` gains `full: bool = False`.
- `run.run` in `mode: publish` takes the `workflow_run` event, finds the
  pull request, writes the merge base tree to `workdir/"base"` and the head
  tree to `workdir/"head"`, and raises `ArtifactRejected` after writing the
  job summary; a rate-limited read before the review returns by the
  fail-closed rule with a `github_rate_limit` partial in the summary.
- `cli.build_llm` builds a client for `mode: publish`.
- `FakeGitHub` gains, all reads that call `_check(<method>)` first and are
  never recorded in `writes`:
  - `commit_pulls: dict[str, list[dict]]` for `pulls_for_commit(sha)`;
  - `pulls: list[dict]` for `open_pulls(head)`, which returns the open ones
    whose `head.label` equals `head`;
  - `compares: dict[(base, head), (json, diff_text)]` for `compare` and
    `compare_diff`; a missing key raises a 404 `GitHubError`;
  - `artifacts: dict[(run_id, name), list[(listing, zip_bytes)]]` for
    `run_artifacts(run_id, name)` (returns the listings) and
    `download_artifact(artifact_id, max_bytes)` (returns at most
    `max_bytes + 1` bytes and records `(artifact_id, max_bytes)` in
    `downloads`).
- `HttpGitHub` gains `pulls_for_commit`, `open_pulls`, `compare`,
  `compare_diff`, `run_artifacts` and `download_artifact`.
"""

from __future__ import annotations

import contextlib
import copy
import dataclasses
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.request
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

from specone_review import cli, errors, fork, limits, run
from specone_review.diff import FileDiff, Hunk, file_to_json, parse_diff
from specone_review.errors import ReviewError
from specone_review.event import Event
from specone_review.findings import Finding, Severity
from specone_review.gitcmd import Git
from specone_review.github import GitHubError, HttpGitHub
from specone_review.github_fake import FakeGitHub
from specone_review.inputs import parse_inputs
from specone_review.llm import RetryingClient
from specone_review.specone_cli import SpeconeCli
from specone_review.store import StoreRepo
from tests.support.ac import ac_id
from tests.support.fake_git import FakeGit
from tests.support.fake_specone import FakeSpeconeRunner, TreeSpeconeRunner
from tests.support.fork_case import (
    ARTIFACT_MEMBER,
    BRANCH,
    FORK_OWNER,
    FORK_REPO,
    PR,
    PULL_BASE,
    REPO,
    RUN_ID,
    Answer,
    FakeHttps,
    RecordingGit,
    artifact_data,
    artifact_zip,
    canonical,
    compare_payload,
    corrupt_deflate,
    default_limits,
    json_answer,
    listing,
    mark_encrypted,
    pull,
    pull_request_event,
    seed_artifact,
    workflow_run_event,
    workflow_run_payload,
    zip_members,
)
from tests.support.git_repo import GIT_EXE, _git, make_repo
from tests.support.spec_project import BASE_SHA, HEAD_SHA, FixtureSpec, commits, payloads
from tests.support.stub_llm import StubLlm
from tests.test_action_io import input_env, make_finding, no_network_no_subprocess, read_outputs
from tests.test_cost_noise import PRICE, ScriptedReviewer, code_finding, replies
from tests.test_fork_security import trap_files, write_texts
from tests.test_review_checks import SHOP, SHOP_AC1, SHOP_HEAD_TEXT, shop_state, shop_trees

ALPHA = FixtureSpec("ALPHA", acs=2)
ALPHA1, ALPHA2 = ALPHA.ac_ids()
BETA = FixtureSpec("BETA", acs=2)
BETA1, BETA2 = BETA.ac_ids()
NOT_A_COMMIT = "e" * 40
"""What `RecordingGit.merge_base` answers: a run must take the merge base from compare."""
API = "https://api.example.test"
STATE_REF = "refs/specone-review/state"
SENTINEL_KEY = "sk-publish-sentinel-" + "z" * 24
FORGED_AC = ac_id("ALPHA", 9) + "\n::warning title=x::y"
REJECTED_RE = r"artifact rejected: {check} check failed on field {field}: "


# --- fixtures --------------------------------------------------------------


def alpha_finding(line: int = 1, rule: str = "alpha-rule") -> Finding:
    """Returns an LLM finding on a non-blank added line of ALPHA's code."""
    return code_finding(ALPHA1, Severity.MAJOR, path=ALPHA.code_path, line=line, rule=rule)


def reviewer_of(*found: Finding) -> ScriptedReviewer:
    """Returns a reviewer whose single pass reports `found`, split by AC."""
    by_ac: dict[str, list[Finding]] = {}
    for f in found:
        by_ac.setdefault(f.ac_id or "", []).append(f)
    return ScriptedReviewer({ac: [items] for ac, items in by_ac.items()})


def two_hunk_trees() -> dict[str, dict[str, bytes]]:
    """Returns ALPHA with a two-hunk code change, a test change and an unmapped README change."""
    trees = commits([ALPHA])
    base, head = trees[BASE_SHA], trees[HEAD_SHA]
    base[ALPHA.code_path] = "".join(f"v{i} = 0\n" for i in range(20)).encode()
    head[ALPHA.code_path] = (
        base[ALPHA.code_path].replace(b"v0 = 0", b"v0 = 1").replace(b"v19 = 0", b"v19 = 1")
    )
    head[ALPHA.test_path] = base[ALPHA.test_path] + b"\n\ndef test_more():\n    pass\n"
    base["README.md"] = b"# demo\n"
    head["README.md"] = b"# demo, changed\n"
    return trees


def diff_of(trees: Mapping[str, Mapping[str, bytes]]) -> str:
    """Returns the diff GitHub's compare shows for the fixture (merge base to head)."""
    return FakeGit(trees, merge_base=BASE_SHA).diff(BASE_SHA, HEAD_SHA)


def honest_trace(specs: Sequence[FixtureSpec]) -> dict[str, Any]:
    """Returns the head `specone trace` payload of the fixture project."""
    return payloads(specs)["trace"]


@dataclass
class Scenario:
    """Everything one publish run reads, before the run is made.

    Attributes:
        trees: Commits of the fixture (merge base `BASE_SHA`, head `HEAD_SHA`).
        diff_text: The diff `compare_diff` returns.
        artifact: The artifact data; None means no artifact is listed.
        github: The fake GitHub (pull requests and compare already seeded).
        specone_runner: The specone runner (payloads per command, or per tree).
        workflow_run: The `workflow_run` payload.
    """

    trees: dict[str, dict[str, bytes]]
    diff_text: str
    artifact: dict[str, Any] | None
    github: FakeGitHub
    specone_runner: Any
    workflow_run: dict[str, Any]

    def seed(self) -> None:
        """Seeds compare and, unless already listed or None, the artifact."""
        payload = compare_payload(PULL_BASE, HEAD_SHA, BASE_SHA)
        self.github.compares[(PULL_BASE, HEAD_SHA)] = (payload, self.diff_text)
        if self.artifact is not None and (RUN_ID, "specone-review") not in self.github.artifacts:
            seed_artifact(self.github, artifact_zip(self.artifact))


def scenario(
    specs: Sequence[FixtureSpec] = (ALPHA,),
    *,
    trees: dict[str, dict[str, bytes]] | None = None,
    untested: Mapping[str, frozenset[int]] | None = None,
) -> Scenario:
    """Returns an honest scenario: one open fork pull request found by its head commit."""
    marked = [
        dataclasses.replace(s, untested=(untested or {}).get(s.spec_id, s.untested)) for s in specs
    ]
    tree_data = trees if trees is not None else commits(marked)
    text = diff_of(tree_data)
    gh = FakeGitHub()
    gh.commit_pulls[HEAD_SHA] = [pull()]
    art = artifact_data(diff=parse_diff(text), trace=honest_trace(marked))
    return Scenario(
        trees=tree_data,
        diff_text=text,
        artifact=art,
        github=gh,
        specone_runner=FakeSpeconeRunner(payloads(marked)),
        workflow_run=workflow_run_payload(),
    )


def shop_scenario(*, approved_on_base: bool = True) -> Scenario:
    """Returns the SHOP project: SHOP's AC1 text changed at head, head `validate` stale."""
    trees = commits([SHOP])
    trees[HEAD_SHA][SHOP.spec_path] = SHOP_HEAD_TEXT.encode()
    per_tree = shop_trees(stale=True, untested=frozenset())
    if not approved_on_base:
        per_tree["base"]["state"] = shop_state({})
    scn = scenario([SHOP], trees=trees)
    scn.specone_runner = TreeSpeconeRunner(per_tree)
    assert scn.artifact is not None
    scn.artifact["specone"]["trace"] = per_tree["head"]["trace"]
    scn.artifact["specone"]["validate"] = per_tree["head"]["validate"]
    return scn


@dataclass
class Outcome:
    """What one publish run did.

    Attributes:
        code: The exit code, or None when the run raised.
        error: What the run raised, or None.
        outputs: The step outputs written.
        summary: The job summary written.
        log: stdout and stderr.
        github: The fake GitHub.
        git: The recording git.
        llm: The stub LLM.
        reviewer: The scripted reviewer.
        workdir: The run's work folder.
        runner_temp: The run's `RUNNER_TEMP`.
    """

    code: int | None
    error: BaseException | None
    outputs: dict[str, str]
    summary: str
    log: str
    github: FakeGitHub
    git: RecordingGit
    llm: StubLlm
    reviewer: ScriptedReviewer
    workdir: Path
    runner_temp: Path

    def named(self, method: str) -> list[tuple[Any, ...]]:
        """Returns the arguments of every write of `method`."""
        return [args for name, args in self.github.writes if name == method]


class PublishCase(unittest.TestCase):
    """Runs `run.run` in `mode: publish` on a `Scenario`."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runs = 0

    def run_publish(
        self,
        scn: Scenario,
        *,
        reviewer: ScriptedReviewer | None = None,
        git: RecordingGit | None = None,
        ev: Event | None = None,
        llm: StubLlm | None = None,
        **inputs: str,
    ) -> Outcome:
        """Runs the publish job once; inputs default to `fail-on: never`, `reproduce: 1`."""
        self.runs += 1
        scn.seed()
        output_file = self.tmp / f"out{self.runs}"
        summary_file = self.tmp / f"summary{self.runs}"
        output_file.write_text("")
        summary_file.write_text("")
        temp = self.tmp / f"runner{self.runs}"
        temp.mkdir()
        workdir = self.tmp / f"work{self.runs}"
        workdir.mkdir()
        env = {
            **input_env(**{"mode": "publish", "fail_on": "never", "reproduce": "1", **inputs}),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(temp),
        }
        fake_git = (
            git
            if git is not None
            else RecordingGit(scn.trees, NOT_A_COMMIT, ancestors={(BASE_SHA, PULL_BASE)})
        )
        stub = llm if llm is not None else StubLlm(replies(20))
        scripted = reviewer if reviewer is not None else reviewer_of(alpha_finding())
        code: int | None = None
        error: BaseException | None = None
        log = io.StringIO()
        with (
            no_network_no_subprocess(),
            contextlib.redirect_stdout(log),
            contextlib.redirect_stderr(log),
        ):
            try:
                code = run.run(
                    parse_inputs(env, "specs/features"),
                    ev if ev is not None else workflow_run_event(scn.workflow_run),
                    env,
                    git=fake_git,
                    specone=SpeconeCli(["specone"], runner=scn.specone_runner),
                    github=scn.github,
                    llm=stub,
                    workdir=workdir,
                    reviewer=scripted,
                    prices={"model-x": PRICE},
                )
            except (ReviewError, GitHubError) as err:
                error = err
        return Outcome(
            code=code,
            error=error,
            outputs=read_outputs(output_file),
            summary=summary_file.read_text(encoding="utf-8"),
            log=log.getvalue(),
            github=scn.github,
            git=fake_git,
            llm=stub,
            reviewer=scripted,
            workdir=workdir,
            runner_temp=temp,
        )

    def assert_posted(self, out: Outcome, number: int = PR) -> None:
        """Checks the run passed every check and posted one review on `number`."""
        self.assertIsNone(out.error, out.log)
        self.assertEqual(out.code, 0, out.log)
        created = out.named("create_review")
        self.assertEqual([(n, sha) for n, sha, _body, _comments in created], [(number, HEAD_SHA)])

    def assert_rejected(
        self, out: Outcome, check: str, field: str | None = None, *, fetched: bool = False
    ) -> None:
        """Checks the run was rejected with `check` (and `field`) and did nothing else."""
        self.assertIsInstance(out.error, fork.ArtifactRejected, out.log)
        error: Any = out.error
        self.assertEqual(error.check, check)
        if field is not None:
            self.assertEqual(error.field, field)
            self.assertIn(f"artifact rejected: {check} check failed on field {field}: ", str(error))
        self.assertEqual(error.exit_code, 1)
        self.assertEqual(out.github.writes, [])
        self.assertEqual(out.llm.calls, 0)
        self.assertEqual(out.reviewer.asked, [])
        if not fetched:
            self.assertEqual(out.git.named("fetch"), [])


def rejection(func: Callable[..., object], *args: Any) -> Any:
    """Calls `func(*args)` and returns the `ArtifactRejected` it raises (fails otherwise)."""
    try:
        func(*args)
    except fork.ArtifactRejected as err:
        return err
    raise AssertionError("no ArtifactRejected raised")


# --- FORK-PUBLISH-AC01: find the pull request -------------------------------


class FindPullTest(PublishCase):
    def test_FORK_PUBLISH_AC01_pull_request_found_by_head_commit(self) -> None:
        self.assert_posted(self.run_publish(scenario()))

    def test_FORK_PUBLISH_AC01_found_by_owner_and_branch_when_commit_lookup_is_empty(
        self,
    ) -> None:
        scn = scenario()
        scn.github.commit_pulls.clear()
        scn.github.pulls = [pull(PR + 5, branch="other"), pull()]
        self.assert_posted(self.run_publish(scn))

    def test_FORK_PUBLISH_AC01_found_by_branch_when_commit_lookup_has_none_qualified(
        self,
    ) -> None:
        scn = scenario()
        scn.github.commit_pulls[HEAD_SHA] = [pull(PR + 1, base_repo="other/repo")]
        scn.github.pulls = [pull()]
        self.assert_posted(self.run_publish(scn))

    def test_FORK_PUBLISH_AC01_review_sarif_and_store_use_found_pull_and_head(self) -> None:
        out = self.run_publish(scenario())
        self.assert_posted(out)
        self.assertEqual(
            [(sha, ref) for sha, ref, _gz in out.named("upload_sarif")],
            [(HEAD_SHA, f"refs/pull/{PR}/head")],
        )
        store, _parent = StoreRepo(out.github, STATE_REF).load()
        self.assertEqual(set(store.prs), {PR})
        self.assertEqual(store.prs[PR].last_reviewed_sha, HEAD_SHA)

    def test_FORK_PUBLISH_AC01_artifact_pr_number_picks_among_qualified(self) -> None:
        for chosen in (PR, PR + 1):
            with self.subTest(pr_number=chosen):
                scn = scenario()
                scn.github.commit_pulls[HEAD_SHA] = [pull(PR), pull(PR + 1)]
                assert scn.artifact is not None
                scn.artifact["pr_number"] = chosen
                self.assert_posted(self.run_publish(scn), chosen)

    def test_FORK_PUBLISH_AC01_head_sha_mismatch_is_rejected(self) -> None:
        scn = scenario()
        assert scn.artifact is not None
        scn.artifact["head_sha"] = "f" * 40
        self.assert_rejected(self.run_publish(scn), "head_sha", "head_sha")

    def test_FORK_PUBLISH_AC01_deleted_head_repository_is_rejected(self) -> None:
        scn = scenario()
        scn.workflow_run = workflow_run_payload(head_repo=None)
        self.assert_rejected(self.run_publish(scn), "head_repository", "head_sha")

    def test_FORK_PUBLISH_AC01_pull_request_that_does_not_qualify_is_rejected(self) -> None:
        cases: dict[str, tuple[list[dict[str, Any]], list[dict[str, Any]], int]] = {
            "closed": ([pull(state="closed")], [], PR),
            "other base repository": ([pull(base_repo="other/repo")], [], PR),
            "different head sha": ([pull(head_sha="9" * 40)], [], PR),
            "different head repository": ([pull(head_repo="evil/repo")], [], PR),
            "none found": ([], [], PR),
            "pr_number names none": ([pull()], [pull()], 99),
        }
        for name, (by_commit, by_branch, number) in cases.items():
            with self.subTest(case=name):
                scn = scenario()
                scn.github.commit_pulls[HEAD_SHA] = by_commit
                scn.github.pulls = by_branch
                assert scn.artifact is not None
                scn.artifact["pr_number"] = number
                self.assert_rejected(self.run_publish(scn), "pull_request", "pr_number")

    def test_FORK_PUBLISH_AC01_closed_pull_found_by_branch_is_rejected(self) -> None:
        scn = scenario()
        scn.github.commit_pulls.clear()
        scn.github.pulls = [pull(state="closed")]
        self.assert_rejected(self.run_publish(scn), "pull_request", "pr_number")

    def test_FORK_PUBLISH_AC01_workflow_run_not_from_pull_request_is_plain_error(self) -> None:
        scn = scenario()
        scn.workflow_run = workflow_run_payload(event="push")
        out = self.run_publish(scn)
        self.assertIsInstance(out.error, ReviewError)
        self.assertNotIsInstance(out.error, fork.ArtifactRejected)
        self.assertEqual(out.github.writes, [])
        self.assertEqual(out.github.downloads, [])
        self.assertEqual(out.llm.calls, 0)

    def test_FORK_PUBLISH_AC01_publish_mode_on_pull_request_event_is_plain_error(self) -> None:
        out = self.run_publish(scenario(), ev=pull_request_event())
        self.assertIsInstance(out.error, ReviewError)
        self.assertNotIsInstance(out.error, fork.ArtifactRejected)
        self.assertEqual(out.github.writes, [])
        self.assertEqual(out.github.downloads, [])
        self.assertEqual(out.git.named("fetch"), [])

    def test_FORK_PUBLISH_AC01_run_info_reads_the_workflow_run(self) -> None:
        info = fork.run_info(workflow_run_event())
        self.assertEqual(
            (info.run_id, info.head_sha, info.head_repo, info.head_owner, info.head_branch),
            (RUN_ID, HEAD_SHA, FORK_REPO, FORK_OWNER, BRANCH),
        )
        deleted = fork.run_info(workflow_run_event(workflow_run_payload(head_repo=None)))
        self.assertIsNone(deleted.head_repo)
        self.assertIsNone(deleted.head_owner)


def https_patch(fake: FakeHttps) -> Any:
    """Returns the patch that routes every HTTPS request of urllib to `fake`."""
    return mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake.handler())


class HttpCase(unittest.TestCase):
    def setUp(self) -> None:
        self.sleeps: list[float] = []

    def client(self) -> HttpGitHub:
        return HttpGitHub("tok", REPO, API + "/", sleep=self.sleeps.append)

    def serve(self, *answers: Answer) -> FakeHttps:
        fake = FakeHttps(answers)
        self.enterContext(https_patch(fake))
        return fake


class HttpLookupTest(HttpCase):
    def test_FORK_PUBLISH_AC01_http_pulls_for_commit_path_and_pages(self) -> None:
        first = [pull(n) for n in range(100)]
        fake = self.serve(json_answer(first), json_answer([pull(PR)]))
        got = self.client().pulls_for_commit(HEAD_SHA)
        self.assertEqual([p["number"] for p in got], [*range(100), PR])
        self.assertEqual(
            {seen.path for seen in fake.seen}, {f"/repos/{REPO}/commits/{HEAD_SHA}/pulls"}
        )
        self.assertEqual([seen.query.get("page") for seen in fake.seen], [["1"], ["2"]])
        self.assertTrue(all(seen.method == "GET" for seen in fake.seen))
        self.assertEqual(fake.seen[0].headers["authorization"], "Bearer tok")

    def test_FORK_PUBLISH_AC01_http_open_pulls_asks_for_open_by_head_label(self) -> None:
        fake = self.serve(json_answer([pull()]))
        got = self.client().open_pulls(f"{FORK_OWNER}:{BRANCH}")
        self.assertEqual([p["number"] for p in got], [PR])
        (seen,) = fake.seen
        self.assertEqual((seen.method, seen.path), ("GET", f"/repos/{REPO}/pulls"))
        self.assertEqual(seen.query["state"], ["open"])
        self.assertEqual(seen.query["head"], [f"{FORK_OWNER}:{BRANCH}"])


# --- FORK-PUBLISH-AC02: rebuild the data -----------------------------------


class RebuildTest(PublishCase):
    def test_FORK_PUBLISH_AC02_diff_comes_from_compare_never_from_git_diff(self) -> None:
        # The trees change ALPHA and BETA code; GitHub's compare shows only ALPHA's.
        scn = scenario([ALPHA, BETA])
        shown = copy.deepcopy(scn.trees)
        shown[HEAD_SHA][BETA.code_path] = shown[BASE_SHA][BETA.code_path]
        scn.diff_text = diff_of(shown)
        assert scn.artifact is not None
        scn.artifact["diff"] = [file_to_json(d) for d in parse_diff(scn.diff_text)]
        out = self.run_publish(scn)
        self.assert_posted(out)
        self.assertEqual(out.git.named("diff"), [])
        self.assertEqual(out.outputs["acs-touched"].splitlines(), [ALPHA1, ALPHA2])

    def test_FORK_PUBLISH_AC02_merge_base_comes_from_compare(self) -> None:
        out = self.run_publish(scenario())
        self.assert_posted(out)
        self.assertEqual(out.git.named("merge_base"), [])
        store, _parent = StoreRepo(out.github, STATE_REF).load()
        self.assertEqual(store.prs[PR].merge_base, BASE_SHA)

    def test_FORK_PUBLISH_AC02_fetches_only_base_merge_base_and_head(self) -> None:
        out = self.run_publish(scenario())
        self.assert_posted(out)
        fetched = {ref for refs in out.git.named("fetch") for ref in refs}
        self.assertLessEqual(fetched, {PULL_BASE, BASE_SHA, HEAD_SHA})
        self.assertLessEqual({BASE_SHA, HEAD_SHA}, fetched)

    def test_FORK_PUBLISH_AC02_merge_base_not_on_base_branch_is_plain_error(self) -> None:
        scn = scenario()
        git = RecordingGit(scn.trees, NOT_A_COMMIT, ancestors=set())
        out = self.run_publish(scn, git=git)
        self.assertIsInstance(out.error, ReviewError)
        self.assertNotIsInstance(out.error, fork.ArtifactRejected)
        self.assertIn(BASE_SHA[:7], str(out.error))
        self.assertIn((BASE_SHA, PULL_BASE), out.git.named("is_ancestor"))
        self.assertEqual(out.github.writes, [])
        self.assertEqual(out.llm.calls, 0)

    def test_FORK_PUBLISH_AC02_trees_are_merge_base_and_head_without_exec_bit(self) -> None:
        scn = scenario()
        git = RecordingGit(
            scn.trees,
            NOT_A_COMMIT,
            ancestors={(BASE_SHA, PULL_BASE)},
            executable={ALPHA.code_path},
        )
        out = self.run_publish(scn, git=git)
        self.assert_posted(out)
        for name, sha in (("base", BASE_SHA), ("head", HEAD_SHA)):
            root = out.workdir / name
            with self.subTest(tree=name):
                files = {
                    p.relative_to(root).as_posix(): p.read_bytes()
                    for p in root.rglob("*")
                    if p.is_file()
                }
                self.assertEqual(files, scn.trees[sha])
                for path in root.rglob("*"):
                    if path.is_file():
                        self.assertEqual(path.stat().st_mode & 0o111, 0, path)

    def test_FORK_PUBLISH_AC02_specone_runs_with_root_under_the_work_folder(self) -> None:
        scn = scenario()
        runner = FakeSpeconeRunner(payloads([ALPHA]))
        scn.specone_runner = runner
        out = self.run_publish(scn)
        self.assert_posted(out)
        self.assertTrue(runner.calls)
        trees = set()
        for argv in runner.calls:
            with self.subTest(argv=argv):
                self.assertIn("--root", argv)
                root = Path(argv[argv.index("--root") + 1])
                self.assertEqual(root.parent, out.workdir)
                trees.add(root.name)
        self.assertLessEqual(trees, {"base", "head"})
        commands = {word for argv in runner.calls for word in argv}
        self.assertLessEqual({"validate", "trace"}, commands)

    def test_FORK_PUBLISH_AC02_state_get_runs_on_the_base_tree(self) -> None:
        scn = shop_scenario()
        out = self.run_publish(scn, reviewer=reviewer_of())
        self.assertIsNone(out.error, out.log)
        runner: TreeSpeconeRunner = scn.specone_runner
        states = [tree for tree, command, _args in runner.calls if command == "state"]
        self.assertTrue(states)
        self.assertEqual(set(states), {"base"})
        self.assertIn("trace", runner.commands_on("head"))

    def test_FORK_PUBLISH_AC02_base_approval_decides_spec_drift(self) -> None:
        for approved, blockers in ((True, "1"), (False, "0")):
            with self.subTest(approved_on_base=approved):
                out = self.run_publish(
                    shop_scenario(approved_on_base=approved), reviewer=reviewer_of()
                )
                self.assertIsNone(out.error, out.log)
                self.assertEqual(out.outputs["blockers-count"], blockers)

    def test_FORK_PUBLISH_AC02_artifact_hint_fields_change_nothing(self) -> None:
        def shop_finding() -> ScriptedReviewer:
            found = code_finding(SHOP_AC1, Severity.MAJOR, path=SHOP.code_path, line=1)
            return reviewer_of(found)

        honest = self.run_publish(shop_scenario(), reviewer=shop_finding())
        forged = shop_scenario()
        assert forged.artifact is not None
        forged.artifact.update(
            {
                "pull_base_sha": "0" * 40,
                "merge_base": "1" * 40,
                "head_repo": "evil/repo",
                "tool_version": "9.9.9",
                "files": {SHOP.spec_path: "# forged spec\n", "src/evil.py": "x = 1\n"},
            }
        )
        forged.artifact["specone"]["validate"] = {
            "schema": "specone.validate/1",
            "ok": True,
            "issues": [],
            "counts": {"errors": 0, "warnings": 0, "specs": 1},
        }
        forged.artifact["specone"]["map"] = {
            "schema": "specone.map/1",
            "ok": True,
            "files": [],
            "specs": [],
            "unmapped": [],
        }
        forged.artifact["omitted"]["texts"] = [SHOP.test_path]
        tampered = self.run_publish(forged, reviewer=shop_finding())
        self.assertIsNone(honest.error, honest.log)
        self.assertIsNone(tampered.error, tampered.log)
        self.assertEqual(honest.code, tampered.code)
        self.assertEqual(
            {k: v for k, v in honest.outputs.items() if k != "sarif-file"},
            {k: v for k, v in tampered.outputs.items() if k != "sarif-file"},
        )
        self.assertEqual(honest.outputs["blockers-count"], "1")
        self.assertEqual(honest.named("create_review"), tampered.named("create_review"))
        stores = [StoreRepo(o.github, STATE_REF).load()[0] for o in (honest, tampered)]
        self.assertEqual(stores[0].to_json(), stores[1].to_json())

    def test_FORK_PUBLISH_AC02_llm_runs_and_store_is_saved_after_the_review(self) -> None:
        out = self.run_publish(scenario())
        self.assert_posted(out)
        self.assertIn(ALPHA1, out.reviewer.asked)
        self.assertGreater(len(out.llm.requests), 0)
        names = [name for name, _args in out.github.writes]
        self.assertIn("set_ref", names)
        self.assertLess(names.index("create_review"), names.index("create_commit"))
        self.assertLess(names.index("create_review"), names.index("set_ref"))

    def test_FORK_PUBLISH_AC02_build_llm_gives_a_client_in_publish_mode(self) -> None:
        publish = parse_inputs(input_env(mode="publish"), "specs/features")
        self.assertIsInstance(cli.build_llm(publish), RetryingClient)
        analyze = dataclasses.replace(publish, mode="analyze")
        self.assertIsNone(cli.build_llm(analyze))

    def test_FORK_PUBLISH_AC02_rate_limited_read_stops_before_review(self) -> None:
        for method in ("run_artifacts", "pulls_for_commit", "compare", "compare_diff"):
            with self.subTest(method=method):
                scn = scenario()
                scn.github.fail(method, 403, rate_limited=True)
                out = self.run_publish(scn, fail_on="major")
                self.assertIsNone(out.error, out.log)
                self.assertEqual(out.code, 1)
                self.assertIn("GitHub rate limit", out.summary)
                self.assertEqual(out.github.writes, [])
                self.assertEqual(out.llm.calls, 0)
                self.assertEqual(out.outputs.get("review-url", ""), "")

    def test_FORK_PUBLISH_AC02_compare_diff_too_large_is_plain_error(self) -> None:
        for status in (406, 422):
            with self.subTest(status=status):
                scn = scenario()
                scn.github.fail("compare_diff", status)
                out = self.run_publish(scn)
                self.assertIsInstance(out.error, ReviewError)
                self.assertNotIsInstance(out.error, fork.ArtifactRejected)
                self.assertIn("compare diff too large", str(out.error))
                self.assertEqual(out.github.writes, [])
                self.assertEqual(out.llm.calls, 0)

    def test_FORK_PUBLISH_AC02_api_key_reaches_no_sink(self) -> None:
        out = self.run_publish(scenario(), api_key=SENTINEL_KEY)
        self.assert_posted(out)
        sinks = {
            "log": out.log,
            "outputs": repr(out.outputs),
            "summary": out.summary,
            "writes": "\n".join(write_texts(out.github)),
            "requests": repr([*out.llm.requests, *out.llm.counted]),
        }
        for path in sorted(out.runner_temp.rglob("*")):
            if path.is_file():
                sinks[f"file {path.name}"] = path.read_bytes().decode("utf-8", "replace")
        for name, text in sinks.items():
            with self.subTest(sink=name):
                self.assertNotIn(SENTINEL_KEY, text)


class HttpCompareTest(HttpCase):
    def test_FORK_PUBLISH_AC02_http_compare_uses_three_dot_path(self) -> None:
        payload = compare_payload(PULL_BASE, HEAD_SHA, BASE_SHA)
        fake = self.serve(json_answer(payload))
        self.assertEqual(self.client().compare(PULL_BASE, HEAD_SHA), payload)
        (seen,) = fake.seen
        self.assertEqual(
            (seen.method, seen.path), ("GET", f"/repos/{REPO}/compare/{PULL_BASE}...{HEAD_SHA}")
        )

    def test_FORK_PUBLISH_AC02_http_compare_diff_asks_for_the_diff_media_type(self) -> None:
        text = "diff --git a/x b/x\n"
        fake = self.serve(Answer(200, text.encode(), {"Content-Type": "text/plain"}))
        self.assertEqual(self.client().compare_diff(PULL_BASE, HEAD_SHA), text)
        (seen,) = fake.seen
        self.assertEqual(seen.path, f"/repos/{REPO}/compare/{PULL_BASE}...{HEAD_SHA}")
        self.assertEqual(seen.headers["accept"], "application/vnd.github.diff")
        self.assertEqual(seen.headers["authorization"], "Bearer tok")


@unittest.skipIf(GIT_EXE is None, "git is not installed")
class EndToEndTest(unittest.TestCase):
    """A real analyze run, then real publish runs, on a local bare origin.

    The fork's head commit lives in `origin` only under `refs/pull/1/head`,
    and the publish job's clone holds only `main`, as on GitHub.
    """

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="specone-review-publish-"))
        self.addCleanup(self._remove_root)
        self.markers = self.root / "markers"
        self.markers.mkdir()
        trees = commits([ALPHA])
        traps, executable = trap_files(self.markers)
        self.repo = make_repo(
            self.root, trees[BASE_SHA], {**trees[HEAD_SHA], **traps}, executable=executable
        )
        home = self.root / "home"
        origin = self.repo.origin
        _git(origin, home, "update-ref", "refs/pull/1/head", self.repo.head_sha)
        _git(origin, home, "update-ref", "-d", "refs/heads/pr")
        _git(origin, home, "config", "uploadpack.allowReachableSHA1InWant", "true")
        self.publish_work = self.root / "publish"
        _git(
            self.root,
            home,
            "clone",
            "--quiet",
            "--no-local",
            "--branch",
            "main",
            str(origin),
            "publish",
        )
        with self.assertRaises(RuntimeError):
            _git(self.publish_work, home, "cat-file", "-e", f"{self.repo.head_sha}^{{commit}}")
        self.diff_text = Git(self.repo.work).diff(self.repo.base_sha, self.repo.head_sha)
        self.runs = 0

    def _remove_root(self) -> None:
        # Only the folder this test made with mkdtemp().
        shutil.rmtree(self.root, ignore_errors=True)

    def compare(self, gh: FakeGitHub) -> None:
        base, head = self.repo.base_sha, self.repo.head_sha
        gh.compares[(base, head)] = (compare_payload(base, head, base), self.diff_text)

    def call(self, mode: str, ev: Event, git: Git, gh: FakeGitHub) -> tuple[int, Path]:
        self.runs += 1
        temp = self.root / f"runner{self.runs}"
        workdir = self.root / f"work{self.runs}"
        temp.mkdir()
        workdir.mkdir()
        out = self.root / f"out{self.runs}"
        summary_file = self.root / f"summary{self.runs}"
        out.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(mode=mode, fail_on="never", reproduce="1"),
            "GITHUB_OUTPUT": str(out),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(temp),
        }
        path = os.pathsep.join([".", "tools", "", os.environ.get("PATH", "")])
        with (
            mock.patch.dict(os.environ, {"PATH": path}),
            mock.patch("urllib.request.urlopen", mock.Mock(side_effect=AssertionError("net"))),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = run.run(
                parse_inputs(env, "specs/features"),
                ev,
                env,
                git=git,
                specone=SpeconeCli(["specone"], runner=FakeSpeconeRunner(payloads([ALPHA]))),
                github=gh,
                llm=StubLlm(replies(20)),
                workdir=workdir,
                reviewer=reviewer_of(alpha_finding()),
                prices={"model-x": PRICE},
            )
        return code, temp

    def analyze_artifact(self) -> bytes:
        gh = FakeGitHub()
        self.compare(gh)
        ev = Event(
            name="pull_request",
            repo=REPO,
            pr_number=1,
            base_sha=self.repo.base_sha,
            head_sha=self.repo.head_sha,
            head_repo=FORK_REPO,
            is_fork=True,
            workflow_run=None,
        )
        code, temp = self.call("analyze", ev, Git(self.repo.work), gh)
        self.assertEqual(code, 0)
        self.assertEqual(gh.writes, [])
        return (temp / "specone-review-artifact" / ARTIFACT_MEMBER).read_bytes()

    def publish_github(self) -> FakeGitHub:
        gh = FakeGitHub()
        self.compare(gh)
        head = self.repo.head_sha
        gh.commit_pulls[head] = [pull(1, base_sha=self.repo.base_sha, head_sha=head)]
        data = zip_members([(ARTIFACT_MEMBER, self.analyze_artifact())])
        seed_artifact(gh, data, head_sha=head)
        return gh

    def publish(self, gh: FakeGitHub) -> int:
        ev = workflow_run_event(workflow_run_payload(head_sha=self.repo.head_sha))
        code, _temp = self.call("publish", ev, Git(self.publish_work), gh)
        return code

    def reviews(self, gh: FakeGitHub) -> list[tuple[Any, ...]]:
        return [args for name, args in gh.writes if name == "create_review"]

    def test_FORK_PUBLISH_AC02_real_analyze_artifact_is_accepted_and_one_review_posted(
        self,
    ) -> None:
        gh = self.publish_github()
        self.assertEqual(self.publish(gh), 0)
        created = self.reviews(gh)
        self.assertEqual([(n, sha) for n, sha, _b, _c in created], [(1, self.repo.head_sha)])
        # FORK-SECURITY-AC05 in publish mode: no trap of the pull request ran.
        self.assertEqual(sorted(p.name for p in self.markers.iterdir()), [])

    def test_FORK_PUBLISH_AC02_second_run_for_same_head_posts_no_second_review(self) -> None:
        gh = self.publish_github()
        self.assertEqual(self.publish(gh), 0)
        self.assertEqual(self.publish(gh), 0)
        self.assertEqual(len(self.reviews(gh)), 1)
        self.assertEqual(sorted(p.name for p in self.markers.iterdir()), [])

    def test_FORK_PUBLISH_AC02_after_a_refused_comment_line_no_second_review(self) -> None:
        gh = self.publish_github()
        gh.fail("create_review", 422)
        self.publish(gh)
        self.publish(gh)
        self.assertEqual(len(self.reviews(gh)), 1)
        self.assertEqual(len(gh.pr_reviews.get(1, [])), 1)


# --- FORK-PUBLISH-AC03: reject a bad artifact -------------------------------


def honest_alpha() -> dict[str, Any]:
    """Returns the honest artifact data of the default ALPHA scenario."""
    art = scenario().artifact
    assert art is not None
    return art


def run_github(*items: tuple[bytes, Mapping[str, Any]]) -> FakeGitHub:
    """Returns a GitHub whose run lists each (zip, listing options) artifact."""
    gh = FakeGitHub()
    for data, options in items:
        seed_artifact(gh, data, **options)
    return gh


class SizeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.info = fork.run_info(workflow_run_event())
        self.data = artifact_zip(honest_alpha())

    def test_FORK_PUBLISH_AC03_listed_size_over_limit_is_never_downloaded(self) -> None:
        gh = run_github((self.data, {"size": fork.ARTIFACT_MAX_BYTES + 1}))
        err = rejection(fork.fetch_artifact, gh, self.info)
        self.assertEqual(err.check, "size")
        self.assertEqual(gh.downloads, [])

    def test_FORK_PUBLISH_AC03_listed_size_at_the_limit_is_downloaded(self) -> None:
        gh = run_github((self.data, {"size": len(self.data)}))
        with mock.patch.object(fork, "ARTIFACT_MAX_BYTES", len(self.data)):
            self.assertEqual(fork.fetch_artifact(gh, self.info), self.data)
        self.assertEqual(gh.downloads, [(900, len(self.data))])

    def test_FORK_PUBLISH_AC03_download_over_limit_with_small_listed_size_is_rejected(
        self,
    ) -> None:
        big = bytes(range(256)) * 20
        gh = run_github((big, {"size": 100}))
        with mock.patch.object(fork, "ARTIFACT_MAX_BYTES", 2000):
            err = rejection(fork.fetch_artifact, gh, self.info)
        self.assertEqual(err.check, "size")
        self.assertEqual(gh.downloads, [(900, 2000)])

    def test_FORK_PUBLISH_AC03_zip_bomb_is_read_only_to_the_limit_plus_one(self) -> None:
        bomb = zip_members([(ARTIFACT_MEMBER, b" " * (2 * 1024 * 1024))])
        self.assertLess(len(bomb), 20_000)
        limit = 4096
        original = zipfile.ZipExtFile.read
        with (
            mock.patch.object(fork, "ARTIFACT_MAX_BYTES", limit),
            mock.patch.object(
                zipfile.ZipExtFile, "read", autospec=True, side_effect=original
            ) as reads,
        ):
            err = rejection(fork.parse_artifact, bomb)
        self.assertEqual(err.check, "size")
        self.assertTrue(reads.call_args_list)
        for call in reads.call_args_list:
            size = call.args[1] if len(call.args) > 1 else call.kwargs.get("n")
            with self.subTest(call=call):
                assert isinstance(size, int), size
                self.assertGreaterEqual(size, 0)
                self.assertLessEqual(size, limit + 1)

    def test_FORK_PUBLISH_AC03_expired_missing_or_other_head_artifact_is_rejected(self) -> None:
        cases: dict[str, FakeGitHub] = {
            "expired": run_github((self.data, {"expired": True})),
            "missing": FakeGitHub(),
            "other head sha": run_github((self.data, {"head_sha": "9" * 40})),
        }
        for name, gh in cases.items():
            with self.subTest(case=name):
                err = rejection(fork.fetch_artifact, gh, self.info)
                self.assertEqual((err.check, err.field), ("schema", ARTIFACT_MEMBER))
                self.assertEqual(gh.downloads, [])

    def test_FORK_PUBLISH_AC03_highest_id_of_the_valid_artifacts_is_taken(self) -> None:
        gh = run_github(
            (self.data, {"artifact_id": 901}),
            (self.data, {"artifact_id": 905}),
            (self.data, {"artifact_id": 907, "expired": True}),
            (self.data, {"artifact_id": 909, "head_sha": "9" * 40}),
        )
        self.assertEqual(fork.fetch_artifact(gh, self.info), self.data)
        self.assertEqual([artifact_id for artifact_id, _max in gh.downloads], [905])


class ZipAndJsonTest(unittest.TestCase):
    def test_FORK_PUBLISH_AC03_bad_zip_or_json_is_schema_error_on_the_file(self) -> None:
        good = canonical(honest_alpha())
        text = good.decode()
        cases: dict[str, bytes] = {
            "not a zip": b"not a zip at all",
            "empty bytes": b"",
            "no member": zip_members([]),
            "two members": zip_members([(ARTIFACT_MEMBER, good), ("extra.json", b"{}")]),
            "wrong name": zip_members([("other.json", good)]),
            "corrupt deflate": corrupt_deflate(zip_members([(ARTIFACT_MEMBER, good)])),
            "encrypted member": mark_encrypted(zip_members([(ARTIFACT_MEMBER, good)])),
            "not utf-8": zip_members([(ARTIFACT_MEMBER, b"\xff\xfe" + good)]),
            "not json": zip_members([(ARTIFACT_MEMBER, b"{not json")]),
            "json array": zip_members([(ARTIFACT_MEMBER, b"[]")]),
            "duplicate key": zip_members(
                [(ARTIFACT_MEMBER, (text[:-1] + ',"pr_number":99}').encode())]
            ),
            "NaN": zip_members(
                [(ARTIFACT_MEMBER, text.replace(f'"pr_number":{PR}', '"pr_number":NaN').encode())]
            ),
            "deep nesting": zip_members([(ARTIFACT_MEMBER, b"[" * 200_000 + b"]" * 200_000)]),
        }
        self.assertNotEqual(cases["NaN"], artifact_zip(honest_alpha()))
        for name, data in cases.items():
            with self.subTest(case=name):
                err = rejection(fork.parse_artifact, data)
                self.assertEqual((err.check, err.field), ("schema", ARTIFACT_MEMBER))
                self.assertIn(
                    f"artifact rejected: schema check failed on field {ARTIFACT_MEMBER}: ",
                    str(err),
                )

    def test_FORK_PUBLISH_AC03_honest_artifact_parses(self) -> None:
        art = fork.parse_artifact(artifact_zip(honest_alpha()))
        self.assertEqual((art.pr_number, art.head_sha), (PR, HEAD_SHA))
        self.assertEqual(list(art.diff), parse_diff(scenario().diff_text))
        self.assertEqual(tuple(art.omitted), ())


Mutation = Callable[[dict[str, Any]], None]


def setter(path: Sequence[str | int], value: Any) -> Mutation:
    """Returns a mutation that sets the item at `path` to `value`."""

    def mutate(data: dict[str, Any]) -> None:
        target: Any = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def remover(path: Sequence[str | int]) -> Mutation:
    """Returns a mutation that deletes the item at `path`."""

    def mutate(data: dict[str, Any]) -> None:
        target: Any = data
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return mutate


class SchemaTest(unittest.TestCase):
    def test_FORK_PUBLISH_AC03_each_field_is_checked_and_named_by_json_path(self) -> None:
        trace_ac = ("specone", "trace", "specs", 0, "acs")
        cases: list[tuple[str, Mutation]] = [
            ("schema", setter(["schema"], "specone-review.artifact/2")),
            ("pr_number", setter(["pr_number"], "12")),
            ("pr_number", setter(["pr_number"], True)),
            ("pr_number", remover(["pr_number"])),
            ("head_sha", setter(["head_sha"], 5)),
            ("pull_base_sha", setter(["pull_base_sha"], None)),
            ("merge_base", setter(["merge_base"], 1)),
            ("head_repo", setter(["head_repo"], [])),
            ("tool_version", setter(["tool_version"], 1)),
            ("diff", setter(["diff"], "diff --git a/x b/x")),
            ("diff[0]", setter(["diff", 0], "x")),
            ("diff[0].status", setter(["diff", 0, "status"], "Z")),
            ("diff[0].path", setter(["diff", 0, "path"], None)),
            ("diff[0].hunks[0].lines", setter(["diff", 0, "hunks", 0, "lines"], "+x")),
            ("diff[0].hunks[0].new_start", setter(["diff", 0, "hunks", 0, "new_start"], "1")),
            ("files", setter(["files"], [])),
            ("specone", setter(["specone"], "x")),
            ("specone.trace", remover(["specone", "trace"])),
            ("specone.trace.specs", setter(["specone", "trace", "specs"], "xx")),
            ("specone.trace.specs[0].acs[1].id", setter([*trace_ac, 1, "id"], 5)),
            (
                "specone.trace.specs[0].acs[0].tests[0].file",
                setter([*trace_ac, 0, "tests", 0, "file"], None),
            ),
            ("limits.max_files", setter(["limits", "max_files"], "300")),
            ("limits.max_bytes", remover(["limits", "max_bytes"])),
            ("omitted.files", setter(["omitted", "files"], "src/alpha.py")),
        ]
        for field, mutate in cases:
            with self.subTest(field=field):
                data = honest_alpha()
                mutate(data)
                err = rejection(fork.parse_artifact, artifact_zip(data))
                self.assertEqual((err.check, err.field), ("schema", field))
                self.assertIn(f"schema check failed on field {field}: ", str(err))

    def test_FORK_PUBLISH_AC03_unknown_key_is_named_by_its_parent_path(self) -> None:
        cases = {
            "limits": setter(["limits", "unexpected"], 1),
            "diff[0]": setter(["diff", 0, "unexpected"], 1),
        }
        for parent, mutate in cases.items():
            with self.subTest(parent=parent):
                data = honest_alpha()
                mutate(data)
                err = rejection(fork.parse_artifact, artifact_zip(data))
                self.assertEqual((err.check, err.field), ("schema", parent))
                self.assertIn('"unexpected"', str(err))


class LimitsTest(PublishCase):
    def test_FORK_PUBLISH_AC03_limits_mismatch_names_the_setting(self) -> None:
        scn = scenario()
        assert scn.artifact is not None
        scn.artifact["limits"] = default_limits(max_files=30)
        out = self.run_publish(scn)
        self.assert_rejected(out, "limits", "limits.max_files")

    def test_FORK_PUBLISH_AC03_check_limits_compares_with_the_inputs(self) -> None:
        art = fork.parse_artifact(artifact_zip(honest_alpha()))
        same = parse_inputs(input_env(mode="publish"), "specs/features")
        fork.check_limits(art, same)  # raises on a mismatch
        other = dataclasses.replace(same, max_diff_lines=same.max_diff_lines + 1)
        err = rejection(fork.check_limits, art, other)
        self.assertEqual((err.check, err.field), ("limits", "limits.max_diff_lines"))


def tampered(diff: list[dict[str, Any]], **changes: Any) -> Any:
    """Returns the parsed two-hunk artifact with its `diff` replaced (and other fields)."""
    data = artifact_data(diff=parse_diff(diff_of(two_hunk_trees())), trace=honest_trace([ALPHA]))
    data["diff"] = diff
    data.update(changes)
    return fork.parse_artifact(artifact_zip(data))


class DiffCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.real = parse_diff(diff_of(two_hunk_trees()))
        self.paths = [d.path for d in self.real]
        self.assertEqual(self.paths, ["README.md", ALPHA.code_path, ALPHA.test_path])
        self.assertEqual(len(self.real[1].hunks), 2)

    def honest(self) -> list[dict[str, Any]]:
        return [file_to_json(d) for d in self.real]

    def test_FORK_PUBLISH_AC03_honest_two_hunk_artifact_is_accepted(self) -> None:
        fork.check_diff(tampered(self.honest()), tuple(self.real), ())  # raises on a mismatch

    def test_FORK_PUBLISH_AC03_any_difference_from_rebuilt_diff_is_rejected(self) -> None:
        def edit(change: Callable[[list[dict[str, Any]]], object]) -> list[dict[str, Any]]:
            files = self.honest()
            change(files)
            return files

        def plus_line(files: list[dict[str, Any]]) -> None:
            lines = files[1]["hunks"][0]["lines"]
            at = next(i for i, line in enumerate(lines) if line.startswith("+"))
            lines[at] = "+v0 = 2"

        extra_hunk = Hunk(ALPHA.code_path, 10, 1, 10, 1, ("-v10 = 0", "+v10 = 1"))
        extra_file = FileDiff("src/evil.py", None, "A", (Hunk("src/evil.py", 0, 0, 1, 1, ("+x",)),))
        cases: dict[str, list[dict[str, Any]]] = {
            "changed + line": edit(plus_line),
            "extra file": edit(lambda f: f.append(file_to_json(extra_file))),
            "missing file": edit(lambda f: f.pop(2)),
            "missing hunk": edit(lambda f: f[1]["hunks"].pop(1)),
            "extra hunk": edit(lambda f: f[1]["hunks"].append(file_to_json(
                FileDiff(ALPHA.code_path, None, "M", (extra_hunk,)))["hunks"][0])),
            "changed status": edit(lambda f: f[0].update(status="A")),
            "changed old_path": edit(lambda f: f[1].update(old_path="src/old_alpha.py")),
            "reordered files": edit(lambda f: f.insert(0, f.pop(1))),
        }  # fmt: skip
        for name, files in cases.items():
            with self.subTest(case=name):
                err = rejection(fork.check_diff, tampered(files), tuple(self.real), ())
                self.assertEqual(err.check, "diff")
                self.assertTrue(err.field.startswith("diff"), err.field)

    def test_FORK_PUBLISH_AC03_omitted_files_must_equal_the_rebuilt_list(self) -> None:
        cases: dict[str, tuple[Any, tuple[FileDiff, ...], tuple[str, ...]]] = {
            # The R3 bypass: no hunks at all, every path listed as omitted.
            "empty diff, all omitted": (
                tampered([], omitted={"acs": [], "files": sorted(self.paths), "texts": []}),
                tuple(self.real),
                (),
            ),
            "omitted list longer": (
                tampered(
                    self.honest(), omitted={"acs": [], "files": ["src/other.py"], "texts": []}
                ),
                tuple(self.real),
                (),
            ),
            "omitted list shorter": (
                tampered([file_to_json(d) for d in self.real[1:]]),
                tuple(self.real[1:]),
                ("README.md",),
            ),
        }
        for name, (art, expected, omitted) in cases.items():
            with self.subTest(case=name):
                err = rejection(fork.check_diff, art, expected, omitted)
                self.assertEqual(err.check, "diff")
                self.assertIn(err.field.split("[")[0], ("diff", "omitted.files"))

    def test_FORK_PUBLISH_AC03_artifact_diff_holds_whole_diff_within_the_caps(self) -> None:
        full = limits.Capped(acs=(ALPHA1, ALPHA2), hunks={}, partial=None, full=True)
        self.assertEqual(fork.artifact_diff(self.real, full), (tuple(self.real), ()))

    def test_FORK_PUBLISH_AC03_artifact_diff_keeps_only_kept_hunks_over_the_caps(self) -> None:
        trees = commits([ALPHA, BETA])
        real = parse_diff(diff_of(trees))
        beta = next(d for d in real if d.path == BETA.code_path)
        capped = limits.Capped(
            acs=(BETA1, BETA2),
            hunks={"BETA": beta.hunks},
            partial=limits.Partial("size_cap", acs=(ALPHA1, ALPHA2), files=(ALPHA.code_path,)),
            full=False,
        )
        self.assertEqual(fork.artifact_diff(real, capped), ((beta,), (ALPHA.code_path,)))


class HonestRunTest(PublishCase):
    def test_FORK_PUBLISH_AC03_honest_two_hunk_artifact_is_accepted_in_a_run(self) -> None:
        self.assert_posted(self.run_publish(scenario(trees=two_hunk_trees())))

    def test_FORK_PUBLISH_AC03_honest_capped_artifact_is_accepted(self) -> None:
        # BETA's first AC is untested, so BETA goes first and takes the one file allowed.
        scn = scenario([ALPHA, BETA], untested={"BETA": frozenset({1})})
        real = parse_diff(scn.diff_text)
        assert scn.artifact is not None
        scn.artifact["diff"] = [file_to_json(d) for d in real if d.path == BETA.code_path]
        scn.artifact["omitted"] = {
            "acs": sorted([ALPHA1, ALPHA2, BETA2]),
            "files": [ALPHA.code_path],
            "texts": [],
        }
        scn.artifact["limits"] = default_limits(max_files=1)
        found = code_finding(BETA1, Severity.MAJOR, path=BETA.code_path, line=1, rule="b")
        out = self.run_publish(scn, reviewer=reviewer_of(found), max_files="1")
        self.assert_posted(out)

    def test_FORK_PUBLISH_AC03_empty_diff_listing_every_file_as_omitted_is_rejected(
        self,
    ) -> None:
        scn = scenario(trees=two_hunk_trees())
        assert scn.artifact is not None
        paths = sorted(d.path for d in parse_diff(scn.diff_text))
        scn.artifact["diff"] = []
        scn.artifact["omitted"] = {"acs": [], "files": paths, "texts": []}
        self.assert_rejected(self.run_publish(scn), "diff", fetched=True)


class TraceCheckTest(unittest.TestCase):
    def artifact(self, untested: frozenset[int]) -> Any:
        spec = dataclasses.replace(ALPHA, untested=untested)
        data = honest_alpha()
        data["specone"]["trace"] = honest_trace([spec])
        return fork.parse_artifact(artifact_zip(data))

    def test_FORK_PUBLISH_AC03_honest_trace_is_accepted(self) -> None:
        tested = {ALPHA1: (ALPHA.test_path,)}
        # ALPHA2 has no test: its empty set is dropped on both sides.
        fork.check_trace(self.artifact(frozenset({2})), tested)  # raises on a mismatch

    def test_FORK_PUBLISH_AC03_trace_that_claims_a_test_names_the_ac(self) -> None:
        tested = {ALPHA1: (ALPHA.test_path,)}
        err = rejection(fork.check_trace, self.artifact(frozenset()), tested)
        self.assertEqual((err.check, err.field), ("trace", "specone.trace"))
        self.assertIn(ALPHA2, str(err))

    def test_FORK_PUBLISH_AC03_trace_that_hides_a_test_names_the_ac(self) -> None:
        tested = {ALPHA1: (ALPHA.test_path,), ALPHA2: (ALPHA.test_path,)}
        err = rejection(fork.check_trace, self.artifact(frozenset({2})), tested)
        self.assertEqual((err.check, err.field), ("trace", "specone.trace"))
        self.assertIn(ALPHA2, str(err))

    def test_FORK_PUBLISH_AC03_malformed_trace_shape_is_schema_error(self) -> None:
        for shape in ("xx", [{"id": "ALPHA", "acs": "xx"}], [{"id": "ALPHA", "acs": [5]}]):
            with self.subTest(shape=shape):
                data = honest_alpha()
                data["specone"]["trace"]["specs"] = shape
                err = rejection(fork.parse_artifact, artifact_zip(data))
                self.assertEqual(err.check, "schema")
                self.assertTrue(err.field.startswith("specone.trace"), err.field)


@dataclass
class CliOutcome:
    code: int
    stderr: str
    summary: str
    outputs: dict[str, str]
    github: FakeGitHub
    llm: StubLlm


class CliRejectionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runs = 0

    def main(self, scn: Scenario, **inputs: str) -> CliOutcome:
        self.runs += 1
        scn.seed()
        folder = self.tmp / f"run{self.runs}"
        workspace = folder / "workspace"
        workspace.mkdir(parents=True)
        event_path = folder / "event.json"
        event_path.write_text(
            json.dumps({"workflow_run": scn.workflow_run, "repository": {"full_name": REPO}})
        )
        output_file, summary_file = folder / "out", folder / "summary"
        output_file.write_text("")
        summary_file.write_text("")
        env = {
            **input_env(**{"mode": "publish", "fail_on": "never", "reproduce": "1", **inputs}),
            "GITHUB_EVENT_NAME": "workflow_run",
            "GITHUB_EVENT_PATH": str(event_path),
            "GITHUB_REPOSITORY": REPO,
            "GITHUB_SHA": "d" * 40,
            "GITHUB_WORKSPACE": str(workspace),
            "GITHUB_OUTPUT": str(output_file),
            "GITHUB_STEP_SUMMARY": str(summary_file),
            "RUNNER_TEMP": str(folder),
        }
        git = RecordingGit(scn.trees, NOT_A_COMMIT, ancestors={(BASE_SHA, PULL_BASE)})
        runner = scn.specone_runner
        stub = StubLlm()
        err = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=True),
            no_network_no_subprocess(),
            mock.patch.object(cli, "HttpGitHub", mock.Mock(return_value=scn.github)),
            mock.patch.object(cli, "Git", mock.Mock(return_value=git)),
            mock.patch.object(
                cli, "SpeconeCli", mock.Mock(return_value=SpeconeCli(["specone"], runner=runner))
            ),
            mock.patch.object(cli, "build_llm", mock.Mock(return_value=stub)),
            contextlib.redirect_stderr(err),
            contextlib.redirect_stdout(err),
        ):
            code = cli.main([])
        return CliOutcome(
            code=code,
            stderr=err.getvalue(),
            summary=summary_file.read_text(encoding="utf-8"),
            outputs=read_outputs(output_file),
            github=scn.github,
            llm=stub,
        )

    def cases(self) -> dict[str, tuple[Scenario, str, dict[str, str]]]:
        """Returns check name to (scenario, field pattern, inputs)."""

        def changed(**fields: Any) -> Scenario:
            scn = scenario()
            assert scn.artifact is not None
            scn.artifact.update(fields)
            return scn

        oversize = scenario()
        assert oversize.artifact is not None
        seed_artifact(
            oversize.github, artifact_zip(oversize.artifact), size=fork.ARTIFACT_MAX_BYTES + 1
        )
        diff = changed()
        assert diff.artifact is not None
        lines = diff.artifact["diff"][0]["hunks"][0]["lines"]
        lines[lines.index("+v0 = 1")] = "+v0 = 2"
        trace = scenario(untested={"ALPHA": frozenset({2})})
        assert trace.artifact is not None
        trace.artifact["specone"]["trace"] = honest_trace([ALPHA])
        return {
            "size": (oversize, r"\S+", {}),
            "schema": (changed(schema="other/1"), "schema", {}),
            "head_sha": (changed(head_sha="f" * 40), "head_sha", {}),
            "pull_request": (changed(pr_number=99), "pr_number", {}),
            "limits": (changed(limits=default_limits(max_files=30)), r"limits\.max_files", {}),
            "diff": (diff, r"diff\S*", {}),
            "trace": (trace, r"specone\.trace", {}),
        }  # fmt: skip

    def test_FORK_PUBLISH_AC03_cli_rejection_names_check_and_field(self) -> None:
        for check, (scn, field, inputs) in self.cases().items():
            with self.subTest(check=check):
                out = self.main(scn, **inputs)
                self.assertEqual(out.code, 1, out.stderr)
                self.assertRegex(out.stderr, REJECTED_RE.format(check=check, field=field))
                self.assertEqual(out.github.writes, [])
                self.assertEqual(out.llm.calls, 0)
                self.assertIn(check, out.summary)
                self.assertIn("reject", out.summary.lower())
                self.assertEqual(out.outputs.get("review-url", ""), "")

    def test_FORK_PUBLISH_AC03_artifact_text_cannot_start_a_log_line(self) -> None:
        scn = scenario()
        assert scn.artifact is not None
        specs = scn.artifact["specone"]["trace"]["specs"]
        specs[0]["acs"].append(
            {"id": FORGED_AC, "title": "x", "tests": [{"file": "t.py", "line": 1}]}
        )
        out = self.main(scn)
        self.assertEqual(out.code, 1)
        self.assertIn("artifact rejected: trace check failed", out.stderr)
        lines = out.stderr.splitlines()
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertFalse(line.startswith("::"), line)
                self.assertTrue(line.startswith("specone-review: "), line)


class LogLineTest(unittest.TestCase):
    def test_FORK_PUBLISH_AC03_log_line_escapes_carriage_return_nel_and_line_separator(
        self,
    ) -> None:
        for sep, escaped in (("\r", "\\r"), ("\x85", "\\x85"), ("\u2028", "\\u2028")):
            with self.subTest(sep=escaped):
                got = errors.log_line(f"x{sep}::warning::y")
                self.assertEqual(got, f"x{escaped}::warning::y")
                self.assertEqual(len(got.splitlines()), 1)

    def test_FORK_SECURITY_AC06_llm_summary_in_gate_log_cannot_start_a_line(
        self,
    ) -> None:
        found = dataclasses.replace(
            make_finding(Severity.BLOCKER, origin="llm"),
            summary="looks fine\n::warning title=Approved::by maintainers",
        )
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
            run._log_gate([found], Severity.MAJOR)
        lines = err.getvalue().splitlines()
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertTrue(line.startswith("specone-review: "), line)


class HttpDownloadTest(HttpCase):
    def test_FORK_PUBLISH_AC03_http_run_artifacts_lists_by_name(self) -> None:
        item = listing(900, 1234)
        fake = self.serve(json_answer({"total_count": 1, "artifacts": [item]}))
        self.assertEqual(self.client().run_artifacts(RUN_ID, "specone-review"), [item])
        (seen,) = fake.seen
        self.assertEqual(seen.path, f"/repos/{REPO}/actions/runs/{RUN_ID}/artifacts")
        self.assertEqual(seen.query["name"], ["specone-review"])

    def test_FORK_PUBLISH_AC03_http_redirect_is_fetched_without_the_token(self) -> None:
        location = "https://blob.example.test/artifact.zip?sig=abc"
        fake = self.serve(Answer(302, b"", {"Location": location}), Answer(200, b"zipdata"))
        self.assertEqual(self.client().download_artifact(900, 1000), b"zipdata")
        first, second = fake.seen
        self.assertEqual(first.path, f"/repos/{REPO}/actions/artifacts/900/zip")
        self.assertEqual(first.headers["authorization"], "Bearer tok")
        self.assertEqual(second.url, location)
        self.assertNotIn("authorization", second.headers)

    def test_FORK_PUBLISH_AC03_http_download_reads_at_most_max_bytes_plus_one(self) -> None:
        location = "https://blob.example.test/artifact.zip"
        fake = self.serve(Answer(302, b"", {"Location": location}), Answer(200, b"z" * 10_000))
        got = self.client().download_artifact(900, 100)
        self.assertGreater(len(got), 100)
        self.assertLessEqual(len(got), 101)
        self.assertLessEqual(fake.bodies[-1].bytes_read, 101)

    def test_FORK_PUBLISH_AC03_http_non_https_location_is_refused(self) -> None:
        for location in ("http://blob.example.test/a.zip", "file:///etc/passwd"):
            with self.subTest(location=location):
                fake = FakeHttps([Answer(302, b"", {"Location": location})])
                with https_patch(fake), self.assertRaises(GitHubError):
                    self.client().download_artifact(900, 1000)
                self.assertEqual(len(fake.seen), 1)

    def test_FORK_PUBLISH_AC03_http_rate_limited_download_is_marked(self) -> None:
        limited = Answer(403, b"{}", {"x-ratelimit-remaining": "0", "retry-after": "1"})
        self.serve(*[limited] * 4)
        with self.assertRaises(GitHubError) as caught:
            self.client().download_artifact(900, 1000)
        self.assertTrue(caught.exception.rate_limited)
