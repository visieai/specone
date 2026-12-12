"""Strict unittest runner: a test that leaves a resource open fails (TEST-HYGIENE-AC04).

Wraps `unittest.main` (argv passes through, so `discover -s tests -t . -q`
works). After each test it runs `gc.collect()`; anything reported through
`sys.unraisablehook` (a ResourceWarning raised in `__del__` under
`-W error::ResourceWarning`) or warned during that collection fails the test.
A leak reported after the last test (class or module teardown) fails the run.
Only ResourceWarnings are recorded; other unraisables print as usual.
Run it as `python -X dev -W error::ResourceWarning scripts/strict_tests.py ...`.
"""

from __future__ import annotations

import gc
import os
import sys
import unittest
import warnings
from typing import Any

_reported: list[str] = []
_default_hook = sys.unraisablehook


def _hook(args: Any) -> None:
    """Records a ResourceWarning raised in `__del__`; other unraisables print as usual."""
    if isinstance(args.exc_type, type) and issubclass(args.exc_type, ResourceWarning):
        _reported.append(f"{args.exc_type.__name__}: {args.exc_value} (in {args.object!r})")
    else:
        _default_hook(args)


def _leaks() -> str:
    """Collects garbage and returns (and clears) what was reported, "" when nothing."""
    with warnings.catch_warnings(record=True) as caught:
        gc.collect()
    for w in caught:
        if issubclass(w.category, ResourceWarning):
            _reported.append(f"{w.category.__name__}: {w.message}")
        else:
            warnings.showwarning(w.message, w.category, w.filename, w.lineno)
    found = "\n".join(_reported)
    _reported.clear()
    return found


class StrictResult(unittest.TextTestResult):
    """Fails a test when a leak was reported during it or the collection after it."""

    def stopTest(self, test: unittest.TestCase) -> None:  # noqa: N802 (unittest's name)
        """Collects garbage, then fails the test if anything was reported."""
        found = _leaks()
        if found:
            try:
                raise AssertionError("resource left open:\n" + found)
            except AssertionError:
                self.addFailure(test, sys.exc_info())
        super().stopTest(test)


def _result(stream: Any, descriptions: bool, verbosity: int) -> StrictResult:
    """Builds the result class (TextTestRunner's typed resultclass factory)."""
    return StrictResult(stream, descriptions, verbosity)


def main() -> None:
    """Runs unittest strictly, then fails the run on a leak reported after the last test."""
    # Naming a test module (par_tests.py, TEST-FAST) needs the folder on the path, as `-t .` did.
    if os.getcwd() not in sys.path:
        sys.path.insert(0, os.getcwd())
    sys.unraisablehook = _hook
    runner = unittest.TextTestRunner(resultclass=_result)
    try:
        unittest.main(module=None, testRunner=runner)
    except SystemExit:
        found = _leaks()
        if found:
            print("resource left open after the last test:\n" + found, file=sys.stderr)
            raise SystemExit(1) from None
        raise


if __name__ == "__main__":
    main()
