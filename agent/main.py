"""Agent entrypoint.

Two modes:
    python3 -m agent.main serve            # long-running, REST-driven (DaemonSet)
    python3 -m agent.main once --label X   # one-shot A/B baseline, no Flask

The one-shot mode exists so the A/B protocol can run before the DaemonSet is
deployed, using exactly the same collectors as the served mode. Same instrument,
same numbers.
"""
import argparse
import json
import os
import sys
import threading
import time

from .config import Config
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
from .core.run import Run, new_run_id
from .core.sampler import Sampler
from .roles import RoleResolver
from .sinks.filesink import FileSink
from .util import utc_now


def log(msg):
    # stderr, not stdout: stdout carries the run summary JSON that capture.sh
    # parses for the run_id. A log line on stdout corrupts it.
    print("[%s] %s" % (utc_now(), msg), file=sys.stderr, flush=True)


def cpu_socket_map(static):
    """cpu -> socket, from the topology already collected for the manifest.

    This is the join key that turns per-thread work into per-SOCKET work, which
    is what a CU+DU split needs: the DU on socket 1 and the CU-UP on socket 0
    are two different RAPL domains.
    """
    out = {}
    for cpu, v in (static.get("topology") or {}).items():
        try:
            out[int(cpu)] = v.get("socket")
        except (TypeError, ValueError):
            continue
    return out


def build(cfg):
    topo = TopologyCollector()
    static = topo.static() if topo.available() else {}
    isolated = static.get("isolated", [])

    cols = [CpuIdleCollector(), ProcStatCollector(), RaplCollector()]
    if cfg.enable_threads:
        cols.append(ThreadCollector(roles=cfg.roles,
                                    cpu_socket=cpu_socket_map(static),
                                    refresh_s=cfg.role_refresh_s))
    if cfg.enable_cpufreq:
        cols.append(CpuFreqThermalCollector())
    if cfg.enable_numa:
        cols.append(NumaCollector(watch_pci=cfg.watch_pci))
    if cfg.redfish_url:
        cols.append(RedfishCollector(cfg.redfish_url, cfg.redfish_user,
                                     cfg.redfish_pass, cfg.redfish_chassis))

    avail, skipped = [], {}
    for c in cols:
        try:
            ok = c.available()
        except Exception as e:
            ok, reason = False, repr(e)
        else:
            reason = "" if ok else c.unavailable_reason()
        if ok:
            avail.append(c)
        else:
            skipped[c.name] = reason
            if not c.optional:
                log("WARN: required collector %s unavailable: %s" % (c.name, reason))

    perf = None
    if cfg.enable_perf and isolated:
        p = PerfCollector(cpus=isolated)
        if p.available():
            perf = p
        else:
            skipped["perf"] = p.unavailable_reason()

    uncore = None
    if cfg.enable_uncore:
        u = UncoreCollector(window=cfg.uncore_window, target_cpus=isolated,
                            enable_probe=cfg.uncore_probe)
        if u.available():
            uncore = u
        else:
            skipped["uncore"] = u.unavailable_reason()

    return topo, static, avail, perf, uncore, skipped


