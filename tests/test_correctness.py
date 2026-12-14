"""Regression tests for logic that cannot be exercised without the real node.

Every case here is a bug that actually occurred on joule.
Run:  python3 -m tests.test_correctness
"""
import sys

from agent.collectors.cpuidle import STALE_RATIO, CpuIdleCollector
from agent.collectors.rapl import RaplCollector
from agent.util import parse_cpuset, parse_stat

FAIL = []


def check(name, cond, detail=""):
    if cond:
        print("  PASS  %s" % name)
    else:
        print("  FAIL  %s  %s" % (name, detail))
        FAIL.append(name)


def test_stale_guard():
    print("\nstale-counter guard (joule 2026-07-17: 28.000s/32.000s constants)")
    c = CpuIdleCollector.__new__(CpuIdleCollector)
    c._cpus = [3, 5, 9]
    c._states = [(0, "POLL"), (1, "C1")]
    c._isolated = {3, 5, 9}

    W = 30.0682
    us = lambda s: int(s * 1e6)
    s0 = {3: {0: 0, 1: 0}, 5: {0: 0, 1: 0}, 9: {0: 0, 1: 0}}
    s1 = {
        3: {0: 0, 1: us(14.196)},   # real work: 52.8% busy
        5: {0: 0, 1: us(28.080)},   # the 28.0 constant -> stale
        9: {0: 0, 1: us(30.239)},   # idle > window -> stale (was negative busy)
    }
    rows = {r["cpu"]: r for r in c.delta(s0, s1, W)["cores"]}

    check("real work reports a busy figure", rows[3]["busy_pct"] is not None)
    check("real work value correct",
          abs(rows[3]["busy_pct"] - 52.80) < 0.05, rows[3]["busy_pct"])
    check("28.0s constant flagged stale", rows[5]["stale"] is True)
    check("28.0s constant reports no busy figure", rows[5]["busy_pct"] is None)
    check("idle>window flagged stale", rows[9]["stale"] is True)
    check("idle>window never yields negative busy", rows[9]["busy_pct"] is None)
    check("STALE_RATIO between real (0.47) and idle (0.93)",
          0.47 < STALE_RATIO <= 0.94, STALE_RATIO)


def test_all_idle_states_count():
    print("\nall idle states count, not just C1")
    c = CpuIdleCollector.__new__(CpuIdleCollector)
    c._cpus = [0]
    c._states = [(0, "POLL"), (1, "C1")]
    c._isolated = set()
    W = 10.0
    # 6s POLL + 3s C1 = 9s idle -> 10% busy. Counting only C1 gives 70%.
    s0 = {0: {0: 0, 1: 0}}
    s1 = {0: {0: 6_000_000, 1: 3_000_000}}
    r = c.delta(s0, s1, W)["cores"][0]
    check("POLL is counted as idle", abs(r["busy_pct"] - 10.0) < 0.01, r["busy_pct"])
    check("not the C1-only answer (70%)", abs(r["busy_pct"] - 70.0) > 1)


def test_rapl_wrap():
    print("\nRAPL wraparound uses max_energy_range_uj (2^38), not 2^32")
    c = RaplCollector.__new__(RaplCollector)
    MAX = 262143328850            # joule's actual value
    c.domains = {"intel-rapl:1": {"name": "package-1", "path": "/dev/null",
                                  "max": MAX, "socket": 1},
                 "intel-rapl:9": {"name": "nomax", "path": "/dev/null",
                                  "max": None, "socket": 9}}
    c.errors = []
    s0 = {"intel-rapl:1": MAX - 1_000_000, "intel-rapl:9": 500}
    s1 = {"intel-rapl:1": 1_000_000, "intel-rapl:9": 100}   # both wrapped
    rows = {r["domain"]: r for r in c.delta(s0, s1, 1.0)["domains"]}
    check("wrap corrected", rows["intel-rapl:1"]["wrapped"] is True)
    check("wrap value = 2 J", abs(rows["intel-rapl:1"]["joules"] - 2.0) < 1e-6,
          rows["intel-rapl:1"]["joules"])
    check("wrap with 2^32 would be wrong",
          abs(rows["intel-rapl:1"]["joules"] - (-1_000_000 + 2**32) / 1e6) > 1)
    check("no max -> sample dropped, never guessed", "intel-rapl:9" not in rows)


