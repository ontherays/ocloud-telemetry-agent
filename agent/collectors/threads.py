"""Per-thread CPU time -> ES TR Table 6.3-2 'CPU Time', plus placement, per ROLE.

Requires hostPID: true. With it, /proc already shows every host process, so
nsenter is unnecessary -- and nsenter cost ~80 fork+exec per sample in the
predecessor, inflating both overhead and the sampling window.

Three distinct notions, deliberately all collected:
  * Cpus_allowed_list  -> the affinity the CONFIG asked for
  * processor (f39)    -> the core the thread LAST RAN ON
  * socket of that core -> which RAPL package the work landed on
Divergence between the first two is thread migration. On joule the DPDK hot pair
moved between deployments (cpu13/25 -> cpu5/17) because eal_args uses grouped
--lcores syntax, which shares one mask across all lcores rather than pinning
1:1. Placement is therefore not reproducible across restarts unless the config
is changed to explicit 0@3,1@5,... mapping.

The third is what makes a disaggregated gNB measurable. Under CU+DU split the
DU runs on socket 1 and the CU-UP on socket 0, so socket-0 energy stops being a
control and becomes a measurement -- but only if per-thread work can be
attributed to a role AND a socket. Rows therefore carry both, and `by_role`
aggregates (role, socket) so the report can join occupancy against RAPL.

Roles replace the old single comm list. Monolithic is one role, so the mono path
is unchanged apart from the two new columns.
"""
import os
import time

from ..roles import RoleResolver, container_of_cgroup, mono_roles
from ..util import parse_stat, read_text
from .base import Collector, measurement

CLK_TCK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


class ThreadCollector(Collector):
    name = "threads"
    optional = True
    measurements = (
        measurement("cpu.role_socket", "percent of one CPU", "role and socket",
                    ["roles"], window_query=True, dictionary_name="roleCpuTime"),
        measurement("cpu.thread", "percent of one CPU", "thread", ["threads"],
                    dictionary_name="cpuTime"),
    )

    def __init__(self, roles=None, cpu_socket=None, comms=None, resolver=None,
                 refresh_s=5.0):
        """roles: [RoleSpec]; comms: legacy GNB_COMM list (one-role fallback)."""
        if resolver is not None:
            self.resolver = resolver
        else:
            specs = list(roles) if roles else mono_roles(
                comms or ("gnb", "nr-softmodem"))
            self.resolver = RoleResolver(specs, refresh_s=refresh_s)
        self.cpu_socket = dict(cpu_socket or {})
        self._allowed_cache = {}

    # ----------------------------------------------------------- lifecycle
    def available(self):
        # Not "a role process runs": the gNB can start after the agent.
        return os.path.isdir("/proc/self/task")

    def unavailable_reason(self):
        return "/proc has no thread data"

    def find_pids(self):
        """Kept for compatibility: the flat pid list across all roles."""
        return self.resolver.all_pids()

    @staticmethod
    def container_of(pid):
        return container_of_cgroup(read_text("/proc/%d/cgroup" % pid))

    def socket_of(self, cpu):
        return self.cpu_socket.get(cpu)

    def roles_report(self):
        return self.resolver.report()

    def static(self):
        """Both shapes: by_role is the new truth, by_pid preserves the old one."""
        by_role, by_pid = {}, {}
        for role, pids in self.resolver.pids_by_role().items():
            entry = {}
            for pid in pids:
                i = self.resolver.info(pid)
                d = {"comm": i.get("comm"),
                     "cmdline": i.get("cmdline"),
                     "container": i.get("container"),
                     "starttime": i.get("starttime")}
                entry[str(pid)] = d
                by_pid[str(pid)] = d
            by_role[role] = entry
        return {"by_role": by_role, "by_pid": by_pid,
                "roles": self.resolver.report()}

    # -------------------------------------------------------------- sample
    def snapshot(self):
        snap = {}
        live = set()
        since_boot = time.clock_gettime(time.CLOCK_BOOTTIME)
        for role, pids in self.resolver.pids_by_role().items():
            for pid in pids:
                live.add(pid)
                tdir = "/proc/%d/task" % pid
                try:
                    tids = os.listdir(tdir)
                except OSError:
                    continue
                for tid in tids:
                    raw = read_text("%s/%s/stat" % (tdir, tid))
                    comm, f = parse_stat(raw)
                    if not f:
                        continue
                    try:
                        ticks = int(f[11]) + int(f[12])   # utime + stime
                        last = int(f[36])                 # processor
                        age = since_boot - int(f[19]) / CLK_TCK
                    except (IndexError, ValueError):
                        continue
                    key = (pid, tid)
                    if key not in self._allowed_cache:
                        allowed = None
                        st = read_text("%s/%s/status" % (tdir, tid))
                        if st:
                            for ln in st.splitlines():
                                if ln.startswith("Cpus_allowed_list:"):
                                    allowed = ln.split(":", 1)[1].strip()
                                    break
                        self._allowed_cache[key] = allowed
                    snap[(role, pid, tid)] = {
                        "comm": comm,
                        "ticks": ticks,
                        "last_cpu": last,
                        "age_s": age,
                        "allowed": self._allowed_cache.get(key),
                    }
        # bound the cache: a long serve-mode run must not accumulate dead pids
        if live:
            self._allowed_cache = {k: v for k, v in self._allowed_cache.items()
                                   if k[0] in live}
        return snap

    def delta(self, s0, s1, dt):
        rows = []
        agg = {}
        churn = self.resolver.churn
        procs = {}
        for key, b in s1.items():
            a = s0.get(key)
            if not a and b.get("age_s", dt) < dt:
                a = {"ticks": 0, "last_cpu": b["last_cpu"]}     # born in the window
            if not a or dt <= 0:
                continue
            d = b["ticks"] - a["ticks"]
            if d < 0:
                continue
            role, pid, tid = key
            pct = round(100.0 * (d / CLK_TCK) / dt, 3)
            socket = self.socket_of(b["last_cpu"])
            rows.append({
                "role": role,
                "pid": pid,
                "tid": int(tid),
                "comm": b["comm"],
                "cpu_pct": pct,
                "last_cpu": b["last_cpu"],
                "socket": socket,
                "migrated": b["last_cpu"] != a["last_cpu"],
                "allowed": b.get("allowed"),
                "delta_ticks": d,
            })
            k = (role, socket)
            e = agg.setdefault(k, {"cpu_pct": 0.0, "n_threads": 0, "pids": set()})
            e["cpu_pct"] += pct
            e["n_threads"] += 1
            e["pids"].add(pid)
            procs.setdefault(role, set()).add(pid)
        rows.sort(key=lambda r: r["cpu_pct"], reverse=True)

        by_role = []
        for (role, socket), e in sorted(
                agg.items(), key=lambda kv: (kv[0][0], -1 if kv[0][1] is None
                                             else kv[0][1])):
            by_role.append({
                "role": role,
                "socket": socket,
                "n_threads": e["n_threads"],
                "n_procs": len(procs.get(role, ())),
                "cpu_pct": round(e["cpu_pct"], 3),
                "restarted": role in churn,
            })
        return {"threads": rows, "by_role": by_role, "clk_tck": CLK_TCK}
