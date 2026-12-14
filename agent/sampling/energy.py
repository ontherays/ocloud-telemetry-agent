"""The RAPL loop. It does nothing else, so no other collector can make a gap."""
import time

from ..util import utc_from
from .grid import TickThread


class EnergySampler(TickThread):
    def __init__(self, rapl, series, grid, on_sample):
        super().__init__("energy", grid)
        self.rapl, self.series, self.on_sample = rapl, series, on_sample
        self._last = None      # (tick, middle of the read, raw counters)

    def on_tick(self, tick):
        before = time.monotonic()
        raw = self.rapl.snapshot()
        middle = (before + time.monotonic()) / 2.0
        if len(raw) < len(self.rapl.domains):
            return             # a failed read: the next tick covers this time
        self.take(tick, middle, raw)

    def take(self, tick, middle, raw):
        last, self._last = self._last, (tick, middle, raw)
        wall = self.grid.wall_at(middle)
        if last is None:
            self.series.append(middle, wall, {k: 0.0 for k in raw})
            return
        last_tick, last_middle, last_raw = last
        gained = self.rapl.increments(last_raw, raw)
        if len(gained) < len(raw):
            self.series.break_here()
        self.series.append(middle, wall, {k: d / 1e6 for k, (d, _) in gained.items()})
        dt = middle - last_middle
        self.on_sample(last_tick, tick, {
            "t_utc": utc_from(self.grid.wall_at(tick)), "elapsed_s": round(dt, 5),
            "data": {"rapl": self.rapl.delta(last_raw, raw, dt)}})
