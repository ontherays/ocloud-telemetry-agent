import ssl
import time
import unittest
from unittest import mock

from agent.collectors import health as H
from agent.collectors import threads as T
from agent.collectors import uncore as U
from agent.collectors.redfish import RedfishCollector
from agent.config import Config


class RedfishTest(unittest.TestCase):
    def test_number_of_power_supplies_is_not_watts(self):
        doc = {"CapacityWatts": 1600, "PowerSupplies": {"Members@odata.count": 2}}
        s = RedfishCollector._parse_subsystem(doc)
        self.assertEqual((s["watts"], s["capacity_watts"]), (None, 1600))
        self.assertEqual(RedfishCollector("http://x").delta(s, s, 1.0), {})

    def test_tls_is_verified_unless_it_is_turned_off(self):
        self.assertEqual(RedfishCollector("https://x")._ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(RedfishCollector("https://x", verify=False)._ctx.verify_mode,
                         ssl.CERT_NONE)
        self.assertTrue(Config({}).redfish_verify_tls)
        self.assertFalse(Config({"REDFISH_VERIFY_TLS": "false"}).redfish_verify_tls)


class VfDropTest(unittest.TestCase):
    LINK = ("    vf 2     link/ether 00:11:22:33:44:55, spoof checking off\n"
            "    RX: bytes  packets  mcast   bcast   dropped\n"
            "    1 2 3 4 5\n"
            "    TX: bytes  packets   %s\n"
            "    10 20 %s\n"
            "    vf 3     link/ether 00:11:22:33:44:56, spoof checking off\n"
            "    TX: bytes  packets   dropped\n"
            "    7 8 99\n")

    def drops(self, names, values):
        h = H.HealthCollector(fh_iface="eth0", fh_vf=2)
        with mock.patch.object(H, "_sh", lambda *a, **k: (0, self.LINK % (names, values), "")), \
                mock.patch.object(H, "read_text", lambda p: "up"):
            return h._nic_vf()["tx_dropped"]

    def test_the_column_is_found_by_its_name(self):
        self.assertEqual(self.drops("dropped", "30"), 30)
        self.assertEqual(self.drops("errors dropped", "4 31"), 31)
        self.assertIsNone(self.drops("errors", "4"))


class ThreadBirthTest(unittest.TestCase):
    def delta(self, age):
        c = T.ThreadCollector.__new__(T.ThreadCollector)
        c.cpu_socket, c.resolver = {3: 1}, mock.Mock(churn={})
        s1 = {("du", 1, "9"): {"comm": "w", "ticks": T.CLK_TCK // 2, "last_cpu": 3,
                               "age_s": age, "allowed": "3"}}
        return c.delta({}, s1, 1.0)

    def test_thread_born_in_the_window_is_counted(self):
        out = self.delta(0.6)
        self.assertEqual((out["threads"][0]["cpu_pct"], out["threads"][0]["socket"]), (50.0, 1))
        self.assertEqual(out["by_role"][0]["cpu_pct"], 50.0)

    def test_older_thread_without_a_start_value_is_left_out(self):
        self.assertEqual(self.delta(30.0)["threads"], [])

    def test_age_comes_from_proc(self):
        start = int((time.clock_gettime(time.CLOCK_BOOTTIME) - 5.0) * T.CLK_TCK)
        fields = ["S"] + ["0"] * 18 + [str(start)] + ["0"] * 16 + ["3"]
        resolver = mock.Mock()
        resolver.pids_by_role.return_value = {"du": [1]}
        c = T.ThreadCollector(resolver=resolver)
        with mock.patch.object(T.os, "listdir", lambda p: ["1"]), \
                mock.patch.object(T, "read_text", lambda p: "1 (w) " + " ".join(fields)):
            row = c.snapshot()[("du", 1, "1")]
        self.assertAlmostEqual(row["age_s"], 5.0, delta=0.5)


class CstateTest(unittest.TestCase):
    def test_no_isolated_cpus_gives_no_value(self):
        with mock.patch.object(U, "_run") as run:
            self.assertEqual(U.UncoreCollector(target_cpus=[])._cstates(1.0), {})
            run.assert_not_called()
