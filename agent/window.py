"""Amounts between two times, from cumulative entries. Pure functions.

The value at an edge lies on a straight line between the two entries around it.
The time between two entries that are too far apart, or that belong to different
segments, is not covered: its amount is left out, never guessed.
"""
from bisect import bisect_left, bisect_right

COVERAGE_LIMIT = 0.95
GAP_INTERVALS = 3.0
SHORT_INTERVALS = 10.0
CLOCK_STEP_S = 0.1


class Amounts:
    def __init__(self, covered_s, samples, totals, clock_step):
        self.covered_s = covered_s
        self.samples = samples
        self.totals = totals
        self.clock_step = clock_step


def to_mono(entries, wall):
    """Monotonic time of a wall time, with the clock pair of the nearest entry."""
    i = min(bisect_left(entries.wall, wall), len(entries.wall) - 1)
    if i > 0 and wall - entries.wall[i - 1] < entries.wall[i] - wall:
        i -= 1
    return wall - (entries.wall[i] - entries.mono[i])


def amounts(entries, start, end, interval):
    """Amounts between two monotonic times."""
    t = entries.mono
    totals = {k: 0.0 for k in entries.columns}
    covered = 0.0
    first = max(0, bisect_right(t, start) - 1)
    last = min(len(t) - 1, bisect_left(t, end))
    for i in range(first, last):
        dt = t[i + 1] - t[i]
        if (dt <= 0 or dt > GAP_INTERVALS * interval
                or entries.segment[i] != entries.segment[i + 1]):
            continue
        part = min(end, t[i + 1]) - max(start, t[i])
        if part <= 0:
            continue
        covered += part
        for key, column in entries.columns.items():
            totals[key] += (column[i + 1] - column[i]) * part / dt
    offsets = [entries.wall[i] - t[i] for i in range(first, last + 1)]
    step = bool(offsets) and max(offsets) - min(offsets) > CLOCK_STEP_S
    samples = bisect_right(t, end) - bisect_left(t, start)
    return Amounts(covered, max(0, samples), totals, step)


def coverage(result, start, end):
    return min(1.0, result.covered_s / (end - start)) if end > start else 0.0
