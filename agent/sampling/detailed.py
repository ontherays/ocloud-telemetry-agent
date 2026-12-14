"""perf and uncore, only during a run that asks for them.

A separate thread: these windows take seconds, one after the other.
"""
import threading
import time

from ..util import utc_now


class DetailedWorker(threading.Thread):
    daemon = True

    def __init__(self, perf, uncore, uncore_groups, perf_window, refusal,
                 activity, on_sample, on_error):
        super().__init__(name="detailed")
        self.perf, self.uncore = perf, uncore
        self.uncore_groups = uncore_groups
        self.perf_window = perf_window
        self.refusal = refusal           # () -> why the PMU is not free, or None
        self.activity = activity
        self.on_sample, self.on_error = on_sample, on_error
        self.refused = None
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()

    def _keep_going(self):
        if self._halt.is_set():
            return False
        self.refused = self.refused or self.refusal()
        return self.refused is None

    def _steps(self):
        if self.perf:
            yield "perf", lambda: dict(self.perf.measure(self.perf_window),
                                       window_s=self.perf_window)
        if self.uncore:
            yield "uncore", lambda: self.uncore.measure(
                groups=self.uncore_groups, keep_going=self._keep_going)

    def run(self):
        self.activity.begin(time.monotonic())
        try:
            while self._keep_going():
                for name, measure in self._steps():
                    if not self._keep_going():
                        return
                    before = time.monotonic()
                    try:
                        result = measure()
                    except Exception as e:
                        self.on_error("%s.measure: %r" % (name, e))
                        result = {"error": repr(e)}
                    if "error" in result:
                        self.on_error("%s: %s" % (name, result["error"]))
                        self._halt.wait(1.0)     # never spin on a broken perf
                    self.on_sample(before, time.monotonic(),
                                   {"t_utc": utc_now(), "data": {name: result}})
        finally:
            self.activity.end(time.monotonic())
