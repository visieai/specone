"""CI-HYGIENE: the OS steps' condition, evals lint, one version everywhere.

`scripts/release.py` is loaded from its file inside each test, so a missing
script is a test failure and not an import error. ci.yml and the Makefile are
read as text. CI-SPEED-AC01 amends AC01 to AC03: the docs-only check is gone.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest import TestCase

from tests.test_ci_tool_check import job_block, steps
from tests.test_test_fast import SCRIPTS, load
from tests.test_test_hygiene import MAKEFILE, make_recipe

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github" / "workflows" / "ci.yml"
CLI_INIT = REPO / "plugin" / "cli" / "src" / "specone" / "__init__.py"
EXAMPLES = REPO / "review" / "examples"
# CLI-HARDENING-AC09 (amended by CI-SPEED-AC01): only a pull request skips the steps.
STEP_IF = "github.event_name != 'pull_request'"


def cli_version() -> str:
    """Returns `__version__` of the CLI."""
    found = re.search(r'__version__ = "([^"]+)"', CLI_INIT.read_text(encoding="utf-8"))
    assert found is not None, "no __version__ in the CLI"
    return found.group(1)


def job_keys(block: list[str]) -> list[str]:
    """Returns the job-level lines of a job block (the least-indented keys)."""
    content = [line for line in block if line.strip() and not line.strip().startswith("#")]
    if not content:
        return []
    indent = min(len(line) - len(line.lstrip()) for line in content)
    return [line.strip() for line in content if len(line) - len(line.lstrip()) == indent]


def step_if(step: list[str]) -> str | None:
    """Returns the condition of a step's `if:`, without a `${{ }}` wrapper."""
    for line in step:
        found = re.fullmatch(r"if:\s*(.+)", line)
        if found:
            cond = found.group(1).strip()
            wrapped = re.fullmatch(r"\$\{\{\s*(.+?)\s*\}\}", cond)
            return wrapped.group(1) if wrapped else cond
    return None


def makefile_vars() -> dict[str, str]:
    """Returns the simple `NAME := value` / `NAME ?= value` / `NAME = value` lines."""
    out: dict[str, str] = {}
    for line in MAKEFILE.read_text(encoding="utf-8").splitlines():
        found = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*[:?]?=\s*(.*)$", line)
        if found:
            out[found.group(1)] = found.group(2).strip()
    return out


def expand(text: str, values: dict[str, str]) -> str:
    """Expands `$(NAME)` from the Makefile variables (BIN and CURDIR become empty)."""
    known = {**values, "BIN": "", "CURDIR": str(REPO)}
    for _ in range(10):
        new = re.sub(r"\$\(([A-Za-z_][A-Za-z0-9_]*)\)", lambda m: known.get(m.group(1), ""), text)
        if new == text:
            break
        text = new
    return text


def ruff_lines(target: str, sub: str) -> list[str]:
    """Returns the expanded recipe lines of a target that run `ruff <sub>` on evals/."""
    values = makefile_vars()
    lines = [expand(line, values) for line in make_recipe(target)]
    return [
        line
        for line in lines
        if re.search(rf"\bruff {re.escape(sub)}(\s|$)", line)
        and re.search(r"\sevals/?(\s|$)", line)
    ]


def evals_settings_ok(line: str, *, select: bool) -> list[str]:
    """Returns what a ruff command line on evals/ is missing."""
    missing = []
    if not re.search(r"--config\s+plugin/cli/pyproject\.toml(\s|$)", line):
        missing.append("--config plugin/cli/pyproject.toml")
    if select and not re.search(r"--select[ =]E,F(\s|$)", line):
        missing.append("--select E,F")
    for folder in ("evals/seeds", "evals/mass/fixtures"):
        if not re.search(rf"(^|[\s,=]){re.escape(folder)}/?([\s,]|$)", line):
            missing.append(f"exclude {folder}")
    return missing


