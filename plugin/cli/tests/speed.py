"""Speed checks that do not depend on the machine (spec: TEST-HYGIENE-AC02).

`assert_linear` and `assert_same_cost` compare two inputs on the same machine
and keep only the 10 s floor of `test_human_only.py` as a fixed limit. They
measure CPU time, so waiting for a busy processor does not count. They
pause the trace function while they time: coverage's C tracer (the default
before Python 3.14) makes the guard about 4 times slower and hides a quadratic
regular expression behind the cost of traced Python lines.
Test code only, never shipped in the CLI.
"""

from __future__ import annotations

import sys
import time
import unittest
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from tests.timing import MIN_TIME, RATIO_LIMIT, SIZE_FACTOR

# The CPU clock of Windows moves in steps of 1/64 s, so a short call reads 0 or one step.
CLOCK_NEEDS = 0.1 if sys.platform == "win32" else 0.0
MAX_CALLS = 1000
# A slow spell of a shared CI machine can outlast 3 tries; quadratic code fails every try.
TRIES = 9


@contextmanager
def untraced() -> Iterator[None]:
    """Pauses this thread's trace function (coverage's C tracer) while the block runs."""
    previous = sys.gettrace()
    sys.settrace(None)
    try:
        yield
    finally:
        sys.settrace(previous)


def _seconds(func: Callable[[Any], Any], arg: object, timer: Callable[[], float]) -> float:
    """Times one untraced call of `func`; a very short one is the mean of many calls."""
    with untraced():
        begin = timer()
        calls, spent = 0, 0.0
        while calls < MAX_CALLS:
            func(arg)
            calls += 1
            spent = timer() - begin
            if spent >= CLOCK_NEEDS:
                break
        return max(spent / calls, MIN_TIME)


def assert_same_cost(
    case: unittest.TestCase,
    func: Callable[[Any], Any],
    small: object,
    large: object,
    timer: Callable[[], float] = time.process_time,
) -> None:
    """Fails when `func(large)` takes 10 s (60 s on Windows), or 8 times as long as `func(small)`.

    TEST-HYGIENE-AC02: a pair over the ratio is timed up to 9 times and the
    fastest run of each counts, so load that came and went does not fail it.

    Args:
        case: The running test.
        func: The function under test; it gets `small` or `large`.
        small: The input to compare with.
        large: The input that must stay cheap.
        timer: The clock, in seconds.
    """
    from tests.test_human_only import MAX_SECONDS  # here: that module imports many others

    small_s = large_s = float("inf")
    for _ in range(TRIES):
        small_s = min(small_s, _seconds(func, small, timer))
        large_s = min(large_s, _seconds(func, large, timer))
        if large_s >= MAX_SECONDS or large_s < RATIO_LIMIT * small_s:
            break
    case.assertLess(large_s, MAX_SECONDS)
    case.assertLess(large_s / small_s, RATIO_LIMIT, f"{large_s:.4f} s, small {small_s:.4f} s")


def assert_linear(
    case: unittest.TestCase,
    func: Callable[[Any], Any],
    shape: Callable[[int], object],
    n: int,
    timer: Callable[[], float] = time.process_time,
) -> None:
    """Fails when `func` is not linear in the size of its input (TEST-HYGIENE-AC02).

    Sizes n and 4 * n are compared: linear code gives about 4, quadratic 16.
    Pick a large n, so a quadratic step outweighs the linear work around it.

    Args:
        case: The running test.
        func: The function under test; it gets one input.
        shape: Builds the input of size n.
        n: The small size; the large input is 4 times that.
        timer: The clock, in seconds.
    """
    assert_same_cost(case, func, shape(n), shape(SIZE_FACTOR * n), timer)
