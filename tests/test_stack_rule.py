import unittest

from agent.roles import RoleResolver, mono_roles
from agent.stack import StackRule
from tests.test_correctness import OAI_SPLIT, OCUDU_MONO, OCUDU_SPLIT, _fake_proc

OWNERS, SHARED = ("nr-softmodem", "nr-cuup"), ("gnb", "odu", "ocuup", "ocucp")


class StackRuleTest(unittest.TestCase):
    def refusal(self, processes, declared=None, gnb="gnb,nr-softmodem"):
        restore = _fake_proc(processes)
        self.addCleanup(restore)
        resolver = RoleResolver(mono_roles(gnb.split(",")), refresh_s=0)
        rule = StackRule(OWNERS, SHARED, resolver,
                         comms=lambda: {p[0] for p in processes.values()})
        return rule.refusal(declared)

    def test_ocudu_is_allowed(self):
        self.assertIsNone(self.refusal(OCUDU_MONO, "OCUDU"))
        self.assertIsNone(self.refusal(OCUDU_SPLIT))

    def test_oai_process_is_refused_whatever_the_request_says(self):
        self.assertIn("nr-cuup", self.refusal(OAI_SPLIT, "OCUDU"))

    def test_oai_is_found_outside_the_configured_roles(self):
        self.assertIn("nr-softmodem", self.refusal(OAI_SPLIT, gnb="gnb"))

    def test_declared_oai_is_refused_before_the_gnb_runs(self):
        for name in ("OAI", "oai-gnb", "OCUDU+OAI", ["OCUDU", "OAI"]):
            self.assertIsNotNone(self.refusal({}, name), name)

    def test_no_gnb_is_allowed(self):
        self.assertIsNone(self.refusal({}))

    def test_unknown_gnb_is_refused(self):
        self.assertIn("stack unknown", self.refusal(
            {1: ("other-gnb", "other-gnb", "a" * 64)}, gnb="other-gnb"))