class CiWorkflowTest(TestCase):
    """CI-HYGIENE-AC01 to AC03 and CLI-HARDENING-AC09, as amended by CI-SPEED-AC01."""

    def setUp(self) -> None:
        self.text = CI.read_text(encoding="utf-8")

    def test_CI_HYGIENE_AC01_docs_only_script_is_gone(self) -> None:
        # CI-HYGIENE-AC01 (amended by CI-SPEED-AC01): no change is sorted into docs and code.
        self.assertFalse((SCRIPTS / "ci_changes.py").exists(), "scripts/ci_changes.py still exists")
        self.assertNotIn("ci_changes", self.text)

    def test_CI_HYGIENE_AC02_no_changes_job_and_os_tests_always_report(self) -> None:
        # CI-HYGIENE-AC02 (amended): no `changes` job; os-tests has no needs, no job if, no name.
        self.assertEqual(job_block(self.text, "changes"), [], "the changes job is still there")
        block = job_block(self.text, "os-tests")
        self.assertTrue(block, "no os-tests job in ci.yml")
        keys = job_keys(block)
        self.assertFalse(any(k.startswith(("needs:", "if:", "name:")) for k in keys), keys)
        check = job_block(self.text, "check")
        self.assertFalse(any(k.startswith(("needs:", "if:")) for k in job_keys(check)))
        self.assertFalse(
            any("github.event_name" in line for line in check if not line.strip().startswith("#")),
            "check reads the event",
        )

    def test_CLI_HARDENING_AC09_os_tests_steps_skip_only_on_pull_request(self) -> None:
        # CLI-HARDENING-AC09 and CI-HYGIENE-AC02 (amended): every step after
        # checkout has `if: github.event_name != 'pull_request'`; the job has
        # no needs and no job-level if, so any other event runs the tests.
        block = job_block(self.text, "os-tests")
        self.assertTrue(block, "no os-tests job in ci.yml")
        self.assertFalse(any(k.startswith(("needs:", "if:")) for k in job_keys(block)))
        items = steps(block)
        self.assertTrue(items and items[0][0].startswith("uses: actions/checkout@"))
        self.assertGreater(len(items), 1, "os-tests has no steps after checkout")
        for step in items[1:]:
            with self.subTest(step=step[0]):
                self.assertEqual(step_if(step), STEP_IF, f"step {step[0]!r} lacks the if")

    def test_CI_HYGIENE_AC03_other_events_run_every_step(self) -> None:
        # CI-HYGIENE-AC03 (amended): any event but pull_request runs every
        # os-tests and mass step.
        from tests.test_ci_docs_fast import evaluate

        for job in ("os-tests", "mass"):
            for step in steps(job_block(self.text, job))[1:]:
                cond = step_if(step) or ""
                for event in ("merge_group", "push", ""):
                    with self.subTest(job=job, step=step[0], event=event):
                        self.assertTrue(evaluate(cond, {"github.event_name": event}))


class EvalsLintTest(TestCase):
    """CI-HYGIENE-AC04: `make lint` and `make format` cover evals/."""

    def test_CI_HYGIENE_AC04_lint_checks_evals_with_e_f_and_exclusions(self) -> None:
        checks = [line for line in ruff_lines("lint", "check") if "--fix" not in line]
        self.assertTrue(checks, "make lint does not run ruff check on evals/")
        self.assertEqual(evals_settings_ok(checks[0], select=True), [], checks[0])

    def test_CI_HYGIENE_AC04_lint_checks_evals_formatting(self) -> None:
        checks = [line for line in ruff_lines("lint", "format") if "--check" in line]
        self.assertTrue(checks, "make lint does not run ruff format --check on evals/")
        self.assertEqual(evals_settings_ok(checks[0], select=False), [], checks[0])

    def test_CI_HYGIENE_AC04_format_formats_evals_with_same_settings(self) -> None:
        formats = [line for line in ruff_lines("format", "format") if "--check" not in line]
        self.assertTrue(formats, "make format does not run ruff format on evals/")
        self.assertEqual(evals_settings_ok(formats[0], select=False), [], formats[0])
        fixes = [line for line in ruff_lines("format", "check") if "--fix" in line]
        self.assertTrue(fixes, "make format does not run ruff check --fix on evals/")
        self.assertEqual(evals_settings_ok(fixes[0], select=True), [], fixes[0])

    def test_CI_HYGIENE_AC04_ruff_on_evals_exits_zero(self) -> None:
        ruff = shutil.which("ruff") or shutil.which("ruff", path=str(REPO / ".venv" / "bin"))
        if ruff is None:
            self.skipTest("ruff is not installed")
        lines = ruff_lines("lint", "check") + ruff_lines("lint", "format")
        self.assertEqual(len(lines), 2, "make lint does not run ruff check and format on evals/")
        for line in lines:
            argv = line.split()
            index = next(i for i, a in enumerate(argv) if a.endswith("ruff"))
            with self.subTest(command=" ".join(argv[index:])):
                proc = subprocess.run(
                    [ruff, *argv[index + 1 :]],
                    cwd=REPO,
                    env={**os.environ, "NO_COLOR": "1"},
                    capture_output=True,
                    text=True,
                    timeout=300,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stdout[-2000:])


