"""An upgrade from the previous release keeps skills, specs and state (UPGRADE-TEST).

Each test extracts the previous release's own CLI with `git archive`, sets a
temp project up with it, commits, then runs the CLI at `HEAD` in it. The
previous release is chosen among the local tags by the rule of
`scripts/fetch_release_tag.py` (CI-FETCH-TAGS-AC04): the newest `vX.Y.Z` tag
not above `HEAD`'s version and not on `HEAD`, without reading history. Without
that tag (or without git) the tests fail in CI and skip outside it
(UPGRADE-TEST-AC04); a failed setup step with the previous release always
fails.
"""

from __future__ import annotations

import functools
import importlib.util
import inspect
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import unittest
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, NoReturn

from tests.git_support import CLI_DIR, REPO, commit_all, git, git_env
from tests.test_ci_tool_check import CI, job_block

HEAD_SRC = CLI_DIR / "src"
HEAD_SKILLS = HEAD_SRC / "specone" / "templates" / "skills"
SKILL_DIRS = (".claude/skills", ".agents/skills")
TOOLS = "claude,codex"
NO_TAG = "no previous v* release tag (run python scripts/fetch_release_tag.py)"
NO_GIT = "git not found"
SPEC_DIR = "specs/features/demo"
EDITED = ".claude/skills/specone-help/SKILL.md"

# Template lines of `specone new` and the real text that replaces them, so
# `validate` can report 0 errors (UPGRADE-TEST-AC02).


