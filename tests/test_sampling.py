import time
import unittest

from agent.collectors.rapl import RaplCollector
from agent.sampling.detailed import DetailedWorker
from agent.sampling.energy import EnergySampler
from agent.sampling.grid import Grid
from agent.sampling.light import LightSampler
from agent.store import ActivityLog, CounterSeries
from tests.fake_node import FakeNode


class GridTest(unittest.TestCase):
    def test_ticks_are_at_the_half_second_and_do_not_drift(self):
        g = Grid(1.0, mono=lambda: 100.0, wall=lambda: 5000.2)
        self.assertAlmostEqual(g.next_after(100.0), 100.3)
        self.assertAlmostEqual(g.wall_at(g.next_after(100.0)), 5000.5)
        self.assertAlmostEqual(g.next_after(100.3), 101.3)
        self.assertAlmostEqual(g.next_after(104.9), 105.3)


def fake_rapl(limit=1000):
    c = RaplCollector.__new__(RaplCollector)
    c.domains = {"d": {"name": "package-0", "path": "", "max": limit, "socket": 0}}
    c.errors = []
    return c


class EnergyTest(unittest.TestCase):
    def sampler(self, rapl):
        self.samples = []
        s = EnergySampler(rapl, CounterSeries(50), Grid(1.0),
                          lambda *a: self.samples.append(a))
        return s

    def test_wrap_is_corrected_in_the_store(self):
        s = self.sampler(fake_rapl(limit=1_000_000))
        for tick, raw in enumerate([900_000, 950_000, 50_000]):
            s.take(tick, float(tick), {"d": raw})
        self.assertAlmostEqual(s.series.copy().columns["d"][-1], 0.15)
        self.assertTrue(self.samples[-1][2]["data"]["rapl"]["domains"][0]["wrapped"])

    def test_wrap_without_a_range_breaks_the_segment(self):
        s = self.sampler(fake_rapl(limit=None))
        for tick, raw in enumerate([900, 950, 50, 60]):
            s.take(tick, float(tick), {"d": raw})
        self.assertEqual(list(s.series.copy().segment), [0, 0, 1, 1])

    def test_failed_read_is_covered_by_the_next_tick(self):
        rapl = fake_rapl()
        s = self.sampler(rapl)
        reads = [{"d": 10}, {}, {"d": 30}]
        rapl.snapshot = lambda: reads.pop(0)
        for tick in range(3):
            s.on_tick(tick)
        self.assertEqual(len(s.series.copy().mono), 2)
        self.assertAlmostEqual(s.series.copy().columns["d"][-1], 20e-6)

    def test_slow_detailed_worker_makes_no_gap(self):
        node = FakeNode()
        self.addCleanup(node.close)

        class SlowPerf:
            name = "perf"

            def measure(self, window):
                time.sleep(0.8)
                return {"raw": {}}
        samples, errors = [], []
        s = EnergySampler(RaplCollector(node.powercap), CounterSeries(100), Grid(0.1),
                          lambda *a: samples.append(a))
        w = DetailedWorker(SlowPerf(), None, (), 1.0, lambda: None, ActivityLog(),
                           lambda *a: None, errors.append)
        s.start()
        w.start()
        time.sleep(1.5)
        for t in (s, w):
            t.stop()
            t.join(timeout=3)
        self.assertGreaterEqual(len(samples), 12)
        for a, b in zip(samples, samples[1:]):
            self.assertEqual(a[1], b[0])       # each interval starts at the last end


class FakeCollector:
    def __init__(self, name):
        self.name, self.n = name, 0

    def snapshot(self):
        self.n += 1
        return {"n": self.n}

    def delta(self, s0, s1, dt):
        return {"gain": s1["n"] - s0["n"]}


class LightTest(unittest.TestCase):
    def test_new_collector_gives_no_value_at_its_first_tick(self):
        samples = []
        s = LightSampler(None, CounterSeries(10), Grid(1.0),
                         lambda *a: samples.append(a[2]["data"]))
        s.on_tick(0)
        s.run_collectors = (FakeCollector("a"),)
        s.on_tick(1)
        s.on_tick(2)
        self.assertEqual(samples, [{}, {"a": {"gain": 1}}])

    def test_broken_collector_does_not_stop_the_others(self):
        samples, errors = [], []
        bad = FakeCollector("bad")
        bad.snapshot = lambda: 1 / 0
        s = LightSampler(None, CounterSeries(10), Grid(1.0),
                         lambda *a: samples.append(a[2]["data"]))
        s.on_error = errors.append
        s.run_collectors = (bad, FakeCollector("good"))
        s.on_tick(0)
        s.on_tick(1)
        self.assertEqual(samples, [{"good": {"gain": 1}}])
        self.assertEqual(len(errors), 2)


class DetailedTest(unittest.TestCase):
    def test_worker_stops_when_the_pmu_is_taken(self):
        answers = [None, None, "taken"]
        calls = []

        class Perf:
            name = "perf"

            def measure(self, window):
                calls.append(window)
                return {"raw": {}}
        w = DetailedWorker(Perf(), None, (), 1.0, lambda: answers.pop(0),
                           ActivityLog(), lambda *a: None, self.fail)
        w.run()
        self.assertEqual((w.refused, len(calls)), ("taken", 1))

    def test_uncore_measures_only_the_requested_groups(self):
        import agent.collectors.uncore as U
        seen = []
        real = U._run, U._run_per_node
        U._run = lambda events, w, cpus=None: seen.append(events[0]) or {}
        U._run_per_node = lambda events, w: seen.append("per-node") or {}
        self.addCleanup(lambda: (setattr(U, "_run", real[0]),
                                 setattr(U, "_run_per_node", real[1])))
        u = U.UncoreCollector(target_cpus=[3])
        u.measure(groups=["hw.membw"])
        self.assertEqual(seen, ["per-node"])
        u.measure(keep_going=lambda: False)
        self.assertEqual(seen, ["per-node"])