class OneVersionTest(TestCase):
    """CI-HYGIENE-AC05: every version and release tag equals the CLI version."""

    def test_CI_HYGIENE_AC05_version_places_match_cli_version(self) -> None:
        release = load("release")
        version = cli_version()
        self.assertTrue(release.VERSION_PLACES, "VERSION_PLACES is empty")
        for rel, pattern in release.VERSION_PLACES.items():
            with self.subTest(file=rel):
                path = REPO / rel
                self.assertTrue(path.is_file(), f"{rel} missing")
                found = re.findall(pattern % r"([0-9A-Za-z.+-]+)", path.read_text(encoding="utf-8"))
                versions = [m[1] if isinstance(m, tuple) else m for m in found]
                self.assertTrue(versions, f"{rel}: no version line")
                self.assertEqual(set(versions), {version}, rel)

    def test_CI_HYGIENE_AC05_doc_release_tags_match_cli_version(self) -> None:
        release = load("release")
        version = cli_version()
        self.assertTrue(release.DOC_FILES, "DOC_FILES is empty")
        tag = re.compile(r"(?<![\w.])[@#]?v(\d+\.\d+\.\d+)(?![\d.]*\d)")
        # Not specone release tags: the version comment of a third-party action
        # pinned to a commit SHA (`uses: x/y@<sha> # v7.0.1`), and a history
        # statement (`since v0.10.0`).
        not_release = re.compile(r"@[0-9a-f]{40}\s+#\s*v\d+\.\d+\.\d+|\b[Ss]ince\s+v\d+\.\d+\.\d+")
        for rel in release.DOC_FILES:
            with self.subTest(file=rel):
                path = REPO / rel
                self.assertTrue(path.is_file(), f"{rel} missing")
                text = not_release.sub("", path.read_text(encoding="utf-8"))
                stale = sorted(
                    {m.group(0) for m in tag.finditer(text)}
                    - {f"v{version}", f"@v{version}", f"#v{version}"}
                )
                self.assertEqual(stale, [], f"{rel}: stale release tags")


class ExampleWorkflowTest(TestCase):
    """CI-HYGIENE-AC06: no stale TODO in review/examples/."""

    def files(self) -> list[Path]:
        found = sorted(p for p in EXAMPLES.iterdir() if p.is_file())
        self.assertTrue(found, "no files in review/examples/")
        return found

    def test_CI_HYGIENE_AC06_examples_have_no_todo_owner(self) -> None:
        for path in self.files():
            with self.subTest(file=path.name):
                self.assertNotIn("TODO(owner)", path.read_text(encoding="utf-8"))

    def test_CI_HYGIENE_AC06_release_sha_lines_follow_a_replace_comment(self) -> None:
        checked = 0
        for path in self.files():
            lines = path.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines):
                if "RELEASE_SHA" not in line or line.strip().startswith("#"):
                    continue
                checked += 1
                comment: list[str] = []
                j = i - 1
                while j >= 0 and lines[j].strip().startswith("#"):
                    comment.insert(0, lines[j].strip().lstrip("#").strip())
                    j -= 1
                text = re.sub(r"\s+", " ", " ".join(comment)).lower()
                with self.subTest(file=path.name, line=i + 1):
                    self.assertIn("replace release_sha", text, "no replace comment above")
                    self.assertIn("release tag", text, "the comment does not name the release tag")
                    self.assertIn("full commit sha", text, "the comment does not name the full SHA")
        self.assertGreater(checked, 0, "no RELEASE_SHA line in review/examples/")
