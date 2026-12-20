"""Outlet power in memory, and the window answer for servers and RUs.

Each outlet has its own cumulative series (agent/store.py). A power sample adds
the energy since the last sample, at the power of the last sample (step
integration), so agent/window.py answers a window with the same coverage,
sample and gap rules as the agent. Times come from galileo's clock. The PDU
clock is wrong, so its timestamp only tells a new reading from a repeat.
"""
import threading
import time

from agent.store import CounterSeries
from agent.window import COVERAGE_LIMIT, SHORT_INTERVALS, amounts, coverage, to_mono

NOT_METERED = "server power not metered yet"
IMPLAUSIBLE = "server power implausible"
NO_SAMPLES = "no PDU samples in the window"
BACKOFF_S = (5.0, 30.0)
ERRORS_BEFORE_BACKOFF = 3


class WindowError(ValueError):
    """The window cannot be answered (422)."""


class WindowTooOld(WindowError):
    """The window starts before the oldest sample (410)."""


def poll_interval(poll_s, errors):
    """5 s after 3 errors in a row, 30 s after 6, never faster than poll_s."""
    steps = errors // ERRORS_BEFORE_BACKOFF
    if steps == 0:
        return poll_s
    return max(poll_s, BACKOFF_S[min(steps, len(BACKOFF_S)) - 1])


class Outlet:
    def __init__(self, number, capacity):
        self.number = number
        self.series = CounterSeries(capacity)
        self.last = None            # (mono, watts) of the newest sample
        self.pdu_ts = None
        self.watts = None
        self.wall = None
        self.breaks = 0
        self.quality = {}

    def add(self, mono, wall, reading):
        """Add one reading. A repeat or an invalid reading adds no sample."""
        if not _usable(reading):
            self.gap()
            return
        if reading.get("timestamp") == self.pdu_ts and self.last is not None:
            return
        joules = self.last[1] * (mono - self.last[0]) if self.last else 0.0
        self.series.append(mono, wall, {"j": joules})
        self.pdu_ts, self.last = reading.get("timestamp"), (mono, float(reading["value"]))
        self.watts, self.wall = float(reading["value"]), wall

    def gap(self):
        """/window does not cover the time to the next sample. The counter holds the last power
        over it: a reader that accepts the gap must not get a smaller energy."""
        if self.last is not None:
            self.series.break_here()
            self.breaks += 1


