"""The agent: wires the parts, samples all the time, and runs one archive."""
import threading
import time

from .catalog import Catalog
from .collectors.cpufreq import CpuFreqThermalCollector
from .collectors.cpuidle import CpuIdleCollector
from .collectors.health import HealthCollector
from .collectors.numa import NumaCollector
from .collectors.perf import PerfCollector
from .collectors.procstat import ProcStatCollector
from .collectors.rapl import RaplCollector
from .collectors.redfish import RedfishCollector
from .collectors.threads import ThreadCollector
from .collectors.topology import TopologyCollector
from .collectors.uncore import UncoreCollector
from .core.run import new_run_id
from .cpu_summary import run_folder, summarize
from .retention import RunRetention
from .roles import RoleResolver
from .core.archive import Archive
from .sampling.detailed import DetailedWorker
from .sampling.energy import EnergySampler
from .sampling.grid import Grid
from .sampling.light import LightSampler
from .stack import StackRule
from .store import ActivityLog, CounterSeries
from .util import log
from .version import agent_version
from .window import COVERAGE_LIMIT, SHORT_INTERVALS, amounts, coverage, to_mono

DECLARING = (RaplCollector, ProcStatCollector, CpuIdleCollector, ThreadCollector,
             CpuFreqThermalCollector, HealthCollector, PerfCollector,
             UncoreCollector, RedfishCollector)


class RunConflict(RuntimeError):
    """The run cannot start or stop now (409)."""


class WindowError(ValueError):
    """The window cannot be answered (422)."""


class WindowTooOld(WindowError):
    """The window starts before the oldest sample (410)."""

    def __init__(self, oldest):
        super().__init__("the window starts before the oldest sample")
        self.oldest = oldest


def health_collector(cfg):
    return HealthCollector(
        ptp_domain=cfg.ptp_domain, ptp_sock=cfg.ptp_sock,
        ptp_client_dir=cfg.ptp_client_dir, gm_identity=cfg.ptp_gm_identity,
        fh_iface=cfg.fh_iface, fh_vf=cfg.fh_vf, interval=cfg.health_interval)


def cpu_socket_map(static):
    """cpu -> socket: the join key that turns per-thread work into per-socket work."""
    out = {}
    for cpu, v in (static.get("topology") or {}).items():
        try:
            out[int(cpu)] = v.get("socket")
        except (TypeError, ValueError):
            continue
    return out


