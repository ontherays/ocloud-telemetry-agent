import http.client
import json
import os
import tempfile
import threading
import time
import unittest

from agent.api.auth import TokenError, load_token
from agent.api.server import make_server
from agent.config import Config
from agent.service import Agent
from tests.fake_node import WATTS, FakeNode

TOKEN = "unit-test-value"


class ApiCase(unittest.TestCase):
    settings = {}
    token = None

    @classmethod
    def setUpClass(cls):
        cls.node = FakeNode(**cls.settings)
        cls.agent = Agent(cls.node.config)
        cls.agent.start_sampling()
        cls.server = make_server(cls.agent, "127.0.0.1", 0, cls.token)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.agent.energy_series.wait_for(time.time(), 5)
        cls.agent.role_series.wait_for(time.time(), 5)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.agent.stop_sampling()
        for s in cls.agent.samplers:
            s.join(timeout=2)
        cls.node.close()

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection(*self.server.server_address, timeout=10)
        data = body if isinstance(body, (str, bytes)) or body is None else json.dumps(body)
        c.request(method, path, data, headers or {})
        r = c.getresponse()
        content = json.loads(r.read())
        c.close()
        return r.status, content


class RoutesTest(ApiCase):
    def test_healthz(self):
        status, b = self.call("GET", "/healthz")
        self.assertEqual((status, b["ok"], b["node"]), (200, True, "fake"))
        self.assertLess(abs(b["ts"] - time.time()), 1.0)
        self.assertIn("version", b)
        self.assertGreater(b["uptime_s"], 0)

    def test_catalog(self):
        status, b = self.call("GET", "/catalog")
        self.assertEqual((status, b["contract_version"]), (200, 1))
        by_id = {m["id"]: m for m in b["measurements"]}
        self.assertTrue(by_id["energy.package"]["available"])
        self.assertFalse(by_id["hw.membw"]["available"])

    def test_window_gives_the_energy_of_exact_times(self):
        start = time.time()
        time.sleep(2.5)
        end = time.time()
        status, b = self.call("GET", "/window?from=%.6f&to=%.6f&measurements="
                              "energy.package,energy.dram,cpu.role_socket" % (start, end))
        self.assertEqual(status, 200, b)
        self.assertGreaterEqual(b["coverage"], 0.95)
        mean = {(r["id"], r["socket"]): r for r in b["energy"]}
        want = {("energy.package", 0): 60.0, ("energy.dram", 0): 5.0,
                ("energy.package", 1): 100.0, ("energy.dram", 1): 7.0}
        self.assertEqual(set(mean), set(want))
        for key, watts in want.items():
            self.assertAlmostEqual(mean[key]["mean_w"], watts, delta=0.05 * watts)
            self.assertAlmostEqual(mean[key]["energy_j"], watts * (end - start),
                                   delta=0.05 * watts * (end - start))
        self.assertIn("role_missing", b["quality"])
        self.assertNotIn("low_coverage", b["quality"])

    def test_window_errors(self):
        now = time.time()
        for query, status in (
                ("from=%f&to=%f&measurements=energy.package" % (now - 9e5, now), 410),
                ("from=%f&to=%f&measurements=energy.package" % (now, now - 1), 422),
                ("from=%f&to=%f&measurements=energy.package" % (now, now + 60), 422),
                ("from=%f&to=%f&measurements=cpu.core_busy" % (now - 1, now), 422),
                ("from=%f&to=%f&measurements=none.such" % (now - 1, now), 422),
                ("from=%f&to=%f" % (now - 1, now), 422),
                ("from=nan&to=%f&measurements=energy.package" % now, 422),
                ("to=%f&measurements=energy.package" % now, 422)):
            got, b = self.call("GET", "/window?" + query)
            self.assertEqual(got, status, query)
            self.assertIn("error", b)

    def test_request_of_ethos_without_measurements(self):
        meta = {"condition": "A_no_gnb", "stack": "OAI", "pmu_mode": "off",
                "enable_perf": False, "run_id": "r1"}
        status, b = self.call("POST", "/experiment/start",
                              {"label": "A_no_gnb-r1", "meta": meta})
        self.assertEqual(status, 201, b)
        self.assertEqual(set(b), {"run_id", "dir", "measurements"})
        with open(os.path.join(b["dir"], "manifest.json")) as f:
            manifest = json.load(f)
        self.assertEqual(manifest["meta"], meta)
        self.assertFalse(any("gnb_config" in k for k in manifest))
        self.assertEqual(self.call("POST", "/experiment/start", {"label": "x"})[0], 409)
        s = self.call("GET", "/experiment/status")[1]
        self.assertTrue(s["active"])
        self.assertIn("rapl", s["collectors"])
        self.assertFalse({"perf", "uncore"} & set(s["collectors"]))
        time.sleep(2.0)
        t = time.monotonic()
        status, b = self.call("POST", "/experiment/stop")
        self.assertLess(time.monotonic() - t, 1.0)
        self.assertEqual(status, 200)
        self.assertTrue(b["completeness"]["ok"], b["completeness"])
        self.assertGreaterEqual(b["n_samples"], 7)
        self.assertEqual(self.call("POST", "/experiment/stop")[0], 409)
        folder = os.path.join(self.node.runs, b["run_id"])
        with open(os.path.join(folder, "manifest.json")) as f:
            m = json.load(f)
        self.assertEqual(m["meta"], meta)
        self.assertIn("rapl", m["collectors_active"])
        self.assertNotIn("perf", m["collectors_active"])
        self.assertIn("energy.package", m["measurements"])
        with open(os.path.join(folder, "power.csv")) as f:
            power = [line.split(",")[1] for line in f][1:]
        with open(os.path.join(folder, "cores.csv")) as f:
            cores = {line.split(",")[1] for line in f.readlines()[1:]}
        self.assertEqual(len(power), b["n_samples"] * len(WATTS))
        self.assertTrue(cores <= set(power))       # the tables join on the tick

    def test_start_refuses_bad_requests(self):
        for body, status in (("{", 400), ([1], 400), ({"meta": 3}, 400),
                             ({"measurements": "energy.package"}, 400),
                             ({"measurements": ["none.such"]}, 422),
                             ({"measurements": ["hw.membw"]}, 422)):
            self.assertEqual(self.call("POST", "/experiment/start", body)[0], status, body)
        self.assertFalse(self.call("GET", "/experiment/status")[1]["active"])

    def test_unknown_route_and_method(self):
        self.assertEqual(self.call("GET", "/snapshot")[0], 404)
        self.assertEqual(self.call("GET", "/experiment/start")[0], 405)

    def test_health_shows_the_run_retention(self):
        status, b = self.call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertIn("issues", b)
        self.assertEqual((b["run_retention"]["max_mb"],
                          b["run_retention"]["compress_after_days"]), (2048.0, 30.0))
        health, self.agent.health = self.agent.health, None
        self.addCleanup(setattr, self.agent, "health", health)
        status, b = self.call("GET", "/health")
        self.assertEqual(status, 404)
        self.assertIn("run_retention", b)

    def test_large_body_is_refused(self):
        self.assertEqual(self.call("POST", "/experiment/start", "x" * 70000)[0], 413)


