"""Cumulative values in memory, for the last hours.

A value is cumulative from the start of the agent, so the difference of two
entries is the amount between them. The arrays have a fixed size.
"""
import threading
from array import array
from collections import deque


class Slice:
    """A copy of some entries, oldest first."""

    def __init__(self, mono, wall, segment, columns):
        self.mono, self.wall, self.segment = mono, wall, segment
        self.columns = columns


class CounterSeries:
    def __init__(self, capacity):
        self.capacity = max(2, int(capacity))
        self._mono = array("d", bytes(8 * self.capacity))
        self._wall = array("d", bytes(8 * self.capacity))
        self._segment = array("l", [0]) * self.capacity
        self._columns = {}
        self._total = {}
        self._count = 0         # entries ever written
        self._seg = 0
        self._changed = threading.Condition()

    def append(self, mono, wall, increments):
        """Add one entry. A column that is new was zero until now."""
        with self._changed:
            for key, amount in increments.items():
                if key not in self._columns:
                    self._columns[key] = array("d", bytes(8 * self.capacity))
                    self._total[key] = 0.0
                self._total[key] += amount
            i = self._count % self.capacity
            self._mono[i], self._wall[i], self._segment[i] = mono, wall, self._seg
            for key, column in self._columns.items():
                column[i] = self._total[key]
            self._count += 1
            self._changed.notify_all()

    def totals(self):
        """({column: total since the agent started}, wall time of the newest entry)."""
        with self._changed:
            if not self._count:
                return {}, None
            return dict(self._total), self._wall[(self._count - 1) % self.capacity]

    def break_here(self):
        """The time between the last and the next entry is not covered."""
        with self._changed:
            self._seg += 1

    def _bounds(self):
        n = min(self._count, self.capacity)
        return self._count - n, n

    def span(self):
        """(wall time of the oldest entry, of the newest entry), or None."""
        with self._changed:
            first, n = self._bounds()
            if not n:
                return None
            return (self._wall[first % self.capacity],
                    self._wall[(self._count - 1) % self.capacity])

    def wait_for(self, wall, timeout):
        """Wait until an entry at or after this wall time exists."""
        with self._changed:
            return self._changed.wait_for(
                lambda: self._count
                and self._wall[(self._count - 1) % self.capacity] >= wall, timeout)

    def copy(self):
        with self._changed:
            first, n = self._bounds()
            at = first % self.capacity

            def ordered(a):
                if n < self.capacity:
                    return a[:n]
                return a[at:] + a[:at]
            return Slice(ordered(self._mono), ordered(self._wall),
                         ordered(self._segment),
                         {k: ordered(c) for k, c in self._columns.items()})


class ActivityLog:
    """Start and stop times of something that is on or off."""

    def __init__(self, size=1000):
        self._spans = deque(maxlen=size)
        self._lock = threading.Lock()

    def begin(self, t):
        with self._lock:
            self._spans.append([t, None])

    def end(self, t):
        with self._lock:
            if self._spans and self._spans[-1][1] is None:
                self._spans[-1][1] = t

    def overlaps(self, start, end):
        with self._lock:
            return any(a < end and (b is None or b > start) for a, b in self._spans)
