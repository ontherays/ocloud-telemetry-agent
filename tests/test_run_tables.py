"""The CSV files of a run are an interface: analysis and the shipper read them.

The fixtures hold what the single-loop agent wrote for the same samples.
"""
import csv
import json
import os
import shutil
import tempfile
import unittest

from agent.core.archive import Archive
from agent.sinks.filesink import SCHEMAS, FileSink

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


class RunTablesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_files_are_byte_identical(self):
        with open(os.path.join(FIXTURES, "run-samples.json")) as f:
            samples = json.load(f)
        a = Archive(self.root, "r", "label", {}, SCHEMAS)
        t0 = a.run.t0_mono = a.accept_from = 0.0
        for s in samples:
            end = t0 + s.pop("t_offset_s")
            data = s["data"]
            rapl = {"rapl": data.pop("rapl")}
            detailed = {k: data.pop(k) for k in ("perf", "uncore")}
            a.add_energy(t0, end, dict(s, data=rapl))
            a.add_light(t0, end, s)
            a.add_detailed(t0, end, {"t_utc": s["t_utc"], "data": detailed})
        a.sink.close()
        want = os.path.join(FIXTURES, "run-tables")
        names = sorted(os.listdir(want))
        self.assertEqual(names, sorted("%s.csv" % t for t in SCHEMAS))
        self.assertEqual(names, sorted(os.listdir(a.run.dir)))
        for name in names:
            with open(os.path.join(want, name), "rb") as x, \
                    open(os.path.join(a.run.dir, name), "rb") as y:
                self.assertEqual(x.read(), y.read(), name)
        self.assertEqual(a.run.n_samples, len(samples))

    def test_each_idle_state_has_a_column_after_the_old_ones(self):
        a = Archive(self.root, "r", "label", {}, [], idle_states=("POLL", "C1"))
        a.add_light(a.accept_from, a.accept_from + 1, {"t_utc": "x", "elapsed_s": 1.0, "data": {
            "cpuidle": {"cores": [{"cpu": 0, "idle_s": {"POLL": 0.1, "C1": 0.8},
                                   "idle_total_s": 0.9}]}}})
        a.sink.close()
        with open(a.run.path("cores.csv")) as f:
            reader = csv.DictReader(f)
            row = next(reader)
        self.assertEqual(reader.fieldnames, SCHEMAS["cores"] + ["idle_POLL_s", "idle_C1_s"])
        self.assertEqual((row["idle_total_s"], row["idle_POLL_s"], row["idle_C1_s"]),
                         ("0.9", "0.1", "0.8"))

    def test_only_the_tables_of_the_run(self):
        a = Archive(self.root, "r", "label", {}, ["roles"])
        a.add_light(a.accept_from, a.accept_from + 1, {
            "t_utc": "x", "elapsed_s": 1.0,
            "data": {"threads": {"threads": [{"role": "du", "cpu_pct": 1.0}],
                                 "by_role": [{"role": "du", "cpu_pct": 1.0}]}}})
        a.sink.close()
        self.assertEqual(sorted(os.listdir(a.run.dir)),
                         ["cores.csv", "power.csv", "roles.csv"])

    def test_sample_that_began_before_the_run_is_refused(self):
        a = Archive(self.root, "r", "label", {}, [])
        sample = {"t_utc": "x", "elapsed_s": 1.0,
                  "data": {"rapl": {"domains": [{"name": "dram"}]}}}
        a.add_energy(a.accept_from - 0.1, a.accept_from + 0.9, sample)
        self.assertEqual(a.run.n_samples, 0)
        a.add_energy(a.accept_from, a.accept_from + 1, sample)
        self.assertEqual(a.run.n_samples, 1)

    def test_late_row_does_not_open_a_file_again(self):
        s = FileSink(self.root)
        s.write("power", [{"name": "dram"}])
        s.close()
        s.write("power", [{"name": "late"}])
        s.write("cores", [{"cpu": 0}])
        self.assertEqual(os.listdir(self.root), ["power.csv"])
        with open(os.path.join(self.root, "power.csv")) as f:
            self.assertEqual([r["name"] for r in csv.DictReader(f)], ["dram"])
