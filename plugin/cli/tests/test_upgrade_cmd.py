"""Tests for UPGRADE-CMD: `specone upgrade` updates specone the way it was installed.

No test runs a real `claude`, `uv`, `pipx` or `git submodule`, or uses the network:
PATH holds only a folder of fake tools, HOME and the caches are temporary folders and
the GitHub request is stubbed. The fake `git` passes its reads on to the real git.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from specone import __version__, update
from specone.project import Project
from specone.secrets import find_program
from tests.git_support import git_env
from tests.schema_check import check, load_schema
from tests.support import make_project, run_cli
from tests.test_human_only import bash, denied

SRC = Path(__file__).resolve().parents[1] / "src"
REPO_GIT = "https://github.com/visieai/specone.git"
REAL_GIT = find_program("git") or "git"
PYTHON = sys.executable  # the pip cases replace it
SPEC_URL = f"git+{REPO_GIT}@v99.0.0#subdirectory=plugin/cli"
PLUGIN = "specone@specone"
MARKET = ["plugin", "marketplace", "update", "specone"]
MARKETS = "plugin marketplace list --json"
PLUGINS = "plugin list --json"
READS = (MARKETS.split(), PLUGINS.split())

# One script for every fake tool: it logs its arguments, then answers from a file.
FAKE = """\
import json, pathlib, shutil, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8")
here, name, args = pathlib.Path(__file__).parent, sys.argv[1], sys.argv[2:]
answers = json.loads((here / "answers.json").read_text("utf-8"))
if name == "git" and "submodule" not in args:
    sys.exit(subprocess.run([answers["real git"], *args]).returncode)
with (here / "calls.jsonl").open("a", encoding="utf-8") as log:
    log.write(json.dumps([name, *args]) + "\\n")
answer = answers.get(" ".join([name, *args]), {})
if "remove" in answer:
    shutil.rmtree(answer["remove"])
