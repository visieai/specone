"""Tests for one clean verify run counting for every spec (spec: VERIFY-ONCE).

`specone testrun B --phase verify --skip-proven` records a `proven_by`
verify run, without running the command, when another spec has a clean
passing run of the same command (`command_sha256`) in the same folder
(`cwd`) at HEAD. Any failed run of it at that commit, or a state file that
cannot be read, refuses the reuse and makes a `proven_by` run stop counting
at done. The verify skill passes `--skip-proven` with `check`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from unittest import mock

from tests.flow_support import (
    json_out,
    portable_skill_text,
    read_state,
    spec_md,
    spec_rel,
    state_file,
    write_state,
)
from tests.git_support import git, git_env
from tests.schema_check import check, load_schema
from tests.support import PY, run_cli
from tests.test_done_lean import sha
from tests.test_plugin_files import normalize
from tests.test_skill_verify import PORTABLE, SKILL, steps
from tests.test_workflow import AC1, AC2, SPEC, GuardHelpers, path_to

DOCS = Path(__file__).resolve().parents[3] / "docs"
OTHER = "OTHER"
THIRD = "ZETA"
APP_CONFIG = '[[apps]]\nname = "app"\npath = "."\n'
CHECK = "make check"
CHECK_CONFIG = APP_CONFIG + f'check = "{CHECK}"\n'
TEST_CONFIG = APP_CONFIG + 'test = "python -m unittest"\n'
VERIFY_INDEX = len(path_to("verifying"))
COPIED = (
    "command",
    "command_sha256",
    "cwd",
    "exit_code",
    "timed_out",
    "commit",
    "duration_s",
    "started_at",
    "output_tail",
    "collection_error",
)


def clean_run(command: str, commit: str | None, **fields: Any) -> dict[str, Any]:
    """Builds a clean passing verify run of a command at a commit.

    Args:
        command: The raw command.
        commit: The recorded commit.
        **fields: Fields to change.

    Returns:
        A run dict as in the state file contract.
    """
    run: dict[str, Any] = {
        "phase": "verify",
        "command": command,
        "command_sha256": sha(command),
        "cwd": ".",
        "exit_code": 0,
        "timed_out": False,
        "matched": True,
        "commit": commit,
        "dirty": False,
        "duration_s": 312.5,
        "started_at": "2026-12-20T10:00:00Z",
        "output_tail": "all checks passed",
        "move_index": VERIFY_INDEX,
        "collection_error": False,
    }
    run.update(fields)
    return run


def failed_run(command: str, commit: str | None, **fields: Any) -> dict[str, Any]:
    """Builds a failed verify run of a command at a commit."""
    return clean_run(command, commit, exit_code=1, matched=False, **fields)


class SharedProofCase(GuardHelpers):
    """Helpers: DEMO (spec B) and other specs in one git project."""

    def setUp(self) -> None:
        """Runs every test with a clean git environment and a marker path."""
        self.enterContext(mock.patch.dict(os.environ, git_env(), clear=True))
        self.marker = self.tmp() / "ran"
        # A command that leaves a mark outside the project when it runs.
        self.cmd = f"{PY} -c \"import pathlib; pathlib.Path(r'{self.marker}').touch()\""

    def committed(self, config: str = APP_CONFIG, others: tuple[str, ...] = (OTHER,)) -> Path:
        """Writes DEMO and other specs, commits them all and returns the root.

        Args:
            config: The `.specone/config.toml` text.
            others: The IDs of the other specs.

        Returns:
            The project root.
        """
        extra = {spec_rel(o): spec_md(o) for o in others}
        extra.update({"tests/test_demo.py": f"# covers {AC1} and {AC2}\n", "src.py": "x = 1\n"})
        root = self.project(config=config, extra=extra)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root

    def head(self, root: Path) -> str:
        """Returns the HEAD commit."""
        return git(root, "rev-parse", "HEAD").strip()

    def other(self, root: Path, runs: list[dict[str, Any]], spec_id: str = OTHER) -> None:
        """Writes another spec in verifying with some runs."""
        write_state(root, spec_id, state="verifying", history=path_to("verifying"), runs=runs)

    def verifying(self, root: Path, runs: list[dict[str, Any]] | None = None) -> None:
        """Writes DEMO in verifying with some runs."""
        write_state(root, SPEC, state="verifying", history=path_to("verifying"), runs=runs or [])

    def skip(self, root: Path, command: str | None = None) -> tuple[int, dict[str, Any]]:
        """Runs `testrun DEMO --phase verify --cmd <command> --skip-proven --json`."""
        argv = ["testrun", SPEC, "--phase", "verify", "--cmd", command or self.cmd]
        return json_out([*argv, "--skip-proven", "--root", str(root)])

    def assert_ran(self, root: Path, before: int, payload: dict[str, Any]) -> None:
        """Asserts the command ran and one own verify run was recorded."""
        self.assertTrue(self.marker.exists(), payload)
        self.assertNotIn("skipped", payload)
        self.assertNotIn("proven_by", payload)
        runs = read_state(root, SPEC)["runs"]
        self.assertEqual(len(runs), before + 1, runs)
        self.assertNotIn("proven_by", runs[-1])
        self.assertEqual(runs[-1]["command_sha256"], sha(self.cmd))


class ReuseTest(SharedProofCase):
    """VERIFY-ONCE-AC01: a clean passing run of another spec is reused and recorded."""

    def test_VERIFY_ONCE_AC01_reuse_records_proven_by_run(self) -> None:
        # VERIFY-ONCE-AC01: the command is not run; B gets one verify run
        # copied from A's, marked proven_by A, with B's move_index.
        for phase in ("green", "verify"):
            with self.subTest(phase=phase):
                self.marker.unlink(missing_ok=True)
                root = self.committed()
                head = self.head(root)
                source = clean_run(self.cmd, head, phase=phase, move_index=3)
                self.other(root, [source])
                self.verifying(root)
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assertFalse(self.marker.exists(), "the command ran")
                self.assertEqual(payload.get("skipped"), "proven", payload)
                self.assertEqual(payload.get("proven_by"), OTHER, payload)
                self.assertEqual(payload.get("proof"), source, payload)
                runs = read_state(root, SPEC)["runs"]
                self.assertEqual(len(runs), 1, runs)
                record = runs[0]
                self.assertEqual(payload.get("run"), record)
                self.assertEqual(record["phase"], "verify")
                self.assertEqual(record["proven_by"], OTHER)
                self.assertIs(record["matched"], True)
                self.assertIs(record["dirty"], False)
                self.assertEqual(record["move_index"], len(path_to("verifying")))
                for key in COPIED:
                    self.assertEqual(record[key], source[key], key)
                self.assertEqual(check(payload, load_schema("testrun-1")), [], payload)
                code, state = self.cli(root, "state", "get", SPEC)
                self.assertEqual(code, 0, state)
                self.assertEqual(check(state, load_schema("state-1")), [], state)

    def test_VERIFY_ONCE_AC01_text_names_source_and_loader_warning(self) -> None:
        # VERIFY-ONCE-AC01: the text names A; ignored_loaders is copied and its
        # warning repeated.
        root = self.committed()
        source = clean_run(self.cmd, self.head(root), ignored_loaders=["conftest.py"])
        self.other(root, [source])
        self.verifying(root)
        argv = ["testrun", SPEC, "--phase", "verify", "--cmd", self.cmd, "--skip-proven"]
        code, out, _err = run_cli([*argv, "--root", str(root)])
        self.assertEqual(code, 0, out)
        self.assertFalse(self.marker.exists(), "the command ran")
        self.assertIn(OTHER, out)
        self.assertIn("conftest.py", out)
        self.assertIn("git-ignored", out)
        self.assertEqual(read_state(root, SPEC)["runs"][0]["ignored_loaders"], ["conftest.py"])

    def test_VERIFY_ONCE_AC01_works_for_check_command(self) -> None:
        # VERIFY-ONCE-AC01: any command counts, the app's check included.
        root = self.committed(config=CHECK_CONFIG)
        source = clean_run(CHECK, self.head(root))
        self.other(root, [source])
        self.verifying(root)
        code, payload = self.skip(root, CHECK)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload.get("proven_by"), OTHER, payload)
        self.assertEqual(read_state(root, SPEC)["runs"][0]["command_sha256"], sha(CHECK))

    def test_VERIFY_ONCE_AC01_own_proof_wins(self) -> None:
        # VERIFY-ONCE-AC01: B's own proof (DONE-LEAN-AC02) is checked first and
        # wins: nothing is recorded and there is no proven_by.
        config = APP_CONFIG + f"test = '''{self.cmd}'''\n"
        root = self.committed(config=config)
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head)])
        own = clean_run(self.cmd, head, phase="green", move_index=len(path_to("implementing")))
        self.verifying(root, [own])
        code, payload = self.skip(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload.get("skipped"), "proven", payload)
        self.assertNotIn("proven_by", payload)
        self.assertEqual(payload.get("proof"), own)
        self.assertEqual(read_state(root, SPEC)["runs"], [own])

    def test_VERIFY_ONCE_AC01_earlier_passing_verify_run_records_nothing(self) -> None:
        # VERIFY-ONCE-AC01: B already has a passing verify run of the command at
        # HEAD (own or proven_by): nothing runs or is recorded; it is the proof.
        root = self.committed()
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head)])
        for name, earlier in (
            ("own", clean_run(self.cmd, head, started_at="2026-12-21T09:00:00Z")),
            ("proven_by", clean_run(self.cmd, head, proven_by=OTHER)),
        ):
            with self.subTest(earlier=name):
                self.verifying(root, [earlier])
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assertFalse(self.marker.exists(), "the command ran")
                self.assertEqual(payload.get("skipped"), "proven", payload)
                self.assertEqual(payload.get("proof"), earlier, payload)
                self.assertEqual(read_state(root, SPEC)["runs"], [earlier])

    def test_VERIFY_ONCE_AC01_earlier_run_needs_same_cwd_and_no_later_failure(self) -> None:
        # VERIFY-ONCE-AC01: an earlier verify run of B counts only with the same
        # cwd (one with no cwd is not proof), and a later failed run of the
        # command, also one with no command_sha256 (matched by masked text,
        # RUN-HASH-AC03), resets it: the command runs.
        root = self.committed()
        head = self.head(root)
        no_cwd = clean_run(self.cmd, head)
        del no_cwd["cwd"]
        from specone.secrets import mask_local_paths, mask_secret_values

        masked = mask_secret_values(mask_local_paths(self.cmd, root))
        failed = failed_run(self.cmd, head, started_at="2026-12-21T09:00:00Z")
        failed["command"] = masked
        del failed["command_sha256"]
        for name, runs in (
            ("no cwd", [no_cwd]),
            ("later hash-less failure", [clean_run(self.cmd, head), failed]),
        ):
            with self.subTest(case=name):
                self.marker.unlink(missing_ok=True)
                self.verifying(root, runs)
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assert_ran(root, len(runs), payload)

    def test_VERIFY_ONCE_AC01_newest_source_then_spec_id(self) -> None:
        # VERIFY-ONCE-AC01: the newest source by started_at is used; a tie is
        # broken by spec ID.
        for newer, expected in ((THIRD, THIRD), (None, OTHER)):
            with self.subTest(newer=newer):
                root = self.committed(others=(OTHER, THIRD))
                head = self.head(root)
                late = "2026-12-21T10:00:00Z"
                self.other(root, [clean_run(self.cmd, head)], OTHER)
                stamp = late if newer == THIRD else "2026-12-20T10:00:00Z"
                self.other(root, [clean_run(self.cmd, head, started_at=stamp)], THIRD)
                self.verifying(root)
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assertEqual(payload.get("proven_by"), expected, payload)

    def test_VERIFY_ONCE_AC01_proof_never_chains(self) -> None:
        # VERIFY-ONCE-AC01: a run with proven_by, or without command_sha256 or
        # cwd, is never a source: the command runs.
        for case in ("proven_by", "no_sha", "no_cwd"):
            with self.subTest(case=case):
                self.marker.unlink(missing_ok=True)
                root = self.committed(others=(OTHER, THIRD))
                source = clean_run(self.cmd, self.head(root))
                if case == "proven_by":
                    source["proven_by"] = THIRD
                else:
                    del source["command_sha256" if case == "no_sha" else "cwd"]
                self.other(root, [source])
                self.verifying(root)
                code, payload = self.skip(root)
                self.assertEqual(code, 0, payload)
                self.assert_ran(root, 0, payload)

    def test_VERIFY_ONCE_AC01_schemas_and_docs_list_proven_by(self) -> None:
        # VERIFY-ONCE-AC01: proven_by is an optional string on every run record
        # in the six schemas, and docs/cli-json.md lists it.
        names = ("testrun", "context", "handoff", "state", "state-list", "move")
        for name in names:
            with self.subTest(schema=name):
                schema = load_schema(f"{name}-1")
                found = list(_run_records(schema))
                self.assertTrue(found, name)
                for props, required in found:
                    self.assertEqual(props.get("proven_by", {}).get("type"), "string", name)
                    self.assertNotIn("proven_by", required, name)
        self.assertIn("proven_by", (DOCS / "cli-json.md").read_text(encoding="utf-8"))


def _run_records(node: Any) -> Any:
    """Yields `(properties, required)` of every run record object in a schema."""
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and "output_tail" in props and "move_index" in props:
            yield props, node.get("required", [])
        for value in node.values():
            yield from _run_records(value)
    elif isinstance(node, list):
        for value in node:
            yield from _run_records(value)


class RefuseTest(SharedProofCase):
    """VERIFY-ONCE-AC02: reuse is refused when the run may not cover this spec."""

    def refused(self, root: Path, runs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Runs the skip with B's runs and asserts the command ran itself."""
        self.marker.unlink(missing_ok=True)
        self.verifying(root, runs)
        code, payload = self.skip(root)
        self.assertEqual(code, 0, payload)
        self.assert_ran(root, len(runs or []), payload)
        return payload

    def test_VERIFY_ONCE_AC02_uncommitted_feature_file(self) -> None:
        # VERIFY-ONCE-AC02: B has an uncommitted feature file: no reuse.
        root = self.committed()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        (root / "src.py").write_text("x = 2\n", encoding="utf-8")
        self.refused(root)

    def test_VERIFY_ONCE_AC02_git_state_unknown(self) -> None:
        # VERIFY-ONCE-AC02: the git state is unknown (DIRTY_UNKNOWN or
        # DIRTY_OTHER_TREE): no reuse.
        from specone.workflow import DIRTY_OTHER_TREE, DIRTY_UNKNOWN

        root = self.committed()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        for sentinel in (DIRTY_UNKNOWN, DIRTY_OTHER_TREE):
            with self.subTest(sentinel=sentinel):
                target = "specone.workflow.dirty_feature_files"
                with mock.patch(target, return_value=[sentinel]):
                    self.refused(root)

    def test_VERIFY_ONCE_AC02_specs_folder_unlistable(self) -> None:
        # VERIFY-ONCE-AC02, AC03: a specs folder that cannot be listed is
        # unreadable, so it refuses reuse and spoils proven_by runs.
        from specone.project import load_project
        from specone.shared_proof import all_runs, spoiled

        root = self.committed()
        project = load_project(str(root))
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError("denied")):
            found = all_runs(project)
        self.assertEqual(found.unreadable, Path(spec_rel(OTHER)).parent.parent.as_posix(), found)
        reason = spoiled(found, clean_run(CHECK, self.head(root), proven_by=OTHER))
        self.assertIsNotNone(reason)
        self.assertIn("cannot be read", str(reason))

    def test_VERIFY_ONCE_AC02_source_not_clean_or_not_same(self) -> None:
        # VERIFY-ONCE-AC02: A's run dirty true or null, another command, another
        # cwd: no reuse.
        cases: dict[str, dict[str, Any]] = {
            "dirty": {"dirty": True},
            "dirty_unknown": {"dirty": None},
            "other_command": {"command_sha256": sha("make other")},
            "other_cwd": {"cwd": "sub"},
        }
        for case, fields in cases.items():
            with self.subTest(case=case):
                root = self.committed()
                self.other(root, [clean_run(self.cmd, self.head(root), **fields)])
                self.refused(root)

    def test_VERIFY_ONCE_AC02_source_not_at_head(self) -> None:
        # VERIFY-ONCE-AC02: A's commit is not HEAD, even when only runtime files
        # changed since: no reuse.
        root = self.committed()
        first = self.head(root)
        self.other(root, [clean_run(self.cmd, first)])
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "state only")
        self.refused(root)

    def test_VERIFY_ONCE_AC02_failed_run_by_any_spec(self) -> None:
        # VERIFY-ONCE-AC02: a failed green or verify run of the command at that
        # commit by any spec (A, B or another), before or after the pass,
        # dirty or not, refuses reuse.
        for case in ("a_after", "b_before", "third_dirty", "green_timed_out"):
            with self.subTest(case=case):
                root = self.committed(others=(OTHER, THIRD))
                head = self.head(root)
                passing = clean_run(self.cmd, head)
                b_runs: list[dict[str, Any]] = []
                if case == "a_after":
                    self.other(root, [passing, failed_run(self.cmd, head)])
                else:
                    self.other(root, [passing])
                if case == "b_before":
                    b_runs = [failed_run(self.cmd, head, started_at="2026-12-19T10:00:00Z")]
                if case == "third_dirty":
                    self.other(root, [failed_run(self.cmd, head, dirty=True)], THIRD)
                if case == "green_timed_out":
                    late = clean_run(self.cmd, head, phase="green", timed_out=True)
                    self.other(root, [late], THIRD)
                self.refused(root, b_runs)

    def test_VERIFY_ONCE_AC02_failed_run_without_hash_or_cwd(self) -> None:
        # VERIFY-ONCE-AC02: a failed run without command_sha256 matches by masked
        # text; one without cwd matches any cwd.
        for missing in ("command_sha256", "cwd"):
            with self.subTest(missing=missing):
                root = self.committed(others=(OTHER, THIRD))
                head = self.head(root)
                self.other(root, [clean_run(self.cmd, head)])
                failed = failed_run(self.cmd, head)
                del failed[missing]
                self.other(root, [failed], THIRD)
                self.refused(root)

    def test_VERIFY_ONCE_AC02_red_run_never_refuses(self) -> None:
        # VERIFY-ONCE-AC02 (constraints): a failing red run is not a failed run.
        root = self.committed(others=(OTHER, THIRD))
        head = self.head(root)
        self.other(root, [clean_run(self.cmd, head)])
        self.other(root, [failed_run(self.cmd, head, phase="red")], THIRD)
        self.verifying(root)
        code, payload = self.skip(root)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload.get("proven_by"), OTHER, payload)

    def test_VERIFY_ONCE_AC02_unreadable_state_file(self) -> None:
        # VERIFY-ONCE-AC02: a state file that cannot be parsed, or is a symlink,
        # refuses reuse; the text names that file.
        for case in ("invalid", "symlink"):
            with self.subTest(case=case):
                root = self.committed(others=(OTHER, THIRD))
                self.other(root, [clean_run(self.cmd, self.head(root))])
                bad = state_file(root, THIRD)
                bad.parent.mkdir(parents=True, exist_ok=True)
                if case == "invalid":
                    bad.write_text("{not json", encoding="utf-8")
                else:
                    bad.symlink_to(state_file(root, OTHER))
                self.marker.unlink(missing_ok=True)
                self.verifying(root)
                argv = ["testrun", SPEC, "--phase", "verify", "--cmd", self.cmd]
                code, out, _err = run_cli([*argv, "--skip-proven", "--root", str(root)])
                self.assertEqual(code, 0, out)
                self.assertTrue(self.marker.exists(), out)
                self.assertIn(spec_rel(THIRD, "state.json"), out)
                self.assertNotIn("proven_by", read_state(root, SPEC)["runs"][-1])

    def test_VERIFY_ONCE_AC02_outside_git(self) -> None:
        # VERIFY-ONCE-AC02: outside git (HEAD unknown) reuse is refused.
        root = self.project(config=APP_CONFIG, extra={spec_rel(OTHER): spec_md(OTHER)})
        for folder in (root, *root.parents):
            if (folder / ".git").exists():
                self.skipTest(f"{folder} is inside a git repository")
        self.other(root, [clean_run(self.cmd, None)])
        self.refused(root)


