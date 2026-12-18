import hashlib
import os
import re
import subprocess
import tarfile
import tempfile
import unittest

from tests.test_manifests import HELM, ROOT, SECRET, YAML, all_text, image_scan, text

CHART = os.path.join(ROOT, "charts", "ocloud-prometheus")
APP = os.path.join(ROOT, "stx-app-prometheus")
FLUX = os.path.join(APP, "fluxcd-manifests")
OVERRIDES = os.path.join(FLUX, "ocloud-prometheus", "ocloud-prometheus-static-overrides.yaml")
AGENT_REPO = os.path.join(ROOT, "stx-app", "fluxcd-manifests", "base", "helmrepository.yaml")


def field(data, key, indent=""):
    return re.search(r"^%s%s: (\S+)$" % (indent, key), data, re.M).group(1)


class PrometheusAppTest(unittest.TestCase):
    def test_app_helm_repo_matches_the_flux_helm_repository(self):
        repo = field(text(os.path.join(APP, "metadata.yaml")), "helm_repo")
        source = text(os.path.join(FLUX, "base", "helmrepository.yaml"))
        self.assertEqual(repo, field(source, "url", "  ").rsplit("/", 1)[1])
        name = field(source, "name", "  ")
        release = text(os.path.join(FLUX, "ocloud-prometheus", "helmrelease.yaml"))
        self.assertIn("sourceRef:\n        kind: HelmRepository\n        name: %s\n" % name, release)
        # both apps share the namespace: a remove of one must keep the other's repository
        self.assertNotEqual(name, field(text(AGENT_REPO), "name", "  "))

    def test_namespace_is_not_a_resource_of_the_app(self):
        base = text(os.path.join(FLUX, "base", "kustomization.yaml"))
        self.assertNotIn("namespace.yaml", re.sub(r"#.*", "", base))
        self.assertFalse(os.path.exists(os.path.join(CHART, "templates", "namespace.yaml")))

    def test_lab_overrides_name_the_pdu_collector_and_the_local_registry_secret(self):
        lab = text(OVERRIDES)
        self.assertIn("  - default-registry-key\n", lab)
        self.assertIn("    - 192.168.206.200:5020", lab)

    @unittest.skipUnless(YAML, "PyYAML is not installed")
    def test_starlingx_image_scan_finds_the_prometheus_image(self):
        self.assertEqual(image_scan(os.path.join(CHART, "values.yaml"), OVERRIDES),
                         "image scan: quay.io/prometheus/prometheus:v3.13.7: passed")


def manifests(*extra, overrides=True):
    import yaml   # only with helm, on the KVM
    lab = ["-f", OVERRIDES] if overrides else []
    out = subprocess.run([HELM, "template", "ocloud-prometheus", CHART, "-n", "ocloud-telemetry"]
                         + lab + list(extra),
                         check=True, capture_output=True, text=True).stdout
    return [o for o in yaml.safe_load_all(out) if o]


def render(*extra, overrides=True):
    return {o["kind"]: o for o in manifests(*extra, overrides=overrides)}


def services(*extra, overrides=True):
    return {o["metadata"]["name"]: o["spec"] for o in manifests(*extra, overrides=overrides)
            if o["kind"] == "Service"}


def gib(size):
    """Prometheus 16GB and Kubernetes 20Gi, both base 1024."""
    return int(re.match(r"(\d+)(?:GB|Gi)$", size).group(1))


