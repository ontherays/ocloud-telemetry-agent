#!/usr/bin/env python3
"""
show.py — print RAW captured telemetry for a run (NO averaging).

Reads the per-sample CSVs written by capture.sh and prints them column-aligned,
exactly as captured. Nothing is meaned or summarised.

Usage:
  python3 show.py [metric] [run] [filters]

  metric : power cores threads perf cstate freq membw cpufreq thermal all
           (default: all)
  run    : a run-id substring OR a full path. Default = newest run in RUNS_DIR.

  filters (optional, never aggregate — they only narrow which rows show):
    --iso            cores  : isolated (DU) cores only
    --last           cores/threads : only the final sample window
    --top            threads: sort the final window by cpu% (desc)
    --cpu N          cores/cpufreq : only cpu N
    --comm STR       threads: only threads whose comm contains STR

Env:
  RUNS_DIR   default /mnt/debugging-logs/runs
"""
import csv, os, sys, glob

RUNS_DIR = os.environ.get("RUNS_DIR", "/mnt/debugging-logs/runs")

FILES = {
    "power":   ("power.csv",          "RAPL package-0/1 + DRAM per socket (watts already window-corrected)"),
    "cores":   ("cores.csv",          "per-core occupancy (procstat + stale-guarded cpuidle)"),
    "threads": ("threads.csv",        "per-thread cpu% + core placement"),
    "perf":    ("perf.csv",           "IPC / MPKI / instructions (empty on OAI — PMU disabled)"),
    "cstate":  ("cstate_hw.csv",      "hardware C1/C6 residency (C6 should be 0)"),
    "freq":    ("freq_delivered.csv", "delivered aperf/mperf frequency ratio"),
    "membw":   ("membw_socket.csv",   "per-socket memory bandwidth"),
    "cpufreq": ("cpufreq.csv",        "requested cur_freq per core"),
    "thermal": ("thermal.csv",        "per-zone temperature"),
}
ORDER = ["power", "cores", "threads", "perf", "cstate", "freq", "membw", "cpufreq", "thermal"]


def resolve_run(sel):
    if sel and os.path.isdir(sel):
        return sel.rstrip("/")
    dirs = sorted(glob.glob(os.path.join(RUNS_DIR, "*/")),
                  key=os.path.getmtime, reverse=True)
    if sel:
        dirs = [d for d in dirs if sel in os.path.basename(d.rstrip("/"))]
    return dirs[0].rstrip("/") if dirs else None


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.reader(fh))   # csv module handles quoted "3,5,7,..." correctly


def print_table(header, rows):
    if not rows:
        print("  (no data rows)")
        return
    grid = [header] + rows
    widths = [max(len(str(r[i])) for r in grid) for i in range(len(header))]
    line = lambda r: "  ".join(str(v).ljust(w) for v, w in zip(r, widths))
    print("  " + line(header))
    print("  " + "  ".join("-" * w for w in widths))
    for r in rows:
        print("  " + line(r))


def show_metric(run, metric, opts):
    fname, desc = FILES[metric]
    path = os.path.join(run, fname)
    print(f"\n== {metric}  ({fname}) — {desc} ==")
    if not os.path.isfile(path):
        print("  (file not present)")
        return
    rows = read_csv(path)
    if len(rows) <= 1:
        print("  (no data rows — expected for perf/membw on OAI)")
        return
    header, data = rows[0], rows[1:]
    idx = {n: i for i, n in enumerate(header)}

    if metric == "cores":
        if opts["iso"]:
            data = [r for r in data if r[idx.get("isolated", 4)] == "True"]
        if opts["last"]:
            t = data[-1][0]; data = [r for r in data if r[0] == t]
        if opts["cpu"] is not None:
            data = [r for r in data if r[idx.get("cpu", 3)] == str(opts["cpu"])]
    elif metric == "threads":
        if opts["last"] or opts["top"]:
            t = data[-1][0]; data = [r for r in data if r[0] == t]
        if opts["comm"]:
            data = [r for r in data if opts["comm"] in r[idx.get("comm", 5)]]
        if opts["top"]:
            ci = idx.get("cpu_pct", 6)
            data.sort(key=lambda r: float(r[ci] or 0), reverse=True)
    elif metric == "cpufreq" and opts["cpu"] is not None:
        data = [r for r in data if r[idx.get("cpu", 3)] == str(opts["cpu"])]

    print_table(header, data)


def main():
    args = sys.argv[1:]
    opts = {"iso": False, "last": False, "top": False, "cpu": None, "comm": None}
    pos = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--iso":    opts["iso"] = True
        elif a == "--last": opts["last"] = True
        elif a == "--top":  opts["top"] = True
        elif a == "--cpu":  i += 1; opts["cpu"] = args[i]
        elif a == "--comm": i += 1; opts["comm"] = args[i]
        else: pos.append(a)
        i += 1

    metric = pos[0] if len(pos) >= 1 else "all"
    sel    = pos[1] if len(pos) >= 2 else None

    run = resolve_run(sel)
    if not run:
        print(f"no run found (sel={sel!r}) under {RUNS_DIR}"); sys.exit(1)
    print(f"run: {os.path.basename(run)}")

    if metric == "all":
        for m in ORDER:
            show_metric(run, m, opts)
    elif metric in FILES:
        show_metric(run, metric, opts)
    else:
        print(f"unknown metric: {metric}\nvalid: {' '.join(ORDER)} all"); sys.exit(1)


if __name__ == "__main__":
    main()