"""A node in a temporary folder: RAPL files that grow, and a config for it."""
import os
import shutil
import tempfile
import threading
import time

from agent.config import Config

WATTS = {"intel-rapl:0": ("package-0", 60.0), "intel-rapl:0:0": ("dram", 5.0),
         "intel-rapl:1": ("package-1", 100.0), "intel-rapl:1:0": ("dram", 7.0)}
MAX_UJ = 262143328850


class FakeNode:
    def __init__(self, **settings):
        self.root = tempfile.mkdtemp()
        self.powercap = os.path.join(self.root, "powercap")
        self.runs = os.path.join(self.root, "runs")
        for entry, (name, _) in WATTS.items():
            folder = os.path.join(self.powercap, entry)
            os.makedirs(folder)
            self._write(entry, "name", name)
            self._write(entry, "max_energy_range_uj", MAX_UJ)
        self._t0 = time.monotonic()
        self.update()
        self._halt = threading.Event()
        self._thread = threading.Thread(target=self._grow, daemon=True)
        self._thread.start()
        env = {"NODE_NAME": "fake", "POWERCAP_ROOT": self.powercap,
               "RUNS_DIR": self.runs, "SAMPLE_INTERVAL": "0.2",
               "GNB_COMM": "no-such-gnb", "ROLE_REFRESH_S": "0",
               "AUTH_REQUIRED": "false"}
        env.update(settings)
        self.config = Config(env)

    def _write(self, entry, name, value):
        path = os.path.join(self.powercap, entry, name)
        with open(path + ".new", "w") as f:
            f.write("%s\n" % value)
        os.replace(path + ".new", path)

    def update(self):
        # close to the counter maximum, so that the counters wrap in the test
        for entry, (_, watts) in WATTS.items():
            uj = MAX_UJ - 50_000_000 + int((time.monotonic() - self._t0) * watts * 1e6)
            self._write(entry, "energy_uj", uj % MAX_UJ)

    def _grow(self):
        while not self._halt.wait(0.005):
            self.update()

    def close(self):
        self._halt.set()
        self._thread.join()
        shutil.rmtree(self.root, ignore_errors=True)
