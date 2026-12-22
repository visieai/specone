"""Strict unittest runner: a test that leaves a resource open fails (TEST-HYGIENE-AC04).

Wraps `unittest.main` (argv passes through, so `discover -s tests -t . -q`
works). After each test it runs `gc.collect()`; anything reported through
`sys.unraisablehook` (a ResourceWarning raised in `__del__` under
`-W error::ResourceWarning`) or warned during that collection fails the test.
A leak reported after the last test (class or module teardown) fails the run.
Only ResourceWarnings are recorded; other unraisables print as usual.
Run it as `python -X dev -W error::ResourceWarning scripts/strict_tests.py ...`.

`--timing-file PATH` (SLOW-TESTS-AC01, given by par_tests.py) appends one
`<test id> <seconds>` line per test, in UTF-8, when the test ends: wall time
from startTest to the end of stopTest. It is an option, not an environment
variable, so a test that starts its own run never writes into this file. A
file that cannot be written is ignored; it never changes a result.
"""

from __future__ import annotations

import gc
import os
import sys
import time
import unittest
import warnings
from typing import Any

_reported: list[str] = []
_default_hook = sys.unraisablehook
_timing_file: str | None = None
TIMING_OPTION = "--timing-file"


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


def _write_timing(line: str) -> None:
    """Appends one line to the timing file, if one was named; write errors are ignored."""
    if _timing_file is None:
        return
    try:
        with open(_timing_file, "a", encoding="utf-8", newline="\n") as out:
            out.write(line)
    except (OSError, ValueError):
        pass


def take_timing_option(argv: list[str]) -> tuple[list[str], str | None]:
    """Removes `--timing-file PATH` (or `--timing-file=PATH`) from argv; returns both."""
    rest: list[str] = []
    found: str | None = None
    args = iter(argv)
    for arg in args:
        if arg == TIMING_OPTION:
            found = next(args, None)
        elif arg.startswith(TIMING_OPTION + "="):
            found = arg.split("=", 1)[1]
        else:
            rest.append(arg)
    return rest, found


class StrictResult(unittest.TextTestResult):
    """Fails a test when a leak was reported during it or the collection after it."""

    _started: dict[str, float]

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: N802 (unittest's name)
        """Notes when the test starts (SLOW-TESTS-AC01)."""
        self._started = getattr(self, "_started", {})
        self._started[test.id()] = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test: unittest.TestCase) -> None:  # noqa: N802 (unittest's name)
        """Collects garbage, fails the test if anything was reported, then writes its time."""
        found = _leaks()
        if found:
            try:
                raise AssertionError("resource left open:\n" + found)
            except AssertionError:
                self.addFailure(test, sys.exc_info())
        super().stopTest(test)
        started = getattr(self, "_started", {}).pop(test.id(), None)
        if started is not None:
            _write_timing(f"{test.id()} {time.perf_counter() - started:.6f}\n")


def _result(stream: Any, descriptions: bool, verbosity: int) -> StrictResult:
    """Builds the result class (TextTestRunner's typed resultclass factory)."""
    return StrictResult(stream, descriptions, verbosity)


def main() -> None:
    """Runs unittest strictly, then fails the run on a leak reported after the last test."""
    # Naming a test module (par_tests.py, TEST-FAST) needs the folder on the path, as `-t .` did.
    if os.getcwd() not in sys.path:
        sys.path.insert(0, os.getcwd())
    global _timing_file
    sys.argv, _timing_file = take_timing_option(sys.argv)
    _write_timing("")  # an empty file: the worker ran, maybe with no test (SLOW-TESTS-AC03)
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
