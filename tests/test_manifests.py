import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

from agent.config import Config, parse_env_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = os.path.join(ROOT, "deploy", "base")
CHART = os.path.join(ROOT, "charts", "ocloud-telemetry-agent")
APP = os.path.join(ROOT, "stx-app")
OVERRIDES = os.path.join(APP, "fluxcd-manifests", "ocloud-telemetry-agent",
                         "ocloud-telemetry-agent-static-overrides.yaml")
HELM = shutil.which("helm")
YAML = importlib.util.find_spec("yaml") is not None   # the image scan reads YAML


def image_scan(values, overrides):
    """The image line of the build gate: values merged with the app overrides, as StarlingX reads them."""
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools", "stx_image_scan.py"),
                           values, overrides], check=True, capture_output=True, text=True).stdout.strip()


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


def text(path):
    with open(path) as f:
        return f.read()


def host_paths(manifest):
    return sorted(re.findall(r"hostPath: \{path: (\S+), type: (\w+)\}", manifest))


def override_nodes():
    """{node: {key: value}} from the lab overrides (2-space node, 4-space keys)."""
    out, node = {}, None
    for line in text(OVERRIDES).split("nodes:\n", 1)[1].splitlines():
        m = re.match(r"  (\w+):$", line)
        if m:
            node = out.setdefault(m.group(1), {})
            continue
        m = re.match(r'    (\w+): "(.*)"$', line)
        if m:
            node[m.group(1)] = m.group(2)
    return out


def all_text(folder):
    for base, _, files in os.walk(folder):
        for name in files:
            with open(os.path.join(base, name), "rb") as f:
                yield os.path.relpath(os.path.join(base, name), folder), f.read()


# a key, a password, a Secret object or a token value; a reference by name is allowed
SECRET = re.compile(rb"BEGIN |stringData|password|^\s*token:|^kind: Secret", re.M)


class ChartTest(unittest.TestCase):
    """The chart makes the objects of deploy/base (TD82)."""

    def test_platform_label_node_label_and_host_network(self):
        template = text(os.path.join(CHART, "templates", "daemonset.yaml"))
        self.assertIn("app.starlingx.io/component: platform", template)
        self.assertIn("hostNetwork: true", template)
        self.assertIn("hostPID: true", template)
        self.assertIn("nodeLabel: {ocloud-telemetry: enabled}", text(os.path.join(CHART, "values.yaml")))
        self.assertIn("apiPort: 5010", text(os.path.join(CHART, "values.yaml")))

    def test_every_host_path_of_the_base(self):
        template = text(os.path.join(CHART, "templates", "daemonset.yaml"))
        self.assertEqual(host_paths(template), host_paths(read("daemonset.yaml")))
        self.assertEqual(len(host_paths(template)), 4)

    def test_only_perfmon_is_added(self):
        template = text(os.path.join(CHART, "templates", "daemonset.yaml"))
        self.assertIn("drop: [ALL]", template)
        self.assertEqual(re.findall(r"add: \[(.*)\]", template), ["PERFMON"])
        self.assertNotIn("privileged: true", template)

    def test_lab_overrides_equal_the_node_files(self):
        nodes = override_nodes()
        self.assertEqual(sorted(nodes), ["joule", "kepler"])
        for node, settings in nodes.items():
            self.assertEqual(settings, parse_env_file(node_file(node)), node)

    def test_app_helm_repo_matches_the_flux_helm_repository(self):
        flux = os.path.join(APP, "fluxcd-manifests")
        repo = re.search(r"^helm_repo: (\S+)$", text(os.path.join(APP, "metadata.yaml")), re.M)
        self.assertIsNotNone(repo, "metadata.yaml sets no helm_repo")
        source = text(os.path.join(flux, "base", "helmrepository.yaml"))
        url = re.search(r"^  url: (\S+)$", source, re.M).group(1)
        self.assertEqual(repo.group(1), url.rstrip("/").rsplit("/", 1)[1])
        name = re.search(r"^  name: (\S+)$", source, re.M).group(1)
        self.assertEqual(name, repo.group(1))
        release = text(os.path.join(flux, "ocloud-telemetry-agent", "helmrelease.yaml"))
        self.assertIn("sourceRef:\n        kind: HelmRepository\n        name: %s\n" % name, release)

    def test_release_and_overrides_name_the_chart_version_and_its_image(self):
        chart = text(os.path.join(CHART, "Chart.yaml"))
        version = re.search(r"^version: (\S+)$", chart, re.M).group(1)
        tag = re.search(r'^appVersion: "(\S+)"$', chart, re.M).group(1)
        release = text(os.path.join(APP, "fluxcd-manifests", "ocloud-telemetry-agent", "helmrelease.yaml"))
        self.assertEqual(re.search(r"^      version: (\S+)$", release, re.M).group(1), version)
        self.assertEqual(re.search(r"^  tag: (\S+)$", text(OVERRIDES), re.M).group(1), tag)

    @unittest.skipUnless(YAML, "PyYAML is not installed")
    def test_starlingx_image_scan_finds_the_agent_image(self):
        self.assertEqual(image_scan(os.path.join(CHART, "values.yaml"), OVERRIDES),
                         "image scan: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:84e90e6: passed")

    def test_token_secret_stays_outside(self):
        values = text(os.path.join(CHART, "values.yaml"))
        self.assertIn("existingSecret: ocloud-telemetry-token", values)
        for name, data in list(all_text(CHART)) + list(all_text(APP)):
            self.assertIsNone(SECRET.search(data), name)

    @unittest.skipUnless(HELM, "helm is not installed")
    def test_render_equals_the_base_except_the_local_registry_pull_secret(self):
        import yaml   # only with helm, on the KVM
        out = subprocess.run([HELM, "template", "ocloud-telemetry-agent", CHART, "-f", OVERRIDES,
                              "--set", "createNamespace=true", "--set", "image.tag=IMAGE_TAG"],
                             check=True, capture_output=True, text=True).stdout
        chart = {o["kind"]: o for o in yaml.safe_load_all(out) if o}
        base = {o["kind"]: o for n in ("namespace.yaml", "nodes.yaml", "daemonset.yaml")
                for o in yaml.safe_load_all(read(n)) if o}
        app_ns = yaml.safe_load(text(os.path.join(APP, "fluxcd-manifests", "base", "namespace.yaml")))
        self.assertEqual(app_ns, base["Namespace"])
        self.assertEqual(chart["Namespace"], base["Namespace"])
        # the app adds the local-registry pull secret; deploy/base keeps regcred only
        pod, base_pod = chart["DaemonSet"]["spec"]["template"]["spec"], \
            base["DaemonSet"]["spec"]["template"]["spec"]
        self.assertEqual(pod["imagePullSecrets"],
                         [{"name": "default-registry-key"}, {"name": "regcred"}])
        self.assertEqual(base_pod["imagePullSecrets"], [{"name": "regcred"}])
        pod["imagePullSecrets"] = base_pod["imagePullSecrets"]
        self.assertEqual(chart["DaemonSet"], base["DaemonSet"],
                         "only the pull secret list may differ")
        for node in ("joule", "kepler"):
            self.assertEqual(parse_env_file(chart["ConfigMap"]["data"][node + ".env"]),
                             parse_env_file(node_file(node)), node)


    @unittest.skipUnless(HELM, "helm is not installed")
    def test_chart_lints_with_its_default_values_as_starlingx_does(self):
        for extra in ([], ["-f", OVERRIDES]):
            lint = subprocess.run([HELM, "lint", CHART] + extra, capture_output=True, text=True)
            self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)