def test_rapl_keyed_by_dir():
    print("\nRAPL keyed by sysfs dir, not name (dram appears once per socket)")
    c = RaplCollector.__new__(RaplCollector)
    c.domains = {"intel-rapl:0:0": {"name": "dram", "path": "", "max": 1 << 38, "socket": 0},
                 "intel-rapl:1:0": {"name": "dram", "path": "", "max": 1 << 38, "socket": 1}}
    c.errors = []
    out = c.delta({"intel-rapl:0:0": 0, "intel-rapl:1:0": 0},
                  {"intel-rapl:0:0": 1_000_000, "intel-rapl:1:0": 2_000_000},
                  1.0)["domains"]
    check("both dram domains survive", len(out) == 2, len(out))
    check("sockets distinguished", {r["socket"] for r in out} == {0, 1})


def test_parse_stat():
    print("\n/proc/stat parsing anchors on the LAST ')'")
    # fields 3..13 = state,ppid,pgrp,session,tty_nr,tpgid,flags,minflt,
    # cminflt,majflt,cmajflt  -> 11 entries, so utime (field 14) is index 11.
    f = ["S", "1", "1", "0", "-1", "4194560"] + ["0"] * 5   # idx 0..10
    f += ["1234", "5678"]                                    # idx 11,12 utime,stime
    f += ["0"] * 23                                          # idx 13..35
    f += ["17"]                                              # idx 36 processor
    raw = "42 (weird (name) here) " + " ".join(f)
    comm, fields = parse_stat(raw)
    check("comm with spaces and parens", comm == "weird (name) here", comm)
    check("utime at fields[11]", fields[11] == "1234", fields[11])
    check("stime at fields[12]", fields[12] == "5678", fields[12])
    check("processor at fields[36]", fields[36] == "17", fields[36])
    check("naive split() would be wrong", raw.split()[1] != comm, raw.split()[1])


def test_cpuset():
    print("\ncpuset parsing (joule isolated=3,5,...,31)")
    check("ranges + singles", parse_cpuset("0-3,8,10-11") == {0, 1, 2, 3, 8, 10, 11})
    check("joule isolated", len(parse_cpuset("3,5,7,9,11,13,15,17,19,21,23,25,27,29,31")) == 15)
    check("empty is empty", parse_cpuset("") == set())
    check("None is empty", parse_cpuset(None) == set())


def test_membw_per_node():
    print("\nmemory bandwidth via perf --per-node (verified format, F17 fixed)")
    from agent.collectors.uncore import UncoreCollector
    import agent.collectors.uncore as U

    # Exact -x , --per-node output captured from joule 2026-07-18:
    real_lines = [
        "N0,1,199.87,MiB,uncore_imc/cas_count_read/,12074958183,100.00,,",
        "N0,1,89.92,MiB,uncore_imc/cas_count_write/,12070278197,100.00,,",
        "N1,1,293.57,MiB,uncore_imc/cas_count_read/,12020030181,100.00,,",
        "N1,1,226.15,MiB,uncore_imc/cas_count_write/,12015468348,100.00,,",
    ]

    class FakeProc:
        returncode = 0
        stderr = "\n".join(real_lines)
    real_run = U.subprocess.run
    U.subprocess.run = lambda *a, **k: FakeProc()
    try:
        nodes = U._run_per_node(
            ["uncore_imc/cas_count_read/", "uncore_imc/cas_count_write/"], 1.0)
    finally:
        U.subprocess.run = real_run

    check("both nodes parsed", set(nodes.keys()) == {0, 1}, nodes)
    check("N0 read = 199.87",
          abs(nodes[0]["uncore_imc/cas_count_read/"] - 199.87) < 1e-6)
    check("N1 read = 293.57 (socket 1, the gNB socket)",
          abs(nodes[1]["uncore_imc/cas_count_read/"] - 293.57) < 1e-6)
    check("N1 write = 226.15",
          abs(nodes[1]["uncore_imc/cas_count_write/"] - 226.15) < 1e-6)

    # And the full measure() assembly, freq + membw together
    def fake_run(events, window, cpus=None):
        j = "".join(events)
        if "aperf" in j:
            return {"msr/aperf/": 1480.0, "msr/mperf/": 1000.0, "msr/tsc/": 1000.0}
        if "c1-residency" in j:
            return {"cstate_core/c1-residency/": 22316784.0,
                    "cstate_core/c6-residency/": 0.0}
        return {}
    def fake_per_node(events, window):
        return {0: {"uncore_imc/cas_count_read/": 199.87,
                    "uncore_imc/cas_count_write/": 89.92},
                1: {"uncore_imc/cas_count_read/": 293.57,
                    "uncore_imc/cas_count_write/": 226.15}}
    rr, rpn = U._run, U._run_per_node
    U._run, U._run_per_node = fake_run, fake_per_node
    c = UncoreCollector.__new__(UncoreCollector)
    c.window = 1.0; c.target_cpus = [5]; c.enable_probe = False; c._n_imc = 12; c._err = ""
    try:
        r = c.measure(1.0)
    finally:
        U._run, U._run_per_node = rr, rpn
    ps = r["mem_bw"]["per_socket"]
    check("socket 1 total = 293.57+226.15 = 519.72",
          abs(ps[1]["total_mib"] - 519.72) < 1e-6, ps[1])
    check("delivered ratio 1.48", abs(r["freq"]["delivered_ratio"] - 1.48) < 1e-6)
    check("c6 residency 0", r["cstate"]["c6_residency"] == 0.0)


