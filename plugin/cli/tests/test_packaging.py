"""Tests for the installable `specone` package (D0039).

Spec: INSTALL-ANY-TOOL-AC01 (the bundled CLI runs wherever specone is
installed) and CLI-CORE-AC01 (the `specone` command and `--version`). D0039
installs the CLI with `uv tool install` or `pipx install` from git, built by
setuptools, so the wheel must hold every template and starter knowledge file
that the CLI reads at runtime, and nothing else may be needed to run it.

The config checks always run. The wheel build runs only when setuptools is
importable (it is a build-time tool, not a dev dependency): it builds from a
temporary copy, so no `build/` or `*.egg-info` lands in the repository.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path
from typing import Any

from specone import __version__

CLI_DIR = Path(__file__).resolve().parents[1]
PACKAGE = CLI_DIR / "src" / "specone"
SKIP_PARTS = frozenset({"__pycache__", ".mypy_cache", ".ruff_cache"})


def pyproject() -> dict[str, Any]:
    """Reads `plugin/cli/pyproject.toml`."""
    return tomllib.loads((CLI_DIR / "pyproject.toml").read_text(encoding="utf-8"))


def package_files(*, data: bool) -> set[str]:
    """Lists the package's files, relative to `src/specone`.

    Args:
        data: True for runtime data files (not `.py`), False for modules.

    Returns:
        POSIX paths, without caches and compiled files.
    """
    found = set()
    for path in PACKAGE.rglob("*"):
        rel = path.relative_to(PACKAGE)
        if not path.is_file() or SKIP_PARTS.intersection(rel.parts) or path.suffix == ".pyc":
            continue
        if (path.suffix == ".py") != data:
            found.add(rel.as_posix())
    return found


class PackageConfigTests(unittest.TestCase):
    def test_INSTALL_ANY_TOOL_AC01_setuptools_builds_a_stdlib_only_package(self) -> None:
        config = pyproject()
        build = config["build-system"]
        self.assertEqual(build["build-backend"], "setuptools.build_meta")
        self.assertEqual(len(build["requires"]), 1)
        self.assertTrue(build["requires"][0].startswith("setuptools"))
        project = config["project"]
        self.assertEqual(project["name"], "specone")
        self.assertEqual(project["dependencies"], [])  # D0001, D0003
        self.assertEqual(project["scripts"], {"specone": "specone.cli:main"})

    def test_INSTALL_ANY_TOOL_AC01_readme_is_inside_the_package_folder(self) -> None:
        readme = CLI_DIR / pyproject()["project"]["readme"]
        self.assertEqual(readme.resolve().parent, CLI_DIR)
        text = readme.read_text(encoding="utf-8")
        self.assertIn("uv tool install", text)
        self.assertIn("pipx install", text)
        self.assertIn("#subdirectory=plugin/cli", text)

    def test_INSTALL_ANY_TOOL_AC01_package_data_covers_every_runtime_file(self) -> None:
        setuptools = pyproject()["tool"]["setuptools"]
        self.assertEqual(setuptools["packages"]["find"]["where"], ["src"])
        matched = set()
        for pattern in setuptools["package-data"]["specone"]:
            for path in PACKAGE.glob(pattern):
                if path.is_file():
                    matched.add(path.relative_to(PACKAGE).as_posix())
        data = package_files(data=True)
        self.assertTrue(data, "no runtime data files found")
        self.assertEqual(data - matched, set(), "data files the wheel would miss")


def _setuptools_builds() -> bool:
    """Tells whether setuptools 77+ (the build requirement) is installed."""
    if importlib.util.find_spec("setuptools") is None:
        return False
    major = importlib.metadata.version("setuptools").split(".", 1)[0]
    return major.isdigit() and int(major) >= 77


@unittest.skipUnless(
    _setuptools_builds(),
    "setuptools 77+ is not installed here (build-time only, D0039); "
    "the release check builds the wheel with `pip install git+...`",
)
class WheelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specone-wheel-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        source = self.tmp / "src-copy"
        shutil.copytree(
            CLI_DIR,
            source,
            ignore=shutil.ignore_patterns(
                ".coverage.*", "tests", "build", "*.egg-info", "__pycache__", "*.pyc"
            ),
        )
        out = self.tmp / "wheels"
        pip_wheel = ["pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index", "--quiet"]
        subprocess.run(
            [sys.executable, "-m", *pip_wheel, "-w", str(out), str(source)],
            check=True,
            capture_output=True,
        )
        (self.wheel,) = out.glob("specone-*.whl")

    def test_INSTALL_ANY_TOOL_AC01_wheel_holds_every_module_and_data_file(self) -> None:
        with zipfile.ZipFile(self.wheel) as wheel:
            names = set(wheel.namelist())
            dist_info = f"specone-{__version__}.dist-info"
            entry_points = wheel.read(f"{dist_info}/entry_points.txt").decode()
            metadata = wheel.read(f"{dist_info}/METADATA").decode()
        packaged = {n.removeprefix("specone/") for n in names if n.startswith("specone/")}
        expected = package_files(data=True) | package_files(data=False)
        self.assertEqual(expected - packaged, set())
        self.assertIn("specone = specone.cli:main", entry_points)
        self.assertNotIn("Requires-Dist", metadata)

    def test_CLI_CORE_AC01_unpacked_wheel_runs_version_and_init(self) -> None:
        site = self.tmp / "site"
        with zipfile.ZipFile(self.wheel) as wheel:
            wheel.extractall(site)
        project = self.tmp / "project"
        project.mkdir()
        env = {k: v for k, v in os.environ.items() if k != "SPECONE_CLI"}
        env["PYTHONPATH"] = str(site)
        command = [sys.executable, "-m", "specone"]

        def run(*args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [*command, *args],
                cwd=project,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )

        version = run("--version")
        self.assertEqual(version.returncode, 0, version.stderr)
        self.assertIn(__version__, version.stdout)
        init = run("init", "--tools", "claude")
        self.assertEqual(init.returncode, 0, init.stdout + init.stderr)
        self.assertTrue((project / "AGENTS.md").is_file())
        self.assertTrue((project / ".claude" / "skills" / "specone-spec" / "SKILL.md").exists())
