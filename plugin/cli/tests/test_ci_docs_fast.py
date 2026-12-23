"""Tests for the os-tests runner per event (spec: CI-DOCS-FAST, amended by CI-SPEED).

Reads `.github/workflows/ci.yml` as text; no workflow runs. The `runs-on`
expression and the step conditions are evaluated with a small model of
GitHub's expression rules (`==`, `!=`, `!`, `&&`, `||`, parentheses), so the
tests check which runner each case gets, not only the text.
"""

from __future__ import annotations

import re
from unittest import TestCase

from tests.test_ci_hygiene import STEP_IF, job_keys, step_if
from tests.test_ci_queue_macos import RUNS_ON, os_tests, runs_on
from tests.test_ci_tool_check import steps

TOKEN = re.compile(r"\s*('(?:[^']|'')*'|==|!=|&&|\|\||[()!]|[A-Za-z_][\w.-]*)")


def tokens(expr: str) -> list[str]:
    out: list[str] = []
    pos = 0
    expr = expr.strip()
    while pos < len(expr):
        found = TOKEN.match(expr, pos)
        if not found:
            raise AssertionError(f"unsupported expression: {expr[pos:]}")
        out.append(found.group(1))
        pos = found.end()
    return out


def evaluate(expr: str, context: dict[str, str]) -> str | bool:
    """Evaluates a GitHub expression over string contexts.

    `&&` gives the first falsy operand or the last; `||` the first truthy or
    the last; `==` compares strings case-insensitively; `''` is falsy.
    """
    wrapped = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", expr, re.DOTALL)
    toks = tokens(wrapped.group(1) if wrapped else expr)
    pos = 0

    def peek() -> str | None:
        return toks[pos] if pos < len(toks) else None

    def take() -> str:
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def truthy(value: str | bool) -> bool:
        return bool(value)

    def primary() -> str | bool:
        tok = take()
        if tok == "(":
            value = or_expr()
            if take() != ")":
                raise AssertionError("unbalanced parentheses")
            return value
        if tok == "!":
            return not truthy(primary())
        if tok.startswith("'"):
            return tok[1:-1].replace("''", "'")
        if tok not in context:
            raise AssertionError(f"unknown context: {tok}")
        return context[tok]

    def compare() -> str | bool:
        left = primary()
        while peek() in ("==", "!="):
            op = take()
            right = primary()
            same = str(left).lower() == str(right).lower()
            left = same if op == "==" else not same
        return left

    def and_expr() -> str | bool:
        left = compare()
        while peek() == "&&":
            take()
            right = compare()
            left = right if truthy(left) else left
        return left

    def or_expr() -> str | bool:
        left = and_expr()
        while peek() == "||":
            take()
            right = and_expr()
            left = left if truthy(left) else right
        return left

    value = or_expr()
    if pos != len(toks):
        raise AssertionError(f"trailing tokens: {toks[pos:]}")
    return value


def ctx(os_name: str, event: str) -> dict[str, str]:
    return {"matrix.os": os_name, "github.event_name": event}


# (case, matrix os, event, runner, steps run): CI-SPEED-AC01 amends AC01, so
# the runner follows the event alone.
CASES = [
    ("macOS pull request", "macos-latest", "pull_request", "ubuntu-latest", False),
    ("macOS merge queue", "macos-latest", "merge_group", "macos-latest", True),
    ("macOS other event", "macos-latest", "push", "macos-latest", True),
    ("Windows pull request", "windows-latest", "pull_request", "ubuntu-latest", False),
    ("Windows merge queue", "windows-latest", "merge_group", "windows-latest", True),
    ("Windows other event", "windows-latest", "push", "windows-latest", True),
]


class DocsFastAC01Test(TestCase):
    """CI-DOCS-FAST-AC01 (amended by CI-SPEED-AC01): the OS runner follows the event."""

    def setUp(self) -> None:
        self.block = os_tests()
        self.assertTrue(self.block, "no os-tests job in ci.yml")

    def test_CI_DOCS_FAST_AC01_runs_on_is_the_expression(self) -> None:
        self.assertEqual(runs_on(self.block), RUNS_ON, "runs-on is not the CI-SPEED expression")

    def test_CI_DOCS_FAST_AC01_runner_and_steps_per_case(self) -> None:
        expr = runs_on(self.block)
        conditions = [step_if(step) for step in steps(self.block)[1:]]
        self.assertTrue(conditions, "os-tests has no steps after checkout")
        for name, os_name, event, runner, run in CASES:
            with self.subTest(case=name):
                context = ctx(os_name, event)
                self.assertEqual(evaluate(expr, context), runner, "wrong runner")
                for cond in conditions:
                    self.assertEqual(bool(evaluate(cond or "", context)), run, "steps disagree")
                self.assertEqual(runner == "ubuntu-latest", not evaluate(STEP_IF, context))

    def test_CI_DOCS_FAST_AC01_names_and_timeout_kept(self) -> None:
        keys = job_keys(self.block)
        self.assertIn("timeout-minutes: 30", keys)
        self.assertFalse(any(k.startswith("name:") for k in keys), "os-tests got a job name")
        self.assertNotIn("exclude:", "\n".join(self.block), "the matrix drops a job")


class DocsFastAC02Test(TestCase):
    """CI-DOCS-FAST-AC02 (amended by CI-SPEED-AC05): the job comment says why."""

    def test_CI_DOCS_FAST_AC02_comment_says_why(self) -> None:
        comments = " ".join(
            line.strip().lstrip("#").strip() for line in os_tests() if line.strip().startswith("#")
        )
        lower = comments.lower()
        for word in ("pull request", "linux", "fail closed"):
            self.assertIn(word, lower, f"comment does not say {word!r}")
        self.assertIn("CI-DOCS-FAST", comments, "comment does not name CI-DOCS-FAST")
        self.assertIn("CI-SPEED", comments, "comment does not name CI-SPEED")
        self.assertRegex(lower, r"merge queue.*macos runner", "the macOS runner wait is not named")
