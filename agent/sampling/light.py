"""Role CPU at all times, and the other light collectors during a run."""
import time

from ..util import utc_from
from .grid import TickThread


class LightSampler(TickThread):
    """Reads all its collectors at each tick and differences them."""

    def __init__(self, threads, series, grid, on_sample):
        super().__init__("light", grid)
        self.threads, self.series, self.on_sample = threads, series, on_sample
        self.run_collectors = ()     # set by the service for the time of a run
        self._last = None            # (tick, middle of the reads, snapshots)

    def _collectors(self):
        always = (self.threads,) if self.threads else ()
        return always + tuple(self.run_collectors)

    def on_tick(self, tick):
        collectors = self._collectors()
        before = time.monotonic()
        now = {}
        for c in collectors:
            try:
                now[c.name] = c.snapshot()
            except Exception as e:
                self.on_error("%s.snapshot: %r" % (c.name, e))
        middle = (before + time.monotonic()) / 2.0
        last, self._last = self._last, (tick, middle, now)
        if last is None:
            self._store(middle, {})
            return
        last_tick, last_middle, then = last
        # midpoint-to-midpoint: the reads themselves take time
        dt = middle - last_middle
        data = {}
        for c in collectors:
            if c.name not in then or c.name not in now:
                continue       # its first read only sets the start point
            try:
                data[c.name] = c.delta(then[c.name], now[c.name], dt)
            except Exception as e:
                self.on_error("%s.delta: %r" % (c.name, e))
        self._store(middle, data.get("threads") or {}, dt)
        self.on_sample(last_tick, tick, {
            "t_utc": utc_from(self.grid.wall_at(tick)), "elapsed_s": round(dt, 5),
            "data": data})

    def _store(self, middle, threads, dt=0.0):
        if not self.threads:
            return
        gained = {}
        for r in threads.get("by_role", []):
            gained[("cpu", r["role"], r["socket"])] = r["cpu_pct"] / 100.0 * dt
        for role, pids in self.threads.resolver.pids_by_role().items():
            gained[("present", role)] = dt if pids else 0.0
        self.series.append(middle, self.grid.wall_at(middle), gained)