# --------------------------------------------------------------------------
# Role resolution. Every fixture below is a MEASURED (comm, cmdline) pair from
# joule 2026-09-02 -- run manifests for the monolithic stacks, deployment charts
# for the split ones -- not an invented string.
# --------------------------------------------------------------------------
OCUDU_MONO = {4001: ("gnb", "gnb -c /tmp/gnb-config.yml", "c" * 64)}
# The 2026-08-27 split campaign: odu + ocuup running, plus the O1 sidecar. Note
# NOTHING here has comm 'gnb' -- which is why the old collector matched the
# sidecar and why `pgrep -x gnb` reported "no gNB" while 87 W flowed on pkg1.
OCUDU_SPLIT = {
    5001: ("odu", "odu /etc/config/du-config.yml", "d" * 64),
    5002: ("ocuup", "ocuup /etc/config/cu-up-config.yml", "e" * 64),
    5003: ("gnb-adapter", "./gnb-adapter", "f" * 64),
}
OAI_MONO = {   # two pids, one container -- a role is a SET of processes
    6001: ("nr-softmodem", "/opt/oai-gnb/bin/nr-softmodem -O /tmp/gnb.yaml --telnetsrv", "a" * 64),
    6002: ("nr-softmodem", "/opt/oai-gnb/bin/nr-softmodem -O /tmp/gnb.yaml --telnetsrv", "a" * 64),
}
OAI_SPLIT = {  # DU and CU-CP are the SAME binary; only the cmdline separates them
    7001: ("nr-softmodem", "/opt/oai-gnb/bin/nr-softmodem -O /tmp/du.conf", "1" * 64),
    7002: ("nr-softmodem", "/opt/oai-gnb/bin/nr-softmodem -O /tmp/cucp.conf", "2" * 64),
    7003: ("nr-cuup", "/opt/oai-gnb/bin/nr-cuup -O /tmp/cuup.conf", "3" * 64),
}


def _fake_proc(fixture, starttimes=None):
    """Install a fake /proc into agent.roles. Returns a restore callable."""
    import agent.roles as R
    st = starttimes or {p: 1000 + p for p in fixture}

    def read_text(path):
        parts = path.split("/")
        try:
            pid, what = int(parts[2]), parts[3]
        except (IndexError, ValueError):
            return None
        if pid not in fixture:
            return None
        comm, cmdline, cgroup = fixture[pid]
        if what == "comm":
            return comm
        if what == "cmdline":
            return cmdline
        if what == "cgroup":
            return "0::/kubepods/burstable/podx/%s" % cgroup
        if what == "stat":
            f = ["S"] + ["0"] * 18 + [str(st[pid])]      # fields[19] = starttime
            return "%d (%s) %s" % (pid, comm, " ".join(f))
        return None

    real = (R.proc_pids, R.read_text)
    R.proc_pids = lambda: sorted(fixture)
    R.read_text = read_text
    return lambda: (setattr(R, "proc_pids", real[0]), setattr(R, "read_text", real[1]))


