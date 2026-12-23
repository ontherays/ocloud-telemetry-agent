import contextlib
import csv
import io
import json
import os
import shutil
import tempfile
import unittest

from agent import cpu_summary as S
from tests.test_api import TOKEN, ApiCase

T0 = 1_800_000_000.0
RUN = "20270115T080000Z-D_iperf-x-abc123"
BASE, TRAFFIC = (T0, T0 + 10), (T0 + 20, T0 + 30)
WINDOWS = {"baseline": BASE, "traffic": TRAFFIC}
# cpu 0 and 1 on socket 0, cpu 2 and 3 (isolated) on socket 1
TOPOLOGY = {str(c): {"socket": c // 2, "core_id": c % 2, "siblings": str(c)} for c in range(4)}


def table(folder, name, rows):
    with open(os.path.join(folder, name + ".csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def sample(i):
    return {"t_utc": "", "t_offset_s": "%.4f" % (i + 1.0), "elapsed_s": "1.0"}


def make_run(root, threads=True, cpufreq=True, extra_threads=0, closed=True, name=RUN):
    """Samples 1 to 30 s after t0. Traffic doubles the du load from second 20 on."""
    folder = os.path.join(root, name)
    os.makedirs(folder)
    with open(os.path.join(folder, "manifest.json"), "w") as f:
        json.dump({"t0_epoch": T0, "config": {"node": "fake"},
                   "node": {"hostname": "fake", "topology": TOPOLOGY, "isolated": [3, 2]}}, f)
    if closed:
        with open(os.path.join(folder, "summary.json"), "w") as f:
            json.dump({"t_end_utc": "2027-01-15T08:01:00Z"}, f)
    cores, roles, freqs, thr = [], [], [], []
    for i in range(30):
        k = 2 if i >= 20 else 1
        busy = {0: 2.0, 1: 10.0, 2: 30.0 * k, 3: 60.0}
        for cpu, pct in busy.items():
            stale = cpu == 3
            cores.append(dict(sample(i), cpu=cpu, isolated=cpu >= 2,
                              idle_busy_pct="" if stale else pct, ps_busy_pct=pct))
            freqs.append(dict(sample(i), cpu=cpu, cur_freq_mhz=1000.0 + 1000 * cpu))
        roles += [dict(sample(i), role="cu", socket=0, cpu_pct=10.0),
                  dict(sample(i), role="du", socket=1, cpu_pct=90.0 * k)]
        for tid, comm, pct in ((1, "main_pool#0", 40.0 * k), (2, "ru_timing", 30.0), (3, "fh_rx", 10.0 * k),
                               (4, "L1_tx", 5.0), (5, "gtp", 5.0)):
            thr.append(dict(sample(i), role="du", tid=tid, comm=comm, cpu_pct=pct, socket=1))
        for n in range(extra_threads):
            thr.append(dict(sample(i), role="du", tid=100 + n, comm="worker_%02d" % n, cpu_pct=1.0, socket=1))
        thr.append(dict(sample(i), role="cu", tid=9, comm="cu_main", cpu_pct=10.0, socket=0))
    table(folder, "cores", cores)
    table(folder, "roles", roles)
    if cpufreq:
        table(folder, "cpufreq", freqs)
    if threads:
        table(folder, "threads", thr)
    return folder


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_answer_has_the_contract_shape_and_values(self):
        a = S.summarize(make_run(self.root), WINDOWS)
        self.assertEqual(set(a), {"agent_run_id", "node", "windows", "cores_per_package",
                                  "isolated_cores", "per_window", "reason"})
        self.assertEqual((a["agent_run_id"], a["node"], a["reason"]), (RUN, "fake", None))
        self.assertEqual(a["windows"], {"baseline": list(BASE), "traffic": list(TRAFFIC)})
        self.assertEqual(a["cores_per_package"], {"0": 2, "1": 2})
        self.assertEqual(a["isolated_cores"], [2, 3])
        base, traffic = a["per_window"]["baseline"], a["per_window"]["traffic"]
        self.assertEqual((base["samples"], traffic["samples"]), (10, 10))
        self.assertEqual(base["roles"], {"cu@0": 0.1, "du@1": 0.9})
        self.assertEqual(traffic["roles"], {"cu@0": 0.1, "du@1": 1.8})
        self.assertEqual(traffic["packages"], {
            "0": {"cores_over_5pct": 1.0, "cores_over_50pct": 0.0, "requested_freq_mhz_busy_cores": 2000.0},
            "1": {"cores_over_5pct": 2.0, "cores_over_50pct": 2.0, "requested_freq_mhz_busy_cores": 3500.0}})
        self.assertEqual(base["packages"]["1"]["cores_over_50pct"], 1.0)

    def test_thread_groups_follow_the_pipeline_prefixes(self):
        a = S.summarize(make_run(self.root), WINDOWS)
        traffic = a["per_window"]["traffic"]
        self.assertEqual(traffic["thread_groups"], {
            "cu@0": {"main_pool": 0.0, "ru": 0.0, "fh_poll": 0.0, "l1": 0.0, "other": 0.1},
            "du@1": {"main_pool": 0.8, "ru": 0.3, "fh_poll": 0.2, "l1": 0.05, "other": 0.05}})
        self.assertEqual(traffic["top_threads"][0], {"name": "cu_main", "role": "cu", "socket": 0, "cores": 0.1})
        self.assertEqual(traffic["top_threads"][1]["name"], "main_pool#0")
        self.assertEqual([S.thread_group(n) for n in ("main_pool#3", "ru_txrx_#0", "fh_poll", "L1_rx", "l1_x")],
                         ["main_pool", "ru", "fh_poll", "l1", "other"])

    def test_a_thread_missing_from_a_sample_counts_zero(self):
        folder = make_run(self.root)
        with open(os.path.join(folder, "threads.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        table(folder, "threads", [r for r in rows if not (r["comm"] == "gtp" and float(r["t_offset_s"]) > 25)])
        traffic = S.summarize(folder, WINDOWS)["per_window"]["traffic"]
        self.assertEqual(traffic["thread_groups"]["du@1"]["other"], 0.025)

    def test_top_threads_keep_ten_for_each_role(self):
        a = S.summarize(make_run(self.root, extra_threads=20), WINDOWS)
        top = a["per_window"]["traffic"]["top_threads"]
        self.assertEqual([sum(t["role"] == r for t in top) for r in ("cu", "du")], [1, 10])
        self.assertEqual([t["name"] for t in top[1:6]], ["main_pool#0", "ru_timing", "fh_rx", "L1_tx", "gtp"])

    def test_no_thread_file_gives_roles_and_null_thread_fields(self):
        a = S.summarize(make_run(self.root, threads=False), WINDOWS)
        for kind in S.KINDS:
            win = a["per_window"][kind]
            self.assertIsNone(win["thread_groups"])
            self.assertIsNone(win["top_threads"])
            self.assertTrue(win["roles"])
        self.assertEqual(a["reason"], "the run has no threads.csv")

    def test_no_cpufreq_file_gives_null_frequency(self):
        a = S.summarize(make_run(self.root, cpufreq=False), WINDOWS)
        self.assertIsNone(a["per_window"]["traffic"]["packages"]["1"]["requested_freq_mhz_busy_cores"])
        self.assertEqual(a["reason"], "the run has no cpufreq.csv")

    def test_a_window_without_samples_gives_a_reason(self):
        a = S.summarize(make_run(self.root), {"baseline": BASE, "traffic": (T0 + 100, T0 + 110)})
        self.assertEqual(a["per_window"]["traffic"]["samples"], 0)
        self.assertEqual(a["reason"], "no core samples in the traffic window; no thread samples in the traffic window")

    def test_bounds(self):
        folder = make_run(self.root)
        for windows, text in (({"baseline": BASE, "traffic": (T0, T0 + 3600.5)}, "longer than 1 hour"),
                              ({"baseline": (T0 + 5, T0), "traffic": TRAFFIC}, "must end after its start"),
                              ({"baseline": BASE}, "needs a start and an end")):
            with self.assertRaises(S.SummaryError) as e:
                S.summarize(folder, windows)
            self.assertEqual(e.exception.status, 422)
            self.assertIn(text, str(e.exception))
        S.summarize(folder, {"baseline": BASE, "traffic": (T0, T0 + 3600)})
        self.assertLess(len(json.dumps(S.summarize(make_run(self.root, extra_threads=40, name=RUN + "0"),
                                                   WINDOWS))), S.MAX_BYTES)

    def test_a_missing_required_file_is_refused(self):
        folder = make_run(self.root)
        os.remove(os.path.join(folder, "roles.csv"))
        with self.assertRaises(S.SummaryError) as e:
            S.summarize(folder, WINDOWS)
        self.assertEqual((e.exception.status, str(e.exception)), (422, "the run folder has no roles.csv"))

    def test_run_folder_states(self):
        make_run(self.root)
        self.assertEqual(S.run_folder(self.root, RUN), os.path.join(self.root, RUN))
        make_run(self.root, closed=False, name="20270115T090000Z-D_iperf-x-abc124")
        open(os.path.join(self.root, "20270115T100000Z-D_iperf-x-abc125.tar.gz"), "w").close()
        for run_id, status in (("20270115T090000Z-D_iperf-x-abc124", 409),
                               ("20270115T100000Z-D_iperf-x-abc125", 410),
                               ("20270115T110000Z-D_iperf-x-abc126", 404),
                               ("..", 404), ("../%s" % RUN, 404)):
            with self.assertRaises(S.SummaryError) as e:
                S.run_folder(self.root, run_id)
            self.assertEqual(e.exception.status, status, run_id)


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = S.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_prints_the_route_answer(self):
        folder = make_run(self.root)
        code, out, err = self.run_main([folder, "--baseline", str(BASE[0]), str(BASE[1]),
                                        "--traffic", str(TRAFFIC[0]), str(TRAFFIC[1])])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), S.summarize(folder, WINDOWS))

    def test_an_error_exits_2_with_one_line(self):
        folder = make_run(self.root)
        code, out, err = self.run_main([folder, "--baseline", str(T0), str(T0 + 4000),
                                        "--traffic", str(TRAFFIC[0]), str(TRAFFIC[1])])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "cpu_summary: the baseline window is longer than 1 hour\n")


class RouteTest(ApiCase):
    token = TOKEN

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        make_run(cls.node.runs)

    def get(self, path, token=TOKEN):
        return self.call("GET", path, headers={"Authorization": "Bearer " + token} if token else {})

    def path(self, run=RUN, **q):
        query = dict(baseline_start=BASE[0], baseline_end=BASE[1], traffic_start=TRAFFIC[0], traffic_end=TRAFFIC[1])
        query.update(q)
        return "/runs/%s/cpu-summary?%s" % (run, "&".join("%s=%s" % kv for kv in query.items()))

    def test_answer_with_token(self):
        status, b = self.get(self.path())
        self.assertEqual(status, 200, b)
        self.assertEqual(b, S.summarize(os.path.join(self.node.runs, RUN), WINDOWS))

    def test_token_is_required(self):
        self.assertEqual(self.get(self.path(), token=None)[0], 401)
        self.assertEqual(self.get(self.path(), token="wrong")[0], 401)

    def test_refusals(self):
        self.assertEqual(self.get(self.path(traffic_end=TRAFFIC[0] + 3601))[0], 422)
        self.assertEqual(self.get("/runs/%s/cpu-summary?baseline_start=1" % RUN)[0], 422)
        self.assertEqual(self.get(self.path(run="20270115T110000Z-D_iperf-x-abc126"))[0], 404)
        self.assertEqual(self.get("/runs/%s/cpu-summary/x" % RUN)[0], 404)
        self.assertEqual(self.call("POST", self.path(), headers={"Authorization": "Bearer " + TOKEN})[0], 405)

    def test_other_routes_are_unchanged(self):
        self.assertEqual(self.get("/catalog")[0], 200)
        self.assertEqual(self.call("POST", "/catalog", headers={"Authorization": "Bearer " + TOKEN})[0], 405)
        self.assertEqual(self.get("/nothing")[0], 404)


if __name__ == "__main__":
    unittest.main()