class Agent:
    def __init__(self, cfg):
        self.cfg = cfg
        self.version = agent_version()
        self.started_mono = time.monotonic()
        self._lock = threading.Lock()       # start and stop of a run
        self._archive = None
        self._run_ids = []
        self._worker = None
        self.sampler_errors = 0
        topology = TopologyCollector()
        self.static = topology.static() if topology.available() else {}
        self.collectors, self.reasons = self._build_collectors()
        self.resolver = (self.collectors["threads"].resolver
                         if "threads" in self.collectors
                         else RoleResolver(cfg.roles, refresh_s=cfg.role_refresh_s))
        self.health = self.collectors.get("health")
        self.catalog = Catalog(DECLARING, self.reasons)
        self.stack_rule = StackRule(cfg.pmu_owner_comms, cfg.pmu_shared_comms,
                                    self.resolver)
        self._build_sampling()
        self.retention = RunRetention(cfg.runs_dir, cfg.runs_max_mb,
                                      cfg.runs_compress_after_days,
                                      busy=lambda: self._archive is not None)
        for name, why in sorted(self.reasons.items()):
            log("collector %-9s SKIPPED: %s" % (name, why))
        log("version %s, node %s, sampling: %s"
            % (self.version, cfg.node, ", ".join(self.active_collectors()) or "nothing"))

    # -------------------------------------------------------------- wiring
    def _build_collectors(self):
        """({name: usable collector}, {name: reason})"""
        cfg = self.cfg
        isolated = self.static.get("isolated", [])
        wanted = [
            (RaplCollector.name, True, lambda: RaplCollector(cfg.powercap_root)),
            (ProcStatCollector.name, True, ProcStatCollector),
            (CpuIdleCollector.name, True, CpuIdleCollector),
            (ThreadCollector.name, cfg.enable_threads or "ENABLE_THREADS is off",
             lambda: ThreadCollector(roles=cfg.roles,
                                     cpu_socket=cpu_socket_map(self.static),
                                     refresh_s=cfg.role_refresh_s)),
            (CpuFreqThermalCollector.name, cfg.enable_cpufreq or "ENABLE_CPUFREQ is off",
             CpuFreqThermalCollector),
            (NumaCollector.name, cfg.enable_numa or "ENABLE_NUMA is off",
             lambda: NumaCollector(watch_pci=cfg.watch_pci)),
            (HealthCollector.name, cfg.enable_health or "ENABLE_HEALTH is off",
             lambda: health_collector(cfg)),
            (PerfCollector.name, cfg.enable_perf or "ENABLE_PERF is off",
             lambda: PerfCollector(cpus=isolated)),
            (UncoreCollector.name, cfg.enable_uncore or "ENABLE_UNCORE is off",
             lambda: UncoreCollector(window=cfg.uncore_window, target_cpus=isolated,
                                     enable_probe=cfg.uncore_probe)),
            (RedfishCollector.name, bool(cfg.redfish_url) or "REDFISH_URL is not set",
             lambda: RedfishCollector(cfg.redfish_url, cfg.redfish_user,
                                      cfg.redfish_pass, cfg.redfish_chassis,
                                      verify=cfg.redfish_verify_tls,
                                      ca_file=cfg.redfish_ca_file)),
        ]
        usable, reasons = {}, {}
        for name, enabled, make in wanted:
            if enabled is not True:
                reasons[name] = enabled
                continue
            try:
                collector = make()
                if collector.available():
                    usable[name] = collector
                else:
                    reasons[name] = collector.unavailable_reason()
            except Exception as e:
                reasons[name] = repr(e)
        if not isolated:
            reasons["hw.cstate"] = "no isolated CPUs"
        return usable, reasons

    def _build_sampling(self):
        entries = int(self.cfg.retention_s / self.cfg.interval) + 1
        self.energy_series = CounterSeries(entries)
        self.role_series = CounterSeries(entries)
        self.detailed_log = ActivityLog()
        self.grid = Grid(self.cfg.interval)
        self.samplers = []
        if "rapl" in self.collectors:
            self.samplers.append(EnergySampler(
                self.collectors["rapl"], self.energy_series, self.grid,
                lambda *s: self._to_archive("add_energy", s)))
        self.light = LightSampler(self.collectors.get("threads"), self.role_series,
                                  self.grid, lambda *s: self._to_archive("add_light", s))
        self.samplers.append(self.light)
        for s in self.samplers:
            s.on_error = self._sampling_error

    def _to_archive(self, method, sample):
        archive = self._archive
        if archive:
            getattr(archive, method)(*sample)

    def _sampling_error(self, text):
        self.sampler_errors += 1
        archive = self._archive
        if archive:
            archive.note_error(text)
        else:
            log("WARN: %s" % text)

    def start_sampling(self):
        for s in self.samplers:
            s.start()

    def stop_sampling(self):
        for s in self.samplers:
            s.stop()

    # ---------------------------------------------------------------- state
    def active_collectors(self):
        """Only what samples now. ETHOS looks here for an active PMU collector."""
        names = [n for n in ("rapl", "threads") if n in self.collectors]
        names += [c.name for c in self.light.run_collectors]
        worker = self._worker
        if worker and worker.is_alive():
            names += [c.name for c in (worker.perf, worker.uncore) if c]
        return names

    def roles_report(self):
        return self.resolver.report()

    def healthz(self):
        return {"ok": True, "ts": time.time(), "version": self.version,
                "node": self.cfg.node,
                "uptime_s": round(time.monotonic() - self.started_mono, 1),
                "auth_required": self.cfg.auth_required}

    def status(self):
        archive = self._archive
        run = archive.run if archive else None
        return {
            "active": run is not None,
            "run_id": run.run_id if run else None,
            "label": run.label if run else None,
            "offset_s": round(run.offset(), 2) if run else None,
            "n_samples": run.n_samples if run else 0,
            "measurements": list(self._run_ids) if run else [],
            "collectors": self.active_collectors(),
            "skipped": self.reasons,
            "roles": self.roles_report(),
            "health": self.health.check().get("ok") if self.health else None,
        }

    def health_report(self):
        """The node checks and the run retention. ok speaks for the checks only."""
        report = dict(self.health.check()) if self.health else {}
        report["run_retention"] = self.retention.status()
        return report

    def catalog_report(self):
        return {"contract_version": 1, "node": self.cfg.node,
                "clock_source": self.cfg.clock_source,
                "measurements": self.catalog.entries(self.stack_rule.refusal())}

    # ------------------------------------------------------------------ run
    def start(self, label, meta=None, measurements=None):
        """Archive a run. Without measurements: every light ID of this node."""
        meta = meta or {}
        if measurements is None:
            ids = self.catalog.light_available()
        else:
            ids = list(dict.fromkeys(measurements))
            self.catalog.check(ids)
        with self._lock:
            if self._archive:
                raise RunConflict("run %s already active" % self._archive.run.run_id)
            worker = self._detailed_worker(ids, meta)
            self.resolver.begin_run()
            tables = [t for i in ids for t in self.catalog.by_id[i].tables]
            archive = Archive(self.cfg.runs_dir, new_run_id(label), label, meta,
                              tables, self.cfg.thread_min_pct, self._idle_states())
            run_collectors = self._light_collectors(ids)
            self._describe(archive, ids, run_collectors, worker)
            self._run_ids = ids
            self.light.run_collectors = run_collectors
            archive.accept_from = time.monotonic()
            self._archive = archive
            if worker:
                self._worker = worker
                worker.start()
            log("run started: %s (label=%s)" % (archive.run.run_id, label))
            return {"run_id": archive.run.run_id, "dir": archive.run.dir,
                    "measurements": ids}

    def _idle_states(self):
        idle = self.collectors.get("cpuidle")
        return [s["name"] for s in idle.static()["states"]] if idle else []

    def _light_collectors(self, ids):
        """Collectors that sample only during a run. cores.csv is in every run."""
        names = {self.catalog.collector_of[i] for i in ids} | {"cpuidle", "procstat"}
        return tuple(self.collectors[n] for n in ("cpuidle", "procstat", "cpufreq", "redfish")
                     if n in names and n in self.collectors)

    def _detailed_worker(self, ids, meta):
        detailed = self.catalog.detailed(ids)
        if not detailed:
            return None
        if self._worker and self._worker.is_alive():
            self._worker.join(timeout=10)    # the last window of the run before
        why = self.stack_rule.refusal(meta.get("stack"))
        if why:
            raise RunConflict("%s refused: %s" % (", ".join(detailed), why))
        names = {self.catalog.collector_of[i] for i in detailed}
        for name in sorted(names):
            why = self.collectors[name].probe()
            if why:
                raise RunConflict("%s refused: %s" % (name, why))
        perf = self.collectors["perf"] if "perf" in names else None
        uncore = self.collectors["uncore"] if "uncore" in names else None
        return DetailedWorker(
            perf, uncore, detailed, self.cfg.perf_window, self.stack_rule.refusal,
            self.detailed_log, lambda *s: self._to_archive("add_detailed", s),
            self._sampling_error)

    def _describe(self, archive, ids, run_collectors, worker):
        """Write the manifest and the health record."""
        run, roles = archive.run, self.roles_report()
        static = dict(self.static)
        for key, name in (("threads", "threads"), ("rapl", "rapl"), ("numa", "numa"),
                          ("cpufreq_thermal", "cpufreq"), ("uncore", "uncore")):
            c = self.collectors.get(name)
            static[key] = c.static() if c else {}
        active = [n for n in ("rapl", "threads", "numa") if n in self.collectors]
        active += [c.name for c in run_collectors]
        if worker:
            active += [c.name for c in (worker.perf, worker.uncore) if c]
        run.write_manifest(static, {
            "agent_version": self.version,
            "config": self.cfg.as_dict(),
            "measurements": ids,
            "collectors_active": active,
            "collectors_skipped": self.reasons,
            "roles": roles,
        })
        if not roles.get("complete"):
            log("WARN: roles incomplete, missing %s - per-role attribution "
                "will be partial" % (roles.get("missing"),))
        if self.health and "health.ptp_vf" in ids:
            try:
                archive.write_json("health.json", self.health.check(force=True))
            except Exception as e:
                log("health record failed: %r" % e)

    def stop(self):
        """End the run. Does not wait for a running perf window."""
        with self._lock:
            archive = self._archive
            if not archive:
                raise RunConflict("no active run")
            self._archive = None
            self.light.run_collectors = ()
            worker = self._worker
            extra = {"measurements": self._run_ids}
            if worker:
                worker.stop()
                extra["detailed_stopped"] = worker.refused
            summary = archive.finish(self.cfg.min_samples, self.roles_report(), extra)
        log("run stopped: %s (%d samples)" % (summary["run_id"], summary["n_samples"]))
        return summary

    # --------------------------------------------------------------- window
    def cpu_summary(self, run_id, windows):
        """CPU summary of a closed run, from its folder (agent/cpu_summary.py)."""
        return summarize(run_folder(self.cfg.runs_dir, run_id), windows, run_id)

    def window(self, start, end, ids):
        """Energy and role CPU between two wall times."""
        self.catalog.check(ids)
        for i in ids:
            if not self.catalog.by_id[i].window_query:
                raise WindowError("measurement %s has no window query" % i)
        if not ids:
            raise WindowError("no measurement named")
        if end <= start:
            raise WindowError("to must be after from")
        interval = self.cfg.interval
        if end > time.time() + interval:
            raise WindowError("to is in the future")
        out = {"contract_version": 1, "node": self.cfg.node, "from": start, "to": end,
               "duration_s": round(end - start, 6)}
        flags = set()
        if end - start < SHORT_INTERVALS * interval:
            flags.add("short_window")
        energy_ids = [i for i in ids if self.catalog.collector_of[i] == "rapl"]
        if energy_ids:
            result, span = self._amounts(self.energy_series, start, end, flags)
            covered = coverage(result, start, end)
            out.update(energy=self._energy_rows(result, energy_ids),
                       samples=result.samples, coverage=round(covered, 4))
            if covered < COVERAGE_LIMIT:
                flags.add("low_coverage")
        if "cpu.role_socket" in ids:
            result, span = self._amounts(self.role_series, start, end, flags)
            covered = coverage(result, start, end)
            out.update(roles=self._role_rows(result), role_coverage=round(covered, 4))
            if covered < COVERAGE_LIMIT:
                flags.add("low_role_coverage")
            if self._role_missing(result):
                flags.add("role_missing")
            if any(span[0] <= t <= span[1] for t, _ in list(self.resolver.changes)):
                flags.add("role_changed")
        if self.detailed_log.overlaps(*span):
            flags.add("detailed_active")
        out["quality"] = sorted(flags)
        return out

    def _amounts(self, series, start, end, flags):
        series.wait_for(end, timeout=2 * self.cfg.interval + 0.5)
        oldest = series.span()
        if oldest is None or start < oldest[0]:
            raise WindowTooOld(oldest[0] if oldest else None)
        entries = series.copy()
        a = to_mono(entries, start)
        b = a + (end - start)
        result = amounts(entries, a, b, self.cfg.interval)
        if result.clock_step:
            flags.add("clock_step")
        return result, (a, b)

    def _energy_rows(self, result, ids):
        rows = []
        if not result.covered_s:
            return rows
        domains = self.collectors["rapl"].domains
        for key in sorted(result.totals):
            d = domains[key]
            mid = "energy.%s" % d["name"].split("-")[0]
            if mid in ids:
                joules = result.totals[key]
                rows.append({"id": mid, "socket": d["socket"], "domain": d["name"],
                             "energy_j": round(joules, 4),
                             "mean_w": round(joules / result.covered_s, 4)})
        return rows

    @staticmethod
    def _role_rows(result):
        if not result.covered_s:
            return []
        rows = [{"id": "cpu.role_socket", "role": key[1], "socket": key[2],
                 "cpu_pct": round(100.0 * seconds / result.covered_s, 3)}
                for key, seconds in result.totals.items()
                if key[0] == "cpu" and seconds > 0]
        return sorted(rows, key=lambda r: (r["role"], str(r["socket"])))

    def _role_missing(self, result):
        required = [s.name for s in self.cfg.roles if s.required]
        present = lambda r: (result.totals.get(("present", r), 0.0)
                             >= COVERAGE_LIMIT * result.covered_s > 0)
        if required:
            return not all(present(r) for r in required)
        return not any(present(s.name) for s in self.cfg.roles)