class DetailedRunTest(ApiCase):
    class FakePerf:
        name = "perf"

        def probe(self):
            return None

        def static(self):
            return {}

        def measure(self, window):
            time.sleep(0.3)
            return {"ipc": 1.0, "raw": {}}

    def setUp(self):
        self.agent.collectors["perf"] = self.FakePerf()
        self.agent.reasons.pop("perf", None)

    def test_detailed_run(self):
        ids = ["energy.package", "hw.ipc_mpki"]
        self.agent.stack_rule.comms = lambda: set()
        start = time.time()
        status, b = self.call("POST", "/experiment/start",
                              {"label": "x", "meta": {"stack": "OCUDU"}, "measurements": ids})
        self.assertEqual(status, 201, b)
        time.sleep(1.0)
        self.assertIn("perf", self.call("GET", "/experiment/status")[1]["collectors"])
        s = self.call("POST", "/experiment/stop")[1]
        self.assertIsNone(s["detailed_stopped"])
        folder = os.path.join(self.node.runs, s["run_id"])
        with open(os.path.join(folder, "perf.csv")) as f:
            self.assertGreaterEqual(len(f.readlines()), 3)
        with open(os.path.join(folder, "manifest.json")) as f:
            self.assertIn("perf", json.load(f)["collectors_active"])
        w = self.call("GET", "/window?from=%f&to=%f&measurements=energy.package"
                      % (start, time.time()))[1]
        self.assertIn("detailed_active", w["quality"])

    def test_oai_is_refused_and_makes_no_folder(self):
        before = os.listdir(self.node.runs) if os.path.isdir(self.node.runs) else []
        self.agent.stack_rule.comms = lambda: {"nr-softmodem"}
        status, b = self.call("POST", "/experiment/start",
                              {"label": "x", "measurements": ["hw.ipc_mpki"]})
        self.assertEqual(status, 409)
        self.assertIn("nr-softmodem", b["error"])
        after = os.listdir(self.node.runs) if os.path.isdir(self.node.runs) else []
        self.assertEqual(before, after)


class TokenTest(ApiCase):
    token = TOKEN

    def test_routes_need_the_token(self):
        good = {"Authorization": "Bearer " + TOKEN}
        self.assertEqual(self.call("GET", "/healthz")[0], 200)
        self.assertEqual(self.call("GET", "/catalog", headers=good)[0], 200)
        for headers in ({}, {"Authorization": "Bearer wrong"},
                        {"Authorization": TOKEN}, {"Authorization": "Basic " + TOKEN}):
            for method, path in (("GET", "/catalog"), ("POST", "/experiment/start"),
                                 ("GET", "/no-such-route")):
                status, b = self.call(method, path, headers=headers)
                self.assertEqual(status, 401)
                self.assertNotIn(TOKEN, json.dumps(b))

    def test_token_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "token")
            with open(path, "w") as f:
                f.write(TOKEN + "\n")
            self.assertEqual(load_token(Config({"AUTH_TOKEN_FILE": path})), TOKEN)
            open(path, "w").close()
            for env in ({}, {"AUTH_TOKEN_FILE": path}, {"AUTH_TOKEN_FILE": "/no/file"}):
                with self.assertRaises(TokenError):
                    load_token(Config(env))
        self.assertIsNone(load_token(Config({"AUTH_REQUIRED": "false"})))
