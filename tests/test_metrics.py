import http.client
import threading
import time
import unittest

from agent.api.metrics import exposition
from agent.api.server import make_server
from agent.service import Agent
from tests.fake_node import FakeNode

TOKEN = "unit-test-value"


def parse(text):
    """{(name, labels text): value} of the sample lines."""
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            key, value = line.rsplit(" ", 1)
            out[key] = float(value)
    return out


class AgentCase(unittest.TestCase):
    settings = {}

    def setUp(self):
        self.node = FakeNode(CLOCK_SOURCE="PTP", **self.settings)
        self.agent = Agent(self.node.config)

    def tearDown(self):
        self.agent.stop_sampling()
        for s in self.agent.samplers:
            if s.is_alive():
                s.join(timeout=2)
        self.node.close()


class ExpositionTest(AgentCase):
    def test_exact_exposition_of_a_fake_node(self):
        a = self.agent
        a.version = "abc1234"
        a.energy_series.append(10.0, 1765872000.0, {k: 0.0 for k in a.collectors["rapl"].domains})
        a.energy_series.append(11.0, 1765872001.25, {
            "intel-rapl:0": 60.5, "intel-rapl:0:0": 5.25,
            "intel-rapl:1": 100.0, "intel-rapl:1:0": 7.0})
        a.role_series.append(11.0, 1765872001.25, {("cpu", "gnb", 1): 0.75,
                                                    ("present", "gnb"): 1.0})
        a._sampling_error("rapl: test")
        self.assertEqual(exposition(a), """\
# HELP ocloud_telemetry_rapl_energy_joules_total Cumulative RAPL energy since the agent started.
# TYPE ocloud_telemetry_rapl_energy_joules_total counter
ocloud_telemetry_rapl_energy_joules_total{node="fake",socket="0",domain="package"} 60.5
ocloud_telemetry_rapl_energy_joules_total{node="fake",socket="0",domain="dram"} 5.25
ocloud_telemetry_rapl_energy_joules_total{node="fake",socket="1",domain="package"} 100.0
ocloud_telemetry_rapl_energy_joules_total{node="fake",socket="1",domain="dram"} 7.0
# HELP ocloud_telemetry_role_cpu_seconds_total CPU time of each gNB role on each socket.
# TYPE ocloud_telemetry_role_cpu_seconds_total counter
ocloud_telemetry_role_cpu_seconds_total{node="fake",socket="1",role="gnb"} 0.75
# HELP ocloud_telemetry_rapl_last_sample_timestamp_seconds Unix time of the newest RAPL sample.
# TYPE ocloud_telemetry_rapl_last_sample_timestamp_seconds gauge
ocloud_telemetry_rapl_last_sample_timestamp_seconds{node="fake"} 1765872001.25
# HELP ocloud_telemetry_sampler_errors_total Failed sampling passes.
# TYPE ocloud_telemetry_sampler_errors_total counter
ocloud_telemetry_sampler_errors_total{node="fake"} 1
# HELP ocloud_telemetry_info Agent version and clock source.
# TYPE ocloud_telemetry_info gauge
ocloud_telemetry_info{node="fake",version="abc1234",clock_source="PTP"} 1
""")

    def test_no_power_gauge_is_exported(self):
        self.assertNotIn("watts", exposition(self.agent))

    def test_a_scrape_reads_no_counter_and_adds_no_sample(self):
        rapl = self.agent.collectors["rapl"]
        reads = []
        original = rapl.snapshot
        rapl.snapshot = lambda: reads.append(1) or original()
        self.agent.energy_series.append(1.0, 1.0, {k: 0.0 for k in rapl.domains})
        before = (self.agent.energy_series.copy().mono, self.agent.role_series.copy().mono)
        for _ in range(50):
            exposition(self.agent)
        self.assertEqual(reads, [])
        self.assertEqual((self.agent.energy_series.copy().mono,
                          self.agent.role_series.copy().mono), before)

    def test_counters_only_grow_across_samples_and_a_rapl_wrap(self):
        # the fake counters start 50 J below the wrap point, so 60 J needs a wrap
        self.agent.start_sampling()
        key = 'ocloud_telemetry_rapl_energy_joules_total{node="fake",socket="1",domain="package"}'
        seen, deadline = [], time.time() + 10
        while time.time() < deadline:
            seen.append(parse(exposition(self.agent)))
            if seen[-1].get(key, 0) > 60:
                break
            time.sleep(0.05)
        self.assertGreater(seen[-1][key], 60)
        for before, after in zip(seen, seen[1:]):
            for name, value in before.items():
                if "_total{" in name:
                    self.assertGreaterEqual(after[name], value, name)


class MetricsRouteTest(AgentCase):
    settings = {"AUTH_REQUIRED": "true"}

    def test_metrics_need_the_token(self):
        server = make_server(self.agent, "127.0.0.1", 0, TOKEN)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            def get(headers):
                c = http.client.HTTPConnection(*server.server_address, timeout=10)
                c.request("GET", "/metrics", headers=headers)
                r = c.getresponse()
                body = r.read().decode()
                c.close()
                return r.status, r.getheader("Content-Type"), body
            status, _, body = get({})
            self.assertEqual(status, 401)
            self.assertNotIn("ocloud_telemetry_", body)
            status, kind, body = get({"Authorization": "Bearer " + TOKEN})
            self.assertEqual((status, kind), (200, "text/plain; version=0.0.4; charset=utf-8"))
            self.assertIn('ocloud_telemetry_info{node="fake"', body)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