def test_role_spec_parsing():
    print("\nrole spec parsing")
    from agent.roles import RoleSpecError, parse_roles
    r = parse_roles("du:comm=odu;cu-up:comm=ocuup,required=0")
    check("two roles", [x.name for x in r] == ["du", "cu-up"], [x.name for x in r])
    check("required default true", r[0].required is True)
    check("required=0 honoured", r[1].required is False)
    r2 = parse_roles("du:comm=nr-softmodem,cmdline~/tmp/du.conf")
    check("cmdline matcher parsed", r2[0].cmdline_sub == ("/tmp/du.conf",),
          r2[0].cmdline_sub)
    r3 = parse_roles("gnb:comm=gnb|nr-softmodem")
    check("comm alternatives", r3[0].comm_exact == ("gnb", "nr-softmodem"),
          r3[0].comm_exact)
    check("empty spec -> no roles", parse_roles("") == [])
    for bad in ("du", "du:", "du:comm", "du:comm=a;du:comm=b", "du:bogus=x"):
        try:
            parse_roles(bad)
            check("rejects %r" % bad, False, "no error raised")
        except RoleSpecError:
            check("rejects %r" % bad, True)


def test_roles_mono_unchanged():
    print("\nmono is the degenerate one-role case (no regression)")
    from agent.roles import RoleResolver, mono_roles
    for name, fx, pids in (("OCUDU", OCUDU_MONO, [4001]),
                           ("OAI", OAI_MONO, [6001, 6002])):
        restore = _fake_proc(fx)
        try:
            r = RoleResolver(mono_roles(("gnb", "nr-softmodem")), refresh_s=0)
            got = r.pids_by_role()
            check("%s mono resolves to one role" % name, list(got) == ["gnb"], got)
            check("%s mono pids %s" % (name, pids), sorted(got["gnb"]) == pids, got)
            check("%s mono complete" % name, r.complete() is True)
        finally:
            restore()


def test_roles_never_matches_the_sidecar():
    print("\nthe 2026-08-27 failure: 52 runs followed gnb-adapter, not the DU")
    from agent.roles import RoleResolver, mono_roles, parse_roles
    restore = _fake_proc(OCUDU_SPLIT)
    try:
        # legacy config (GNB_COMM=gnb) against a split deployment
        r = RoleResolver(mono_roles(("gnb",)), refresh_s=0)
        got = r.pids_by_role()
        check("legacy spec matches NOTHING (not the O1 sidecar)",
              got.get("gnb") == [], got)
        check("gnb-adapter pid absent", 5003 not in r.all_pids(), r.all_pids())

        # the same fixture with an explicit split spec
        r2 = RoleResolver(parse_roles("du:comm=odu;cu-up:comm=ocuup"), refresh_s=0)
        got2 = r2.pids_by_role()
        check("du -> odu", got2["du"] == [5001], got2)
        check("cu-up -> ocuup", got2["cu-up"] == [5002], got2)
        check("split spec complete", r2.complete() is True)

        # a declared-but-absent role is MISSING, never 'missing by design'
        r3 = RoleResolver(parse_roles("du:comm=odu;cu-cp:comm=ocucp"), refresh_s=0)
        check("absent required role -> incomplete", r3.complete() is False)
        check("absent role listed as missing", r3.missing() == ["cu-cp"], r3.missing())
    finally:
        restore()


