"""CI-CACHE: a cache-only workflow on push to main warms the pip cache CI restores.

Reads `.github/workflows/cache-warm.yml` and `ci.yml` as text (no YAML
library), like test_ci_fast.py and test_ci_tool_check.py. The AC02 test
derives the cached Python setups from ci.yml itself, so a later ci.yml change
that caches another setup fails it until the warm matrix follows.
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from unittest import TestCase

from tests.test_ci_fast import (
    INSTALL,
    SETUP_PYTHON,
    on_block,
    on_events,
    run_lines,
    top_block,
    top_keys,
)
from tests.test_ci_tool_check import job_block, steps

REPO = Path(__file__).resolve().parents[3]
CI = REPO / ".github" / "workflows" / "ci.yml"
WARM = REPO / ".github" / "workflows" / "cache-warm.yml"
CHECKOUT = "uses: actions/checkout@"
DEP_PATH = "requirements-dev.txt"
# The Python setups ci.yml caches today (CI-CACHE-AC01 names them).
EXPECTED = {
    ("ubuntu-latest", "3.11", "pip", DEP_PATH),
    ("ubuntu-latest", "3.15", "pip", DEP_PATH),
    ("macos-latest", "3.11", "pip", DEP_PATH),
    ("windows-latest", "3.11", "pip", DEP_PATH),
}
NOT_IN_WARM = ("unittest", "pytest", "par_tests", "make ", "ruff", "mypy", "coverage", "lint")


def unquote(value: str) -> str:
    value = value.split(" #", 1)[0].strip()
    return value.strip("\"'")


def job_names(text: str) -> list[str]:
    """Returns the job ids directly under the top-level `jobs:`."""
    return top_keys(text, "jobs")


def sub_block(block: list[str], key: str) -> list[str]:
    """Returns the lines nested under the first `key:` line of a block."""
    out: list[str] = []
    indent = None
    for line in block:
        stripped = line.strip()
        lead = len(line) - len(line.lstrip())
        if indent is None:
            if re.fullmatch(rf"{re.escape(key)}:\s*(#.*)?", stripped):
                indent = lead
            continue
        if stripped and lead <= indent:
            break
        out.append(line)
    return out


def parse_list(value: str) -> list[str]:
    inner = value.split(" #", 1)[0].strip()
    if inner.startswith("[") and inner.endswith("]"):
        return [unquote(item) for item in inner[1:-1].split(",") if item.strip()]
    return [unquote(inner)]


def matrix_entries(block: list[str]) -> list[dict[str, str]]:
    """Expands a job's `strategy.matrix`: inline-list axes, or `include:` entries alone.

    Other shapes fail the test, so a new ci.yml matrix shape is never misread.
    """
    matrix = sub_block(block, "matrix")
    lines = [line for line in matrix if line.strip() and not line.strip().startswith("#")]
    if not lines:
        return [{}]
    indent = min(len(line) - len(line.lstrip()) for line in lines)
    axes: dict[str, list[str]] = {}
    includes: list[dict[str, str]] = []
    for line in lines:
        stripped = line.strip()
        if len(line) - len(line.lstrip()) == indent:
            key, _, value = stripped.partition(":")
            if key.strip() != "include":
                if not value.strip().startswith("["):
                    raise AssertionError(f"unsupported matrix axis: {stripped}")
                axes[key.strip()] = parse_list(value)
            continue
        if stripped.startswith("- "):
            includes.append({})
            stripped = stripped[2:]
        key, _, value = stripped.partition(":")
        includes[-1][key.strip()] = unquote(value)
    if axes and includes:
        raise AssertionError("unsupported matrix: axes and include together")
    if includes:
        return includes
    return [dict(zip(axes, values, strict=True)) for values in itertools.product(*axes.values())]


def resolve(value: str, combo: dict[str, str]) -> str:
    def lookup(found: re.Match[str]) -> str:
        return combo.get(found.group(1), found.group(0))

    return re.sub(r"\$\{\{\s*matrix\.([\w-]+)\s*\}\}", lookup, unquote(value))


def field(lines: list[str], key: str) -> str | None:
    for line in lines:
        found = re.fullmatch(rf"{re.escape(key)}:\s*(.*)", line.strip())
        if found:
            return found.group(1)
    return None


# A runner chosen by event or change kind (CI-QUEUE-MACOS-AC01,
# CI-DOCS-FAST-AC01): in the merge queue or on a docs-only pull request the
# matched matrix OS runs on another runner, so both runners cache.
EVENT_RUNNER = re.compile(
    r"\$\{\{\s*matrix\.os == '([\w.-]+)' && \(github\.event_name == 'merge_group'"
    r" \|\| needs\.changes\.outputs\.code == 'false'\) && '([\w.-]+)' \|\| matrix\.os\s*\}\}"
)


def runners(runs_on: str, combo: dict[str, str]) -> list[str]:
    """The runners one matrix entry uses: `runs-on`, or both sides of the event choice.

    Any other expression with `github.` or `needs.` fails the test, so it is
    never misread.
    """
    found = EVENT_RUNNER.fullmatch(unquote(runs_on))
    if found:
        os_name = combo.get("os", "")
        return [os_name, found.group(2)] if os_name == found.group(1) else [os_name]
    if "github." in runs_on or "needs." in runs_on:
        raise AssertionError(f"unsupported runs-on: {runs_on}")
    return [resolve(runs_on, combo)]


def cached_setups(text: str, job: str) -> list[tuple[str, str, str, str]]:
    """Returns (runs-on, python-version, cache, cache-dependency-path) per cached setup."""
    block = job_block(text, job)
    runs_on = field(block, "runs-on")
    out = []
    for combo in matrix_entries(block):
        for step in steps(block):
            if not step or not step[0].startswith(SETUP_PYTHON):
                continue
            if unquote(field(step, "cache") or "") != "pip":
                continue
            for runner in runners(runs_on or "", combo):
                out.append(
                    (
                        runner,
                        resolve(field(step, "python-version") or "", combo),
                        resolve(field(step, "cache") or "", combo),
                        resolve(field(step, "cache-dependency-path") or "", combo),
                    )
                )
    return out


def all_cached_setups(text: str) -> list[tuple[str, str, str, str]]:
    return [setup for job in job_names(text) for setup in cached_setups(text, job)]


def uses_line(text: str, prefix: str) -> set[str]:
    return {
        line.strip().removeprefix("- ").split(" #", 1)[0].strip()
        for line in text.splitlines()
        if line.strip().removeprefix("- ").startswith(prefix)
    }


def warm_text(case: TestCase) -> str:
    """Loads cache-warm.yml inside the test, so a missing file is a test failure."""
    if not WARM.is_file():
        case.fail(".github/workflows/cache-warm.yml missing")
    return WARM.read_text(encoding="utf-8")


def warm_job(case: TestCase) -> list[str]:
    text = warm_text(case)
    names = job_names(text)
    case.assertEqual(len(names), 1, f"cache-warm.yml must have one job: {names}")
    return job_block(text, names[0])


class CiCacheWorkflowTest(TestCase):
    """CI-CACHE-AC01: a cache-only workflow on main."""

    def test_CI_CACHE_AC01_runs_only_on_push_to_main_and_dispatch(self) -> None:
        # CI-CACHE-AC01: on: has push (branches main only) and workflow_dispatch.
        text = warm_text(self)
        self.assertEqual(sorted(on_events(text)), ["push", "workflow_dispatch"])
        push = sub_block(on_block(text), "push")
        keys = [
            line.strip().split(":", 1)[0]
            for line in push
            if line.strip() and not line.strip().startswith(("#", "- "))
        ]
        self.assertEqual(keys, ["branches"], f"push must filter on branches only: {keys}")
        branches = [line.strip() for line in push if line.strip()]
        self.assertTrue(branches, "push has no branches filter")
        head = branches[0].split(":", 1)[1].strip()
        inline = parse_list(head) if head else []
        listed = [unquote(line[2:]) for line in branches[1:] if line.startswith("- ")]
        self.assertEqual(inline + listed, ["main"], "push must run on main only")

    def test_CI_CACHE_AC01_permissions_contents_read(self) -> None:
        # CI-CACHE-AC01: top-level permissions: contents: read, and nothing more.
        text = warm_text(self)
        perms = [line.strip() for line in top_block(text, "permissions") if line.strip()]
        self.assertEqual(perms, ["contents: read"])
        job = warm_job(self)
        self.assertFalse(
            [line for line in job if line.strip().startswith("permissions:")],
            "the warm job must not widen permissions",
        )

    def test_CI_CACHE_AC01_one_job_with_the_ci_cached_matrix(self) -> None:
        # CI-CACHE-AC01: one job; matrix of exactly ubuntu 3.11 and 3.15, macOS and Windows 3.11.
        text = warm_text(self)
        self.assertEqual(len(job_names(text)), 1, f"jobs: {job_names(text)}")
        found = all_cached_setups(text)
        self.assertEqual(len(found), len(set(found)), f"duplicate warm entries: {found}")
        self.assertEqual(set(found), EXPECTED)

    def test_CI_CACHE_AC01_checkout_without_credentials_same_pin_as_ci(self) -> None:
        # CI-CACHE-AC01: checkout with persist-credentials: false, the same SHA pin as ci.yml.
        job = warm_job(self)
        ci_pins = uses_line(CI.read_text(encoding="utf-8"), CHECKOUT)
        self.assertEqual(len(ci_pins), 1, f"ci.yml checkout pins: {ci_pins}")
        found = [step for step in steps(job) if step and step[0].startswith(CHECKOUT)]
        self.assertEqual(len(found), 1, "the warm job must check out once")
        pin = found[0][0].split(" #", 1)[0].strip()
        self.assertEqual({pin}, ci_pins)
        self.assertRegex(pin, r"@[0-9a-f]{40}$")
        self.assertIn("persist-credentials: false", found[0])

    def test_CI_CACHE_AC01_setup_python_same_pin_with_pip_cache(self) -> None:
        # CI-CACHE-AC01: same SHA-pinned setup-python, cache: pip, cache-dependency-path.
        job = warm_job(self)
        ci_pins = uses_line(CI.read_text(encoding="utf-8"), SETUP_PYTHON)
        self.assertEqual(len(ci_pins), 1, f"ci.yml setup-python pins: {ci_pins}")
        found = [step for step in steps(job) if step and step[0].startswith(SETUP_PYTHON)]
        self.assertEqual(len(found), 1, "the warm job must set up Python once")
        step = found[0]
        pin = step[0].split(" #", 1)[0].strip()
        self.assertEqual({pin}, ci_pins)
        self.assertRegex(pin, r"@[0-9a-f]{40}$")
        self.assertEqual(unquote(field(step, "cache") or ""), "pip")
        self.assertEqual(unquote(field(step, "cache-dependency-path") or ""), DEP_PATH)

    def test_CI_CACHE_AC01_runs_only_the_hashed_install(self) -> None:
        # CI-CACHE-AC01: the only command is the --require-hashes install; no other actions.
        job = warm_job(self)
        items = steps(job)
        self.assertTrue(items, "the warm job has no steps")
        commands = [line.strip() for step in items for line in run_lines(step) if line.strip()]
        self.assertEqual(commands, [INSTALL])
        others = [
            line
            for step in items
            for line in step
            if line.startswith("uses:") and not line.startswith((CHECKOUT, SETUP_PYTHON))
        ]
        self.assertEqual(others, [], "the warm job may use only checkout and setup-python")

    def test_CI_CACHE_AC01_runs_no_tests_or_lint(self) -> None:
        # CI-CACHE-AC01: no test, lint or build command anywhere in the workflow.
        text = warm_text(self)
        commands = [line.strip() for step in steps(warm_job(self)) for line in run_lines(step)]
        bad = [line for line in commands for word in NOT_IN_WARM if word in line]
        self.assertEqual(bad, [], "the warm job runs tests, lint or builds")
        self.assertNotRegex(text, r"(?m)^\s*-?\s*run:.*(unittest|pytest|par_tests|make )")

    def test_CI_CACHE_AC01_ci_yml_triggers_unchanged(self) -> None:
        # CI-CACHE-AC01: ci.yml keeps on: with only pull_request (to main) and merge_group.
        text = CI.read_text(encoding="utf-8")
        self.assertEqual(sorted(on_events(text)), ["merge_group", "pull_request"])
        self.assertRegex("\n".join(on_block(text)), r"pull_request:\s*\n\s+branches:\s*\[main\]")


class CiCacheKeysTest(TestCase):
    """CI-CACHE-AC02: the warm job saves the keys CI restores."""

    def test_CI_CACHE_AC02_ci_cached_setups_are_derived(self) -> None:
        # CI-CACHE-AC02: the parser finds ci.yml's cached setups (guards the comparison).
        found = all_cached_setups(CI.read_text(encoding="utf-8"))
        self.assertTrue(found, "no setup-python step with cache: pip found in ci.yml")
        self.assertEqual(set(found), EXPECTED)

    def test_CI_CACHE_AC02_warm_entries_match_ci_cached_setups(self) -> None:
        # CI-CACHE-AC02: one warm entry per ci.yml (runs-on, python-version, cache,
        # cache-dependency-path), and no warm entry that ci.yml does not cache.
        ci = set(all_cached_setups(CI.read_text(encoding="utf-8")))
        self.assertTrue(ci, "no setup-python step with cache: pip found in ci.yml")
        warm = all_cached_setups(warm_text(self))
        self.assertEqual(len(warm), len(set(warm)), f"duplicate warm entries: {warm}")
        self.assertEqual(sorted(ci - set(warm)), [], "ci.yml caches setups the warm job misses")
        self.assertEqual(sorted(set(warm) - ci), [], "the warm job warms setups ci.yml never reads")
