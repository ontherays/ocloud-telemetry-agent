import json
import os
import shutil
import tarfile
import tempfile
import time
import unittest

from agent import retention as R

NOW = 1_800_000_000.0


class RetentionTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.n = 0

    def run_folder(self, days, size=1000, closed=True):
        self.n += 1
        start = NOW - days * R.DAY_S
        name = "%s-D_iperf-x-%06x" % (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(start)),
                                      self.n)
        folder = os.path.join(self.root, name)
        os.makedirs(folder)
        with open(os.path.join(folder, "power.csv"), "wb") as f:
            f.write(os.urandom(size))
        if closed:
            with open(os.path.join(folder, "summary.json"), "w") as f:
                json.dump({"t_end_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                      time.gmtime(start))}, f)
        return name

    def retention(self, max_mb=0, days=30, busy=lambda: False):
        return R.RunRetention(self.root, max_mb, days, busy, now=lambda: NOW)

    def names(self):
        return set(os.listdir(self.root))

    def test_only_old_closed_runs_are_compressed(self):
        old, young = self.run_folder(31), self.run_folder(29)
        active = self.run_folder(40, closed=False)
        with open(os.path.join(self.root, old, "power.csv"), "rb") as f:
            content = f.read()
        r = self.retention()
        self.assertTrue(r.run_pass())
        self.assertEqual(self.names(), {old + ".tar.gz", young, active})
        with tarfile.open(os.path.join(self.root, old + ".tar.gz")) as tar:
            self.assertEqual(tar.extractfile(old + "/power.csv").read(), content)
        s = r.status()
        self.assertEqual((s["runs"], s["archives"]), (2, 1))
        self.assertEqual([(a["action"], a["run"]) for a in s["actions"]],
                         [("compressed", old)])

    def test_the_oldest_archives_go_first_and_young_runs_stay(self):
        size = 400 * 1024
        a60, a50 = self.run_folder(60, size), self.run_folder(50, size)
        c20, c3 = self.run_folder(20, size), self.run_folder(3, size)
        active = self.run_folder(90, size, closed=False)
        self.retention(days=30).run_pass()
        self.assertEqual(self.names(), {a60 + ".tar.gz", a50 + ".tar.gz", c20, c3, active})
        r = self.retention(max_mb=1.7)
        r.run_pass()
        self.assertEqual(self.names(), {a50 + ".tar.gz", c20, c3, active})
        r = self.retention(max_mb=0.1)
        r.run_pass()
        self.assertEqual(self.names(), {c3, active})
        self.assertTrue(r.status()["above_limit"])
        self.assertEqual([a["run"] for a in r.status()["actions"]], [a50 + ".tar.gz", c20])

    def test_foreign_names_and_links_are_never_touched(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside, True)
        target = self.run_folder(99)
        os.rename(os.path.join(self.root, target), os.path.join(outside, target))
        os.symlink(os.path.join(outside, target), os.path.join(self.root, target))
        os.makedirs(os.path.join(self.root, "notes"))
        for name in ("notes/summary.json", "backup.tar.gz", "gnb.log"):
            path = os.path.join(self.root, name)
            with open(path, "w") as f:
                f.write("{}")
            os.utime(path, (0, 0))
        before = self.names()
        self.retention(max_mb=0.000001, days=1).run_pass()
        self.assertEqual(self.names(), before)
        self.assertTrue(os.path.exists(os.path.join(outside, target, "power.csv")))

    def test_nothing_happens_beside_an_active_run(self):
        old = self.run_folder(60)
        self.assertFalse(self.retention(busy=lambda: True).run_pass())
        self.assertEqual(self.names(), {old})

    def test_zero_disables_each_limit(self):
        old = self.run_folder(60, 2 * R.MB)
        self.assertFalse(self.retention(0, 0).enabled)
        self.retention(0, 0).run_pass()
        self.assertEqual(self.names(), {old})

    def test_interrupted_removal_is_finished(self):
        old = self.run_folder(60)
        folder = os.path.join(self.root, old)
        with tarfile.open(folder + ".tar.gz", "w:gz") as tar:
            tar.add(folder, arcname=old)
        os.remove(os.path.join(folder, "power.csv"))
        self.retention().run_pass()
        self.assertEqual(self.names(), {old + ".tar.gz"})
        with tarfile.open(folder + ".tar.gz") as tar:
            self.assertIn(old + "/power.csv", tar.getnames())

    def test_an_archive_that_differs_keeps_the_folder(self):
        old = self.run_folder(60)
        folder = os.path.join(self.root, old)
        with tarfile.open(folder + ".tar.gz", "w:gz") as tar:
            tar.add(folder, arcname=old)
        with open(os.path.join(folder, "power.csv"), "ab") as f:
            f.write(b"more")
        r = self.retention()
        r.run_pass()
        self.assertEqual(self.names(), {old, old + ".tar.gz"})
        self.assertEqual(r.status()["actions"][-1]["action"], "failed")