def test_roles_oai_split_needs_cmdline():
    print("\nOAI split: DU and CU-CP share comm, cmdline is the discriminator")
    from agent.roles import RoleResolver, parse_roles
    restore = _fake_proc(OAI_SPLIT)
    try:
        spec = ("du:comm=nr-softmodem,cmdline~/tmp/du.conf;"
                "cu-up:comm=nr-cuup,cmdline~/tmp/cuup.conf;"
                "cu-cp:comm=nr-softmodem,cmdline~/tmp/cucp.conf")
        r = RoleResolver(parse_roles(spec), refresh_s=0)
        got = r.pids_by_role()
        check("du -> the du.conf pid", got["du"] == [7001], got)
        check("cu-cp -> the cucp.conf pid", got["cu-cp"] == [7002], got)
        check("cu-up -> nr-cuup", got["cu-up"] == [7003], got)
        check("all three roles complete", r.complete() is True)
        st = r.status()
        check("matched_by records cmdline", "cmdline" in (st["du"]["matched_by"] or ""),
              st["du"]["matched_by"])
        # comm alone must NOT be enough here
        r2 = RoleResolver(parse_roles("du:comm=nr-softmodem"), refresh_s=0)
        check("comm-only spec would grab both softmodems",
              sorted(r2.pids_by_role()["du"]) == [7001, 7002])
    finally:
        restore()


def test_roles_truncation_not_substring():
    print("\ncomm truncation is handled; substring matching is not the rule")
    from agent.roles import RoleResolver, parse_roles
    fx = {8001: ("nr-softmodem-ex", "/opt/bin/nr-softmodem-extra -O /tmp/du.conf", "9" * 64)}
    restore = _fake_proc(fx)
    try:
        # configured name is 17 chars; the kernel truncated comm to 15
        r = RoleResolver(parse_roles("du:comm=nr-softmodem-extra"), refresh_s=0)
        check("truncated comm matches", r.pids_by_role()["du"] == [8001])
        check("rule recorded as truncated",
              r.status()["du"]["matched_by"] == "comm-truncated",
              r.status()["du"]["matched_by"])
        # the old `token in comm` rule would have failed this case anyway
        check("old substring rule would NOT have matched",
              "nr-softmodem-extra" not in "nr-softmodem-ex")
    finally:
        restore()


def test_roles_churn():
    print("\nrestart detection: a run must not average across an NF restart")
    from agent.roles import RoleResolver, parse_roles
    fx = {5001: ("odu", "odu /etc/config/du-config.yml", "d" * 64)}
    restore = _fake_proc(fx, starttimes={5001: 111})
    try:
        r = RoleResolver(parse_roles("du:comm=odu"), refresh_s=0)
        r.refresh(force=True)
        check("no churn on first resolve", r.churn == {}, r.churn)
    finally:
        restore()
    restore = _fake_proc(fx, starttimes={5001: 222})   # same pid, restarted
    try:
        r.refresh(force=True)
        check("restart detected via starttime", "du" in r.churn, r.churn)
        check("status flags restarted", r.status()["du"]["restarted"] is True)
    finally:
        restore()


