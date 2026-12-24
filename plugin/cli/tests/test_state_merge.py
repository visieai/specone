"""Tests for the `state.json` merge driver (spec: STATE-MERGE, AC01 to AC04).

The driver runs in process through `run_cli` on three temporary files; one
test per outcome runs a real `git merge` in a temporary repository with the
driver set to this checkout's CLI.
"""

from __future__ import annotations

import copy
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tests.git_support import commit_all, git, git_env
from tests.schema_check import check, load_schema
from tests.support import run_cli

CLI_SRC = Path(__file__).resolve().parents[1] / "src"
LINE = "specs/features/*/state.json merge=specone-state"
DRIVER = ".specone/bin/specone state merge %O %A %B %P"


def history(*moves: str) -> list[dict[str, Any]]:
    """Builds a history whose entries move through `moves` in order."""
    out: list[dict[str, Any]] = []
    previous: str | None = None
    for index, target in enumerate(moves):
        out.append(
            {
                "from": previous,
                "to": target,
                "at": f"2026-12-0{index + 1}T00:00:00Z",
                "by": "specone",
                "note": "",
                "rework": False,
                "forced": False,
            }
        )
        previous = target
    return out


def run(name: str, at: str | None, **extra: Any) -> dict[str, Any]:
    """Builds a minimal run record."""
    item: dict[str, Any] = {
        "phase": "green",
        "command": name,
        "cwd": ".",
        "exit_code": 0,
        "timed_out": False,
        "matched": True,
        "commit": None,
        "dirty": False,
        "duration_s": 1.0,
        "output_tail": "",
        "move_index": 2,
        **extra,
    }
    if at is not None:
        item["started_at"] = at
    return item


def state(
    moves: tuple[str, ...] = ("draft", "approved", "implementing"), **extra: Any
) -> dict[str, Any]:
    """Builds a state record for spec X."""
    data: dict[str, Any] = {
        "schema_version": 1,
        "id": "X",
        "state": moves[-1],
        "lane": "full",
        "approval": None,
        "blocked_from": None,
        "question": None,
        "runs": [],
        "history": history(*moves),
    }
    data.update(extra)
    return data