class Agent:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.run = None
        self.sink = None
        self.sampler = None
        (self.topo, self.static, self.collectors, self.perf, self.uncore,
         self.skipped) = build(cfg)
        # The resolver survives even when the thread collector is dropped as
        # unavailable, so a run with no workload still reports WHICH roles are
        # missing rather than saying nothing at all.
        tc = next((c for c in self.collectors if c.name == "threads"), None)
        self.resolver = tc.resolver if tc else RoleResolver(
            cfg.roles, refresh_s=cfg.role_refresh_s)
        self.health = HealthCollector(interval=cfg.health_interval) if cfg.enable_health else None
        for k, v in self.skipped.items():
            log("collector %-9s SKIPPED: %s" % (k, v))
        log("collectors active: %s%s%s"
            % (", ".join(c.name for c in self.collectors),
               " + perf" if self.perf else "",
               " + uncore" if self.uncore else ""))

    # ---------------------------------------------------------------- rows
    @staticmethod
    def _core_rows(s):
        idle = {r["cpu"]: r for r in s["data"].get("cpuidle", {}).get("cores", [])}
        ps = {r["cpu"]: r for r in s["data"].get("procstat", {}).get("cores", [])}
        rows = []
        for cpu in sorted(set(idle) | set(ps)):
            i, p = idle.get(cpu, {}), ps.get(cpu, {})
            rows.append({
                "cpu": cpu,
                "isolated": i.get("isolated"),
                "idle_total_s": i.get("idle_total_s"),
                "idle_busy_pct": i.get("busy_pct"),
                "idle_stale": i.get("stale"),
                "ps_busy_pct": p.get("busy_pct"),
                "ps_user": p.get("user"), "ps_system": p.get("system"),
                "ps_irq": p.get("irq"), "ps_softirq": p.get("softirq"),
                "ps_iowait": p.get("iowait"), "ps_steal": p.get("steal"),
            })
        return rows

    def _on_sample(self, s):
        with self.lock:
            run, sink = self.run, self.sink
        if not run or not sink:
            return
        base = {"t_utc": s["t_utc"], "t_offset_s": round(run.offset(), 4),
                "elapsed_s": s["elapsed_s"]}

        sink.write("cores", [dict(base, **r) for r in self._core_rows(s)])
        sink.write("power", [dict(base, **r)
                             for r in s["data"].get("rapl", {}).get("domains", [])])

        thr = s["data"].get("threads", {})
        th = thr.get("threads", [])
        if self.cfg.thread_min_pct > 0:
            th = [t for t in th if t["cpu_pct"] >= self.cfg.thread_min_pct]
        sink.write("threads", [dict(base, **t) for t in th])
        # per (role, socket): never filtered by thread_min_pct -- the aggregate
        # must account for all of a role's work, including its quiet threads.
        sink.write("roles", [dict(base, **r) for r in thr.get("by_role", [])])

        rf = s["data"].get("redfish") or {}
        if rf and "error" not in rf:
            sink.write("redfish", [dict(base, **rf)])

        cf = s["data"].get("cpufreq") or {}
        if cf:
            sink.write("cpufreq", [dict(base, **r) for r in cf.get("cores", [])])
            sink.write("thermal", [dict(base, **r) for r in cf.get("thermal", [])])

        pf = s["data"].get("perf") or {}
        if pf and "error" not in pf:
            raw = pf.get("raw", {})
            sink.write("perf", [{
                "t_utc": s["t_utc"], "t_offset_s": round(run.offset(), 4),
                "window_s": pf.get("window_s"),
                "ipc": pf.get("ipc"), "mpki": pf.get("mpki"),
                "instructions": raw.get("instructions"), "cycles": raw.get("cycles"),
                "cache_misses": raw.get("cache-misses"),
                "context_switches": raw.get("context-switches"),
                "cpu_migrations": raw.get("cpu-migrations"),
            }])
        uc = s["data"].get("uncore") or {}
        if uc and "error" not in uc:
            w = uc.get("window_s")
            b2 = {"t_utc": s["t_utc"], "t_offset_s": round(run.offset(), 4),
                  "window_s": w}
            fr = uc.get("freq") or {}
            if fr:
                sink.write("freq_delivered", [dict(b2, **{
                    "aperf": fr.get("aperf"), "mperf": fr.get("mperf"),
                    "tsc": fr.get("tsc"),
                    "delivered_ratio": fr.get("delivered_ratio")})])
            cs = uc.get("cstate") or {}
            if cs:
                sink.write("cstate_hw", [dict(b2, **{
                    "c1_residency": cs.get("c1_residency"),
                    "c6_residency": cs.get("c6_residency")})])
            mb = uc.get("mem_bw") or {}
            soc_rows = []
            for sock, v in (mb.get("per_socket") or {}).items():
                soc_rows.append(dict(b2, socket=sock,
                                     read_mib=v.get("read_mib"),
                                     write_mib=v.get("write_mib"),
                                     total_mib=v.get("total_mib")))
            sink.write("membw_socket", soc_rows)

        run.n_samples += 1

    # ---------------------------------------------------------------- api
    def roles_report(self):
        r = self.resolver.report()
        r["deployment"] = self.cfg.deployment
        return r

    def start(self, label, meta=None):
        with self.lock:
            if self.run and not self.run.stopped:
                raise RuntimeError("run %s already active" % self.run.run_id)
            rid = new_run_id(label)
            run = Run(self.cfg.runs_dir, rid, label, meta)
            sink = FileSink(run.dir)

            archived = run.archive(self.cfg.gnb_config_path, "gnb-config.yml")
            sink.ensure("power", "cores")
            static = dict(self.static)
            static["threads"] = next(
                (c.static() for c in self.collectors if c.name == "threads"), {})
            static["rapl"] = next(
                (c.static() for c in self.collectors if c.name == "rapl"), {})
            static["numa"] = next(
                (c.static() for c in self.collectors if c.name == "numa"), {})
            static["cpufreq_thermal"] = next(
                (c.static() for c in self.collectors if c.name == "cpufreq"), {})
            static["uncore"] = self.uncore.static() if self.uncore else {}
            roles = self.roles_report()
            run.write_manifest(static, {
                "config": self.cfg.as_dict(),
                "collectors_active": [c.name for c in self.collectors]
                                     + (["perf"] if self.perf else [])
                                     + (["uncore"] if self.uncore else []),
                "collectors_skipped": self.skipped,
                "gnb_config_archived": bool(archived),
                "gnb_config_source": self.cfg.gnb_config_path,
                "roles": roles,
            })
            if not roles.get("complete"):
                log("WARN: roles incomplete, missing %s - per-role attribution "
                    "will be partial" % (roles.get("missing"),))
            if not archived:
                log("WARN: no gnb-config.yml at %s - run is NOT reproducible"
                    % self.cfg.gnb_config_path)
            if self.health:
                try:
                    import json as _json
                    with open(run.path("health.json"), "w") as _f:
                        _json.dump(self.health.check(force=True), _f, indent=2, default=str)
                except Exception as _e:
                    log("health snapshot failed: %r" % _e)

            self.run, self.sink = run, sink
            self.sampler = Sampler(self.collectors, self.cfg.interval,
                                   self._on_sample, self.perf, self.cfg.perf_window,
                                   self.uncore)
            self.sampler.start()
            log("run started: %s (label=%s)" % (rid, label))
            return {"run_id": rid, "dir": run.dir,
                    "gnb_config_archived": bool(archived)}

    def stop(self):
        with self.lock:
            if not self.run or self.run.stopped:
                raise RuntimeError("no active run")
            self.sampler.stop()
            sampler, run, sink = self.sampler, self.run, self.sink
        sampler.join(timeout=self.cfg.interval * 3 + 5)
        sink.close()
        roles = self.roles_report()
        summary = run.finalize({
            "sampler_errors": sampler.errors[:50],
            "completeness": run.completeness(
                min_samples=self.cfg.min_samples,
                requested_window_s=(run.meta or {}).get("window_s")),
            "roles_complete": roles.get("complete"),
            "roles_missing": roles.get("missing"),
            "roles_restarted": sorted(roles.get("churn") or {}),
        })
        with self.lock:
            self.run, self.sink, self.sampler = None, None, None
        log("run stopped: %s (%d samples)" % (summary["run_id"],
                                              summary["n_samples"]))
        return summary

    def status(self):
        with self.lock:
            r = self.run
            return {
                "active": bool(r and not r.stopped),
                "run_id": r.run_id if r else None,
                "label": r.label if r else None,
                "offset_s": round(r.offset(), 2) if r else None,
                "n_samples": r.n_samples if r else 0,
                "collectors": [c.name for c in self.collectors]
                              + (["perf"] if self.perf else [])
                              + (["uncore"] if self.uncore else []),
                "skipped": self.skipped,
                "roles": self.roles_report(),
                "health": (self.health.check().get("ok") if self.health else None),
            }