class Collector:
    def __init__(self, cfg, client=None, clock=time.time, mono=time.monotonic):
        self.cfg, self.client = cfg, client
        self.clock, self.mono = clock, mono
        capacity = int(cfg.retention_s / cfg.poll_s) + 10
        self.outlets = {n: Outlet(n, capacity) for n in cfg.outlets}
        self.errors = 0
        self.errors_total = 0
        self.check = {n: CrossCheck() for n in cfg.outlets}
        self._stop = threading.Event()
        self._thread = None

    # -------------------------------------------------------------- sampling
    def ingest(self, readings, mono=None, wall=None):
        mono = self.mono() if mono is None else mono
        wall = self.clock() if wall is None else wall
        for n, outlet in self.outlets.items():
            outlet.add(mono, wall, readings.get(n))

    def ingest_quality(self, readings):
        for (n, quantity), reading in readings.items():
            if _usable(reading):
                self.outlets[n].quality[quantity] = float(reading["value"])
        for n, outlet in self.outlets.items():
            wh = outlet.quality.get("activeEnergy")
            if wh is not None and outlet.series.span():
                self.check[n].add(wh, outlet.series.copy().columns["j"][-1], outlet.breaks)

    def poll_once(self):
        try:
            self.ingest(self.client.read_power())
            self.errors = 0
        except Exception:
            self.errors += 1
            self.errors_total += 1
            for outlet in self.outlets.values():
                outlet.gap()
            raise

    def run(self, log):
        next_quality = self.mono()
        while not self._stop.is_set():
            started = self.mono()
            try:
                self.poll_once()
                if started >= next_quality:
                    self.ingest_quality(self.client.read_quality())
                    next_quality = started + self.cfg.quality_s
            except Exception as e:
                log("poll failed (%d in a row): %s" % (self.errors, e))
            wait = poll_interval(self.cfg.poll_s, self.errors) - (self.mono() - started)
            self._stop.wait(max(0.0, wait))

    def start(self, log):
        self._thread = threading.Thread(target=self.run, args=(log,), daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    # ---------------------------------------------------------------- window
    def window(self, start, end):
        if end <= start:
            raise WindowError("to must be after from")
        if end > self.clock() + self.cfg.poll_s:
            raise WindowError("to is in the future")
        spans = [o.series.span() for o in self.outlets.values() if o.series.span()]
        if not spans or start < min(s[0] for s in spans):
            raise WindowTooOld("the window starts before the oldest sample")
        deadline = self.mono() + 2 * self.cfg.poll_s + 0.5
        for outlet in self.outlets.values():
            outlet.series.wait_for(end, max(0.0, deadline - self.mono()))
        flags = set()
        if end - start < SHORT_INTERVALS * self.cfg.poll_s:
            flags.add("short_window")
        out = {"contract_version": 1, "source": "pdu", "from": start, "to": end,
               "duration_s": round(end - start, 6), "servers": [], "rus": []}
        for g in self.cfg.groups:
            row = self._group_row(g, start, end, flags)
            out["servers" if g.kind == "server" else "rus"].append(row)
        out["quality"] = sorted(flags)
        return out

    def _group_row(self, g, start, end, flags):
        row = {g.kind: g.name, "outlets": list(g.outlets), "source": "pdu", "mean_w": None,
               "energy_j": None, "coverage": None, "samples": None}
        if g.kind == "server" and g.state != "connected":
            return dict(row, reason=NOT_METERED)
        parts = [self._outlet_amount(self.outlets[n], start, end, flags) for n in g.outlets]
        if any(p is None for p in parts):
            return dict(row, reason=NO_SAMPLES)
        mean_w = sum(j / s for j, s, _, _ in parts)
        row.update(coverage=round(min(c for _, _, c, _ in parts), 4),
                   samples=min(n for _, _, _, n in parts))
        if row["coverage"] < COVERAGE_LIMIT:
            flags.add("low_coverage")
        if g.floor_w is not None and mean_w < g.floor_w:
            return dict(row, reason=IMPLAUSIBLE)
        return dict(row, mean_w=round(mean_w, 3),
                    energy_j=round(sum(j for j, _, _, _ in parts), 3), reason=None)

    def _outlet_amount(self, outlet, start, end, flags):
        """(joules, covered s, coverage, samples), or None without coverage."""
        if not outlet.series.span():
            return None
        entries = outlet.series.copy()
        a = to_mono(entries, start)
        result = amounts(entries, a, a + (end - start), self.cfg.poll_s)
        if result.clock_step:
            flags.add("clock_step")
        if not result.covered_s:
            return None
        return (result.totals["j"], result.covered_s, coverage(result, start, end),
                result.samples)

    # ---------------------------------------------------------------- status
    def newest_age_s(self):
        walls = [o.wall for o in self.outlets.values() if o.wall is not None]
        return round(self.clock() - max(walls), 3) if walls else None


class CrossCheck:
    """Integrated energy against the PDU's own Wh counter, over gap-free spans."""

    def __init__(self):
        self.prev = None
        self.meter_j = 0.0
        self.integrated_j = 0.0

    def add(self, wh, joules, breaks):
        if self.prev and self.prev[2] == breaks and wh >= self.prev[0]:
            self.meter_j += (wh - self.prev[0]) * 3600.0
            self.integrated_j += joules - self.prev[1]
        self.prev = (wh, joules, breaks)

    def ratio(self):
        return self.integrated_j / self.meter_j if self.meter_j > 0 else None


def _usable(reading):
    return bool(reading) and reading.get("valid", True) and reading.get("available", True) \
        and isinstance(reading.get("value"), (int, float))
