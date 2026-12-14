import unittest
from unittest import mock

from agent.collectors import health as H

REPLY = ("sending: GET TIME_STATUS_NP\n"
         "\tb49691.fffe.cf0a80-0 seq 0 RESPONSE MANAGEMENT TIME_STATUS_NP\n"
         "\t\tmaster_offset              12\n\t\tgmPresent                  true\n"
         "\t\tgmIdentity                 e8c57a.fffe.9053e9\n")


class HealthTest(unittest.TestCase):
    def ptp(self, reply, **settings):
        self.commands = []

        def sh(cmd, timeout=6):
            self.commands.append(cmd)
            return 0, reply if cmd[0] == "pmc" else "", ""
        with mock.patch.object(H, "_sh", sh), \
                mock.patch.object(H, "_is_root", lambda: True), \
                mock.patch.object(H.shutil, "which", lambda name: "/usr/sbin/" + name):
            return H.HealthCollector(ptp_domain=1, ptp_sock="/s", **settings)._ptp()

    def test_answer(self):
        r = self.ptp(REPLY, ptp_client_dir="/shared")
        self.assertEqual((r["sync_ok"], r["master_offset_ns"]), (True, 12))
        self.assertIn("/shared/pmc.", " ".join(self.commands[-1]))

    def test_no_answer_is_unknown_and_not_out_of_sync(self):
        self.assertIsNone(self.ptp("sending: GET TIME_STATUS_NP\n")["sync_ok"])

    def test_checks_without_settings_are_skipped(self):
        h = H.HealthCollector()
        self.assertFalse(h._ptp()["checked"] or h._nic_vf()["checked"])