@functools.cache
def load_rule() -> ModuleType:
    """Imports `scripts/fetch_release_tag.py`, whose `pick` CI uses too (CI-FETCH-TAGS-AC04)."""
    script = REPO / "scripts" / "fetch_release_tag.py"
    if not script.is_file():
        raise AssertionError("scripts/fetch_release_tag.py missing")
    spec = importlib.util.spec_from_file_location("specone_release_rule", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["specone_release_rule"] = module
    spec.loader.exec_module(module)
    return module


FILL = {
    "- When ..., the system shall ...": "- When a user opens the demo, the system shall show it.",
    "<short title>": "Shows the demo",
    "- **Given** ...": "- **Given** a project with the demo",
    "- **When** ...": "- **When** a user opens it",
    "- **Then** ...": "- **Then** the demo shows",
}


def fail_or_skip(message: str, env: Mapping[str, str]) -> NoReturn:
    """Fails closed in CI (`CI` set), else skips with the same message (UPGRADE-TEST-AC04)."""
    if env.get("CI"):
        raise AssertionError(message)
    raise unittest.SkipTest(message)


def previous_release(repo: Path, env: Mapping[str, str]) -> str:
    """Finds the previous release tag (UPGRADE-TEST-AC04, CI-FETCH-TAGS-AC04).

    Args:
        repo: The repository under test.
        env: The environment; its `PATH` finds git and its `CI` decides fail or skip.

    Returns:
        The tag `scripts/fetch_release_tag.py`'s rule picks among the local tags.
    """
    if shutil.which("git", path=env.get("PATH", "")) is None:
        fail_or_skip(NO_GIT, env)
    rule = load_rule()
    try:
        tags = rule.local_tags(repo, env)
        tag: str | None = rule.pick(tags, rule.head_version(repo), rule.head_commit(repo, env))
    except rule.ReleaseTagError as exc:
        raise AssertionError(str(exc)) from exc
    if tag is None:
        fail_or_skip(NO_TAG, env)
    return tag


def old_step(
    tag: str, step: str, argv: Sequence[str], cwd: Path, env: Mapping[str, str]
) -> subprocess.CompletedProcess[bytes]:
    """Runs one setup step with the previous release; a failure fails, never skips (AC04).

    Args:
        tag: The previous release tag, named in the failure.
        step: The step's name (`git archive`, `old init`, ...).
        argv: The command.
        cwd: The working folder.
        env: The environment.

    Returns:
        The finished process (stdout as bytes).

    Raises:
        AssertionError: Naming the tag, the step and its stderr when it fails.
    """
    try:
        proc = subprocess.run(
            list(argv), cwd=cwd, env=dict(env), capture_output=True, timeout=120, check=False
        )
    except OSError as exc:
        raise AssertionError(f"{tag}: {step} failed: {exc}") from exc
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", "replace").strip()
        raise AssertionError(f"{tag}: {step} failed (exit {proc.returncode}): {stderr}")
    return proc


def extract_old_cli(tag: str, dest: Path, env: Mapping[str, str]) -> Path:
    """Extracts the tag's `specone` and `plugin/cli/src` with `git archive` into `dest`.

    Returns:
        The archive's `plugin/cli/src` folder (for `PYTHONPATH`).
    """
    archive = dest / "old.tar"
    old_step(
        tag,
        "git archive",
        ["git", "archive", "--format=tar", "-o", str(archive), tag, "specone", "plugin/cli/src"],
        REPO,
        env,
    )
    with tarfile.open(archive) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
        else:  # pragma: no cover - Python without extraction filters
            tar.extractall(dest)  # noqa: S202 - our own repository's archive
    return dest / "plugin" / "cli" / "src"


def tree(folder: Path) -> dict[str, bytes]:
    """Maps every file under a folder (posix path inside it) to its bytes."""
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def skill_copies(project: Path) -> dict[str, dict[str, bytes]]:
    """Maps each `specone-*` skill copy (project-relative path) to its files."""
    found: dict[str, dict[str, bytes]] = {}
    for base in SKILL_DIRS:
        folder = project / base
        if folder.is_dir():
            for skill in sorted(folder.glob("specone-*")):
                found[f"{base}/{skill.name}"] = tree(skill)
    return found


def flat_config(path: Path) -> dict[str, Any]:
    """Flattens `.specone/config.toml` into dotted keys and their values."""
    flat: dict[str, Any] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                walk(f"{prefix}{key}.", inner)
        else:
            flat[prefix.rstrip(".")] = value

    walk("", tomllib.loads(path.read_text(encoding="utf-8")))
    return flat


@dataclass
class Upgrade:
    """A temp project the previous release set up and committed."""

    tag: str
    project: Path
    env: dict[str, str]


class UpgradeFromPreviousReleaseTest(unittest.TestCase):
    """UPGRADE-TEST-AC01 to AC03: the previous release's project, upgraded by `HEAD`."""

    def make_env(self, home: Path) -> dict[str, str]:
        """Builds the isolated environment: temp `HOME`/`USERPROFILE`, no update check."""
        env = git_env({"HOME": str(home), "USERPROFILE": str(home)})
        env["SPECONE_NO_UPDATE_CHECK"] = "1"
        return env

    def build(self, *, edit: bool = False) -> Upgrade:
        """Sets a project up with the previous release's CLI and commits it.

        Args:
            edit: Also edit one skill copy file with CRLF line ends (AC03).
        """
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home, old, project = tmp / "home", tmp / "old", tmp / "project"
        for folder in (home, old, project):
            folder.mkdir()
        env = self.make_env(home)
        tag = previous_release(REPO, env)
        old_src = extract_old_cli(tag, old, env)
        old_env = {**env, "PYTHONPATH": str(old_src)}
        git(project, "init", "-q", env=env)
        run_old = [sys.executable, "-m", "specone"]
        old_step(tag, "old init", [*run_old, "init", "--tools", TOOLS, "--json"], project, old_env)
        old_step(
            tag, "old new", [*run_old, "new", "DEMO", "--title", "Demo", "--json"], project, old_env
        )
        spec = project / SPEC_DIR / "spec.md"
        text = spec.read_text(encoding="utf-8")
        for template, real in FILL.items():
            text = text.replace(template, real)
        spec.write_text(text, encoding="utf-8", newline="\n")
        old_step(
            tag,
            "old state set",
            [*run_old, "state", "set", "DEMO", "spec_review", "--by", "old", "--note", "old"],
            project,
            old_env,
        )
        if edit:
            path = project / EDITED
            lines = [*path.read_text(encoding="utf-8").splitlines(), "", "A local note."]
            path.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
        commit_all(project, "set up with the previous release")
        return Upgrade(tag, project, env)

    def head(self, up: Upgrade, *args: str) -> tuple[int, dict[str, Any]]:
        """Runs `HEAD`'s CLI with `--json` in the project."""
        proc = subprocess.run(
            [sys.executable, "-m", "specone", *args, "--json"],
            cwd=up.project,
            env={**up.env, "PYTHONPATH": str(HEAD_SRC)},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise AssertionError(f"{' '.join(args)}: no JSON: {proc.stdout}{proc.stderr}") from exc
        return proc.returncode, data

    def expected_methods(self, before: Mapping[str, Mapping[str, bytes]]) -> dict[str, str]:
        """The method each skill path should get: copy when new, update when it differs.

        A copy of a skill HEAD no longer ships gets `remove` (SKILL-CLEANUP).
        """
        head = {skill.name: tree(skill) for skill in HEAD_SKILLS.iterdir() if skill.is_dir()}
        expected: dict[str, str] = {}
        for base in SKILL_DIRS:
            for name, files in head.items():
                path = f"{base}/{name}"
                if path not in before:
                    expected[path] = "copy"
                else:
                    expected[path] = "unchanged" if before[path] == files else "update"
        expected.update({path: "remove" for path in before if path not in expected})
        return expected

    def test_UPGRADE_TEST_AC01_previous_release_upgrades_with_update_never_conflict(self) -> None:
        up = self.build()
        p = up.project
        copies = skill_copies(p)
        config = flat_config(p / ".specone/config.toml")
        spec_before = tree(p / SPEC_DIR)
        expected = self.expected_methods(copies)
        same = all(m == "unchanged" for m in expected.values())
        note = f"previous release {up.tag}" + (
            "; it ships the same skills as HEAD, so every item is unchanged" if same else ""
        )

        gone = sorted(path for path, method in expected.items() if method == "remove")
        print(note + (f"; HEAD no longer ships: {gone}" if gone else ""), file=sys.stderr)

        code, out = self.head(up, "init", "--tools", TOOLS)
        self.assertEqual(code, 0, f"{note}: HEAD init failed: {out}")
        methods = {item["path"]: item["method"] for item in out["tools"]}
        self.assertNotIn("conflict", methods.values(), f"{note}: {methods}")
        codes = [w.get("code") for w in out.get("warnings", [])]
        self.assertNotIn("skills_conflict", codes, note)
        self.assertEqual(methods, expected, note)

        after = skill_copies(p)
        for path in set(expected) - set(gone):
            self.assertEqual(
                after.get(path),
                tree(HEAD_SKILLS / path.rsplit("/", 1)[1]),
                f"{note}: {path} is not HEAD's skill",
            )
        for path in gone:  # SKILL-CLEANUP: an untouched skill HEAD no longer ships is removed
            self.assertIsNone(after.get(path), f"{note}: retired skill left in place: {path}")

        new_config = flat_config(p / ".specone/config.toml")
        for key, value in config.items():
            self.assertEqual(new_config.get(key), value, f"{note}: config key {key}")
        self.assertEqual(tree(p / SPEC_DIR), spec_before, f"{note}: {SPEC_DIR} changed")

        changed = [
            line.split(None, 1)[1]
            for line in git(p, "status", "--porcelain", env=up.env).splitlines()
        ]
        # UPGRADE-TEST-AC01 (amended 2026-12-23): `.specone/.gitignore` may change too,
        # since INIT-CONFLICT-HELP-AC02 adds `backup/` to it, and
        # `.claude/settings.json`, where SECRET-LIST-AC08 appends the new deny rules,
        # and `.gitattributes`, where STATE-MERGE-AC04 adds the state.json merge line.
        allowed = re.compile(
            r"^(\.claude/skills/|\.agents/skills/|\.specone/config\.toml$"
            r"|\.specone/\.gitignore$|\.claude/settings\.json$|\.gitattributes$)"
        )
        stray = [path for path in changed if not allowed.match(path.strip('"'))]
        self.assertEqual(stray, [], f"{note}: init changed more than skills, config and gitignore")

        code, again = self.head(up, "init", "--tools", TOOLS)
        self.assertEqual(code, 0, f"{note}: second init failed: {again}")
        self.assertEqual(
            {item["method"] for item in again["tools"]}, {"unchanged"}, f"{note}: re-run"
        )

    def test_UPGRADE_TEST_AC02_old_specs_and_state_json_still_read(self) -> None:
        up = self.build()
        self.assertEqual(self.head(up, "init", "--tools", TOOLS)[0], 0)
        state_path = up.project / SPEC_DIR / "state.json"
        raw = state_path.read_bytes()
        old = json.loads(raw)
        self.assertEqual(old["state"], "spec_review", "the old state set did not move DEMO")

        code, nxt = self.head(up, "next")
        self.assertEqual(code, 0, nxt)
        self.assertEqual(nxt.get("spec_id"), "DEMO", nxt)
        # A spec in spec_review waits for approval: next reads the old state as written.
        self.assertEqual(nxt.get("action"), "approve", f"next misreads DEMO's state: {nxt}")

        code, got = self.head(up, "state", "get", "DEMO")
        self.assertEqual(code, 0, got)
        self.assertEqual(got["state"], old["state"])
        self.assertEqual(got["history"], old["history"], "history differs from the old CLI's")
        self.assertEqual(got["history"][-1]["note"], "old")

        code, val = self.head(up, "validate", "DEMO")
        self.assertEqual(code, 0, val)
        errors = [i for i in val["issues"] if i["severity"] == "error"]
        self.assertEqual(errors, [], f"previous release {up.tag}: validate errors")
        self.assertEqual(state_path.read_bytes(), raw, "a command rewrote state.json")

    def test_UPGRADE_TEST_AC03_edited_copy_stays_conflict_and_untouched(self) -> None:
        up = self.build(edit=True)
        p = up.project
        edited = EDITED.rsplit("/", 1)[0]
        copies = skill_copies(p)
        expected = self.expected_methods(copies)
        expected[edited] = "conflict"

        code, out = self.head(up, "init", "--tools", TOOLS)
        self.assertEqual(code, 0, out)
        methods = {item["path"]: item["method"] for item in out["tools"]}
        self.assertEqual(methods, expected, f"previous release {up.tag}")
        conflict = [w for w in out.get("warnings", []) if w.get("code") == "skills_conflict"]
        self.assertEqual(len(conflict), 1, out.get("warnings"))
        self.assertEqual(conflict[0]["files"], [edited])
        self.assertEqual(skill_copies(p)[edited], copies[edited], f"{edited} changed")
        self.assertIn(b"\r\n", (p / EDITED).read_bytes())


class FailClosedTest(unittest.TestCase):
    """UPGRADE-TEST-AC04: every OS runs the tests, and a missing input never passes."""

    def setUp(self) -> None:
        self.text = CI.read_text(encoding="utf-8")
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_CI_FETCH_TAGS_AC04_shallow_clone_with_one_tag_finds_it(self) -> None:
        from tests.test_fetch_release_tag import make_clone

        clone = make_clone(self.tmp)
        env = git_env()
        git(
            clone,
            "fetch",
            "-q",
            "--no-tags",
            "--depth=1",
            "origin",
            "+refs/tags/v0.10.0:refs/tags/v0.10.0",
            env=env,
        )
        self.assertEqual(previous_release(clone, env), "v0.10.0")
        self.assertNotIn("--merged", inspect.getsource(previous_release))

    def test_UPGRADE_TEST_AC04_both_jobs_run_the_cli_suite_with_these_tests(self) -> None:
        self.assertEqual(Path(__file__).resolve().parent, CLI_DIR / "tests")
        check = "\n".join(job_block(self.text, "check"))
        self.assertRegex(check, r"make check\b")
        self.assertRegex(check, r"make .*coverage")
        os_tests = "\n".join(job_block(self.text, "os-tests"))
        self.assertRegex(os_tests, r"scripts/par_tests\.py .*plugin/cli")

    def test_UPGRADE_TEST_AC04_os_tests_run_upgrade_tests_only_off_pull_requests(self) -> None:
        # UPGRADE-TEST-AC04 (CI-SPEED): check runs them on a pull request; os-tests
        # fetch the tag and run the suite on any other event (the merge queue).
        self.assertRegex(self.text, r"(?m)^  merge_group:")
        skip = r"if: github\.event_name != 'pull_request'\n\s+run: python scripts/"
        os_tests = "\n".join(job_block(self.text, "os-tests"))
        self.assertRegex(os_tests, skip + r"fetch_release_tag\.py")
        self.assertRegex(os_tests, skip + r"par_tests\.py .*plugin/cli")
        check = "\n".join(job_block(self.text, "check"))
        self.assertIn("python scripts/fetch_release_tag.py", check)
        self.assertNotIn("github.event_name", check)

    def untagged_repo(self) -> Path:
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        version = repo / "plugin" / "cli" / "src" / "specone" / "__init__.py"
        version.parent.mkdir(parents=True)
        version.write_text('__version__ = "1.0.0"\n', encoding="utf-8")
        commit_all(repo, "one")
        git(repo, "tag", "v1.0.0")  # on HEAD itself: not a previous release
        return repo

    def test_UPGRADE_TEST_AC04_no_tag_fails_in_ci_and_skips_outside(self) -> None:
        # CI-FETCH-TAGS-AC04 (amends UPGRADE-TEST-AC04): the new no-tag message.
        repo = self.untagged_repo()
        with self.assertRaises(AssertionError) as failed:
            previous_release(repo, git_env({"CI": "true"}))
        self.assertEqual(str(failed.exception), NO_TAG)
        local = git_env()
        local.pop("CI", None)
        with self.assertRaises(unittest.SkipTest) as skipped:
            previous_release(repo, local)
        self.assertEqual(str(skipped.exception), NO_TAG)

    def test_UPGRADE_TEST_AC04_missing_git_fails_in_ci_and_skips_outside(self) -> None:
        empty = self.tmp / "nobin"
        empty.mkdir()
        with self.assertRaises(AssertionError) as failed:
            previous_release(REPO, {"PATH": str(empty), "CI": "true"})
        self.assertEqual(str(failed.exception), NO_GIT)
        with self.assertRaises(unittest.SkipTest) as skipped:
            previous_release(REPO, {"PATH": str(empty)})
        self.assertEqual(str(skipped.exception), NO_GIT)

    def test_UPGRADE_TEST_AC04_failed_setup_step_fails_naming_tag_step_and_stderr(self) -> None:
        env = git_env()
        env.pop("CI", None)  # a setup failure fails even outside CI
        with self.assertRaises(AssertionError) as archive:
            extract_old_cli("v0.0.0-missing", self.tmp, env)
        self.assertIn("v0.0.0-missing: git archive failed", str(archive.exception))
        self.assertRegex(str(archive.exception), r"exit \d+\): \S")
        boom = [sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"]
        for step in ("old init", "old new", "old state set"):
            with self.subTest(step=step), self.assertRaises(AssertionError) as failed:
                old_step("v9.9.9", step, boom, self.tmp, env)
            self.assertEqual(str(failed.exception), f"v9.9.9: {step} failed (exit 3): boom")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
