"""Strict unittest runner: a test that leaves a resource open fails (TEST-HYGIENE-AC04).

Wraps `unittest.main` (argv passes through, so `discover -s tests -t . -q`
works). After each test it runs `gc.collect()`; anything reported through
`sys.unraisablehook` (a ResourceWarning raised in `__del__` under
`-W error::ResourceWarning`) or warned during that collection fails the test.
Run it as `python -X dev -W error::ResourceWarning scripts/strict_tests.py ...`.
"""

from __future__ import annotations

import gc
import sys
import unittest
import warnings
from typing import Any

_reported: list[str] = []


def _hook(args: Any) -> None:
    """Records an unraisable exception (sys.unraisablehook) instead of only printing it."""
    _reported.append(f"{args.exc_type.__name__}: {args.exc_value} (in {args.object!r})")


class StrictResult(unittest.TextTestResult):
    """Fails a test when a leak was reported during it or the collection after it."""

    def stopTest(self, test: unittest.TestCase) -> None:  # noqa: N802 (unittest's name)
        """Collects garbage, then fails the test if anything was reported."""
        with warnings.catch_warnings(record=True) as caught:
            gc.collect()
        _reported.extend(f"{w.category.__name__}: {w.message}" for w in caught)
        if _reported:
            message = "resource left open:\n" + "\n".join(_reported)
            _reported.clear()
            try:
                raise AssertionError(message)
            except AssertionError:
                self.addFailure(test, sys.exc_info())
        super().stopTest(test)


def _result(stream: Any, descriptions: bool, verbosity: int) -> StrictResult:
    """Builds the result class (TextTestRunner's typed resultclass factory)."""
    return StrictResult(stream, descriptions, verbosity)


def main() -> None:
    """Runs unittest with the strict result class and the recording hook."""
    sys.unraisablehook = _hook
    runner = unittest.TextTestRunner(resultclass=_result)
    unittest.main(module=None, testRunner=runner)


if __name__ == "__main__":
    main()