def test_thread_rows_carry_role_and_socket():
    print("\nper-thread rows gain role + socket; by_role aggregates per socket")
    from agent.collectors.threads import CLK_TCK, ThreadCollector
    c = ThreadCollector.__new__(ThreadCollector)
    c.cpu_socket = {0: 0, 2: 0, 3: 1, 5: 1}
    c._allowed_cache = {}

    class FakeResolver:
        churn = {}
    c.resolver = FakeResolver()

    W = 10.0
    tick = lambda pct: int(pct / 100.0 * W * CLK_TCK)
    s0 = {("du", 1, "1"): {"comm": "du", "ticks": 0, "last_cpu": 3, "allowed": "3,5"},
          ("du", 1, "2"): {"comm": "du", "ticks": 0, "last_cpu": 5, "allowed": "3,5"},
          ("cu-up", 2, "3"): {"comm": "cuup", "ticks": 0, "last_cpu": 0, "allowed": "0-2"},
          ("cu-up", 2, "4"): {"comm": "cuup", "ticks": 0, "last_cpu": 2, "allowed": "0-2"}}
    s1 = {("du", 1, "1"): {"comm": "du", "ticks": tick(100), "last_cpu": 3, "allowed": "3,5"},
          ("du", 1, "2"): {"comm": "du", "ticks": tick(50), "last_cpu": 5, "allowed": "3,5"},
          ("cu-up", 2, "3"): {"comm": "cuup", "ticks": tick(30), "last_cpu": 0, "allowed": "0-2"},
          ("cu-up", 2, "4"): {"comm": "cuup", "ticks": tick(20), "last_cpu": 2, "allowed": "0-2"}}
    out = c.delta(s0, s1, W)
    rows = out["threads"]
    check("every row has a role", all(r["role"] for r in rows))
    check("every row has a socket", all(r["socket"] is not None for r in rows))
    top = rows[0]
    check("hottest thread is the DU one at 100%", abs(top["cpu_pct"] - 100.0) < 0.01,
          top["cpu_pct"])
    check("DU thread mapped to socket 1", top["socket"] == 1, top["socket"])

    agg = {(r["role"], r["socket"]): r for r in out["by_role"]}
    check("DU aggregated on socket 1 only", set(agg) == {("du", 1), ("cu-up", 0)}, set(agg))
    check("DU cpu_pct = 150", abs(agg[("du", 1)]["cpu_pct"] - 150.0) < 0.01,
          agg[("du", 1)]["cpu_pct"])
    check("CU-UP cpu_pct = 50 on socket 0",
          abs(agg[("cu-up", 0)]["cpu_pct"] - 50.0) < 0.01, agg[("cu-up", 0)]["cpu_pct"])
    check("thread counts per role", agg[("du", 1)]["n_threads"] == 2)
    check("proc counts per role", agg[("cu-up", 0)]["n_procs"] == 1)

    # split across sockets: one CU-UP thread migrates to socket 1
    s1[("cu-up", 2, "4")]["last_cpu"] = 5
    agg2 = {(r["role"], r["socket"]): r for r in c.delta(s0, s1, W)["by_role"]}
    check("role split across two sockets is reported per socket",
          set(agg2) == {("du", 1), ("cu-up", 0), ("cu-up", 1)}, set(agg2))
    check("socket-0 share is the 30% thread",
          abs(agg2[("cu-up", 0)]["cpu_pct"] - 30.0) < 0.01)


