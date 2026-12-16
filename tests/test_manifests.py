import os
import re
import tempfile
import unittest

from agent.config import Config, parse_env_file

DEPLOY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "deploy", "base")


def read(name):
    with open(os.path.join(DEPLOY, name)) as f:
        return f.read()


def node_file(node):
    """The text of <node>.env in the ConfigMap (a literal block, 4 spaces deep)."""
    lines = read("nodes.yaml").splitlines()
    start = lines.index("  %s.env: |" % node) + 1
    out = []
    for line in lines[start:]:
        if line.strip() and not line.startswith("    "):
            break
        out.append(line[4:])
    return "\n".join(out)


def node_config(node):
    """Config as the pod of <node> builds it, with the env of the DaemonSet."""
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, node + ".env"), "w") as f:
            f.write(node_file(node))
        return Config({"NODE_NAME": node, "NODE_CONFIG_DIR": d,
                       "RUNS_DIR": "/mnt/debugging-logs/runs"})


class KeplerEntryTest(unittest.TestCase):
    def test_lab_values(self):
        c = node_config("kepler")
        self.assertEqual(c.node_config_file[-10:], "kepler.env")
        self.assertEqual((c.watch_pci, c.fh_iface, c.fh_vf),
                         (("0000:ca:11.2",), "enp202s0f1", 2))
        self.assertEqual((c.ptp_sock, c.ptp_domain, c.clock_source),
                         ("/var/run/ptp4l-ptp-fh", 24, "PTP"))

    def test_switches(self):
        c = node_config("kepler")
        self.assertTrue(c.enable_health and c.auth_required)
        self.assertTrue(c.enable_perf and c.enable_uncore)
        self.assertFalse(hasattr(c, "gnb_config_path"))
        self.assertEqual(c.runs_dir, "/mnt/debugging-logs/runs")

    def test_token_required_on_both_nodes(self):
        # TB43: ETHOS sends the token to joule and kepler, so neither node turns it off
        for node in ("joule", "kepler"):
            self.assertNotIn("AUTH_REQUIRED=false", node_file(node), node)
            self.assertTrue(node_config(node).auth_required, node)

    def test_retention_as_joule(self):
        k, j = node_config("kepler"), node_config("joule")
        self.assertEqual((k.runs_max_mb, k.runs_compress_after_days), (2048.0, 0.0))
        self.assertEqual((k.runs_max_mb, k.runs_compress_after_days),
                         (j.runs_max_mb, j.runs_compress_after_days))

    def test_every_key_is_read_by_the_agent(self):
        with open(os.path.join(DEPLOY, "..", "..", "agent", "config.py")) as f:
            read_keys = set(re.findall(r'"([A-Z][A-Z0-9_]+)"', f.read()))
        for node in ("joule", "kepler"):
            self.assertEqual(set(parse_env_file(node_file(node))) - read_keys, set(), node)


class DaemonSetTest(unittest.TestCase):
    def test_runs_folder_is_made_when_missing(self):
        self.assertRegex(read("daemonset.yaml"),
                         r"path: /mnt/debugging-logs/runs, type: DirectoryOrCreate")

    def test_runs_dir_matches_the_mount(self):
        text = read("daemonset.yaml")
        self.assertIn("{name: RUNS_DIR, value: /mnt/debugging-logs/runs}", text)
        self.assertIn("{name: runs, mountPath: /mnt/debugging-logs/runs}", text)
        self.assertNotIn("mountPath: /mnt/debugging-logs,", text)   # no config file (TD65)

    def test_image_tag_is_set_at_render(self):
        self.assertRegex(read("daemonset.yaml"), r"image: \S+/ocloud-telemetry-agent:IMAGE_TAG\n")


if __name__ == "__main__":
    unittest.main()
