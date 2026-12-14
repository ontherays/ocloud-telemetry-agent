"""The tick times that all sampling loops share.

Ticks have a fixed grid: a late tick never moves the next one. Each tick is at
the half of a wall-clock second, so a time text with 1 s resolution is never the
same for two samples.
"""
import math
import threading
import time


class Grid:
    def __init__(self, interval, mono=time.monotonic, wall=time.time):
        self.interval = float(interval)
        self._mono, self._wall = mono, wall
        self.base = mono() + (0.5 - wall() % 1.0) % 1.0

    def next_after(self, now):
        k = math.floor((now - self.base) / self.interval + 1e-9) + 1
        return self.base + k * self.interval

    def wall_at(self, mono_time):
        return self._wall() - (self._mono() - mono_time)


class TickThread(threading.Thread):
    """Calls on_tick(tick) at each grid time. A tick that is missed is skipped."""

    daemon = True

    def __init__(self, name, grid):
        super().__init__(name=name)
        self.grid = grid
        # NOT _stop: threading.Thread._stop is an internal CPython method
        # that join() calls.
        self._halt = threading.Event()
        self.on_error = lambda text: None

    def stop(self):
        self._halt.set()

    def on_tick(self, tick):
        raise NotImplementedError

    def run(self):
        while not self._halt.is_set():
            now = time.monotonic()
            tick = self.grid.next_after(now)
            if self._halt.wait(max(0.0, tick - now)):
                return
            try:
                self.on_tick(tick)
            except Exception as e:   # a bad read must not end the sampling
                self.on_error("%s: %r" % (self.name, e))