class DoneGuardTest(SharedProofCase):
    """VERIFY-ONCE-AC03: the done guard accepts a proven_by run."""

    def ready(self, config: str = CHECK_CONFIG, command: str = CHECK) -> tuple[Path, str]:
        """Writes DEMO ready for done with only a proven_by verify run at HEAD."""
        root = self.committed(config=config, others=(OTHER, THIRD))
        head = self.head(root)
        self.other(root, [clean_run(command, head)])
        self.ready_for_done(root)
        state = read_state(root, SPEC)
        runs = [clean_run(command, head, proven_by=OTHER)]
        write_state(root, SPEC, **{**state, "runs": runs})
        return root, head

    def add_runs(self, root: Path, spec_id: str, runs: list[dict[str, Any]]) -> None:
        """Appends runs to a spec's state file."""
        state = read_state(root, spec_id)
        write_state(root, spec_id, **{**state, "runs": [*state["runs"], *runs]})

    def test_VERIFY_ONCE_AC03_done_accepts_proven_by_run(self) -> None:
        # VERIFY-ONCE-AC03: a proven_by run counts as B's own verify run, for
        # `check` (VERIFY-CHECK-AC03) and for `test` (CLI-WORKFLOW-AC03).
        for config, command in ((CHECK_CONFIG, CHECK), (TEST_CONFIG, "python -m unittest")):
            with self.subTest(command=command):
                root, _head = self.ready(config, command)
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 0, payload)
                self.assertEqual(read_state(root, SPEC)["state"], "done")

    def test_VERIFY_ONCE_AC03_later_own_failed_run_refuses(self) -> None:
        # VERIFY-ONCE-AC03: a later failed verify run of the command by B makes
        # done_verify_missing as today.
        root, head = self.ready()
        self.add_runs(root, SPEC, [failed_run(CHECK, head)])
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "done_verify_missing")

    def test_VERIFY_ONCE_AC03_failed_run_of_any_spec_refuses(self) -> None:
        # VERIFY-ONCE-AC03: a failed run of the command and cwd at that commit
        # in any spec's state.json, also one recorded after the reuse, makes
        # the proven_by run stop counting; the refusal names that spec.
        for spec_id in (OTHER, THIRD):
            with self.subTest(spec=spec_id):
                root, head = self.ready()
                if spec_id == THIRD:
                    self.other(root, [], THIRD)
                self.add_runs(root, spec_id, [failed_run(CHECK, head, dirty=True)])
                code, payload = self.move(root, SPEC, "done")
                self.assertEqual(code, 1, payload)
                message = self.refusal(payload, "done_verify_missing")["message"]
                self.assertIn(spec_id, message)
                self.assertNotEqual(read_state(root, SPEC)["state"], "done")

    def test_VERIFY_ONCE_AC03_unreadable_state_file_refuses(self) -> None:
        # VERIFY-ONCE-AC03: an unreadable state.json makes the proven_by run
        # stop counting; the refusal names the file.
        root, _head = self.ready()
        bad = state_file(root, THIRD)
        bad.write_text("{not json", encoding="utf-8")
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        message = self.refusal(payload, "done_verify_missing")["message"]
        self.assertIn(spec_rel(THIRD, "state.json"), message)

    def test_VERIFY_ONCE_AC03_other_command_counts_for_nothing(self) -> None:
        # VERIFY-ONCE-AC03: a proven_by run whose hash matches no configured
        # command counts for nothing.
        root = self.committed(config=CHECK_CONFIG)
        head = self.head(root)
        self.ready_for_done(root)
        state = read_state(root, SPEC)
        runs = [clean_run("make other", head, proven_by=OTHER)]
        write_state(root, SPEC, **{**state, "runs": runs})
        code, payload = self.move(root, SPEC, "done")
        self.assertEqual(code, 1, payload)
        self.refusal(payload, "done_verify_missing")