@unittest.skipUnless(HELM, "helm is not installed")
class PrometheusChartTest(unittest.TestCase):
    def setUp(self):
        self.objects = render()
        self.pod = self.objects["Deployment"]["spec"]["template"]["spec"]
        self.container = self.pod["containers"][0]

    def test_chart_defaults_have_no_placement_rule(self):
        pod = render(overrides=False)["Deployment"]["spec"]["template"]["spec"]
        self.assertFalse({"nodeSelector", "tolerations", "affinity"} & set(pod))

    def test_chart_lints_with_its_default_values_as_starlingx_does(self):
        for extra in ([], ["-f", OVERRIDES]):
            lint = subprocess.run([HELM, "lint", CHART] + extra, capture_output=True, text=True)
            self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)

    def test_render_scrapes_the_agents_and_the_pdu_collector_with_the_token_file(self):
        import yaml
        config = yaml.safe_load(self.objects["ConfigMap"]["data"]["prometheus.yml"])
        self.assertEqual(config["global"], {"scrape_interval": "5s", "scrape_timeout": "4s"})
        jobs = {j["job_name"]: j for j in config["scrape_configs"]}
        self.assertEqual(sorted(jobs), ["ocloud-agent", "pdu-collector"])
        agent = jobs["ocloud-agent"]
        self.assertEqual((agent["scrape_interval"], agent["scrape_timeout"]), ("1s", "800ms"))
        # the PDU collector job takes the global 5 s
        self.assertFalse({"scrape_interval", "scrape_timeout"} & set(jobs["pdu-collector"]))
        self.assertTrue(agent["honor_labels"])
        sd = agent["kubernetes_sd_configs"][0]
        self.assertEqual(sd["namespaces"]["names"], ["ocloud-telemetry"])
        self.assertEqual(sd["selectors"], [{"role": "pod", "label": "app=ocloud-telemetry-agent"}])
        self.assertIn({"source_labels": ["__meta_kubernetes_pod_container_port_number"],
                       "regex": "5010", "action": "keep"}, agent["relabel_configs"])
        self.assertIn({"source_labels": ["__meta_kubernetes_pod_node_name"], "target_label": "node"},
                      agent["relabel_configs"])
        self.assertEqual(jobs["pdu-collector"]["static_configs"], [{"targets": ["192.168.206.200:5020"]}])
        mount = {m["name"]: m for m in self.container["volumeMounts"]}["token"]
        for job in jobs.values():
            self.assertEqual(job["authorization"], {"type": "Bearer",
                             "credentials_file": mount["mountPath"] + "/token"})
        token = {v["name"]: v for v in self.pod["volumes"]}["token"]["secret"]
        self.assertEqual(token["secretName"], "ocloud-telemetry-token")
        self.assertEqual(token["items"], [{"key": "token", "path": "token"}])
        self.assertTrue(mount["readOnly"])

    def test_render_without_collector_targets_has_only_the_agent_job(self):
        import yaml
        config = render("--set", "pduCollector.targets=null")["ConfigMap"]["data"]["prometheus.yml"]
        self.assertEqual([j["job_name"] for j in yaml.safe_load(config)["scrape_configs"]],
                         ["ocloud-agent"])

    def test_render_keeps_the_data_on_a_volume(self):
        claim = self.objects["PersistentVolumeClaim"]
        self.assertEqual(claim["metadata"]["annotations"], {"helm.sh/resource-policy": "keep"})
        pvc = claim["spec"]
        self.assertEqual(pvc["storageClassName"], "general")
        self.assertEqual(pvc["accessModes"], ["ReadWriteOnce"])
        size = pvc["resources"]["requests"]["storage"]
        self.assertEqual(size, "20Gi")
        args = self.container["args"]
        self.assertIn("--storage.tsdb.path=/prometheus", args)
        self.assertIn("--storage.tsdb.retention.time=365d", args)
        limit = [a.split("=", 1)[1] for a in args if a.startswith("--storage.tsdb.retention.size=")][0]
        self.assertLess(gib(limit), gib(size))
        self.assertIn({"name": "data", "mountPath": "/prometheus"}, self.container["volumeMounts"])
        self.assertEqual(self.objects["Deployment"]["spec"]["strategy"], {"type": "Recreate"})
        self.assertEqual(self.objects["Deployment"]["spec"]["replicas"], 1)

    def test_render_places_one_restricted_pod_on_worker_0_or_worker_1(self):
        terms = self.pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"]
        self.assertEqual(terms["nodeSelectorTerms"], [{"matchExpressions": [
            {"key": "kubernetes.io/hostname", "operator": "In", "values": ["worker-0", "worker-1"]}]}])
        self.assertNotIn("nodeSelector", self.pod)
        self.assertNotIn("tolerations", self.pod)
        self.assertEqual(self.container["resources"], {"requests": {"cpu": "200m", "memory": "512Mi"},
                                                       "limits": {"cpu": "1", "memory": "1536Mi"}})
        self.assertTrue(self.pod["securityContext"]["runAsNonRoot"])
        self.assertTrue(self.container["securityContext"]["readOnlyRootFilesystem"])
        self.assertNotIn("hostNetwork", self.pod)
        self.assertEqual(self.container["image"], "quay.io/prometheus/prometheus:v3.13.7")
        self.assertEqual(self.pod["imagePullSecrets"], [{"name": "default-registry-key"}])

    def test_render_keeps_the_cluster_ip_and_adds_a_node_port_for_ethos(self):
        found = services()
        self.assertEqual(sorted(found), ["ocloud-prometheus", "ocloud-prometheus-nodeport"])
        cluster, node = found["ocloud-prometheus"], found["ocloud-prometheus-nodeport"]
        self.assertEqual(cluster["type"], "ClusterIP")
        self.assertEqual(cluster["ports"], [{"name": "web", "port": 9090, "targetPort": "web"}])
        self.assertEqual(node["type"], "NodePort")
        self.assertEqual(node["ports"], [{"name": "web", "port": 9090, "targetPort": "web",
                                          "nodePort": 30909}])
        self.assertEqual(node["selector"], cluster["selector"])
        self.assertEqual(sorted(services(overrides=False)), ["ocloud-prometheus"])

    def test_render_mounts_the_web_config_from_the_hand_made_secret(self):
        args = self.container["args"]
        self.assertIn("--web.config.file=/etc/prometheus/web/web.yml", args)
        self.assertFalse([a for a in args if "enable-admin-api" in a or "enable-lifecycle" in a])
        mount = {m["name"]: m for m in self.container["volumeMounts"]}["web"]
        self.assertEqual(mount, {"name": "web", "mountPath": "/etc/prometheus/web", "readOnly": True})
        web = {v["name"]: v for v in self.pod["volumes"]}["web"]["secret"]
        self.assertEqual(web, {"secretName": "ocloud-prometheus-web",
                               "items": [{"key": "web.yml", "path": "web.yml"}], "defaultMode": 0o440})
        # /-/ready and /-/healthy answer 401 without credentials
        for probe in ("readinessProbe", "livenessProbe"):
            self.assertEqual(self.container[probe]["tcpSocket"], {"port": "web"})
            self.assertNotIn("httpGet", self.container[probe])
        self.assertNotIn("Secret", {o["kind"] for o in manifests()})

    def test_render_without_the_web_secret_has_no_web_config(self):
        pod = render("--set", "webSecret=")["Deployment"]["spec"]["template"]["spec"]
        self.assertFalse([a for a in pod["containers"][0]["args"] if a.startswith("--web.config.file")])
        self.assertNotIn("web", {v["name"] for v in pod["volumes"]})


