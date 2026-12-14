import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AnalyzeTest(unittest.TestCase):
    def labels(self, runs):
        with tempfile.TemporaryDirectory() as d:
            for i, label in enumerate(runs):
                folder = os.path.join(d, "20260806T06064%dZ-%s-0a0b0c" % (i % 10, label))
                os.makedirs(folder)
                with open(os.path.join(folder, "power.csv"), "w") as f:
                    f.write("a,b,c,d,name,socket,joules,watts\nx,x,x,x,package-1,1,9,%d\n"
                            % (100 + i))
            out = subprocess.run(["bash", os.path.join(ROOT, "scripts", "analyze.sh")],
                                 env=dict(os.environ, RUNS_DIR=d),
                                 capture_output=True, text=True).stdout
        return {line.strip("- ") for line in out.splitlines() if line.startswith("--- ")}

    def test_old_and_new_labels_share_a_group(self):
        self.assertEqual(
            self.labels(["A-ocudu-no-gnb", "A_no_gnb-ocudu", "B-oai-noUE",
                         "C-ocudu-ue-noTraffic", "D-ocudu-iperf-100M", "D_iperf-ocudu-100M"]),
            {"A_no_gnb-ocudu", "B_gnb_noUE-oai", "C_ue_noTraffic-ocudu", "D_iperf-ocudu-100M"})

    def test_labels_of_the_campaign_script(self):
        self.assertEqual(
            self.labels(["A-idle-no-gnb", "B-gnb-idle", "B-ue-gnb-attached", "C-iperf",
                         "D_iperf", "test"]),
            {"A_no_gnb", "B_gnb_noUE-UE_not_verified", "C_ue_noTraffic",
             "D_iperf-UE_not_verified", "D_iperf"})
