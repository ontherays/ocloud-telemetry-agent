"""The roles of every mode that ETHOS deploys, with the node settings of the lab."""
import unittest

from agent.api.metrics import _role_cpu
from agent.collectors.threads import ThreadCollector
from agent.config import Config
from agent.roles import RoleResolver, RoleSpecError, parse_roles
from agent.sampling.grid import Grid
from agent.sampling.light import LightSampler
from agent.stack import StackRule
from agent.store import CounterSeries
from tests.test_correctness import OAI_MONO, OCUDU_MONO, _fake_proc
from tests.test_manifests import node_config

OAI = "/opt/oai-gnb/bin/nr-softmodem -O "
# the command lines of the pilot runs of 2026-12-20: two processes for each container
OAI_CU = {p: ("nr-softmodem", OAI + "/opt/oai-gnb/etc/gnb.yaml --log_config.global_log_options"
              " level,nocolor,time", "1" * 64) for p in (101, 102)}
OAI_DU = {p: ("nr-softmodem", OAI + "/tmp/gnb.yaml --telnetsrv --telnetsrv.shrmod o1",
              "2" * 64) for p in (201, 202)}
OCUDU_CU = {301: ("ocu", "ocu -c /tmp/cu-config.yml", "3" * 64)}
OCUDU_DU = {401: ("odu", "odu -c /tmp/du-config.yml", "4" * 64)}
ADAPTER = {501: ("gnb-adapter", "./gnb-adapter", "5" * 64)}

PAIRINGS = {"C1": (OAI_CU, OAI_DU), "C2": (OCUDU_CU, OCUDU_DU),
            "C3": (OAI_CU, OCUDU_DU), "C4": (OCUDU_CU, OAI_DU)}


class DeployedRolesTest(unittest.TestCase):
    def resolver(self, processes, roles=None):
        self.addCleanup(_fake_proc(processes | ADAPTER))
        return RoleResolver(roles or node_config("kepler").roles, refresh_s=0)

    def test_each_pairing_has_a_cu_and_a_du(self):
        for name, (cu, du) in PAIRINGS.items():
            with self.subTest(name):
                r = self.resolver(cu | du)
                self.assertEqual(r.pids_by_role(), {"cu": sorted(cu), "du": sorted(du), "gnb": []})
                self.assertEqual(r.report()["deployment"], "split")
                self.assertTrue(r.complete())

    def test_each_mono_gnb_is_the_role_gnb(self):
        for processes in (OCUDU_MONO, OAI_MONO):
            r = self.resolver(processes)
            self.assertEqual(r.pids_by_role(), {"cu": [], "du": [], "gnb": sorted(processes)})
            self.assertEqual(r.report()["deployment"], "monolithic")

    def test_no_gnb_is_complete_and_has_no_role(self):
        r = self.resolver({})
        self.assertEqual(r.pids_by_role(), {"cu": [], "du": [], "gnb": []})
        self.assertTrue(r.complete())

    def test_both_lab_nodes_use_the_deployed_roles(self):
        for node in ("joule", "kepler"):
            self.assertEqual({s.name for s in node_config(node).roles}, {"cu", "du", "gnb"})

    def test_a_site_keeps_its_own_names(self):
        self.assertEqual([s.name for s in Config({"GNB_COMM": "gnb"}).roles], ["gnb"])
        self.assertEqual([s.name for s in Config({"GNB_ROLES": "du:comm=odu"}).roles], ["du"])

    def test_perf_is_allowed_only_without_an_oai_process(self):
        c = node_config("kepler")
        for name, (cu, du) in PAIRINGS.items():
            processes = cu | du
            rule = StackRule(c.pmu_owner_comms, c.pmu_shared_comms, self.resolver(processes),
                             comms=lambda: {p[0] for p in processes.values()})
            self.assertEqual(rule.refusal(None) is None, name == "C2", name)

    def test_a_condition_needs_a_role_without_a_condition(self):
        for bad in ("du:comm=odu,with=cu", "cu:comm=a,without=du;du:comm=b,with=cu"):
            with self.assertRaises(RoleSpecError):
                parse_roles(bad)

    def test_a_split_gnb_is_present_for_each_role(self):
        threads = ThreadCollector(resolver=self.resolver(OAI_CU | OAI_DU))
        light = LightSampler(threads, CounterSeries(10), Grid(1.0), lambda *a: None)
        light.on_tick(0)
        light.on_tick(1)
        columns = light.series.copy().columns
        present = [columns[("present", role)][-1] > 0 for role in ("cu", "du", "gnb")]
        self.assertEqual(present, [True, True, False])


class PrometheusRoleTest(unittest.TestCase):
    def test_the_cu_and_the_du_stay_one_gnb_series(self):
        rows = _role_cpu("n", {("cpu", "cu", 1): 1.0, ("cpu", "du", 1): 2.5, ("cpu", "cu", 0): 0.5,
                               ("present", "cu"): 9.0, ("present", "gnb"): 0.0})
        self.assertEqual([(dict(labels)["socket"], dict(labels)["role"], v) for labels, v in rows],
                         [(0, "gnb", 0.5), (1, "gnb", 3.5)])


if __name__ == "__main__":
    unittest.main()
