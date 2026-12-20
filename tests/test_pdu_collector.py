"""PDU collector against a fake PDU. No test contacts a real device."""
import contextlib
import hashlib
import http.client
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from pdu_collector.api import PREFIX, App, exposition, make_servers, serve_all
from pdu_collector.client import (HttpsTransport, NotAllowed, PduClient, PduError, PinMismatch,
                                  check_call)
from pdu_collector.collector import (IMPLAUSIBLE, NOT_METERED, Collector, WindowTooOld,
                                     poll_interval)
from pdu_collector.config import Config, ConfigError

PASSWORD = "pw-never-shown-7Q"
CERT = b"fake DER certificate of the PDU"
PIN = hashlib.sha256(CERT).hexdigest()
TOKEN = "token-for-the-test"
CONFIG = """[pdu]
host = 192.0.2.10
allowed_outlets = 1,2,3,6,12
poll_s = %(poll)s
pin_sha256 = %(pin)s
credentials_file = %(dir)s/creds.ini
[api]
listen = 127.0.0.1
port = 0
token_file = %(dir)s/token
[server.kepler]
outlets = 6
state = connected
floor_w = 50
[server.joule]
outlets = 3,12
state = not_connected
[ru.RU-A]
outlet = 1
[ru.RU-B]
outlet = %(ru_b)s
"""


FOLDERS = []


def tearDownModule():
    for d in FOLDERS:
        shutil.rmtree(d, ignore_errors=True)


class Files:
    def __init__(self, poll="1", ru_b="2", mode=0o600, pin=PIN):
        d = tempfile.mkdtemp()
        FOLDERS.append(d)
        self.path = os.path.join(d, "outlets.ini")
        with open(self.path, "w") as f:
            f.write(CONFIG % {"poll": poll, "dir": d, "ru_b": ru_b, "pin": pin})
        for name, text in (("creds.ini", "[pdu]\nuser = viewer\npassword = %s\n" % PASSWORD),
                           ("token", TOKEN)):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
            os.chmod(os.path.join(d, name), mode)

    def config(self):
        return Config(self.path)


class FakePdu:
    """Answers the Raritan JSON-RPC calls and records every request."""

    def __init__(self, n_outlets=12, label_of=str):
        self.requests = []
        self.watts = {n: 0.0 for n in range(1, n_outlets + 1)}
        self.ts = 1000
        self.n, self.label_of = n_outlets, label_of
        self.fail = False

    def __call__(self, path, body, headers):
        msg = json.loads(body)
        self.requests.append((path, msg["method"], headers))
        if self.fail:
            raise PduError("no answer from the PDU: timeout")
        if path == "/session":
            return 200, self._ok(msg, {"_ret_": 0, "token": "session-1"})
        if path == "/bulk":
            parts = [{"statcode": 200, "json": self._reading(r["rid"], r["json"])}
                     for r in msg["params"]["requests"]]
            return 200, self._ok(msg, {"responses": parts})
        if msg["method"] == "getOutlets":
            return 200, self._ok(msg, {"_ret_": [{"rid": "/o/%d" % n} for n in range(1, self.n + 1)]})
        n = int(path.split("/")[2])
        if msg["method"] == "getMetaData":
            return 200, self._ok(msg, {"_ret_": {"label": self.label_of(n)}})
        if msg["method"] == "getSensors":
            sensors = {q: {"rid": "/o/%d/%s" % (n, q)} for q in
                       ("activePower", "voltage", "current", "powerFactor", "activeEnergy")}
            return 200, self._ok(msg, {"_ret_": sensors})
        return 400, b"{}"

    def _reading(self, rid, inner):
        n, quantity = int(rid.split("/")[2]), rid.split("/")[3]
        value = {"activePower": self.watts[n], "activeEnergy": 1000.0}.get(quantity, 1.0)
        return {"jsonrpc": "2.0", "id": inner["id"], "result": {"_ret_": {
            "timestamp": self.ts, "available": True, "valid": True, "value": value}}}

    @staticmethod
    def _ok(msg, result):
        return json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}).encode()


def readings(**watts):
    """{outlet: reading} with one PDU timestamp."""
    ts = readings.ts = getattr(readings, "ts", 0) + 1
    return {int(k[1:]): {"timestamp": ts, "valid": True, "available": True, "value": float(v)}
            for k, v in watts.items()}