def cmd_once(cfg, args):
    meta = {"mode": "once", "window_s": args.window}
    if args.meta:
        try:
            extra = json.loads(args.meta)
        except ValueError as e:
            print("--meta is not valid JSON: %s" % e, file=sys.stderr)
            return 2
        if not isinstance(extra, dict):
            print("--meta must be a JSON object", file=sys.stderr)
            return 2
        meta.update(extra)
    if args.min_samples is not None:
        cfg.min_samples = args.min_samples

    agent = Agent(cfg)
    agent.start(args.label, meta)
    time.sleep(args.window)
    s = agent.stop()
    d = os.path.join(cfg.runs_dir, s["run_id"])
    print(json.dumps(s, indent=2, default=str))
    print("\nrun dir: %s" % d, file=sys.stderr)
    for f in sorted(os.listdir(d)):
        print("  %s" % f, file=sys.stderr)

    comp = s.get("completeness") or {}
    if not comp.get("ok"):
        log("INCOMPLETE run %s: %s" % (s["run_id"], "; ".join(comp.get("reasons", []))))
    # Off by default so ad-hoc `agent.once` is unaffected; capture.sh turns it on.
    if args.require_complete and not comp.get("ok"):
        return 1
    if args.require_roles and not s.get("roles_complete"):
        log("MISSING roles: %s" % (s.get("roles_missing"),))
        return 1
    return 0