@unittest.skipUnless(HELM, "helm is not installed")
class PrometheusTarballTest(unittest.TestCase):
    LAYOUT = [
        "charts/ocloud-prometheus-0.1.0.tgz",
        "checksum.md5",
        "fluxcd-manifests/base/helmrepository.yaml",
        "fluxcd-manifests/base/kustomization.yaml",
        "fluxcd-manifests/base/namespace.yaml",
        "fluxcd-manifests/kustomization.yaml",
        "fluxcd-manifests/ocloud-prometheus/helmrelease.yaml",
        "fluxcd-manifests/ocloud-prometheus/kustomization.yaml",
        "fluxcd-manifests/ocloud-prometheus/ocloud-prometheus-static-overrides.yaml",
        "fluxcd-manifests/ocloud-prometheus/ocloud-prometheus-system-overrides.yaml",
        "metadata.yaml",
    ]

    def test_tarball_passes_every_gate_and_holds_no_secret(self):
        with tempfile.TemporaryDirectory() as d:
            out = subprocess.run([os.path.join(ROOT, "tools", "build_stx_app.sh"), d,
                                  "stx-app-prometheus"],
                                 check=True, capture_output=True, text=True).stdout.splitlines()
            self.assertEqual(out[0], os.path.join(d, "ocloud-prometheus-24.09-1.tgz"))
            self.assertEqual(out[-3:], [
                "helm lint with the chart default values: passed",
                "helm_repo stx-platform matches the HelmRepository URL: passed",
                "no Secret and no token in the tarball: passed"])
            folder = os.path.join(d, "x")
            with tarfile.open(out[0]) as t:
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
                if not name.endswith(".tgz"):
                    self.assertIsNone(SECRET.search(data), name)


if __name__ == "__main__":
    unittest.main()
