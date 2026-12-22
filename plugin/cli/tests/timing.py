"""Ratio timing for the linear-time trace test (spec: TRACE-TIMING).

A fixed time limit measures the machine, not the code. `size_ratios` times a
function on a small and a 4 times larger line instead: linear code gives a
ratio of about 4, quadratic code about 16, on any machine speed. Test code
only, never shipped in the CLI.
"""

from __future__ import annotations

import gc
import time
from collections.abc import Callable, Sequence
from typing import Any

START_N = 25_000
CAP_N = 1_000_000
MIN_SMALL = 0.05
RATIO_LIMIT = 8
RUNS = 3
SIZE_FACTOR = 4
MIN_TIME = 1e-6

LINE_SHAPES: tuple[Callable[[int], str], ...] = (
    lambda n: "A_" * n,
    lambda n: "A-" * n + "x",
)


def _attempt(
    func: Callable[[str], Any],
    start_n: int,
    cap_n: int,
    min_small: float,
    timer: Callable[[], float],
) -> list[float]:
    """Measures each line shape once and returns its large/small time ratio.

    With garbage collection off, one small run of each shape is timed from
    `start_n`, doubling n (up to `cap_n`) until every shape's small run takes
    at least `min_small`. Then each shape runs large, small, large, small,
    large, so the last small run is reused and small and large alternate.
    The fastest of the 3 runs of each size counts.
    """

    def run(line: str) -> float:
        begin = timer()
        func(line)
        return max(timer() - begin, MIN_TIME)

    gc.disable()
    try:
        n = start_n
        while True:
            smalls = [[run(shape(n))] for shape in LINE_SHAPES]
            if n >= cap_n or all(small[0] >= min_small for small in smalls):
                break
            n = min(2 * n, cap_n)
        ratios: list[float] = []
        for shape, small in zip(LINE_SHAPES, smalls, strict=True):
            large: list[float] = []
            for index in range(RUNS):
                if index:
                    small.append(run(shape(n)))
                large.append(run(shape(SIZE_FACTOR * n)))
            ratios.append(min(large) / min(small))
    finally:
        gc.enable()
    return ratios


def size_ratios(
    func: Callable[[str], Any],
    start_n: int = START_N,
    cap_n: int = CAP_N,
    min_small: float = MIN_SMALL,
    timer: Callable[[], float] = time.perf_counter,
) -> list[list[float]]:
    """Times `func` on `"A_" * n` and `"A-" * n + "x"` at n and 4 * n.

    When any shape's ratio is 8 or more, the whole measurement is repeated
    once, so load that came and went does not fail linear code.

    Args:
        func: The function under test; it gets one line.
        start_n: The first small size n.
        cap_n: The largest small size n; doubling stops there.
        min_small: The time in seconds the small run of each shape must reach.
        timer: The clock, in seconds.

    Returns:
        The ratios of each attempt (one or two), one per line shape.
    """
    attempts = [_attempt(func, start_n, cap_n, min_small, timer)]
    if any(ratio >= RATIO_LIMIT for ratio in attempts[0]):
        attempts.append(_attempt(func, start_n, cap_n, min_small, timer))
    return attempts


def quadratic_shapes(attempts: Sequence[Sequence[float]]) -> list[int]:
    """Returns the indexes of the line shapes whose ratio was 8 or more in every attempt."""
    return [
        index
        for index in range(len(attempts[0]))
        if all(ratios[index] >= RATIO_LIMIT for ratios in attempts)
    ]