class SkillAndContextTest(SharedProofCase):
    """VERIFY-ONCE-AC04: the verify skill reuses the check run."""

    def test_VERIFY_ONCE_AC04_skill_runs_check_with_skip_proven(self) -> None:
        # VERIFY-ONCE-AC04: the check call passes --skip-proven, a skipped
        # proven result is a pass, and the one-line result names proven_by.
        text = steps()
        call = '`specone testrun <ID> --phase verify --cmd "<check>" --skip-proven --json`'
        self.assertIn(call, text)
        self.assertIn('`"skipped": "proven"`', text)
        self.assertIn("`proven_by`", text)
        self.assertEqual(
            (PORTABLE / "SKILL.md").read_text(encoding="utf-8"), portable_skill_text("verify")
        )
        self.assertIn("--skip-proven --json", normalize(SKILL.read_text(encoding="utf-8")))

    def test_VERIFY_ONCE_AC04_status_skill_shows_proven_by(self) -> None:
        # VERIFY-ONCE-AC04 (owner decision, amended 2026-12-23): the status
        # skill reads `proven_by` of a spec's last run from the row of
        # `specone status --open --json` it already reads, not the large `state list`.
        skills = Path(__file__).resolve().parents[2] / "skills"
        text = normalize((skills / "status" / "SKILL.md").read_text(encoding="utf-8"))
        rule = next((part for part in text.split(" - ") if "`proven by <ID>`" in part), "")
        for needle in ("`specone status --open --json`", "`proven_by`", "last run", "table row"):
            with self.subTest(needle=needle):
                self.assertIn(needle, rule)
        self.assertNotIn("`specone context <ID>`", text)
        self.assertNotIn("state list", text)

    def test_VERIFY_ONCE_AC04_status_row_has_last_run_proven_by(self) -> None:
        # VERIFY-ONCE-AC04: `specone status --json` gives the last run's
        # `proven_by` on the spec's row, and only when that run has one.
        root = self.committed()
        self.verifying(root, [clean_run(CHECK, self.head(root), proven_by=OTHER)])
        code, payload = json_out(["status", "--root", str(root)])
        self.assertEqual(code, 0, payload)
        self.assertEqual(check(payload, load_schema("status-1")), [], payload)
        rows = {row["id"]: row for row in payload["specs"]}
        self.assertEqual(rows[SPEC]["proven_by"], OTHER)
        self.assertNotIn("proven_by", rows[OTHER])
        self.verifying(
            root,
            [
                clean_run(CHECK, self.head(root), proven_by=OTHER),
                clean_run(CHECK, self.head(root)),
            ],
        )
        _code, payload = json_out(["status", "--root", str(root)])
        self.assertNotIn("proven_by", {row["id"]: row for row in payload["specs"]}[SPEC])
        portable = PORTABLE.parent / "specone-status" / "SKILL.md"
        self.assertEqual(portable.read_text(encoding="utf-8"), portable_skill_text("status"))

    def test_VERIFY_ONCE_AC04_context_text_names_proven_by(self) -> None:
        # VERIFY-ONCE-AC04: `specone context` text adds `, proven by <ID>` to
        # the run line of a reused verify run.
        root = self.committed()
        self.verifying(root, [clean_run(CHECK, self.head(root), proven_by=OTHER)])
        code, out, _err = run_cli(["context", SPEC, "--root", str(root)])
        self.assertEqual(code, 0, out)
        lines = [line for line in out.splitlines() if f", proven by {OTHER}" in line]
        self.assertEqual(len(lines), 1, out)
        self.assertIn(CHECK, lines[0])