def fed_collector(seconds=60, kepler_w=238.0, ru_w=30.0, poll=1.0, files=None):
    """A collector with a known power series, ending 5 s ago."""
    files = files or Files(poll=str(poll))
    c = Collector(files.config())
    end_wall, end_mono = time.time() - 5, time.monotonic() - 5
    steps = int(seconds / poll)
    for i in range(steps + 1):
        t = (steps - i) * poll
        c.ingest(readings(o6=kepler_w, o1=ru_w, o2=ru_w, o3=0.0, o12=3.0),
                 mono=end_mono - t, wall=end_wall - t)
    return c, end_wall, files


class ReadOnlyClientTest(unittest.TestCase):
    def client(self, pdu=None):
        self.pdu = pdu or FakePdu()
        return PduClient(self.pdu, "viewer", PASSWORD)

    def test_a_switch_or_write_call_raises_before_anything_is_sent(self):
        c = self.client()
        for method in ("setPowerState", "cyclePowerState", "setSettings", "resetValue",
                       "setMetaData", "deleteSession"):
            with self.assertRaises(NotAllowed):
                c._call("/model/pdu/0/outlet/5", method, {})
        self.assertEqual(self.pdu.requests, [])

    def test_bulk_accepts_only_get_reading_inside(self):
        with self.assertRaises(NotAllowed):
            check_call("/bulk", "performBulk", ["getReading", "setPowerState"])
        with self.assertRaises(NotAllowed):
            check_call("/bulk", "getReading")
        with self.assertRaises(NotAllowed):
            check_call("/session", "getReading")
        check_call("/bulk", "performBulk", ["getReading"])

    def test_start_uses_read_calls_and_one_session(self):
        c = self.client()
        c.resolve([1, 2, 3, 6, 12])
        c.read_power()
        c.read_quality()
        methods = {m for _, m, _ in self.pdu.requests}
        self.assertEqual(methods, {"newSession", "getOutlets", "getMetaData", "getSensors",
                                   "performBulk"})
        self.assertEqual(sum(m == "newSession" for _, m, _ in self.pdu.requests), 1)
        self.assertEqual(sorted(c.power_rids), [1, 2, 3, 6, 12])

    def test_one_bulk_request_reads_every_outlet(self):
        c = self.client()
        c.resolve([1, 2, 6])
        self.pdu.watts[6] = 238.0
        before = len(self.pdu.requests)
        power = c.read_power()
        self.assertEqual(len(self.pdu.requests) - before, 1)
        self.assertEqual(power[6]["value"], 238.0)

    def test_an_outlet_with_another_label_stops_the_start(self):
        c = self.client(FakePdu(label_of=lambda n: "A%d" % n))
        with self.assertRaises(PduError):
            c.resolve([6])


class ConfigTest(unittest.TestCase):
    def test_lab_map(self):
        cfg = Files().config()
        self.assertEqual(cfg.outlets, [1, 2, 3, 6, 12])
        self.assertEqual([(g.kind, g.name, g.state) for g in cfg.groups],
                         [("server", "kepler", "connected"), ("server", "joule", "not_connected"),
                          ("ru", "RU-A", "connected"), ("ru", "RU-B", "connected")])

    def test_an_outlet_outside_the_allowlist_stops_the_start(self):
        with self.assertRaises(ConfigError):
            Files(ru_b="7").config()

    def test_poll_below_one_second_is_refused_and_default_is_five(self):
        with self.assertRaises(ConfigError):
            Files(poll="0.5").config()
        files = Files()
        with open(files.path) as f:
            text = f.read().replace("poll_s = 1\n", "")
        with open(files.path, "w") as f:
            f.write(text)
        self.assertEqual(files.config().poll_s, 5.0)

    def test_credentials_need_mode_600(self):
        with self.assertRaises(ConfigError):
            Files(mode=0o644).config().credentials()
        self.assertEqual(Files().config().credentials(), ("viewer", PASSWORD))

    def test_a_pin_is_required(self):
        for value in ("", "abc", "zz" * 32):
            with self.assertRaises(ConfigError):
                Files(pin=value).config()
        openssl_form = "sha256 Fingerprint=" + ":".join(PIN[i:i + 2].upper() for i in range(0, 64, 2))
        self.assertEqual(Files(pin=openssl_form).config().pin_sha256, PIN)

    def test_the_example_file_is_valid_once_the_pin_is_set(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "pdu_collector", "outlets.ini.example")) as f:
            text = f.read()
        with self.assertRaises(ConfigError):
            Config(_written(text))
        cfg = Config(_written(text.replace("pin_sha256 =\n", "pin_sha256 = %s\n" % PIN)))
        self.assertEqual((cfg.poll_s, cfg.port, cfg.listen), (5.0, 5020,
                         ["192.168.8.35", "192.168.206.200"]))


