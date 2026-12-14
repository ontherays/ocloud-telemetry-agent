import unittest

from agent.roles import RoleResolver, parse_roles
from agent.sampling.grid import Grid
from agent.sampling.light import LightSampler
from agent.collectors.threads import ThreadCollector
from agent.store import CounterSeries
from tests.test_correctness import _fake_proc

DU = {5001: ("odu", "odu /etc/config/du-config.yml", "d" * 64)}


class RoleTrackingTest(unittest.TestCase):
    def resolver(self):
        return RoleResolver(parse_roles("du:comm=odu"), refresh_s=0)

    def test_gnb_that_starts_after_the_agent_is_found(self):
        restore = _fake_proc({})
        threads = ThreadCollector(resolver=self.resolver())
        self.assertTrue(threads.available())
        light = LightSampler(threads, CounterSeries(10), Grid(1.0), lambda *a: None)
        light.on_tick(0)
        light.on_tick(1)
        restore()
        restore = _fake_proc(DU)
        self.addCleanup(restore)
        light.on_tick(2)
        self.assertGreater(light.series.copy().columns[("present", "du")][-1], 0.0)
        self.assertEqual([r for _, r in threads.resolver.changes], ["du"])

    def test_restart_belongs_to_one_run(self):
        r = self.resolver()
        for start in (111, 222):
            restore = _fake_proc(DU, starttimes={5001: start})
            r.refresh(force=True)
            restore()
        self.assertIn("du", r.churn)
        restore = _fake_proc(DU, starttimes={5001: 222})
        self.addCleanup(restore)
        r.begin_run()
        r.refresh(force=True)
        self.assertEqual(r.churn, {})