class AllRunsCacheTest(SharedProofCase):
    """VERIFY-ONCE-AC02: the runs of every spec are read once per process (v0.32 speed audit)."""

    def test_VERIFY_ONCE_AC02_all_runs_reads_each_state_once_until_one_changes(self) -> None:
        # VERIFY-ONCE-AC02: a second call with no state file changed reads none
        # and gives the same answer; a changed state file is read again.
        from specone import shared_proof
        from specone.project import load_project
        from specone.state import load_state, update_state

        root = self.committed()
        self.other(root, [clean_run(self.cmd, self.head(root))])
        self.verifying(root)
        project = load_project(str(root))
        target = "specone.shared_proof.load_state"
        with mock.patch(target, side_effect=load_state) as loads:
            first = shared_proof.all_runs(project)
            count = loads.call_count
            self.assertEqual(count, 2)
            second = shared_proof.all_runs(project)
            self.assertEqual(loads.call_count, count)
            self.assertEqual(second, first)
            update_state(project, OTHER, lambda s: s["runs"].append(failed_run(CHECK, "abc")))
            third = shared_proof.all_runs(project)
            self.assertGreater(loads.call_count, count)
        self.assertEqual(third.runs[-1], (OTHER, failed_run(CHECK, "abc")))
        self.assertEqual(len(third.runs), len(first.runs) + 1)