print(answer.get("out", ""), flush=True)
time.sleep(answer.get("sleep", 0))
sys.exit(answer.get("code", 0))
"""


def git(cwd: Path, *args: str) -> None:
    """Runs the real git, which is not on the PATH of these tests."""
    subprocess.run([REAL_GIT, *args], cwd=cwd, check=True, capture_output=True, timeout=60)


def load() -> Any:
    try:
        return importlib.import_module("specone.self_upgrade")
    except ImportError:
        raise AssertionError("specone.self_upgrade missing") from None


class UpgradeCase(unittest.TestCase):
    """A project, fake tools on PATH and a stubbed release request."""

    tag: str | None = "v99.0.0"
    cause = ""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_project(self.tmp / "app", {"README.md": "x\n"})
        self.tools = self.tmp / "tools"
        self.tools.mkdir()
        self.answers: dict[str, Any] = {"real git": REAL_GIT}
        (self.tools / "fake.py").write_text(FAKE, encoding="utf-8")
        for name in ("claude", "uv", "pipx", "git"):
            self.add_tool(name)
        self.save()
        home = self.tmp / "home"
        home.mkdir()
        env = {k: v for k, v in git_env().items() if not k.startswith("CLAUDE_")}
        env.pop("CI", None)
        env |= {"PATH": str(self.tools), "HOME": str(home), "USERPROFILE": str(home)}
        env |= {"XDG_CACHE_HOME": str(home / "cache"), "LOCALAPPDATA": str(home / "cache")}
        self.home = home
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        self.enterContext(
            mock.patch("urllib.request.urlopen", side_effect=AssertionError("network"))
        )
        self.fetch = self.enterContext(
            mock.patch.object(update, "fetch_latest", side_effect=self.latest)
        )
        self.mod = load()
        self.enterContext(mock.patch.object(self.mod, "WINDOWS", False))

    def latest(self, *_args: object) -> tuple[str | None, str]:
        return self.tag, self.cause

    def add_tool(self, name: str, folder: Path | None = None) -> Path:
        """Writes a fake tool: a script on POSIX, a `.cmd` file on Windows."""
        folder = folder or self.tools
        script = self.tools / "fake.py"
        if os.name == "nt":
            path = folder / f"{name}.cmd"
            path.write_text(f'@"{PYTHON}" "{script}" {name} %*\n', encoding="utf-8")
        else:
            path = folder / name
            line = f'exec "{PYTHON}" "{script}" {name} "$@"\n'
            path.write_text("#!/bin/sh\n" + line, encoding="utf-8")
            path.chmod(0o755)
        return path

    def save(self) -> None:
        (self.tools / "answers.json").write_text(json.dumps(self.answers), encoding="utf-8")

    def answer(self, command: str, **fields: Any) -> None:
        self.answers[command] = fields
        self.save()

    def calls(self) -> list[list[str]]:
        log = self.tools / "calls.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text("utf-8").splitlines()]

    def changes(self) -> list[list[str]]:
        """The logged calls that are not reads."""
        return [call for call in self.calls() if call[1:] not in READS]

    def upgrade(self, *args: str) -> tuple[int, str]:
        code, out, err = run_cli(["upgrade", "--root", str(self.root), *args])
        self.assertEqual(err, "")
        return code, out

    def upgrade_json(self, *args: str) -> tuple[int, dict[str, Any]]:
        code, out = self.upgrade("--json", *args)
        payload: dict[str, Any] = json.loads(out)
        self.assertEqual(check(payload, load_schema("upgrade-1")), [])
        return code, payload

    # The installs.

    def runs_from(self, where: Path) -> None:
        where.mkdir(parents=True, exist_ok=True)
        cli = where.parents[1] / "bin" / "specone"
        self.enterContext(mock.patch.multiple(self.mod, PACKAGE=where, CLI=cli))

    def plugin(self, *rows: dict[str, Any], **market: Any) -> None:
        version = self.home / ".claude" / "plugins" / "cache" / "specone" / "specone" / "0.1.0"
        self.runs_from(version / "cli" / "src" / "specone")
        listed = [{"id": PLUGIN, "version": "0.1.0"} | row for row in rows]
        found = {"name": "specone", "source": "github", "repo": "visieai/specone", "ref": "dist"}
        self.answer(f"claude {PLUGINS}", out=json.dumps([{"id": "other@x"}, *listed]))
        self.answer(f"claude {MARKETS}", out=json.dumps([found | market]))

    def venv(
        self,
        marker: str,
        revision: str | None,
        url: str = REPO_GIT,
        name: str = "specone",
        prefix: Path | None = None,
    ) -> None:
        prefix = prefix or self.home / "envs" / name
        site = prefix / "lib" / "site-packages"
        self.runs_from(site / "specone")
        (prefix / marker).write_text("", encoding="utf-8")
        info = site / f"specone-{__version__}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: specone\nVersion: {__version__}\n", encoding="utf-8"
        )
        vcs = {"vcs": "git", "commit_id": "0" * 40}
        if revision is not None:
            vcs["requested_revision"] = revision
        data = {"url": url, "vcs_info": vcs, "subdirectory": "plugin/cli"}
        (info / "direct_url.json").write_text(json.dumps(data), encoding="utf-8")
        self.enterContext(mock.patch.object(sys, "prefix", str(prefix)))

    def pip(
        self, revision: str | None = "v0.34.0", *, url: str = REPO_GIT, where: Path | None = None
    ) -> list[str]:
        """Specone installed by pip in a virtual environment; returns its pip command."""
        prefix = where or self.home / "envs" / "my tools"
        site = prefix / "lib" / "site-packages"
        self.venv("pyvenv.cfg", revision, url, prefix=prefix)
        (site / f"specone-{__version__}.dist-info" / "INSTALLER").write_text(
            "pip\n", encoding="utf-8"
        )
        (site / "pip").mkdir()
        (prefix / "bin").mkdir()
        python = str(self.add_tool("python", prefix / "bin"))
        self.enterContext(mock.patch.object(sys, "executable", python))
        return [python, "-I", "-m", "pip", "install", "--upgrade"]

    def submodule(self, url: str = REPO_GIT, branch: str = "dist") -> Path:
        folder = self.root / "tools" / "specone"
        (folder / "plugin" / "cli" / "bin").mkdir(parents=True)
        for rel in ("specone", "plugin/cli/bin/specone"):
            (folder / rel).write_text("x\n", encoding="utf-8")
        self.runs_from(folder / "plugin" / "cli" / "src" / "specone")
        (folder / "plugin/cli/src/specone/a.py").write_text("x = 1\n", encoding="utf-8")
        for args in (
            ("init", "-q"),
            ("remote", "add", "origin", url),
            ("add", "-A"),
            ("commit", "-qm", "release"),
        ):
            git(folder, *args)
        (self.root / ".gitmodules").write_text(
            f'[submodule "s"]\n\tpath = tools/specone\n\turl = {url}\n\tbranch = {branch}\n',
            encoding="utf-8",
        )
        git(self.root, "init", "-q")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        return folder


class OneCommandAC01Test(UpgradeCase):
    def test_UPGRADE_CMD_AC01_plugin_updates_each_scope_that_applies(self) -> None:
        self.plugin(
            {"scope": "user"},
            {"scope": "project", "projectPath": str(self.root)},
            {"scope": "project", "projectPath": str(self.tmp / "other")},
            {"scope": "synced"},
        )
        code, out = self.upgrade()
        self.assertEqual(code, 0, out)
        update_cmd = ["claude", "plugin", "update", PLUGIN, "--scope"]
        self.assertEqual(
            self.changes(), [["claude", *MARKET], [*update_cmd, "user"], [*update_cmd, "project"]]
        )
        plan = out.index(f"claude plugin update {PLUGIN} --scope project")
        for words in ("plugin", __version__, "99.0.0"):
            self.assertLess(out.index(words), plan + 1)
        self.assertGreater(out.index("/specone:init"), plan)
        self.assertRegex(out[plan:], r"(?i)restart Claude Code")

    def test_UPGRADE_CMD_AC01_uv_and_pipx_follow_the_installed_revision(self) -> None:
        cases = {
            ("uv-receipt.toml", "v0.34.0"): ["uv", "tool", "install", "--force", SPEC_URL],
            ("uv-receipt.toml", "dist"): ["uv", "tool", "upgrade", "specone"],
            ("pipx_metadata.json", "v0.34.0"): ["pipx", "install", "--force", SPEC_URL],
            ("pipx_metadata.json", "dist"): ["pipx", "upgrade", "specone"],
        }
        for (marker, revision), command in cases.items():
            with self.subTest(marker=marker, revision=revision):
                self.setUp()
                self.venv(marker, revision)
                code, out = self.upgrade()
                self.assertEqual(code, 0, out)
                self.assertEqual(self.calls(), [command])
                self.assertIn("`specone init`", out)
                if revision != "dist":
                    self.assertIn(f'{command[0]} {" ".join(command[1:-1])} "{SPEC_URL}"', out)

    def test_UPGRADE_CMD_AC01_submodule_is_updated_and_never_committed(self) -> None:
        self.submodule()
        code, out = self.upgrade()
        self.assertEqual(code, 0, out)
        self.assertEqual(
            self.calls(), [["git", "submodule", "update", "--remote", "--", "tools/specone"]]
        )
        self.assertIn("git add tools/specone && git commit -m", out)
        self.assertIn("`.specone/bin/specone init`", out)

    def test_UPGRADE_CMD_AC01_dry_run_prints_the_same_and_runs_nothing(self) -> None:
        self.plugin({"scope": "user"})
        code, payload = self.upgrade_json("--dry-run")
        self.assertEqual((code, payload["status"]), (0, "dry_run"))
        self.assertEqual(self.changes(), [])
        code, done = self.upgrade_json()
        self.assertEqual((code, done["status"], done["install"]), (0, "upgraded", "plugin"))
        for field in ("install", "current", "latest", "commands", "left"):
            self.assertEqual(payload[field], done[field], field)

    def test_UPGRADE_CMD_AC01_newest_runs_nothing(self) -> None:
        self.tag = f"v{__version__}"
        self.runs_from(self.tmp / "checkout" / "specone")  # whatever the install type
        code, payload = self.upgrade_json()
        self.assertEqual((code, payload["status"]), (0, "newest"))
        self.assertEqual(payload["commands"], [])
        code, out = self.upgrade()
        self.assertIn(__version__, out)
        self.assertEqual(self.calls(), [])

    def test_UPGRADE_CMD_AC01_newest_looks_at_every_plugin_scope(self) -> None:
        self.tag = f"v{__version__}"
        project = {"scope": "project", "projectPath": str(self.root)}
        self.plugin({"scope": "user", "version": __version__}, project)
        self.assertEqual(self.upgrade_json("--dry-run")[1]["status"], "dry_run")
        self.plugin({"scope": "user", "version": __version__}, project | {"version": __version__})
        self.assertEqual(self.upgrade_json()[1]["status"], "newest")
        self.assertEqual(self.changes(), [])

    def test_UPGRADE_CMD_AC01_asks_github_now_also_when_the_check_is_off(self) -> None:
        # Also UPDATE-NOTICE-AC02: the off switches do not stop `specone upgrade`.
        self.tag = f"v{__version__}"
        os.environ["SPECONE_NO_UPDATE_CHECK"] = "1"
        self.upgrade()
        self.assertEqual(self.fetch.call_args.args[0], 10)
        self.assertFalse(update.cache_file().exists())

    def test_UPGRADE_CMD_AC01_works_when_the_command_replaces_specone(self) -> None:
        # The real package runs from the submodule; the fake update deletes it.
        folder = self.submodule()
        package = folder / "plugin" / "cli" / "src" / "specone"
        shutil.rmtree(package)
        shutil.copytree(
            SRC / "specone", package, ignore=shutil.ignore_patterns("__pycache__", "templates")
        )
        git(folder, "add", "-A")
        git(folder, "commit", "-qm", "real")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "real")
        self.answer("git submodule update --remote -- tools/specone", remove=str(package))
        for args in ([], ["--json"]):
            with self.subTest(args=args):
                script = (
                    f"import sys; sys.path.insert(0, {str(package.parent)!r}); "
                    "from specone import update; "
                    "update.fetch_latest = lambda *a: ('v99.0.0', ''); "
                    "from specone.cli import main; "
                    f"sys.exit(main(['upgrade', '--root', {str(self.root)!r}, *{args!r}]))"
                )
                done = subprocess.run(
                    [sys.executable, "-B", "-c", script],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                )
                self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
                self.assertFalse(package.exists())
                git(folder, "checkout", "-q", "--", ".")


class FailureAC02Test(UpgradeCase):
    FIRST = f"claude {' '.join(MARKET)}"

    def setUp(self) -> None:
        super().setUp()
        self.plugin({"scope": "user"})

    def test_UPGRADE_CMD_AC02_stops_at_the_first_failure(self) -> None:
        self.answer(self.FIRST, code=7, out='no access\u202e, password = "northwest12"')
        code, out = self.upgrade()
        self.assertEqual(code, 1)
        self.assertEqual(self.changes(), [["claude", *MARKET]])
        after = out[out.index("no access") - 200 :]
        self.assertIn("exit code 7", after)
        self.assertNotIn("northwest12", out)
        self.assertNotIn("\u202e", out)
        self.assertIn(f"claude plugin update {PLUGIN} --scope user", after)
        code, payload = self.upgrade_json()
        self.assertEqual((code, payload["status"]), (1, "failed"))
        self.assertIn("no access", payload["reason"])
        self.assertEqual(payload["left"], [f"claude plugin update {PLUGIN} --scope user"])

    def test_UPGRADE_CMD_AC02_a_slow_command_is_stopped(self) -> None:
        self.answer(self.FIRST, sleep=30, out="working")
        with mock.patch.object(self.mod, "COMMAND_TIMEOUT_S", 3):
            code, out = self.upgrade()
        self.assertEqual(code, 1)
        self.assertIn("timed out", out)
        self.assertEqual(self.changes(), [["claude", *MARKET]])

    def test_UPGRADE_CMD_AC02_a_command_that_cannot_start(self) -> None:
        with mock.patch.object(self.mod.subprocess, "Popen", side_effect=OSError("no exec")):
            result = self.mod.run_command(["claude", "x"], self.root)
        self.assertIsNotNone(result)
        self.assertIn("could not start", result)


class NotSure(UpgradeCase):
    def refused(self, *words: str) -> dict[str, Any]:
        """Both forms change nothing and exit 1; the text names the case on one line."""
        self.assertEqual(self.upgrade_json("--dry-run")[0], 1)
        code, payload = self.upgrade_json()
        self.assertEqual((code, payload["status"]), (1, "refused"))
        self.assertEqual(self.changes(), [])
        self.assertNotIn("\n", payload["reason"])
        for word in words:
            self.assertIn(word, payload["reason"])
        _code, out = self.upgrade()
        self.assertIn(payload["reason"], out)
        for command in payload["commands"]:
            self.assertIn(command, out)
        self.assertIn("https://visieai.github.io/specone/install/#upgrade", out)
        return payload


class NotSureAC03Test(NotSure):
    def test_UPGRADE_CMD_AC03_pinned_plugin_shows_the_way_off_the_pin(self) -> None:
        self.plugin({"scope": "user"}, ref="dist-v0.34.0")
        payload = self.refused("pinned", "dist-v0.34.0")
        self.assertEqual(
            payload["commands"],
            [
                "claude plugin marketplace remove specone",
                "/plugin install specone --marketplace visieai/specone#dist",
            ],
        )

    def test_UPGRADE_CMD_AC03_other_plugin_installs(self) -> None:
        for market in ({"repo": "x/specone"}, {"ref": None}, {"name": "x"}, {"source": "git"}):
            with self.subTest(market=market):
                self.setUp()
                self.plugin({"scope": "user"}, **market)
                self.refused("marketplace")
        self.setUp()
        self.plugin({"scope": "project", "projectPath": str(self.tmp / "other")})
        self.assertIn(f"claude {' '.join(MARKET)}", self.refused("project")["commands"])

    def test_UPGRADE_CMD_AC03_answers_that_cannot_be_read(self) -> None:
        for fields in ({"out": "{broken"}, {"out": "{}"}, {"code": 1}, {"out": '[{"id": 1}, 2]'}):
            for command in (PLUGINS, MARKETS):
                with self.subTest(command=command, fields=fields):
                    self.setUp()
                    self.plugin({"scope": "user"})
                    self.answer(f"claude {command}", **fields)
                    self.refused()

    def test_UPGRADE_CMD_AC03_uv_or_pipx_from_elsewhere(self) -> None:
        cases: list[tuple[str | None, str]] = [
            (None, REPO_GIT),
            ("main", REPO_GIT),
            ("dist-v0.34.0", REPO_GIT),
            ("v0.34.0", "https://github.com/x/specone.git"),
            ("v0.34.0", "https://github.com.example/visieai/specone.git"),
        ]
        for marker in ("uv-receipt.toml", "pipx_metadata.json"):
            for revision, url in cases:
                with self.subTest(marker=marker, revision=revision, url=url):
                    self.setUp()
                    self.venv(marker, revision, url)
                    self.assertIn("v99.0.0", self.refused()["commands"][0])

    def test_UPGRADE_CMD_AC03_specone_inside_another_tools_folder_is_unknown(self) -> None:
        # `uv tool install other --with specone` or `pipx inject other specone`
        for marker in ("uv-receipt.toml", "pipx_metadata.json"):
            with self.subTest(marker=marker):
                self.setUp()
                self.venv(marker, "v0.34.0", name="other")
                self.assertEqual(self.refused()["install"], "unknown")

    def test_UPGRADE_CMD_AC03_unknown_installs(self) -> None:
        self.runs_from(self.tmp / "checkout" / "plugin" / "cli" / "src" / "specone")
        payload = self.refused()
        self.assertEqual((payload["install"], payload["commands"]), ("unknown", []))

    def test_UPGRADE_CMD_AC03_submodule_with_an_odd_path_is_unknown(self) -> None:
        with mock.patch.object(self.mod, "PATH_RE", re.compile("x")):
            self.submodule()
            payload = self.refused()
        self.assertEqual((payload["install"], payload["commands"]), ("unknown", []))

    def test_UPGRADE_CMD_AC03_submodule_with_changes_or_another_commit(self) -> None:
        folder = self.submodule()
        extra = folder / "notes.txt"
        extra.write_text("mine\n", encoding="utf-8")
        payload = self.refused("changed or untracked files")
        self.assertEqual(payload["commands"][0], "git submodule update --remote -- tools/specone")
        git(folder, "add", "-A")
        git(folder, "commit", "-qm", "mine")
        self.refused("another commit")

    def test_UPGRADE_CMD_AC03_submodule_that_is_not_ours_or_not_dist(self) -> None:
        for url, branch in ((REPO_GIT, "main"), ("https://github.com/x/specone.git", "dist")):
            with self.subTest(url=url, branch=branch):
                self.setUp()
                self.submodule(url, branch)
                self.refused("dist")
        # Git fetches from the rewritten URL, or from the remote the branch names.
        for key, value in (
            ("url.https://x.example/.insteadOf", "https://github.com/"),
            ("branch.main.remote", "https://x.example/specone.git"),
        ):
            with self.subTest(key=key):
                self.setUp()
                folder = self.submodule()
                git(folder, "checkout", "-q", "-B", "main")
                git(folder, "tag", "main")  # git still reads `branch.main`
                git(folder, "config", key, value)
                self.refused("does not follow the `dist` branch")
        self.setUp()  # a remote git does not fetch from does not matter
        folder = self.submodule()
        git(folder, "remote", "add", "fork", "https://github.com/x/specone.git")
        git(folder, "checkout", "-q", "--detach")
        git(folder, "config", "branch.HEAD.remote", "fork")
        self.assertEqual(self.upgrade_json("--dry-run")[0], 0)
        # The clone's own config wins over .gitmodules in git, so it is read too.
        for key, value in (("branch", "main"), ("update", "!touch owned"), ("update", "merge")):
            with self.subTest(key=key, value=value):
                self.setUp()
                self.submodule()
                git(self.root, "config", f"submodule.s.{key}", value)
                self.refused()

    def test_UPGRADE_CMD_AC03_missing_tool_or_one_inside_the_project(self) -> None:
        for name, install in (("claude", self.plugin), ("uv", None), ("pipx", None)):
            with self.subTest(tool=name):
                self.setUp()
                if install is not None:
                    self.plugin({"scope": "user"})
                else:
                    marker = {"uv": "uv-receipt.toml", "pipx": "pipx_metadata.json"}[name]
                    self.venv(marker, "v0.34.0")
                inside = self.root / "bin"
                inside.mkdir()
                for tool in self.tools.glob(f"{name}*"):
                    tool.unlink()
                self.refused(f"`{name}`", "not found")
                self.add_tool(name, inside)
                os.environ["PATH"] = f"{inside}{os.pathsep}{self.tools}"
                self.refused(f"`{name}`", "not found")
                self.assertEqual(self.calls(), [])

    def test_UPGRADE_CMD_AC03_missing_git(self) -> None:
        self.submodule()
        for tool in self.tools.glob("git*"):
            tool.unlink()
        self.assertEqual(self.refused("`git`", "not found")["install"], "submodule")

    def test_UPGRADE_CMD_AC03_a_repository_supplies_no_tool(self) -> None:
        # Also without a config, for the tools a tool starts, and with a relative PATH entry.
        self.submodule()
        (self.root / ".specone" / "config.toml").unlink()
        inside = self.root / "bin"
        inside.mkdir()
        self.add_tool("git", inside)
        os.environ["PATH"] = os.pathsep.join((str(inside), "bin", str(self.tools)))
        self.assertEqual(
            self.mod._outside(Project(self.root, {}, False), os.environ["PATH"]), str(self.tools)
        )
        self.upgrade("--dry-run")
        self.assertEqual(os.environ["PATH"], str(self.tools))
        self.assertEqual(os.environ["NODEFAULTCURRENTDIRECTORYINEXEPATH"], "1")
        with mock.patch.object(self.mod.secrets, "find_program", return_value=str(inside / "git")):
            self.refused("`git`", "not found")  # a link outside that ends in the project
        (self.home / ".git").mkdir()  # a home folder kept in git keeps its own tools
        project = Project(self.home / "app", {}, True)
        self.assertEqual(self.mod._outside(project, os.environ["PATH"]), str(self.tools))

    def test_UPGRADE_CMD_AC03_no_usable_release(self) -> None:
        for tag, cause, words in (
            (None, "certificate", "certificate problem"),
            ("v99.0.0-rc1", "", "vX.Y.Z"),
            ("99.0.0", "", "vX.Y.Z"),
            ("v99.0.0\n", "", "vX.Y.Z"),
            ("v99.0.\u0663", "", "vX.Y.Z"),
        ):
            with self.subTest(tag=tag):
                self.setUp()
                self.tag, self.cause = tag, cause
                self.venv("uv-receipt.toml", "v0.34.0")
                payload = self.refused(words)
                self.assertIsNone(payload["latest"])
                self.assertIn("@vX.Y.Z#", payload["commands"][0])

    def test_UPGRADE_CMD_AC03_unknown_option_exits_2(self) -> None:
        code, _out, err = run_cli(["upgrade", "--to", "1.0.0"])
        self.assertEqual(code, 2)
        self.assertIn("--to", err)

    def test_UPGRADE_CMD_AC03_docs_name_the_same_commands(self) -> None:
        text = (SRC.parents[2] / "docs" / "install.md").read_text(encoding="utf-8")
        section = " ".join(text.split("## Upgrade\n", 1)[1].split("\n## ", 1)[0].split())
        plugin = f"claude plugin update {PLUGIN}"
        shown = [" ".join(["claude", *MARKET]), plugin, f"{plugin} --scope project"]
        shown += [*self.mod.UNPIN, "uv tool install", "pipx install", "--force"]
        shown += ["uv tool upgrade specone", "pipx upgrade specone"]
        for words in ("specone upgrade", "--dry-run", *shown, "git submodule update --remote"):
            self.assertIn(words, section)


class WindowsAC04Test(UpgradeCase):
    def test_UPGRADE_CMD_AC04_uv_and_pipx_print_the_command(self) -> None:
        for marker in ("uv-receipt.toml", "pipx_metadata.json"):
            with self.subTest(marker=marker):
                self.setUp()
                self.venv(marker, "v0.34.0")
                with mock.patch.object(self.mod, "WINDOWS", True):
                    code, payload = self.upgrade_json()
                    dry, out = self.upgrade("--dry-run")
                self.assertEqual((code, payload["status"], dry), (1, "refused", 0))
                self.assertIn("Windows", payload["reason"])
                self.assertIn(f'"{SPEC_URL}"', payload["commands"][0])
                for words in (payload["reason"], payload["commands"][0]):
                    self.assertIn(words, out)
                self.assertEqual(self.calls(), [])

    def test_UPGRADE_CMD_AC04_plugin_and_submodule_work_there(self) -> None:
        for install in ("plugin", "submodule"):
            with self.subTest(install=install):
                self.setUp()
                if install == "plugin":
                    self.plugin({"scope": "user"})
                else:
                    self.submodule()
                with mock.patch.object(self.mod, "WINDOWS", True):
                    self.assertEqual(self.upgrade()[0], 0)
                self.assertTrue(self.changes())


class PipAC06Test(NotSure):
    def test_UPGRADE_CMD_AC06_runs_the_environments_own_pip(self) -> None:
        for revision, url in (("v0.34.0", SPEC_URL), ("dist", SPEC_URL.replace("v99.0.0", "dist"))):
            with self.subTest(revision=revision):
                self.setUp()
                command = self.pip(revision)
                code, dry = self.upgrade_json("--dry-run")
                self.assertEqual((code, dry["status"], self.calls()), (0, "dry_run", []))
                code, done = self.upgrade_json()
                self.assertEqual((code, done["status"], done["install"]), (0, "upgraded", "pip"))
                self.assertEqual(self.calls(), [["python", *command[1:], url]])
                self.assertEqual(
                    done["commands"], [f'"{command[0]}" {" ".join(command[1:])} "{url}"']
                )
                self.assertIn("`specone init`", " ".join(done["left"]))

    def test_UPGRADE_CMD_AC06_shows_the_command_when_it_is_not_sure(self) -> None:
        cases: dict[str, dict[str, Any]] = {
            "inside this project": {"where": self.root / ".venv"},
            "no `pip`": {},
            "release tag": {"revision": "main"},
            "`dist`": {"url": "https://github.com/x/specone.git"},
        }
        for reason, install in cases.items():
            with self.subTest(reason=reason):
                self.setUp()
                if "where" in install:
                    install = {"where": self.root / ".venv"}  # setUp made a new project
                self.pip(**install)
                if reason == "no `pip`":
                    (self.mod.PACKAGE.parent / "pip").rmdir()
                payload = self.refused(reason)
                self.assertEqual(payload["install"], "pip")
                self.assertIn(f'-I -m pip install --upgrade "{SPEC_URL}"', payload["commands"][0])
                self.assertEqual(self.calls(), [])

    def test_UPGRADE_CMD_AC06_windows_shows_the_command(self) -> None:
        self.pip()
        with mock.patch.object(self.mod, "WINDOWS", True):
            code, payload = self.upgrade_json()
            dry = self.upgrade_json("--dry-run")[0]
        self.assertEqual((code, payload["status"], dry), (1, "refused", 0))
        self.assertIn("Windows", payload["reason"])
        self.assertIn(SPEC_URL, payload["commands"][0])
        self.assertEqual(self.calls(), [])

    def test_UPGRADE_CMD_AC06_windows_command_starts_without_a_quote(self) -> None:
        # Review F1: PowerShell reads a line that starts with a quote as text.
        rest = ("-I", "-m", "pip")
        cases = {
            r"C:\envs\tools\python.exe": r"C:\envs\tools\python.exe -I -m pip",
            r"C:\my envs\python.exe": r'C:\"my envs\python.exe" -I -m pip',
            r"\\server\my envs\python.exe": r'\\"server\my envs\python.exe" -I -m pip',
        }
        with mock.patch.object(self.mod, "WINDOWS", True):
            for path, line in cases.items():
                with self.subTest(path=path):
                    self.assertEqual(self.mod.shown((path, *rest)), line)

    @unittest.skipUnless(os.name == "nt", "the shells of Windows")
    def test_UPGRADE_CMD_AC06_windows_command_runs_in_both_shells(self) -> None:
        folder = self.tmp / "my tools"
        folder.mkdir()
        with mock.patch.object(self.mod, "WINDOWS", True):  # setUp says False
            line = self.mod.shown((str(self.add_tool("python", folder)), "-m", "pip", SPEC_URL))
        system = Path(os.environ["SYSTEMROOT"]) / "System32"
        script = self.tmp / "line.cmd"
        script.write_text(f"@{line}\n", encoding="utf-8")
        shells = (
            [str(system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile", "-Command", line],
            [str(system / "cmd.exe"), "/d", "/c", str(script)],
        )
        for number, shell in enumerate(shells, 1):
            with self.subTest(shell=shell[0]):
                done = subprocess.run(shell, capture_output=True, timeout=60, check=False)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(self.calls(), [["python", "-m", "pip", SPEC_URL]] * number)

    def test_UPGRADE_CMD_AC06_other_pip_installs_stay_unknown(self) -> None:
        self.pip()
        with mock.patch.object(sys, "base_prefix", sys.prefix):  # no virtual environment
            self.assertEqual(self.refused()["install"], "unknown")
        # `pipx inject other specone`: pipx installs with pip, and owns this environment
        (Path(sys.prefix) / "pipx_metadata.json").write_text("", encoding="utf-8")
        self.assertEqual(self.refused()["install"], "unknown")

    def test_UPGRADE_CMD_AC06_docs_name_pip(self) -> None:
        text = (SRC.parents[2] / "docs" / "install.md").read_text(encoding="utf-8")
        section = text.split("## Upgrade\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("-m pip install --upgrade", " ".join(section.split()))


class PersonOnlyAC05Test(unittest.TestCase):
    def test_UPGRADE_CMD_AC05_guard_refuses_it_and_names_the_owner_form(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_project(Path(tmp).resolve(), {})
            for command in (
                "specone upgrade",
                "specone upgrade --dry-run",
                ".specone/bin/specone --root . upgrade --json",
                "cd x && python3 -m specone upgrade",
                "specone 'upgrade",
            ):
                with self.subTest(command=command):
                    refused, reason = denied(bash(command) | {"cwd": str(root)})
                    self.assertTrue(refused, command)
                    self.assertIn("`Next:` line", reason)
                    self.assertIn("`! specone upgrade", reason)
            launcher = root / ".specone" / "bin" / "specone"
            launcher.parent.mkdir(parents=True)
            launcher.write_text("x", encoding="utf-8")
            _refused, reason = denied(bash("specone upgrade") | {"cwd": str(root)})
            self.assertIn("`! .specone/bin/specone upgrade`", reason)

    def test_UPGRADE_CMD_AC05_every_host_form(self) -> None:
        from specone.guard import human_only_reason

        for host, typed in (("codex", "`! "), ("copilot", "`! "), ("gemini", "in a terminal")):
            with self.subTest(host=host):
                reason = human_only_reason("upgrade", "specone upgrade", host)
                self.assertIn(typed, reason)
                self.assertIn("specone upgrade`", reason)
                self.assertIn("`Next:` line", reason)

    def test_UPGRADE_CMD_AC05_help_and_other_upgrades_go_on(self) -> None:
        for command in (
            "specone upgrade --help",
            "uv tool upgrade specone",
            "pipx upgrade specone",
            "git commit -m 'docs: how to upgrade specone'",
            '"$BREW" upgrade',
            "$ALEMBIC upgrade head",
        ):
            with self.subTest(command=command):
                self.assertEqual(denied(bash(command)), (False, ""))

    def test_UPGRADE_CMD_AC05_the_cli_in_a_variable(self) -> None:
        for command in (
            "S=specone; $S upgrade",
            "S=specone\n$S upgrade 'x",
            'P=$(command -v specone); "$P" upgrade',
            'for P in x/specone.cmd; do "$P" upgrade; done',
        ):
            with self.subTest(command=command):
                self.assertTrue(denied(bash(command))[0])


if __name__ == "__main__":
    unittest.main()
