# ruff: noqa: N802  (test names carry the uppercase AC ID, QA-MASS design)
"""Tests for `evals/corpus/runner.py`, the read-only corpus run (QA-MASS-AC02).

The "network" origin is a local git repository reached by a `file://` URL,
so the clone path (init, shallow fetch at the pinned sha, checkout) runs
without the network. A fake `specone` package produces crashes and writes.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
RUNNER_PATH = REPO / "evals" / "corpus" / "runner.py"
SCHEMA_CHECK = REPO / "plugin" / "cli" / "tests" / "schema_check.py"
MARKER = "NOT-A-REAL-SECRET"  # noqa: S105 (dummy marker)


def load(name: str, path: Path) -> ModuleType:
    """Imports a module from its file."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CORPUS = load("corpus_runner", RUNNER_PATH)
SCHEMAS = load("corpus_schema_check", SCHEMA_CHECK)

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.invalid",
}


def git(cwd: Path, *args: str) -> str:
    """Runs git in `cwd` and returns stdout."""
    return subprocess.run(  # noqa: S603
        ["git", *args], cwd=cwd, env=GIT_ENV, check=True, capture_output=True, text=True
    ).stdout.strip()


def tree_hash(root: Path) -> str:
    """One hash over every path, its bytes and its mtime (test-owned files only)."""
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        st = path.lstat()
        h.update(str(path.relative_to(root)).encode() + str(st.st_mtime_ns).encode())
        if path.is_file() and not path.is_symlink():
            h.update(path.read_bytes())
    return h.hexdigest()


_FAKE_MAIN = """
import json, sys
from pathlib import Path
argv = sys.argv[1:]
root = Path(argv[argv.index("--root") + 1])
if argv[0] == "stack":
    raise RuntimeError("stack blew up")
if argv[0] == "init":
    (root / "written.txt").write_text("x")
print(json.dumps({"schema": "specone.error/1", "ok": False, "error": "fake"}))
sys.exit(1)
"""