class MergeCase(unittest.TestCase):
    """Runs the driver on three files in a temporary folder."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def merge(self, base: Any, ours: Any, theirs: Any, *flags: str) -> tuple[int, str, str, str]:
        """Writes the three files (a str is written as is) and runs the driver.

        Returns:
            The exit code, stdout, stderr and the ours file's text afterwards.
        """
        paths = []
        for name, value in (("base", base), ("ours", ours), ("theirs", theirs)):
            path = self.tmp / name
            text = value if isinstance(value, str) else json.dumps(value, indent=2) + "\n"
            path.write_text(text, encoding="utf-8")
            paths.append(str(path))
        code, out, err = run_cli(
            ["--root", str(self.tmp), "state", "merge", *paths, "specs/x/state.json", *flags]
        )
        return code, out, err, (self.tmp / "ours").read_text(encoding="utf-8")

    def merged(self, base: Any, ours: Any, theirs: Any) -> dict[str, Any]:
        """Runs the driver, asserts a clean merge and returns the merged object."""
        code, _out, err, text = self.merge(base, ours, theirs)
        self.assertEqual(code, 0, err)
        result: dict[str, Any] = json.loads(text)
        return result

    def assert_conflict(self, base: Any, ours: Any, theirs: Any) -> str:
        """Asserts exit 1 and returns stderr."""
        code, _out, err, _text = self.merge(base, ours, theirs)
        self.assertEqual(code, 1, err)
        return err

    # A real repository with the driver set to this checkout's CLI.
    def repo(self) -> Path:
        self.env = git_env({"PYTHONPATH": str(CLI_SRC), "SPECONE_NO_UPDATE_CHECK": "1"})
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q", env=self.env)
        driver = f"{shlex.quote(sys.executable)} -m specone state merge %O %A %B %P"
        git(repo, "config", "merge.specone-state.driver", driver, env=self.env)
        (repo / ".gitattributes").write_text(
            "specs/*/state.json merge=specone-state\n", encoding="utf-8"
        )
        (repo / "specs/x").mkdir(parents=True)
        (repo / "specs/x/state.json").write_text(
            json.dumps(state(), indent=2) + "\n", encoding="utf-8"
        )
        commit_all(repo, "base")
        git(repo, "branch", "side", env=self.env)
        return repo

    def branch_change(self, repo: Path, branch: str, change: Any) -> None:
        git(repo, "checkout", "-q", branch, env=self.env)
        path = repo / "specs/x/state.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        commit_all(repo, branch)


class RunsTests(MergeCase):
    """STATE-MERGE-AC01."""

    def test_STATE_MERGE_AC01_runs_from_both_sides_joined_once_in_time_order(self) -> None:
        old = run("old", "2026-12-05T00:00:00Z")
        base = state(runs=[old])
        same = run("same", "2026-12-07T00:00:00Z")
        ours = state(runs=[old, run("a", "2026-12-08T00:00:00Z"), same])
        theirs = state(runs=[old, same, run("b", "2026-12-06T00:00:00Z")])
        theirs["runs"].append(run("c", "2026-12-08T00:00:00Z"))
        names = [r["command"] for r in self.merged(base, ours, theirs)["runs"]]
        self.assertEqual(names, ["old", "b", "same", "a", "c"])  # ours first on equal times

    def test_STATE_MERGE_AC01_run_trimmed_on_one_side_is_left_out(self) -> None:
        old = run("old", "2026-12-05T00:00:00Z")
        base = state(runs=[old])
        ours = state(runs=[run("a", "2026-12-08T00:00:00Z")])  # trimmed `old`
        theirs = state(runs=[old, run("b", "2026-12-09T00:00:00Z")])
        names = [r["command"] for r in self.merged(base, ours, theirs)["runs"]]
        self.assertEqual(names, ["a", "b"])

    def test_STATE_MERGE_AC01_result_trimmed_as_append_run_trims(self) -> None:
        from specone.workflow import trim_runs

        ours_runs = [run("t", f"2026-12-10T00:{i:02d}:00Z", n=i) for i in range(40)]
        theirs_runs = [run("t", f"2026-12-10T01:{i:02d}:00Z", n=i) for i in range(40)]
        expected = state(runs=ours_runs + theirs_runs)
        trim_runs(expected)
        got = self.merged(state(), state(runs=ours_runs), state(runs=theirs_runs))
        self.assertLess(len(got["runs"]), 80)
        self.assertEqual(got["runs"], expected["runs"])

    def test_STATE_MERGE_AC01_written_as_specone_writes_and_matches_schema(self) -> None:
        base = state()
        ours = state(runs=[run("a", "2026-12-08T00:00:00Z")])
        theirs = state(runs=[run("b", "2026-12-09T00:00:00Z")], knowledge=None)
        code, _out, err, text = self.merge(base, ours, theirs)
        self.assertEqual(code, 0, err)
        data = json.loads(text)
        self.assertEqual(text, json.dumps(data, indent=2) + "\n")
        self.assertEqual(list(data), [*ours, "knowledge"])  # ours' order, then theirs' new keys
        # The schema describes `state get`: the file's fields, without `schema_version`.
        shown = {"schema": "specone.state/1", "ok": True, **data}
        del shown["schema_version"]
        shown["review_fix_rounds"] = 0  # computed by `state get` (REVIEW-LOOP-AC02), not stored
        self.assertEqual(check(shown, load_schema("state-1")), [])

    def test_STATE_MERGE_AC01_added_run_without_started_at_on_both_sides_conflicts(self) -> None:
        ours = state(runs=[run("a", None)])
        theirs = state(runs=[run("b", "2026-12-09T00:00:00Z")])
        self.assertIn("started_at", self.assert_conflict(state(), ours, theirs))

    def test_STATE_MERGE_AC01_real_git_merge_joins_runs(self) -> None:
        repo = self.repo()
        self.branch_change(
            repo, "side", lambda s: s["runs"].append(run("b", "2026-12-09T01:00:00Z"))
        )
        self.branch_change(
            repo, "main", lambda s: s["runs"].append(run("a", "2026-12-09T00:00:00Z"))
        )
        git(repo, "merge", "-q", "--no-edit", "side", env=self.env)
        merged = json.loads((repo / "specs/x/state.json").read_text(encoding="utf-8"))
        self.assertEqual([r["command"] for r in merged["runs"]], ["a", "b"])


class OneSideTests(MergeCase):
    """STATE-MERGE-AC02."""

    def test_STATE_MERGE_AC02_history_from_the_side_that_extended_it(self) -> None:
        base = state()
        moved = state(("draft", "approved", "implementing", "verifying"))
        got = self.merged(base, state(runs=[run("a", "2026-12-09T00:00:00Z")]), moved)
        self.assertEqual(got["history"], moved["history"])
        self.assertEqual(got["state"], "verifying")
        self.assertEqual(len(got["runs"]), 1)

    def test_STATE_MERGE_AC02_same_history_extension_on_both_sides_is_kept(self) -> None:
        moved = state(("draft", "approved", "implementing", "verifying"))
        self.assertEqual(self.merged(state(), moved, copy.deepcopy(moved))["state"], "verifying")

    def test_STATE_MERGE_AC02_field_changed_on_one_side_is_taken(self) -> None:
        theirs = state(approval={"by": "o"}, question="q")
        ours = state(lane="quick")
        got = self.merged(state(), ours, theirs)
        self.assertEqual(
            (got["approval"], got["question"], got["lane"]), ({"by": "o"}, "q", "quick")
        )

    def test_STATE_MERGE_AC02_same_change_on_both_sides_is_kept(self) -> None:
        got = self.merged(state(), state(question="q"), state(question="q"))
        self.assertEqual(got["question"], "q")

    def test_STATE_MERGE_AC02_last_review_keeps_the_later_time(self) -> None:
        early = {"commit": "a", "at": "2026-12-09T00:00:00Z"}
        late = {"commit": "b", "at": "2026-12-09T01:00:00Z"}
        self.assertEqual(
            self.merged(state(), state(last_review=late), state(last_review=early))["last_review"],
            late,
        )
        self.assertEqual(
            self.merged(state(), state(last_sync=early), state(last_sync=late))["last_sync"], late
        )

    def test_STATE_MERGE_AC02_last_review_with_equal_time_conflicts(self) -> None:
        one = {"commit": "a", "at": "2026-12-09T00:00:00Z"}
        two = {"commit": "b", "at": "2026-12-09T00:00:00Z"}
        self.assert_conflict(state(), state(last_review=one), state(last_review=two))

    def test_STATE_MERGE_AC02_state_not_the_last_move_conflicts(self) -> None:
        moved = state(("draft", "approved", "implementing", "verifying"))
        stuck = state(state="reviewing")  # changed state with no move
        self.assert_conflict(state(), stuck, moved)

    def test_STATE_MERGE_AC02_draft_with_empty_history_is_merged(self) -> None:
        new = state(("draft",), history=[])
        got = self.merged(new, state(("draft",), history=[], lane="quick"), new)
        self.assertEqual((got["state"], got["lane"], got["history"]), ("draft", "quick", []))
        self.assert_conflict(new, state(("draft",), history=[], state="approved"), new)


class ConflictTests(MergeCase):
    """STATE-MERGE-AC03."""

    def test_STATE_MERGE_AC03_unjoinable_inputs_exit_1(self) -> None:
        verifying = state(("draft", "approved", "implementing", "verifying"))
        blocked = state(("draft", "approved", "implementing", "blocked"))
        cases: dict[str, tuple[Any, Any, Any]] = {
            "history differs": (state(), verifying, blocked),
            "field differs": (state(), state(question="a"), state(question="b")),
            "base not a prefix": (verifying, state(), state()),
            "id differs": (state(), state(id="Y"), state()),
            "schema differs": (state(), state(), state(schema_version=2)),
            "empty": (state(), "", state()),
            "not an object": (state(), state(), "[1]\n"),
            "not JSON": ("{", state(), state()),
            "runs not a list": (state(), state(runs={}), state()),
            "history not a list": (state(), state(), state(history=None)),
        }
        for name, (base, ours, theirs) in cases.items():
            with self.subTest(name):
                self.assert_conflict(base, ours, theirs)

    def test_STATE_MERGE_AC03_writes_git_line_merge_into_ours(self) -> None:
        ours, theirs = state(question="a"), state(question="b")
        _code, _out, _err, text = self.merge(state(), ours, theirs)
        self.assertIn("<<<<<<<", text)
        self.assertIn('"question": "a"', text)
        self.assertIn('"question": "b"', text)

    def test_STATE_MERGE_AC03_stderr_names_the_first_reason(self) -> None:
        verifying = state(("draft", "approved", "implementing", "verifying"))
        blocked = state(("draft", "approved", "implementing", "blocked"))
        err = self.assert_conflict(state(), verifying, blocked)
        self.assertEqual(err.strip(), "state.json merge: both sides moved X (history differs)")

    def test_STATE_MERGE_AC03_json_payload(self) -> None:
        code, out, _err, _text = self.merge(
            state(), state(question="a"), state(question="b"), "--json"
        )
        payload = json.loads(out)
        self.assertEqual((code, payload["merged"]), (1, False))
        self.assertTrue(payload["reasons"])
        self.assertEqual(check(payload, load_schema("state-merge-1")), [])
        code, out, _err, _text = self.merge(state(), state(), state(question="b"), "--json")
        payload = json.loads(out)
        self.assertEqual((code, payload["merged"], payload["reasons"]), (0, True, []))
        self.assertEqual(check(payload, load_schema("state-merge-1")), [])

    def test_STATE_MERGE_AC03_real_git_merge_marks_the_file_conflicted(self) -> None:
        repo = self.repo()
        self.branch_change(repo, "side", lambda s: s.update(question="b"))
        self.branch_change(repo, "main", lambda s: s.update(question="a"))
        subprocess.run(
            ["git", "merge", "-q", "--no-edit", "side"],
            cwd=repo,
            env=self.env,
            capture_output=True,
            check=False,
        )
        self.assertIn("UU specs/x/state.json", git(repo, "status", "--short", env=self.env))


class InitTests(unittest.TestCase):
    """STATE-MERGE-AC04."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def git_repo(self) -> None:
        git(self.root, "init", "-q")

    def init(self, *extra: str) -> dict[str, Any]:
        code, out, err = run_cli(["--root", str(self.root), "init", "--json", *extra])
        self.assertEqual(code, 0, out + err)
        payload: dict[str, Any] = json.loads(out)
        self.assertEqual(check(payload, load_schema("init-1")), [])
        return payload

    def local(self, key: str) -> str:
        return git(self.root, "config", "--local", "--get", key)

    def codes(self, payload: dict[str, Any]) -> set[str]:
        return {w["code"] for w in payload["warnings"]}

    def test_STATE_MERGE_AC04_line_added_and_listed(self) -> None:
        self.git_repo()
        payload = self.init()
        self.assertIn(".gitattributes", payload["created"])
        lines = (self.root / ".gitattributes").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, [LINE])
        # STATE-MERGE-AC04: the commit step names the file init wrote, so the line is shared.
        self.assertIn(".gitattributes", payload["commit"].split())

    def test_STATE_MERGE_AC04_existing_file_gets_the_line_at_the_end(self) -> None:
        self.git_repo()
        (self.root / ".specone").mkdir()
        (self.root / ".specone/config.toml").write_text(
            'specs_dir = "docs/specs"\n', encoding="utf-8"
        )
        (self.root / ".gitattributes").write_text("* text=auto\n*.png binary", encoding="utf-8")
        payload = self.init()
        self.assertIn(".gitattributes", payload["updated"])
        text = (self.root / ".gitattributes").read_text(encoding="utf-8")
        self.assertEqual(
            text, "* text=auto\n*.png binary\ndocs/specs/*/state.json merge=specone-state\n"
        )

    def test_STATE_MERGE_AC04_git_config_set_to_the_launcher(self) -> None:
        self.git_repo()
        payload = self.init()
        self.assertEqual(self.local("merge.specone-state.driver"), DRIVER)
        self.assertTrue(self.local("merge.specone-state.name"))
        self.assertEqual(payload["merge_driver"]["action"], "set")

    def test_STATE_MERGE_AC04_other_driver_is_kept_with_a_warning(self) -> None:
        self.git_repo()
        git(self.root, "config", "merge.specone-state.driver", "my-driver %A")
        payload = self.init()
        self.assertEqual(self.local("merge.specone-state.driver"), "my-driver %A")
        self.assertIn("merge_driver_kept", self.codes(payload))

    def test_STATE_MERGE_AC04_second_init_changes_nothing(self) -> None:
        self.git_repo()
        self.init()
        before = (self.root / ".gitattributes").read_text(encoding="utf-8")
        payload = self.init()
        self.assertIn(".gitattributes", payload["skipped"])
        self.assertNotIn(".gitattributes", payload["commit"].split())
        self.assertEqual(payload["merge_driver"]["action"], "unchanged")
        self.assertEqual((self.root / ".gitattributes").read_text(encoding="utf-8"), before)
        self.assertFalse({"merge_driver_kept", "merge_driver_not_set"} & self.codes(payload))

    def test_STATE_MERGE_AC04_outside_git_line_added_config_skipped(self) -> None:
        payload = self.init()
        self.assertIn(".gitattributes", payload["created"])
        self.assertIn("merge_driver_not_set", self.codes(payload))
        self.assertEqual(payload["merge_driver"]["action"], "skipped")

    def test_STATE_MERGE_AC04_dry_run_writes_nothing_and_lists_both(self) -> None:
        self.git_repo()
        payload = self.init("--dry-run")
        self.assertFalse((self.root / ".gitattributes").exists())
        self.assertIn(".gitattributes", payload["created"])
        self.assertEqual(payload["merge_driver"]["action"], "set")
        self.assertNotIn("merge.specone-state", git(self.root, "config", "--local", "--list"))


if __name__ == "__main__":
    unittest.main()