def test_run_completeness():
    print("\ncompleteness gate (20260827T121558Z: manifest, no CSVs, still counted)")
    import shutil
    import tempfile
    from agent.core.run import Run
    root = tempfile.mkdtemp()
    try:
        r = Run(root, "rid-empty", "A-ocudu-no-gnb")
        r.n_samples = 0
        c = r.completeness(min_samples=3)
        check("no CSVs -> not ok", c["ok"] is False)
        check("names the absent table", any("power.csv absent" in x for x in c["reasons"]),
              c["reasons"])
        check("names the sample shortfall", any("samples" in x for x in c["reasons"]),
              c["reasons"])

        r2 = Run(root, "rid-ok", "B-ocudu-noUE")
        for t in ("power", "cores"):
            with open(r2.path("%s.csv" % t), "w") as f:
                f.write("h1,h2\n")
                for i in range(12):
                    f.write("%d,%d\n" % (i, i))
        r2.n_samples = 6                      # a REAL OCUDU count for a 30 s window
        c2 = r2.completeness(min_samples=3, requested_window_s=None)
        check("6 samples with data -> ok", c2["ok"] is True, c2["reasons"])
        check("rows counted without the header", c2["tables"]["power"]["rows"] == 12,
              c2["tables"]["power"]["rows"])
        check("samples_per_s recorded", c2["samples_per_s"] is not None)

        # header-only file: created but never written to
        r3 = Run(root, "rid-hdr", "D-ocudu-iperf-900M")
        with open(r3.path("power.csv"), "w") as f:
            f.write("t_utc,watts\n")
        with open(r3.path("cores.csv"), "w") as f:
            f.write("t_utc,cpu\n")
        r3.n_samples = 5
        c3 = r3.completeness(min_samples=3)
        check("header-only file -> not ok", c3["ok"] is False, c3["reasons"])
        check("distinguishes empty from absent",
              any("no data rows" in x for x in c3["reasons"]), c3["reasons"])
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_health_parsing():
    print("\nhealth: pmc + VF parsing + drift (real joule formats)")
    from agent.collectors.health import HealthCollector
    import agent.collectors.health as H

    h = HealthCollector(ptp_domain=24, ptp_sock="/var/run/ptp4l-ptp-fh",
                        fh_iface="enp202s0f0", fh_vf=3,
                        gm_identity="e8c57a.fffe.9053e9")

    # --- pmc parse (from the joule PTP guide "healthy" snippet) ---
    pmc_out = ("b49691.fffe.cf0a80-0 seq 0 RESPONSE MANAGEMENT TIME_STATUS_NP\n"
               "\tmaster_offset              1\n"
               "\tingress_time               1776252134391273179\n"
               "\tgmPresent                  true\n"
               "\tgmIdentity                 e8c57a.fffe.9053e9\n")
    real_sh, real_which, real_root = H._sh, H.shutil.which, H._is_root
    H._sh = lambda cmd, timeout=6: (0, pmc_out, "") if cmd[0] == "pmc" else (0, "", "")
    H.shutil.which = lambda x: "/usr/bin/" + x
    H._is_root = lambda: True
    try:
        p = h._ptp()
    finally:
        H._sh, H.shutil.which, H._is_root = real_sh, real_which, real_root
    check("master_offset parsed", p["master_offset_ns"] == 1)
    check("gm_present true", p["gm_present"] is True)
    check("sync_ok (offset<100, gm present, id match)", p["sync_ok"] is True)

    # offset over threshold -> not ok
    bad = pmc_out.replace("master_offset              1",
                          "master_offset              350")
    H._sh = lambda cmd, timeout=6: (0, bad, "") if cmd[0] == "pmc" else (0, "", "")
    H.shutil.which = lambda x: "/usr/bin/" + x
    H._is_root = lambda: True
    try:
        p2 = h._ptp()
    finally:
        H._sh, H.shutil.which, H._is_root = real_sh, real_which, real_root
    check("offset 350ns -> sync not ok", p2["sync_ok"] is False)

    # --- VF parse (from the user's ip -s link snippet) ---
    ip_out = (
        "5: enp202s0f0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 9000\n"
        "    vf 3     link/ether 00:11:22:33:44:55 brd ff:ff:ff:ff:ff:ff, "
        "spoof checking off, link-state auto, trust on\n"
        "    RX: bytes  packets\n"
        "    349529532565    64607641\n"
        "    TX: bytes  packets  dropped\n"
        "    20241255227074    2833347437    0\n")
    real_sh2 = H._sh
    H._sh = lambda cmd, timeout=6: (0, ip_out, "")
    real_rt = H.read_text
    H.read_text = lambda p: "up" if "operstate" in p else None
    try:
        nic = h._nic_vf()
    finally:
        H._sh = real_sh2
        H.read_text = real_rt
    check("VF spoof off detected", nic["spoof_off"] is True)
    check("VF link-state auto", nic["link_state"] == "auto")
    check("VF trust on", nic["trust_on"] is True)
    check("VF tx_dropped=0", nic["tx_dropped"] == 0)

    # --- drift: first run captures baseline, no false alarm ---
    h2 = HealthCollector()
    real_sh3 = H._sh
    H._sh = lambda cmd, timeout=6: (1, "", "not root")   # iptables unavailable
    H.read_text = lambda p: "0\n" if "route" in p else None
    try:
        r1 = h2.check(force=True)
        r2 = h2.check(force=True)
    finally:
        H._sh = real_sh3
        H.read_text = real_rt
    check("first run captures baseline", r1["drift"]["baseline_captured"] is True)
    check("second run no false route drift", r2["drift"]["route_changed"] is False)

if __name__ == "__main__":
    for fn in (test_stale_guard, test_all_idle_states_count, test_rapl_wrap,
               test_rapl_keyed_by_dir, test_parse_stat, test_cpuset,
               test_membw_per_node,
               test_role_spec_parsing, test_roles_mono_unchanged,
               test_roles_never_matches_the_sidecar,
               test_roles_oai_split_needs_cmdline,
               test_roles_truncation_not_substring, test_roles_churn,
               test_thread_rows_carry_role_and_socket, test_run_completeness,
               test_health_parsing):
        fn()
    print("\n%s" % ("-" * 52))
    if FAIL:
        print("FAILED: %s" % ", ".join(FAIL))
        sys.exit(1)
    print("all correctness tests passed")
