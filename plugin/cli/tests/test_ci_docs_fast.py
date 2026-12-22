"""Tests for the os-tests runner on docs-only pull requests (spec: CI-DOCS-FAST).

Reads `.github/workflows/ci.yml` as text; no workflow runs. The `runs-on`
expression and the step conditions are evaluated with a small model of
GitHub's expression rules (`==`, `!=`, `!`, `&&`, `||`, parentheses), so the
tests check which runner each case gets, not only the text.
"""

from __future__ import annotations

import re
from unittest import TestCase

from tests.test_ci_fast import ci_text
from tests.test_ci_hygiene import STEP_IF, job_keys, step_if
from tests.test_ci_tool_check import job_block, steps

RUNS_ON = (
    "${{ matrix.os == 'macos-latest' && (github.event_name == 'merge_group'"
    " || needs.changes.outputs.code == 'false') && 'ubuntu-latest' || matrix.os }}"
)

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


def os_tests() -> list[str]:
    return job_block(ci_text(), "os-tests")


def runs_on(block: list[str]) -> str:
    found = [line.strip() for line in block if line.strip().startswith("runs-on:")]
    if len(found) != 1:
        raise AssertionError(f"os-tests needs one runs-on: {found}")
    return " ".join(found[0].removeprefix("runs-on:").split())


def ctx(os_name: str, event: str, code: str) -> dict[str, str]:
    return {
        "matrix.os": os_name,
        "github.event_name": event,
        "needs.changes.outputs.code": code,
    }


# (case, matrix os, event, code, runner, steps run)
CASES = [
    ("docs-only pull request", "macos-latest", "pull_request", "false", "ubuntu-latest", False),
    ("code pull request", "macos-latest", "pull_request", "true", "macos-latest", True),
    ("changes failed or cancelled", "macos-latest", "pull_request", "", "macos-latest", True),
    ("merge queue", "macos-latest", "merge_group", "true", "ubuntu-latest", True),
    ("other event", "macos-latest", "push", "true", "macos-latest", True),
    ("windows docs-only", "windows-latest", "pull_request", "false", "windows-latest", False),
    ("windows code", "windows-latest", "pull_request", "true", "windows-latest", True),
    ("windows failed changes", "windows-latest", "pull_request", "", "windows-latest", True),
    ("windows queue", "windows-latest", "merge_group", "true", "windows-latest", True),
    ("windows other event", "windows-latest", "push", "true", "windows-latest", True),
]


class DocsFastAC01Test(TestCase):
    """CI-DOCS-FAST-AC01: the macOS entry's runner follows the change kind."""

    def setUp(self) -> None:
        self.block = os_tests()
        self.assertTrue(self.block, "no os-tests job in ci.yml")

    def test_CI_DOCS_FAST_AC01_runs_on_is_the_expression(self) -> None:
        self.assertEqual(runs_on(self.block), RUNS_ON, "runs-on is not the CI-DOCS-FAST expression")

    def test_CI_DOCS_FAST_AC01_runner_and_steps_per_case(self) -> None:
        expr = runs_on(self.block)
        conditions = [step_if(step) for step in steps(self.block)[1:]]
        self.assertTrue(conditions, "os-tests has no steps after checkout")
        for name, os_name, event, code, runner, run in CASES:
            with self.subTest(case=name):
                context = ctx(os_name, event, code)
                self.assertEqual(evaluate(expr, context), runner, "wrong runner")
                for cond in conditions:
                    self.assertEqual(bool(evaluate(cond or "", context)), run, "steps disagree")

    def test_CI_DOCS_FAST_AC01_runner_uses_the_step_comparison(self) -> None:
        # The runner moves only when the step condition skips the steps.
        expr = runs_on(self.block)
        for code in ("false", "FALSE", "true", "", "False"):
            with self.subTest(code=code):
                context = ctx("macos-latest", "pull_request", code)
                skipped = not evaluate(STEP_IF, context)
                self.assertEqual(evaluate(expr, context) == "ubuntu-latest", skipped)

    def test_CI_DOCS_FAST_AC01_job_otherwise_unchanged(self) -> None:
        text = "\n".join(self.block)
        keys = job_keys(self.block)
        self.assertRegex(text, r"os:\s*\[macos-latest,\s*windows-latest\]", "matrix changed")
        self.assertNotIn("exclude:", text, "the matrix drops a job (required check)")
        self.assertIn("needs: changes", keys)
        self.assertIn("if: ${{ !cancelled() }}", keys)
        self.assertIn("timeout-minutes: 30", keys)
        self.assertFalse(any(k.startswith("name:") for k in keys), "os-tests got a job name")
        after_checkout = steps(self.block)[1:]
        self.assertTrue(after_checkout)
        for step in after_checkout:
            self.assertEqual(step_if(step), STEP_IF, f"step condition changed: {step[0]}")


class DocsFastAC02Test(TestCase):
    """CI-DOCS-FAST-AC02: the job comment says why."""

    def test_CI_DOCS_FAST_AC02_comment_says_why(self) -> None:
        comments = " ".join(
            line.strip().lstrip("#").strip()
            for line in os_tests()
            if line.strip().startswith("#")
        )
        lower = comments.lower()
        for word in ("docs-only", "linux", "fail closed"):
            self.assertIn(word, lower, f"comment does not say {word!r}")
        self.assertIn("CI-DOCS-FAST", comments, "comment does not name CI-DOCS-FAST")
        self.assertRegex(lower, r"merge queue.*macos runner", "CI-QUEUE-MACOS text lost")
        self.assertIn("not tested on macos", lower, "residual risk not named")
