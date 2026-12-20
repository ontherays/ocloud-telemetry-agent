"""Append-only CSV per run. Authoritative dataset.

Files, not InfluxDB, are the thesis record: no silent drops when a network path
hiccups, immutable per run, and still readable in two years. Long format, one
row per (sample, entity), which pandas reads directly.

Never load-and-rewrite (the predecessor did load_workbook/save every batch,
making measurement overhead grow with run length). Open once, append, flush.
"""
import csv
import os
import threading

SCHEMAS = {
    "cores": ["t_utc", "t_offset_s", "elapsed_s", "cpu", "isolated",
              "idle_total_s", "idle_busy_pct", "idle_stale",
              "ps_busy_pct", "ps_user", "ps_system", "ps_irq", "ps_softirq",
              "ps_iowait", "ps_steal"],
    "power": ["t_utc", "t_offset_s", "elapsed_s", "domain", "name", "socket",
              "joules", "watts", "wrapped"],
    "threads": ["t_utc", "t_offset_s", "elapsed_s", "role", "pid", "tid", "comm",
                "cpu_pct", "last_cpu", "socket", "migrated", "allowed"],
    # per (sample, role, socket): the join key between occupancy and RAPL, and
    # the reason a disaggregated gNB's socket-0 cost can be attributed at all.
    "roles": ["t_utc", "t_offset_s", "elapsed_s", "role", "socket", "n_procs",
              "n_threads", "cpu_pct", "restarted"],
    "perf": ["t_utc", "t_offset_s", "window_s", "ipc", "mpki",
             "instructions", "cycles", "cache_misses", "context_switches",
             "cpu_migrations"],
    "redfish": ["t_utc", "t_offset_s", "elapsed_s", "watts", "avg_watts",
                "capacity_watts", "joules"],
    "cpufreq": ["t_utc", "t_offset_s", "elapsed_s", "cpu", "cur_freq_mhz"],
    "thermal": ["t_utc", "t_offset_s", "elapsed_s", "zone", "type", "temp_c"],
    "freq_delivered": ["t_utc", "t_offset_s", "window_s", "aperf", "mperf",
                       "tsc", "delivered_ratio"],
    "cstate_hw": ["t_utc", "t_offset_s", "window_s", "c1_residency",
                  "c6_residency"],
    "membw_socket": ["t_utc", "t_offset_s", "window_s", "socket",
                     "read_mib", "write_mib", "total_mib"],
}


class FileSink:
    def __init__(self, run_dir, extra_columns=None):
        """extra_columns: {table: names} that depend on the node, at the line end."""
        self.dir = run_dir
        self.extra_columns = extra_columns or {}
        self._fh = {}
        self._w = {}
        self._lock = threading.Lock()   # each sampling thread writes
        self._closed = False

    def _writer(self, table):
        if table in self._w:
            return self._w[table]
        path = os.path.join(self.dir, "%s.csv" % table)
        new = not os.path.exists(path)
        fh = open(path, "a", newline="")
        columns = SCHEMAS[table] + list(self.extra_columns.get(table, ()))
        w = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        if new:
            w.writeheader()
        self._fh[table] = fh
        self._w[table] = w
        return w

    def ensure(self, *tables):
        """Create header-only files up front.

        Without this, a table that never receives a row is simply absent, so
        "the collector produced nothing" is indistinguishable from "the run was
        never started". One 2026-08-27 run directory holds a manifest and no CSVs
        at all, and was still counted as a run.
        """
        for t in tables:
            if t in SCHEMAS:
                self._writer(t)

    def write(self, table, rows):
        if not rows:
            return
        with self._lock:
            if self._closed:
                return          # a late row never opens a file again
            w = self._writer(table)
            for r in rows:
                w.writerow(r)
            self._fh[table].flush()

    def close(self):
        with self._lock:
            self._closed = True
            for fh in self._fh.values():
                try:
                    fh.close()
                except OSError:
                    pass
            self._fh.clear()
            self._w.clear()
