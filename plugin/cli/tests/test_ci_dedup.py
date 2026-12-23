"""CI-DEDUP: CI runs each check once; the clone tests build their fixture once.

Reads `.github/workflows/ci.yml` and the Makefile as text (no YAML library),
like test_ci_hygiene.py; `test_tools.py` and `test_init.py` are read with `ast`.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from unittest import TestCase

from tests.test_ci_fast import ci_text, run_lines
from tests.test_ci_hygiene import STEP_IF, job_keys, step_if
from tests.test_ci_tool_check import job_block, steps
from tests.test_test_hygiene import make_recipe

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github" / "workflows" / "ci.yml"
TESTS = Path(__file__).resolve().parent
PYTHONS = ("3.11", "3.15")
PARALLEL = re.compile(r"(^|\s)(-j\s*\d*|--jobs(=\d+)?)(\s|$)")


def runs_for(cond: str | None, python: str) -> bool:
    """True when a step `if:` lets the step run for this matrix Python."""
    if cond is None:
        return True
    found = re.fullmatch(r"matrix\.python\s*(==|!=)\s*'([^']+)'", " ".join(cond.split()))
    if not found:
        raise AssertionError(f"unexpected step condition in the check job: {cond!r}")
    same = found.group(2) == python
    return same if found.group(1) == "==" else not same


def make_commands(python: str) -> list[str]:
    """Returns the `make` command lines the check job runs for one matrix Python."""
    out: list[str] = []
    for step in steps(job_block(ci_text(), "check")):
        if not runs_for(step_if(step), python):
            continue
        out.extend(
            " ".join(line.split()) for line in run_lines(step) if line.strip().startswith("make")
        )
    return out


def targets(command: str) -> list[str]:
    """Returns the make targets of a command line (no options, no VAR=value)."""
    return [w for w in command.split()[1:] if not w.startswith("-") and "=" not in w]


class CheckJobTest(TestCase):
    """CI-DEDUP-AC01: the check job runs each check once."""

    def test_CI_DEDUP_AC01_matrix_keeps_both_pythons(self) -> None:
        block = job_block(ci_text(), "check")
        self.assertTrue(block, "no check job in ci.yml")
        self.assertTrue(
            any(
                re.fullmatch(r'python:\s*\[\s*"3\.11"\s*,\s*"3\.15"\s*\](\s*#.*)?', line.strip())
                for line in block
            ),
            "the check matrix is not [3.11, 3.15]",
        )

    def test_CI_DEDUP_AC01_oldest_python_runs_make_check(self) -> None:
        commands = make_commands("3.11")
        self.assertEqual(commands, ["make check BIN="], commands)
        recipe = " ".join(make_recipe("check"))
        for name in ("lint", "typecheck", "coverage", "validate-specs"):
            with self.subTest(target=name):
                self.assertIn(name, recipe, f"make check does not run {name}")

    def test_CI_DEDUP_AC01_newest_python_runs_typecheck_and_coverage_in_parallel(self) -> None:
        commands = make_commands("3.15")
        self.assertEqual(len(commands), 1, commands)
        command = commands[0]
        self.assertEqual(sorted(targets(command)), ["coverage", "typecheck"], command)
        self.assertRegex(command, PARALLEL, f"not run in parallel: {command}")
        self.assertIn("BIN=", command.split(), command)

    def test_CI_DEDUP_AC01_lint_and_validate_specs_run_once(self) -> None:
        for name in ("lint", "validate-specs"):
            with self.subTest(target=name):
                runs = [
                    python
                    for python in PYTHONS
                    for command in make_commands(python)
                    if name in targets(command) or targets(command) == ["check"]
                ]
                self.assertEqual(runs, ["3.11"], f"{name} runs on {runs}")

    def test_CI_DEDUP_AC01_coverage_floor_on_both_pythons(self) -> None:
        for python in PYTHONS:
            with self.subTest(python=python):
                names = [t for c in make_commands(python) for t in targets(c)]
                self.assertTrue(
                    "coverage" in names or "check" in names, f"{python} runs no coverage"
                )


class MassJobTest(TestCase):
    """CI-DEDUP-AC02 (amended by CI-SPEED-AC01): mass skips its steps on a pull request."""

    def setUp(self) -> None:
        self.block = job_block(ci_text(), "mass")
        self.assertTrue(self.block, "no mass job in ci.yml")

    def test_CI_DEDUP_AC02_mass_on_ubuntu_with_no_needs_or_job_if(self) -> None:
        keys = job_keys(self.block)
        self.assertIn("runs-on: ubuntu-latest", keys)
        self.assertFalse(any(k.startswith(("needs:", "if:")) for k in keys), keys)

    def test_CI_DEDUP_AC02_mass_steps_after_checkout_skip_only_on_pull_request(self) -> None:
        items = steps(self.block)
        self.assertTrue(items, "mass has no steps")
        self.assertTrue(items[0][0].startswith("uses: actions/checkout@"), items[0])
        self.assertIsNone(step_if(items[0]), "checkout must always run")
        self.assertGreater(len(items), 1, "mass has no steps after checkout")
        for step in items[1:]:
            with self.subTest(step=step[0]):
                self.assertEqual(step_if(step), STEP_IF)


def class_node(path: Path, name: str) -> ast.ClassDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise AssertionError(f"no class {name} in {path.name}")


def called_names(node: ast.AST) -> set[str]:
    """Returns the names of every function or method called inside a node."""
    out: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            func = sub.func
            if isinstance(func, ast.Name):
                out.add(func.id)
            elif isinstance(func, ast.Attribute):
                out.add(func.attr)
    return out


def strings(node: ast.AST) -> set[str]:
    return {
        sub.value
        for sub in ast.walk(node)
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
    }


class CloneFixtureTest(TestCase):
    """CI-DEDUP-AC03: the end-to-end clone tests build their source repo once per class."""

    def setUp(self) -> None:
        self.cls = class_node(TESTS / "test_tools.py", "EndToEndAC01Test")
        self.methods = {n.name: n for n in self.cls.body if isinstance(n, ast.FunctionDef)}

    def test_CI_DEDUP_AC03_source_repo_built_in_set_up_class(self) -> None:
        setup = self.methods.get("setUpClass")
        self.assertIsNotNone(setup, "EndToEndAC01Test has no setUpClass")
        assert setup is not None
        self.assertIn(
            "classmethod", {d.id for d in setup.decorator_list if isinstance(d, ast.Name)}
        )
        reach = called_names(setup)
        for name in set(reach):
            if name in self.methods:
                reach |= called_names(self.methods[name])
        self.assertIn("copy_specone", reach, "setUpClass does not build the source repo")
        self.assertIn("submodule", strings(self.cls), "no submodule is added")

    def test_CI_DEDUP_AC03_tests_do_not_build_the_source_repo(self) -> None:
        tests = {k: v for k, v in self.methods.items() if k.startswith("test_")}
        self.assertEqual(
            set(tests),
            {
                "test_INSTALL_ANY_TOOL_AC01_submodule_init_clone_recursive",
                "test_INSTALL_ANY_TOOL_AC01_clone_without_recursive_gives_hint",
            },
        )
        builders = {"copy_specone", "dist_project", "setUpClass"}
        for name, node in tests.items():
            with self.subTest(test=name):
                self.assertFalse(called_names(node) & builders, f"{name} builds its own repo")
                self.assertIn("clone", strings(node), f"{name} no longer clones")
        recursive = tests["test_INSTALL_ANY_TOOL_AC01_submodule_init_clone_recursive"]
        self.assertIn(
            "POSIX_ONLY", {d.id for d in recursive.decorator_list if isinstance(d, ast.Name)}
        )
        flat = tests["test_INSTALL_ANY_TOOL_AC01_clone_without_recursive_gives_hint"]
        self.assertEqual(flat.decorator_list, [], "the flat clone test must run on every OS")

    def test_CI_DEDUP_AC03_init_clone_test_stays(self) -> None:
        tree = ast.parse((TESTS / "test_init.py").read_text(encoding="utf-8"))
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertIn("test_CLI_INIT_AC05_launcher_works_after_clone_recursive", names)