def cmd_roles(cfg, args):
    """Resolve the declared roles and say what is running. Exit 1 if a required
    role is absent, so capture.sh can gate a rung on the RIGHT set of processes
    instead of the monolithic 'one gnb process' assumption."""
    resolver = RoleResolver(cfg.roles, refresh_s=0.0)   # resolve only, no sampling
    report = resolver.report()
    report["deployment"] = cfg.deployment
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print("deployment: %s" % report["deployment"])
        for name, v in sorted(report["resolved"].items()):
            print("  %-8s %-9s pids=%-18s %s"
                  % (name, "OK" if v["ok"] else "MISSING",
                     ",".join(str(p) for p in v["pids"]) or "-", v["why"]))
            for cl in v["cmdlines"][:2]:
                print("           %s" % cl[:100])
        if report["churn"]:
            print("  churn: %s" % report["churn"])
    return 0 if report["complete"] else 1


def cmd_health(cfg, args):
    from .collectors.health import HealthCollector
    import json
    h = HealthCollector(interval=0)
    r = h.check(force=True)
    print(json.dumps(r, indent=2, default=str))
    return 0 if r['ok'] else 1


def cmd_serve(cfg, args):
    from .api.rest import serve
    return serve(Agent(cfg), cfg)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ocloud-telemetry-agent")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="long-running REST-driven agent")
    s.set_defaults(fn=cmd_serve)

    o = sub.add_parser("once", help="one-shot timed capture")
    o.add_argument("--label", required=True)
    o.add_argument("--window", type=float, default=30.0)
    o.add_argument("--meta", default="",
                   help="JSON object recorded verbatim in the manifest "
                        "(stack, deployment, rung, replicate, offered_rate ...)")
    o.add_argument("--require-complete", action="store_true",
                   help="exit 1 if the run produced no usable data")
    o.add_argument("--require-roles", action="store_true",
                   help="exit 1 if a required role was not running")
    o.add_argument("--min-samples", type=int, default=None)
    o.set_defaults(fn=cmd_once)

    r = sub.add_parser("roles", help="resolve declared roles; exit 1 if incomplete")
    r.add_argument("--json", action="store_true")
    r.set_defaults(fn=cmd_roles)

    h = sub.add_parser("health", help="one-shot health check (PTP/iptables/route/VF)")
    h.set_defaults(fn=cmd_health)

    args = ap.parse_args(argv)
    return args.fn(Config(), args)


if __name__ == "__main__":
    sys.exit(main())