def _written(text):
    d = tempfile.mkdtemp()
    FOLDERS.append(d)
    path = os.path.join(d, "outlets.ini")
    with open(path, "w") as f:
        f.write(text)
    return path


class FakeTls:
    """An HTTPS connection whose peer shows CERT. It records what is sent."""
    sent = []

    def __init__(self, host, timeout, context):
        self.sock = self
        self.context = context

    def connect(self):
        pass

    def getpeercert(self, binary_form=False):
        return CERT

    def request(self, method, path, body, headers):
        FakeTls.sent.append(path)

    def getresponse(self):
        return self

    status = 200

    def read(self):
        return b'{"jsonrpc": "2.0", "id": 1, "result": {"_ret_": 0, "token": "s"}}'

    def close(self):
        pass


class PinningTest(unittest.TestCase):
    def setUp(self):
        FakeTls.sent = []

    def test_a_matching_pin_connects(self):
        t = HttpsTransport("192.0.2.10", 4, PIN, connection=FakeTls)
        self.assertEqual(t("/session", b"{}", {})[0], 200)
        self.assertEqual(FakeTls.sent, ["/session"])
        self.assertFalse(t.ctx.check_hostname)

    def test_a_wrong_pin_refuses_before_any_json_rpc_call(self):
        t = HttpsTransport("192.0.2.10", 4, "0" * 64, connection=FakeTls)
        client = PduClient(t, "viewer", PASSWORD)
        with self.assertRaises(PinMismatch) as caught:
            client.resolve([6])
        self.assertEqual(FakeTls.sent, [])
        self.assertIn(PIN, str(caught.exception))
        self.assertNotIn(PASSWORD, str(caught.exception))


class WindowTest(unittest.TestCase):
    def test_known_power_series(self):
        c, end, _ = fed_collector()
        w = c.window(end - 30, end)
        kepler = w["servers"][0]
        self.assertEqual(kepler["server"], "kepler")
        self.assertAlmostEqual(kepler["mean_w"], 238.0, places=3)
        self.assertAlmostEqual(kepler["energy_j"], 238.0 * 30, places=1)
        self.assertEqual(kepler["coverage"], 1.0)
        self.assertGreaterEqual(kepler["samples"], 30)
        self.assertEqual((kepler["source"], kepler["reason"]), ("pdu", None))
        self.assertAlmostEqual(w["rus"][1]["mean_w"], 30.0, places=3)
        self.assertEqual(w["quality"], [])

    def test_a_step_in_power_is_integrated(self):
        c = Collector(Files().config())
        m0, w0 = time.monotonic() - 100, time.time() - 100
        for i in range(21):
            c.ingest(readings(o6=200.0 if i < 10 else 300.0, o1=1, o2=1, o3=1, o12=1),
                     mono=m0 + i, wall=w0 + i)
        kepler = c.window(w0, w0 + 20)["servers"][0]
        self.assertAlmostEqual(kepler["energy_j"], 200.0 * 10 + 300.0 * 10, places=3)

    def test_not_connected_server_has_a_reason_and_no_number(self):
        c, end, _ = fed_collector()
        joule = c.window(end - 30, end)["servers"][1]
        self.assertEqual(joule["reason"], NOT_METERED)
        self.assertIsNone(joule["mean_w"])
        self.assertIsNone(joule["energy_j"])

    def test_power_below_the_floor_has_a_reason_and_no_number(self):
        c, end, _ = fed_collector(kepler_w=3.0)
        kepler = c.window(end - 30, end)["servers"][0]
        self.assertEqual(kepler["reason"], IMPLAUSIBLE)
        self.assertIsNone(kepler["mean_w"])

    def test_a_repeated_reading_adds_no_sample(self):
        c = Collector(Files().config())
        same = readings(o6=238, o1=1, o2=1, o3=1, o12=1)
        m, w = time.monotonic() - 50, time.time() - 50
        c.ingest(same, mono=m, wall=w)
        c.ingest(same, mono=m + 1, wall=w + 1)
        c.ingest(readings(o6=238, o1=1, o2=1, o3=1, o12=1), mono=m + 2, wall=w + 2)
        self.assertEqual(len(c.outlets[6].series.copy().mono), 2)

    def test_a_gap_is_not_covered_and_flagged(self):
        c = Collector(Files().config())
        m, w = time.monotonic() - 100, time.time() - 100
        for i in list(range(10)) + list(range(20, 31)):
            c.ingest(readings(o6=238, o1=1, o2=1, o3=1, o12=1), mono=m + i, wall=w + i)
        out = c.window(w, w + 30)
        self.assertLess(out["servers"][0]["coverage"], 0.95)
        self.assertIn("low_coverage", out["quality"])
        self.assertAlmostEqual(out["servers"][0]["mean_w"], 238.0, places=3)

    def test_failed_polls_keep_the_energy_in_the_counter_and_the_gap_in_the_window(self):
        for failed in ([7], [7, 8], [7, 8, 9, 10, 11]):
            with self.subTest(failed=failed):
                now = [1766040000.0]
                c = Collector(Files(poll="5").config(), clock=lambda: now[0], mono=lambda: now[0])
                c.client = mock.Mock()
                for i in range(21):
                    c.client.read_power.side_effect = \
                        PduError("no answer") if i in failed else [readings(o6=250, o1=1, o2=1, o3=1, o12=1)]
                    with contextlib.suppress(PduError):
                        c.poll_once()
                    now[0] += 5
                start = 1766040000.0
                self.assertEqual(c.outlets[6].series.copy().columns["j"][-1], 250.0 * 100)
                row = c.window(start, start + 100)["servers"][0]
                self.assertEqual(row["mean_w"], 250.0)
                self.assertAlmostEqual(row["coverage"], 1 - 5 * (len(failed) + 1) / 100, places=4)
                self.assertEqual(c.errors_total, len(failed))

    def test_a_window_before_the_memory_is_too_old(self):
        c, end, _ = fed_collector(seconds=20)
        with self.assertRaises(WindowTooOld):
            c.window(end - 100, end)