@unittest.skipUnless(HELM, "helm is not installed")
class AppTarballTest(unittest.TestCase):
    LAYOUT = [
        "charts/ocloud-telemetry-agent-0.1.1.tgz",
        "checksum.md5",
        "fluxcd-manifests/base/helmrepository.yaml",
        "fluxcd-manifests/base/kustomization.yaml",
        "fluxcd-manifests/base/namespace.yaml",
        "fluxcd-manifests/kustomization.yaml",
        "fluxcd-manifests/ocloud-telemetry-agent/helmrelease.yaml",
        "fluxcd-manifests/ocloud-telemetry-agent/kustomization.yaml",
        "fluxcd-manifests/ocloud-telemetry-agent/ocloud-telemetry-agent-static-overrides.yaml",
        "fluxcd-manifests/ocloud-telemetry-agent/ocloud-telemetry-agent-system-overrides.yaml",
        "metadata.yaml",
    ]

    def test_tarball_layout_checksum_and_no_secret(self):
        with tempfile.TemporaryDirectory() as d:
            out = subprocess.run([os.path.join(ROOT, "tools", "build_stx_app.sh"), d],
                                 check=True, capture_output=True, text=True).stdout
            path = out.splitlines()[0]
            self.assertEqual(path, os.path.join(d, "ocloud-telemetry-24.09-2.tgz"))
            folder = os.path.join(d, "x")
            with tarfile.open(path) as t:
                files = sorted(m.name for m in t.getmembers() if m.isfile())
                t.extractall(folder)
            self.assertEqual(files, self.LAYOUT)
            for line in text(os.path.join(folder, "checksum.md5")).splitlines():
                digest, name = line.split("  ", 1)
                with open(os.path.join(folder, name), "rb") as f:
                    self.assertEqual(hashlib.md5(f.read()).hexdigest(), digest, name)
            with tarfile.open(os.path.join(folder, files[0])) as t:
                t.extractall(os.path.join(folder, "chart"))
            for name, data in all_text(folder):
                if name.endswith(".tgz"):
                    continue
                self.assertIsNone(SECRET.search(data), name)


if __name__ == "__main__":
    unittest.main()
