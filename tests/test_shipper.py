import io
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from influxDB import influx_ship as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = os.path.join(ROOT, "tests", "fixtures", "run-tables")
TOKEN = "unit-test-value"
T0 = 1786000000.25


class FakeInflux(HTTPServer):
    """Keeps points as InfluxDB does: same series and same time is one point."""

    def __init__(self):
        self.points, self.requests, self.status = {}, 0, 204
        super().__init__(("127.0.0.1", 0), self.Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            self.server.requests += 1
            if self.server.status == 204:
                for text in body.split("\n"):
                    series, fields, ts = re.split(r"(?<!\\) ", text)
                    self.server.points[(series, ts)] = fields
            self.send_response(self.server.status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass


class ShipperTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.influx = FakeInflux()
        self.addCleanup(self.influx.server_close)
        self.addCleanup(self.influx.shutdown)
        self.mirror = os.path.join(self.root, "mirror")
        self.env = {"INFLUX_URL": "http://127.0.0.1:%d" % self.influx.server_port,
                    "INFLUX_ORG": "o", "INFLUX_BUCKET": "b", "INFLUX_TOKEN": TOKEN,
                    "MIRROR_DIR": self.mirror,
                    "SHIP_SOURCES": "joule=%s/joule kepler=%s/kepler" % (self.root, self.root)}
        self.shipper = S.Shipper(S.Settings(self.env))

    def make_run(self, name="20260806T060640Z-D_iperf-x-0a0b0c", node="joule",
                 label="D_iperf-x", closed=True, rows=None, meta=None):
        """A run in the mirror. rows: lines of each table, header included."""
        folder = os.path.join(self.mirror, node, name)
        os.makedirs(folder)
        with open(os.path.join(folder, "manifest.json"), "w") as f:
            json.dump({"run_id": name, "label": label, "t0_epoch": T0, "meta": meta or {}}, f)
        for table in os.listdir(TABLES):
            with open(os.path.join(TABLES, table)) as src, \
                    open(os.path.join(folder, table), "w") as dst:
                dst.writelines(src.readlines()[:rows])
        if closed:
            self.close_run(folder)
        return folder

    @staticmethod
    def close_run(folder):
        with open(os.path.join(folder, "summary.json"), "w") as f:
            f.write("{}")

    def ship(self, call=None):
        out = io.StringIO()
        with redirect_stdout(out):
            (call or (lambda: [self.shipper.ship_node(n) for n in self.shipper.s.sources]))()
        self.assertNotIn(TOKEN, out.getvalue())
        return out.getvalue()

    def test_closed_run_is_shipped_once(self):
        folder = self.make_run()
        self.ship()
        power = [k for k in self.influx.points if k[0].startswith("ocloud_power,")]
        with open(os.path.join(folder, "power.csv")) as f:
            self.assertEqual(len(power), len(f.readlines()) - 1)
        self.assertTrue(all(",node=joule," in series and ",condition=D_iperf" in series
                            for series, _ in self.influx.points))
        self.assertEqual(S.state_of(folder), "shipped")
        sent = self.influx.requests
        self.ship()
        self.assertEqual(self.influx.requests, sent)

    def series_of(self, measurement):
        return [k[0] for k in self.influx.points if k[0].startswith(measurement + ",")]

    def test_ethos_ids_are_tags_only_when_the_meta_holds_them(self):
        self.make_run(meta={"run_id": "20261214T0635Z-ocudu-mono_x_kepler-DL100M-168",
                            "job_id": "j-20261214T063337Z", "condition": "D_iperf"})
        self.make_run(name="20260806T070000Z-A_no_gnb-y-0d0e0f", label="A_no_gnb-y")
        self.ship()
        tagged = [s for s in self.series_of("ocloud_power") if ",job_id=" in s]
        self.assertTrue(tagged)
        self.assertTrue(all(",ethos_run_id=20261214T0635Z-ocudu-mono_x_kepler-DL100M-168" in s
                            and ",job_id=j-20261214T063337Z" in s and "0a0b0c" in s
                            for s in tagged))
        untagged = [s for s in self.series_of("ocloud_power") if "0d0e0f" in s]
        self.assertTrue(untagged)
        self.assertFalse(any("ethos_run_id=" in s or "job_id=" in s for s in untagged))

    def test_cpu_rows_only_with_ship_cpu_and_never_threads(self):
        self.make_run()
        self.make_run(name="20260806T070000Z-D_iperf-y-0d0e0f", meta={"ship_cpu": True})
        self.make_run(name="20260806T080000Z-D_iperf-z-1a1b1c", meta={"ship_cpu": "true"})
        self.ship()
        cpu = self.series_of("ocloud_cpu")
        self.assertTrue(cpu)
        self.assertTrue(all("0d0e0f" in s for s in cpu))
        for measurement in ("ocloud_power", "ocloud_thermal", "ocloud_perf", "ocloud_freq",
                            "ocloud_cstate", "ocloud_membw"):
            self.assertTrue(any("1a1b1c" in s for s in self.series_of(measurement)), measurement)
        names = {k[0].split(",")[0] for k in self.influx.points}
        self.assertFalse(names & {"ocloud_threads", "ocloud_roles", "ocloud_cpufreq",
                                  "ocloud_redfish"})

    def test_open_run_waits_and_is_then_complete(self):
        folder = self.make_run(closed=False, rows=2)
        self.assertIn("1 run(s) without summary.json", self.ship())
        self.assertEqual((self.influx.points, S.state_of(folder)), ({}, "open"))
        shutil.rmtree(folder)
        whole = self.make_run()
        self.ship()
        self.assertEqual(len(self.influx.points), len(S.build_lines(whole, "joule")))

    def test_run_that_grows_after_shipping_is_shipped_again(self):
        folder = self.make_run(rows=2)
        self.ship()
        first = dict(self.influx.points)
        for table in os.listdir(TABLES):
            shutil.copy(os.path.join(TABLES, table), folder)
        self.assertEqual(S.state_of(folder), "changed")
        self.ship()
        self.assertGreater(len(self.influx.points), len(first))
        self.assertLessEqual(set(first), set(self.influx.points))
        self.assertEqual(S.state_of(folder), "shipped")

    def test_second_shipment_adds_no_point(self):
        self.make_run()
        self.ship()
        first = dict(self.influx.points)
        self.ship(self.shipper.reship)
        self.assertEqual(self.influx.points, first)

    def test_empty_runs(self):
        for n, rows in (("a", 0), ("b", 1)):      # no content, header only
            folder = self.make_run("20260806T060640Z-x-00000" + n, rows=rows)
            self.ship()
            self.assertEqual(S.state_of(folder), "shipped")
        self.assertEqual(self.influx.requests, 0)

    def test_failed_write_is_tried_again(self):
        folder = self.make_run()
        self.influx.status = 503
        self.assertIn("FAILED", self.ship())
        self.assertEqual(S.state_of(folder), "new")
        self.influx.status = 204
        self.ship()
        self.assertEqual(S.state_of(folder), "shipped")

    def test_runs_of_the_older_shipper_are_sent_only_by_name(self):
        folder = self.make_run()
        with open(os.path.join(folder, S.MARK), "w") as f:
            f.write("2026-08-06T06:10:00Z")
        self.ship()
        self.assertIn("left out 1 run(s)", self.ship(self.shipper.reship))
        self.assertEqual(self.influx.requests, 0)
        self.ship(lambda: self.shipper.reship(os.path.basename(folder)))
        self.assertGreater(self.influx.requests, 0)

    def test_each_node_has_its_tag_and_one_failure_does_not_stop_the_other(self):
        self.make_run()
        self.make_run(node="kepler")
        fails = {"joule"}

        def rsync(cmd, **kw):
            node = os.path.basename(cmd[-1].rstrip("/"))
            return mock.Mock(returncode=23 if node in fails else 0, stderr="no such folder")
        with mock.patch.object(S.subprocess, "run", rsync):
            out = self.ship(self.shipper.cycle)
            self.assertIn("joule: rsync failed", out)
            self.assertEqual({re.search(",node=([a-z]+)", s).group(1)
                              for s, _ in self.influx.points}, {"kepler"})
            self.assertEqual(self.ship(self.shipper.cycle), "")     # said once
            fails.clear()
            self.assertIn("from joule", self.ship(self.shipper.cycle))

    @unittest.skipUnless(shutil.which("rsync"), "rsync is not installed")
    def test_pull_leaves_out_archives_and_keeps_the_marks(self):
        source = os.path.join(self.root, "joule")
        shutil.copytree(TABLES, os.path.join(source, "20260806T060640Z-x-0a0b0c"))
        open(os.path.join(source, "20260706T060640Z-x-0a0b0c.tar.gz"), "w").close()
        self.assertTrue(self.shipper.pull("joule", source + "/"))
        self.assertEqual(os.listdir(os.path.join(self.mirror, "joule")),
                         ["20260806T060640Z-x-0a0b0c"])
        mark = os.path.join(self.mirror, "joule", "20260806T060640Z-x-0a0b0c", S.MARK)
        open(mark, "w").close()
        self.assertTrue(self.shipper.pull("joule", source + "/"))
        self.assertTrue(os.path.exists(mark))
        self.ship(lambda: self.assertFalse(self.shipper.pull("kepler", "/no/such/folder/")))

    @unittest.skipUnless(shutil.which("rsync"), "rsync is not installed")
    @unittest.skipIf(os.geteuid() == 0, "root reads every file")
    def test_unreadable_gnb_config_is_left_out_and_other_errors_block(self):
        run = "20260827T125615Z-A-ocudu-no-gnb-0a0b0c"
        source = os.path.join(self.root, "joule")
        shutil.copytree(TABLES, os.path.join(source, run))
        self.close_run(os.path.join(source, run))
        secret = os.path.join(source, run, "gnb-config.yml")
        open(secret, "w").close()
        os.chmod(secret, 0)
        self.assertIn("shipped %s from joule" % run, self.ship(self.shipper.cycle))
        self.assertNotIn("gnb-config.yml", os.listdir(os.path.join(self.mirror, "joule", run)))
        other = os.path.join(source, run, "threads.csv")
        open(other, "w").close()
        os.chmod(other, 0)
        self.assertIn("joule: rsync failed", self.ship(lambda: self.shipper.pull(
            "joule", source + "/")))


class LineTest(unittest.TestCase):
    def test_time_of_a_row(self):
        row = {"t_utc": "2026-08-06T06:06:41Z", "t_offset_s": "1.5001"}
        self.assertAlmostEqual(S.row_time_ns(row, T0) / 1e9, T0 + 1.5001, places=5)
        other = dict(row, t_offset_s="1.7001")          # the same second
        self.assertNotEqual(S.row_time_ns(row, T0), S.row_time_ns(other, T0))
        self.assertEqual(S.row_time_ns(row, None), 1785996401 * 10**9)
        self.assertIsNone(S.row_time_ns({}, T0))

    def test_escaping(self):
        self.assertEqual(S.esc_tag("a b,c=d"), "a\\ b\\,c\\=d")
        self.assertEqual(S.esc_tag("x\ny\\"), "x\\ y")
        self.assertEqual(S.field_value('say "a\\b"'), '"say \\"a\\\\b\\""')
        self.assertEqual([S.field_value(v) for v in ("nan", "inf", "", None, "3")],
                         [None, None, None, None, "3.0"])
        self.assertEqual(S.line("m", {"t": "a b", "e": ""}, {"f": "1", "g": "x"}, 5),
                         'm,t=a\\ b f=1.0,g="x" 5')
        self.assertIsNone(S.line("m", {}, {"f": ""}, 5))
        self.assertIsNone(S.line("m", {}, {"f": 1}, None))

    def test_conditions_of_old_and_new_labels(self):
        for label, want in (
                ("A-ocudu-no-gnb", "A_no_gnb"), ("A-idle-no-gnb", "A_no_gnb"),
                ("B-oai-noUE", "B_gnb_noUE"), ("B-gnb-idle", "B_gnb_noUE"),
                ("B-ue-gnb-attached", "C_ue_noTraffic"),
                ("C-ocudu-ue-noTraffic", "C_ue_noTraffic"), ("C-iperf", "D_iperf"),
                ("D-ocudu-iperf-100M", "D_iperf"), ("D_iperf-ocudu-100M", "D_iperf"),
                ("A_no_gnb-20260806T1", "A_no_gnb"), ("", "unknown"), (None, "unknown")):
            self.assertEqual(S.condition_of(label), want, label)


class SettingsTest(unittest.TestCase):
    GOOD = {"INFLUX_URL": "u", "INFLUX_ORG": "o", "INFLUX_BUCKET": "b", "INFLUX_TOKEN": TOKEN}

    def test_sources(self):
        self.assertEqual(S.parse_sources("joule=a@b:/runs kepler=/x/"),
                         {"joule": "a@b:/runs/", "kepler": "/x/"})
        for bad in ("", "joule", "../x=/a", "a=/x a=/y"):
            with self.assertRaises(S.SettingsError):
                S.parse_sources(bad)

    def test_old_mirror_layout_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(self.GOOD, SHIP_SOURCES="joule=/x", MIRROR_DIR=d)
            S.Settings(env)
            os.makedirs(os.path.join(d, "20260806T060640Z-x-0a0b0c"))
            with self.assertRaises(S.SettingsError):
                S.Settings(env)

    def test_missing_token_is_named_without_a_value(self):
        with self.assertRaisesRegex(S.SettingsError, "INFLUX_TOKEN"):
            S.Settings({k: v for k, v in self.GOOD.items() if k != "INFLUX_TOKEN"})

    def test_manual_runs_read_the_settings_like_the_service(self):
        folder = os.path.join(ROOT, "influxDB")
        with open(os.path.join(folder, "ship_influx.sh")) as f:
            launcher = f.read()
        with open(os.path.join(folder, "ocloud-shipper.service")) as f:
            unit = dict(re.findall(r"^(\w+)=(.*)$", f.read(), re.M))
        self.assertIsNone(re.search(r"^\s*(\.|source)\s", launcher, re.M))
        self.assertIn("exec systemd-run ", launcher)
        self.assertIn('ENV_FILE:-%s}' % unit["EnvironmentFile"], launcher)
        self.assertIn('SHIPPER_DIR:-%s}' % unit["WorkingDirectory"], launcher)

    def test_one_file_name_and_no_address_in_the_code(self):
        folder = os.path.join(ROOT, "influxDB")
        self.assertIn("influx_ship.py", os.listdir(folder))
        for name in ("ocloud-shipper.service", "ship_influx.sh"):
            with open(os.path.join(folder, name)) as f:
                self.assertEqual(set(re.findall(r"[\w-]+\.py", f.read())), {"influx_ship.py"})
        for name in os.listdir(folder):
            if os.path.isfile(os.path.join(folder, name)):
                with open(os.path.join(folder, name)) as f:
                    self.assertIsNone(re.search(r"\d+\.\d+\.\d+\.\d+", f.read()), name)