class BackoffTest(unittest.TestCase):
    def test_slower_after_three_errors_in_a_row(self):
        self.assertEqual([poll_interval(1.0, e) for e in (0, 2, 3, 5, 6, 50)],
                         [1.0, 1.0, 5.0, 5.0, 30.0, 30.0])
        self.assertEqual(poll_interval(5.0, 3), 5.0)

    def test_errors_count_and_reset(self):
        pdu = FakePdu()
        client = PduClient(pdu, "viewer", PASSWORD)
        client.resolve([1, 2, 3, 6, 12])
        c = Collector(Files().config(), client)
        pdu.fail = True
        for _ in range(3):
            with self.assertRaises(PduError):
                c.poll_once()
        self.assertEqual((c.errors, poll_interval(c.cfg.poll_s, c.errors)), (3, 5.0))
        pdu.fail = False
        c.poll_once()
        self.assertEqual(c.errors, 0)


class PollTimestampTest(unittest.TestCase):
    """Energy, power and server_connected carry the poll time of their reading (ms)."""
    STAMPED = ("outlet_energy_joules_total", "outlet_power_watts", "server_connected")

    def setUp(self):
        self.now = 1766040000.0
        self.c = Collector(Files().config(), clock=lambda: self.now)
        self.wall = self.now - 3.25

    def poll(self, wall, data=None):
        self.c.ingest(data or readings(o6=238, o1=30, o2=29, o3=0, o12=3), mono=wall, wall=wall)

    def lines(self):
        out = {}
        for line in exposition(App(self.c, TOKEN, "v")).splitlines():
            if line and not line.startswith("#"):
                out[line.split(" ")[0]] = line.split(" ")[1:]
        return out

    def stamps(self):
        return {k: v[1] for k, v in self.lines().items()
                if any(k.startswith(PREFIX + n + "{") for n in self.STAMPED)}

    def test_the_timestamp_is_the_poll_time(self):
        self.poll(self.wall - 1)
        self.poll(self.wall)
        stamps = self.stamps()
        self.assertEqual(len(stamps), 5 + 5 + 2)   # 5 outlets with energy and power, 2 servers
        self.assertEqual(set(stamps.values()), {str(int(self.wall * 1000))})
        self.assertIn('%soutlet_power_watts{outlet="6",server="kepler",ru=""}' % PREFIX, stamps)
        self.assertIn('%soutlet_energy_joules_total{outlet="2",server="",ru="RU-B"}' % PREFIX, stamps)

    def test_the_timestamp_stays_between_polls_and_follows_a_new_poll(self):
        same = readings(o6=238, o1=30, o2=29, o3=0, o12=3)
        self.poll(self.wall - 1)
        self.poll(self.wall, same)
        first = self.lines()
        self.now += 4
        self.assertEqual(self.lines(), first)        # a second scrape of the same reading
        self.poll(self.wall + 1, same)               # a repeat from the PDU adds no sample
        self.assertEqual(self.lines(), first)
        self.poll(self.wall + 2)
        self.assertEqual(set(self.stamps().values()), {str(int((self.wall + 2) * 1000))})

    def test_the_timestamp_is_never_later_than_the_scrape(self):
        self.poll(self.wall)
        self.now = self.wall - 10                    # the clock stepped back
        self.assertEqual(set(self.stamps().values()), {str(int(self.now * 1000))})

    def test_the_other_series_have_no_timestamp(self):
        self.poll(self.wall - 1)
        self.poll(self.wall)
        self.c.check[6].add(1000.0, 0.0, 0)
        self.c.check[6].add(1001.0, 3600.0, 0)
        other = {k: v for k, v in self.lines().items()
                 if not any(k.startswith(PREFIX + n + "{") for n in self.STAMPED)}
        names = {k.split("{")[0][len(PREFIX):] for k in other}
        self.assertEqual(names, {"outlet_last_sample_timestamp_seconds", "outlet_meter_energy_ratio",
                                 "poll_errors_total", "info"})
        self.assertTrue(all(len(v) == 1 for v in other.values()), other)

    def test_no_timestamp_before_the_first_reading(self):
        line = self.lines()['%sserver_connected{server="kepler"}' % PREFIX]
        self.assertEqual(line, ["1"])


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.collector, cls.end, cls.files = fed_collector()
        cls.collector.check[6].add(1000.0, 0.0, 0)
        cls.collector.check[6].add(1001.0, 3600.0, 0)
        cls.servers = make_servers(App(cls.collector, TOKEN, "abc1234"), ["127.0.0.1"], 0)
        cls.port = cls.servers[0].server_address[1]
        serve_all(cls.servers)

    @classmethod
    def tearDownClass(cls):
        for s in cls.servers:
            s.shutdown()
            s.server_close()

    def get(self, path, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path, headers={"Authorization": "Bearer " + token} if token else {})
        r = conn.getresponse()
        body = r.read().decode()
        conn.close()
        return r.status, body

    def test_healthz_is_open(self):
        status, body = self.get("/healthz")
        b = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual((b["version"], b["poll_s"]), ("abc1234", 1.0))
        self.assertGreater(b["newest_sample_age_s"], 0)

    def test_window_and_metrics_need_the_token(self):
        for path in ("/window?from=1&to=2", "/metrics"):
            self.assertEqual(self.get(path)[0], 401)
            self.assertEqual(self.get(path, "wrong")[0], 401)
        status, body = self.get("/window?from=%f&to=%f" % (self.end - 30, self.end), TOKEN)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["servers"][0]["server"], "kepler")

    def test_metrics_exposition(self):
        status, body = self.get("/metrics", TOKEN)
        self.assertEqual(status, 200)
        self.assertIn("# TYPE ocloud_telemetry_pdu_outlet_energy_joules_total counter", body)
        self.assertIn('ocloud_telemetry_pdu_outlet_power_watts{outlet="6",server="kepler",ru=""} 238.0',
                      body)
        self.assertIn('{outlet="2",server="",ru="RU-B"}', body)
        self.assertIn('ocloud_telemetry_pdu_server_connected{server="joule"} 0', body)
        self.assertIn('ocloud_telemetry_pdu_outlet_meter_energy_ratio{outlet="6",server="kepler",ru=""} 1.0',
                      body)
        names = {line.split("{")[0].split(" ")[0] for line in body.splitlines()
                 if line and not line.startswith("#")}
        self.assertTrue(all(n.startswith("ocloud_telemetry_pdu_") for n in names))

    def test_errors_of_the_window_query(self):
        self.assertEqual(self.get("/window?from=x&to=2", TOKEN)[0], 422)
        self.assertEqual(self.get("/window?from=5&to=1", TOKEN)[0], 422)
        self.assertEqual(self.get("/window?from=1&to=2", TOKEN)[0], 410)


class SecretsTest(unittest.TestCase):
    def test_no_credential_in_logs_errors_or_answers(self):
        pdu = FakePdu()
        client = PduClient(pdu, "viewer", PASSWORD)
        client.resolve([1, 2, 3, 6, 12])
        files = Files()
        c = Collector(files.config(), client)
        pdu.fail = True
        log = io.StringIO()
        stop = threading.Event()
        c._stop = stop
        threading.Timer(0.3, stop.set).start()
        with contextlib.redirect_stderr(log):
            c.run(lambda text: print(text, file=log))
        texts = [log.getvalue(), json.dumps(exposition(App(c, TOKEN, "v"))),
                 repr(client.__dict__.get("power_rids"))]
        try:
            client._call("/model/pdu/0", "setPowerState", {})
        except NotAllowed as e:
            texts.append(str(e))
        joined = "\n".join(texts)
        self.assertIn("poll failed", joined)
        self.assertNotIn(PASSWORD, joined)
        self.assertNotIn(TOKEN, joined)


if __name__ == "__main__":
    unittest.main()
