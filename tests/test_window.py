import unittest

from agent.store import ActivityLog, CounterSeries
from agent.window import amounts, coverage, to_mono

OFFSET = 1000.0      # wall minus monotonic


def series(times, watts=10.0, capacity=100):
    s = CounterSeries(capacity)
    last = None
    for t in times:
        s.append(t, t + OFFSET, {"p": 0.0 if last is None else watts * (t - last)})
        last = t
    return s


class StoreTest(unittest.TestCase):
    def test_ring_keeps_the_newest_entries_in_order(self):
        s = series(range(10), capacity=4)
        self.assertEqual(list(s.copy().mono), [6.0, 7.0, 8.0, 9.0])
        self.assertEqual(s.span(), (1006.0, 1009.0))
        self.assertEqual(list(s.copy().columns["p"]), [60.0, 70.0, 80.0, 90.0])

    def test_new_column_starts_at_zero(self):
        s = series(range(3))
        s.append(3.0, 1003.0, {"p": 10.0, "q": 4.0})
        self.assertEqual(list(s.copy().columns["q"]), [0.0, 0.0, 0.0, 4.0])

    def test_missing_increment_keeps_the_total(self):
        s = series(range(3))
        s.append(3.0, 1003.0, {})
        self.assertEqual(list(s.copy().columns["p"]), [0.0, 10.0, 20.0, 20.0])

    def test_empty_store_has_no_span(self):
        self.assertIsNone(CounterSeries(5).span())
        self.assertFalse(CounterSeries(5).wait_for(1.0, timeout=0.01))

    def test_activity_overlap(self):
        a = ActivityLog()
        a.begin(5.0)
        self.assertTrue(a.overlaps(6.0, 7.0))
        a.end(8.0)
        self.assertFalse(a.overlaps(8.0, 9.0))
        self.assertFalse(a.overlaps(1.0, 5.0))


class WindowTest(unittest.TestCase):
    def test_edges_between_samples(self):
        r = amounts(series(range(11)).copy(), 2.25, 7.75, 1.0)
        self.assertAlmostEqual(r.totals["p"], 55.0)
        self.assertAlmostEqual(r.covered_s, 5.5)
        self.assertEqual(r.samples, 5)
        self.assertEqual(coverage(r, 2.25, 7.75), 1.0)

    def test_window_inside_one_interval(self):
        r = amounts(series(range(5)).copy(), 2.2, 2.7, 1.0)
        self.assertAlmostEqual(r.totals["p"], 5.0)

    def test_two_halves_equal_the_whole(self):
        e = series([0, 1.1, 1.9, 3.2, 4.0, 5.05]).copy()
        a, b, c = (amounts(e, x, y, 1.0).totals["p"]
                   for x, y in ((0.3, 2.4), (2.4, 4.9), (0.3, 4.9)))
        self.assertAlmostEqual(a + b, c)

    def test_long_gap_is_not_covered(self):
        e = series([0, 1, 2, 8, 9, 10]).copy()
        r = amounts(e, 0.0, 10.0, 1.0)
        self.assertAlmostEqual(r.covered_s, 4.0)
        self.assertAlmostEqual(r.totals["p"], 40.0)
        self.assertAlmostEqual(coverage(r, 0.0, 10.0), 0.4)

    def test_short_gap_is_covered_by_the_counter(self):
        r = amounts(series([0, 1, 4, 5]).copy(), 0.0, 5.0, 1.0)
        self.assertEqual((r.covered_s, r.totals["p"]), (5.0, 50.0))

    def test_segment_break_is_not_covered(self):
        s = series([0, 1, 2])
        s.break_here()
        s.append(3.0, 1003.0, {"p": 10.0})
        s.append(4.0, 1004.0, {"p": 10.0})
        self.assertAlmostEqual(amounts(s.copy(), 0.0, 4.0, 1.0).covered_s, 3.0)

    def test_end_after_the_last_sample_lowers_the_coverage(self):
        r = amounts(series(range(5)).copy(), 2.0, 6.0, 1.0)
        self.assertAlmostEqual(coverage(r, 2.0, 6.0), 0.5)

    def test_clock_step_is_reported(self):
        s = series(range(3))
        s.append(3.0, 1003.5, {"p": 10.0})
        e = s.copy()
        self.assertTrue(amounts(e, 0.5, 3.0, 1.0).clock_step)
        self.assertFalse(amounts(e, 0.0, 1.5, 1.0).clock_step)

    def test_wall_time_uses_the_nearest_clock_pair(self):
        s = series(range(3))
        s.append(3.0, 1003.5, {"p": 10.0})
        self.assertAlmostEqual(to_mono(s.copy(), 1001.2), 1.2)
        self.assertAlmostEqual(to_mono(s.copy(), 1003.4), 2.9)
