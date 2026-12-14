import os
import re
import tempfile
import unittest

from agent.config import Config, parse_env_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ConfigTest(unittest.TestCase):
    def test_env_file_syntax(self):
        text = '# note\nA=1\n B = "two words" \nC=\nbroken\nD=x=y\n'
        self.assertEqual(parse_env_file(text),
                         {"A": "1", "B": "two words", "C": "", "D": "x=y"})

    def test_environment_wins_over_node_file_over_default(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "n1.env"), "w") as f:
                f.write("API_PORT=6000\nFH_VF=3\nCLOCK_SOURCE=PTP\n")
            c = Config({"NODE_NAME": "n1", "NODE_CONFIG_DIR": d, "API_PORT": "6001"})
        self.assertEqual((c.api_port, c.fh_vf, c.clock_source), (6001, 3, "PTP"))
        self.assertEqual(c.retention_s, 21600.0)

    def test_node_without_a_file_uses_safe_defaults(self):
        c = Config({"NODE_NAME": "other", "NODE_CONFIG_DIR": "/no/such/folder"})
        self.assertEqual(c.node_config_file, "")
        self.assertFalse(c.enable_perf or c.enable_uncore)
        self.assertTrue(c.auth_required)

    def test_empty_values_mean_not_set(self):
        c = Config({"FH_VF": "", "PTP_DOMAIN": "", "WATCH_PCI": "", "CLOCK_SOURCE": ""})
        self.assertIsNone(c.fh_vf)
        self.assertIsNone(c.ptp_domain)
        self.assertEqual((c.watch_pci, c.clock_source), ((), "unknown"))

    def test_lab_values_have_no_default(self):
        c = Config({})
        self.assertFalse(c.fh_iface or c.fh_vf or c.ptp_sock or c.ptp_domain
                         or c.watch_pci or c.redfish_url)

    def test_password_is_redacted(self):
        d = Config({"REDFISH_PASSWORD": "placeholder"}).as_dict()
        self.assertNotIn("placeholder", repr(d))

    def test_code_has_no_private_address(self):
        pattern = re.compile(r"\b(?:192\.168|10\.\d+)\.\d+\.\d+\b")
        for folder, _, files in os.walk(os.path.join(ROOT, "agent")):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(folder, name)) as f:
                        self.assertIsNone(pattern.search(f.read()), name)
