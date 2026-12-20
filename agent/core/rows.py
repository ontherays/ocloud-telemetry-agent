"""Collector results -> rows of the CSV tables. Pure functions."""


def idle_column(state):
    """The cores.csv column of one idle state, for example idle_C1_s."""
    return "idle_%s_s" % state


def core_rows(data):
    idle = {r["cpu"]: r for r in data.get("cpuidle", {}).get("cores", [])}
    ps = {r["cpu"]: r for r in data.get("procstat", {}).get("cores", [])}
    rows = []
    for cpu in sorted(set(idle) | set(ps)):
        i, p = idle.get(cpu, {}), ps.get(cpu, {})
        rows.append({
            **{idle_column(n): s for n, s in (i.get("idle_s") or {}).items()},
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


def light_tables(data, thread_min_pct=0.0):
    """{table: rows} of one tick. Also holds the RAPL rows, if present."""
    threads = data.get("threads", {})
    redfish = data.get("redfish") or {}
    cpufreq = data.get("cpufreq") or {}
    return {
        "cores": core_rows(data),
        "power": data.get("rapl", {}).get("domains", []),
        "threads": [t for t in threads.get("threads", [])
                    if thread_min_pct <= 0 or t["cpu_pct"] >= thread_min_pct],
        # per (role, socket): never filtered by thread_min_pct -- the aggregate
        # must account for all of a role's work, including its quiet threads.
        "roles": threads.get("by_role", []),
        "redfish": [redfish] if redfish and "error" not in redfish else [],
        "cpufreq": cpufreq.get("cores", []),
        "thermal": cpufreq.get("thermal", []),
    }


def detailed_tables(data):
    """{table: rows} of one perf or uncore result, with its own window."""
    out = {}
    perf = data.get("perf") or {}
    if perf and "error" not in perf:
        raw = perf.get("raw", {})
        out["perf"] = [{
            "window_s": perf.get("window_s"),
            "ipc": perf.get("ipc"), "mpki": perf.get("mpki"),
            "instructions": raw.get("instructions"), "cycles": raw.get("cycles"),
            "cache_misses": raw.get("cache-misses"),
            "context_switches": raw.get("context-switches"),
            "cpu_migrations": raw.get("cpu-migrations"),
        }]
    uncore = data.get("uncore") or {}
    if uncore and "error" not in uncore:
        window = {"window_s": uncore.get("window_s")}
        if uncore.get("freq"):
            out["freq_delivered"] = [dict(window, **uncore["freq"])]
        if uncore.get("cstate"):
            out["cstate_hw"] = [dict(window, **uncore["cstate"])]
        per_socket = (uncore.get("mem_bw") or {}).get("per_socket") or {}
        out["membw_socket"] = [dict(window, socket=s, **v)
                               for s, v in per_socket.items()]
    return out