class CorpusAC02Test(unittest.TestCase):
    """QA-MASS-AC02: approval first, shallow clone at the pin, read-only, zero crashes."""

    def tmp(self) -> Path:
        """A temp folder removed after the test."""
        return Path(self.enterContext(tempfile.TemporaryDirectory()))

    def origin(self, tmp: Path) -> tuple[Path, str]:
        """A local origin: commit 1 is a Node app (the pin), commit 2 a Python one."""
        origin = tmp / "origin"
        origin.mkdir()
        git(origin, "init", "-q", "-b", "main")
        (origin / "package.json").write_text('{"name": "demo", "version": "1.0.0"}\n')
        git(origin, "add", ".")
        git(origin, "commit", "-q", "-m", "node")
        pin = git(origin, "rev-parse", "HEAD")
        (origin / "package.json").unlink()
        (origin / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1"\n')
        git(origin, "add", "-A")
        git(origin, "commit", "-q", "-m", "python")
        return origin, pin

    def repos_file(self, tmp: Path, origin: Path, pin: str, kind: str = "other") -> Path:
        """A repos.toml with one entry pointing at the local origin."""
        path = tmp / "repos.toml"
        path.write_text(
            textwrap.dedent(
                f"""
                [[repo]]
                name = "demo"
                url = "{origin.as_uri()}"
                ref = "HEAD"
                sha = "{pin}"
                ecosystem = "node"
                kind = "{kind}"
                size_mb = 1
                """
            )
        )
        return path

    def run_main(self, args: list[str], **kw: Any) -> tuple[int, str]:
        """Runs main with stdin not a terminal; returns (exit code, stdout)."""
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
            mock.patch.object(sys, "stdin", io.StringIO("")),
        ):
            code = CORPUS.main(args, **kw)
        return code, out.getvalue()

    def test_QA_MASS_AC02_nothing_is_cloned_without_approval(self) -> None:
        tmp = self.tmp()
        origin, pin = self.origin(tmp)
        repos = self.repos_file(tmp, origin, pin)
        with mock.patch.object(CORPUS, "clone") as clone:
            code, out = self.run_main(["--repos-file", str(repos), "--allow-file-urls"])
        self.assertEqual(code, 2)
        clone.assert_not_called()
        self.assertIn("demo", out)
        self.assertIn("1 repositories, about 1 MB", out)

    def test_QA_MASS_AC02_shallow_clone_at_pin_three_commands_and_pass(self) -> None:
        tmp = self.tmp()
        origin, pin = self.origin(tmp)
        repos = self.repos_file(tmp, origin, pin, kind="docs")
        code, out = self.run_main(["--repos-file", str(repos), "--yes", "--json", "--allow-file-urls"])
        report = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertEqual(SCHEMAS.check(report, SCHEMAS.load_schema("corpus-run-1")), [])
        item = report["repos"][0]
        self.assertEqual(
            [c["command"] for c in item["commands"]],
            ["specone stack detect", "specone init --dry-run", "specone validate"],
        )
        self.assertTrue(all(c["seconds"] >= 0 for c in item["commands"]))
        self.assertEqual(item["changed"], [])
        self.assertFalse(item["clone_failed"])
        # The pin (the Node commit) was checked out, not the branch head.
        self.assertIn("node", item["detected"]["languages"])
        self.assertEqual(item["detected"]["depth"], 1)
        # A wrong expected kind is recorded, never a failure.
        self.assertTrue(any("kind" in m for m in item["mismatches"]))
        self.assertTrue(report["ok"])

    def test_QA_MASS_AC02_crash_and_changed_tree_fail_the_run(self) -> None:
        tmp = self.tmp()
        origin, pin = self.origin(tmp)
        repos = self.repos_file(tmp, origin, pin)
        pkg = tmp / "fakesrc" / "specone"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("")
        (pkg / "__main__.py").write_text(textwrap.dedent(_FAKE_MAIN))
        code, out = self.run_main(
            ["--repos-file", str(repos), "--yes", "--json", "--allow-file-urls"], cli_src=pkg.parent
        )
        report = json.loads(out)
        self.assertEqual(code, 1)
        self.assertFalse(report["ok"])
        self.assertEqual(report["crashes"], 1)
        self.assertEqual(report["changed"], 1)
        item = report["repos"][0]
        self.assertTrue(any("traceback" in r for r in item["commands"][0]["crash"]))
        self.assertEqual(item["changed"], ["written.txt"])
        text_code, text = self.run_main(
            ["--repos-file", str(repos), "--yes", "--allow-file-urls"], cli_src=pkg.parent
        )
        self.assertEqual(text_code, 1)
        self.assertIn("CRASH demo: specone stack detect", text)
        self.assertIn("CHANGED demo: written.txt", text)

    def test_QA_MASS_AC02_clone_failure_is_recorded_not_a_crash(self) -> None:
        tmp = self.tmp()
        origin, _pin = self.origin(tmp)
        repos = self.repos_file(tmp, origin, "0" * 40)
        code, out = self.run_main(["--repos-file", str(repos), "--yes", "--json", "--allow-file-urls"])
        report = json.loads(out)
        self.assertTrue(report["repos"][0]["clone_failed"])
        self.assertEqual(report["crashes"], 0)
        self.assertEqual(code, 0)

    def test_QA_MASS_AC02_local_copy_skips_secrets_and_never_writes_the_source(self) -> None:
        tmp = self.tmp()
        src = tmp / "pilot"
        (src / "app").mkdir(parents=True)
        (src / "requirements.txt").write_text("fastapi==0.115.0\n")
        (src / "app" / "main.py").write_text("print('hi')\n")
        (src / ".env").write_text(f"TOKEN={MARKER}\n")
        (src / "app" / "server.key").write_text(MARKER)
        (src / "node_modules" / "x").mkdir(parents=True)
        (src / "node_modules" / "x" / "index.js").write_text("x")
        (src / ".git").mkdir()
        (src / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        (src / "big.bin").write_bytes(b"0" * (CORPUS.MAX_FILE_BYTES + 1))
        (src / "link").symlink_to("app")
        before = tree_hash(src)
        dest = tmp / "copy"
        skipped = CORPUS.copy_tree(src, dest)
        self.assertTrue((dest / "app" / "main.py").is_file())
        self.assertTrue((dest / "link").is_symlink())
        for gone in (".env", "app/server.key", "node_modules", ".git", "big.bin"):
            self.assertFalse((dest / gone).exists(), gone)
        self.assertEqual(skipped, {"secret": 2, "folder": 2, "large": 1})
        code, out = self.run_main(["--local", str(src), "--json"])
        self.assertEqual(code, 0, out)
        self.assertNotIn(MARKER, out)
        self.assertEqual(tree_hash(src), before)
        self.assertEqual(json.loads(out)["repos"][0]["source"], str(src.resolve()))

    def test_QA_MASS_AC02_unknown_repo_name_exits_2(self) -> None:
        tmp = self.tmp()
        origin, pin = self.origin(tmp)
        repos = self.repos_file(tmp, origin, pin)
        code, _ = self.run_main(["--repos-file", str(repos), "--repo", "nope", "--yes"])
        self.assertEqual(code, 2)

    def test_QA_MASS_AC02_repos_file_fields_are_checked(self) -> None:
        # Review 1.7 finding 8: the repos file is data; bad fields never reach git or a path.
        tmp = self.tmp()
        origin, pin = self.origin(tmp)
        good = self.repos_file(tmp, origin, pin).read_text()
        bad = {
            "name": ('name = "demo"', 'name = "../escape"'),
            "abs name": ('name = "demo"', 'name = "/tmp/x"'),
            "dot name": ('name = "demo"', 'name = ".."'),
            "sha": (f'sha = "{pin}"', 'sha = "--upload-pack=touch /tmp/x"'),
            "url": (origin.as_uri(), "ext::sh -c touch% /tmp/x"),
        }
        for label, (old, new) in bad.items():
            with self.subTest(label):
                path = tmp / f"repos-{label.replace(' ', '-')}.toml"
                path.write_text(good.replace(old, new))
                with mock.patch.object(CORPUS, "clone") as clone:
                    code, _ = self.run_main(
                        ["--repos-file", str(path), "--yes", "--allow-file-urls"]
                    )
                self.assertEqual(code, 2)
                clone.assert_not_called()
        # A file:// URL needs the test flag.
        with mock.patch.object(CORPUS, "clone") as clone:
            code, _ = self.run_main(["--repos-file", str(tmp / "repos.toml"), "--yes"])
        self.assertEqual(code, 2)
        clone.assert_not_called()

    def test_QA_MASS_AC02_git_allows_only_https_unless_file_allowed(self) -> None:
        calls: list[list[str]] = []

        def fake_run(argv: list[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        tmp = self.tmp()
        with mock.patch.object(CORPUS.subprocess, "run", side_effect=fake_run):
            CORPUS.clone("https://example.com/x.git", "a" * 40, tmp / "d1", tmp)
            CORPUS.clone("file:///x", "a" * 40, tmp / "d2", tmp, allow_file=True)
        https_fetch = next(c for c in calls[:4] if "fetch" in c)
        self.assertIn("protocol.allow=never", https_fetch)
        self.assertIn("protocol.https.allow=always", https_fetch)
        self.assertNotIn("protocol.file.allow=always", https_fetch)
        file_fetch = next(c for c in calls[4:] if "fetch" in c)
        self.assertIn("protocol.file.allow=always", file_fetch)

    def test_QA_MASS_AC02_two_local_folders_with_one_name_stay_apart(self) -> None:
        tmp = self.tmp()
        one, two = tmp / "a" / "app", tmp / "b" / "app"
        for folder, marker in ((one, "pyproject.toml"), (two, "package.json")):
            folder.mkdir(parents=True)
        (one / "pyproject.toml").write_text('[project]\nname = "a"\nversion = "1"\n')
        (two / "package.json").write_text('{"name": "b", "version": "1.0.0"}\n')
        code, out = self.run_main(["--local", str(one), "--local", str(two), "--json"])
        self.assertEqual(code, 0, out)
        langs = [r["detected"]["languages"] for r in json.loads(out)["repos"]]
        self.assertEqual(len(langs), 2)
        self.assertNotIn("node", langs[0])
        self.assertNotIn("python", langs[1])

    def test_QA_MASS_AC02_real_list_has_50_plus_mixed_repos_pinned(self) -> None:
        repos = CORPUS.load_repos(CORPUS.REPOS_FILE)
        self.assertGreaterEqual(len(repos), 50)
        kinds = {r["ecosystem"] for r in repos}
        self.assertEqual(kinds, {"python", "node"})
        for r in repos:
            self.assertRegex(r["sha"], r"^[0-9a-f]{40}$")
            self.assertTrue(r["url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
