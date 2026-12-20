"""One archived run: which rows it takes, and its files."""
import json

from .run import Run
from ..sinks.filesink import FileSink
from .rows import detailed_tables, idle_column, light_tables

ALWAYS = ("power", "cores")     # the completeness check needs them


class Archive:
    def __init__(self, root, run_id, label, meta, tables, thread_min_pct=0.0,
                 idle_states=()):
        self.run = Run(root, run_id, label, meta)
        self.sink = FileSink(self.run.dir, {"cores": [idle_column(n) for n in idle_states]})
        self.sink.ensure(*ALWAYS)
        self.tables = set(tables) | set(ALWAYS)
        self.thread_min_pct = thread_min_pct
        self.accept_from = self.run.t0_mono
        self.errors = []

    def note_error(self, text):
        if len(self.errors) < 50:
            self.errors.append(text)

    def _write(self, end, sample, tables):
        base = {k: sample[k] for k in ("t_utc", "elapsed_s") if k in sample}
        base["t_offset_s"] = round(end - self.run.t0_mono, 4)
        for table, rows in tables.items():
            if table in self.tables:
                self.sink.write(table, [dict(base, **r) for r in rows])

    def add_light(self, start, end, sample):
        """Take a sample only if all of it lies inside the run."""
        if start < self.accept_from:
            return
        self._write(end, sample, light_tables(sample["data"], self.thread_min_pct))

    def add_energy(self, start, end, sample):
        if start < self.accept_from:
            return
        self.add_light(start, end, sample)
        self.run.n_samples += 1

    def add_detailed(self, start, end, sample):
        if start >= self.accept_from:
            self._write(end, sample, detailed_tables(sample["data"]))

    def write_json(self, name, content):
        with open(self.run.path(name), "w") as f:
            json.dump(content, f, indent=2, default=str)

    def finish(self, min_samples, roles, extra=None):
        self.sink.close()
        return self.run.finalize(dict({
            "sampler_errors": self.errors,
            "completeness": self.run.completeness(
                min_samples=min_samples,
                requested_window_s=self.run.meta.get("window_s")),
            "roles_complete": roles.get("complete"),
            "roles_missing": roles.get("missing"),
            "roles_restarted": sorted(roles.get("churn") or {}),
        }, **(extra or {})))
