"""CPU summary of one run: roles, thread groups, top threads and busy cores of
its baseline and traffic windows, from the files of the run folder.

The rules are those of the thesis pipeline (ravi-ethos-rApp-doc,
docs/thesis/analysis, capture.py and thread_group in analysis.py), so the
numbers match. Idle-state residency is left out: it is not reliable on
isolated cores.

    python3 -m agent.cpu_summary RUN_FOLDER --baseline START END --traffic START END
"""
import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict

from .retention import RUN_NAME, SUFFIX

LOW_PCT, HIGH_PCT = 5.0, 50.0
EDGE_S = 1e-3            # a sample edge on a window edge still counts as inside
MAX_WINDOW_S = 3600.0
MAX_BYTES = 20 * 1024
TOP_THREADS = 10
KINDS = ("baseline", "traffic")
GROUPS = (("main_pool", "main_pool"), ("ru_", "ru"), ("fh_", "fh_poll"), ("L1_", "l1"))
GROUP_KEYS = [key for _, key in GROUPS] + ["other"]
REQUIRED = ("manifest.json", "cores.csv", "roles.csv")


class SummaryError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def check_windows(windows):
    """{kind: (start, end)} with finite times, start before end, at most 1 h."""
    out = {}
    for kind in KINDS:
        try:
            start, end = (float(x) for x in windows[kind])
        except (KeyError, TypeError, ValueError):
            raise SummaryError(422, "the %s window needs a start and an end in Unix seconds" % kind)
        if not (math.isfinite(start) and math.isfinite(end)) or end <= start:
            raise SummaryError(422, "the %s window must end after its start" % kind)
        if end - start > MAX_WINDOW_S:
            raise SummaryError(422, "the %s window is longer than 1 hour" % kind)
        out[kind] = (start, end)
    return out


def thread_group(name):
    return next((key for prefix, key in GROUPS if name.startswith(prefix)), "other")


def _busy(row):
    """Busy percent of a core sample; /proc/stat when the idle counter is stale."""
    return float(row["idle_busy_pct"] if row["idle_busy_pct"] != "" else row["ps_busy_pct"])


def _cut(folder, name, t0, windows):
    """{kind: rows whose sample interval lies in the window}, or None without the file."""
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return None
    out = {kind: [] for kind in windows}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            t = t0 + float(row["t_offset_s"])
            start = t - float(row["elapsed_s"])
            for kind, (a, b) in windows.items():
                if start >= a - EDGE_S and t <= b + EDGE_S:
                    out[kind].append(row)
    return out


def _roles(rows):
    found = defaultdict(list)
    for r in rows:
        found["%s@%s" % (r["role"], int(r["socket"]))].append(float(r["cpu_pct"]) / 100)
    return {k: round(sum(v) / len(v), 4) for k, v in sorted(found.items())}


def _packages(cores, freq, socket_of):
    values, busy_at, freqs = defaultdict(list), {}, defaultdict(list)
    for r in cores:
        cpu, value = int(r["cpu"]), _busy(r)
        values[cpu].append(value)
        busy_at[(r["t_offset_s"], cpu)] = value
    for r in freq or ():
        cpu = int(r["cpu"])
        if busy_at.get((r["t_offset_s"], cpu), 0.0) > LOW_PCT:
            freqs[socket_of[cpu]].append(float(r["cur_freq_mhz"]))
    out = {}
    for socket in sorted(set(socket_of.values())):
        means = [sum(v) / len(v) for c, v in values.items() if socket_of[c] == socket]
        mhz = freqs[socket]
        out[str(socket)] = {
            "cores_over_5pct": float(sum(m > LOW_PCT for m in means)),
            "cores_over_50pct": float(sum(m > HIGH_PCT for m in means)),
            "requested_freq_mhz_busy_cores": round(sum(mhz) / len(mhz), 1) if mhz else None}
    return out


def _threads(rows):
    """Thread groups and top threads; a thread missing from a sample counts 0."""
    n = len({r["t_offset_s"] for r in rows})
    total = defaultdict(float)
    for r in rows:
        total[(r["role"], int(r["socket"]), r["comm"])] += float(r["cpu_pct"])
    groups = defaultdict(lambda: dict.fromkeys(GROUP_KEYS, 0.0))
    for (role, socket, name), pct in total.items():
        groups["%s@%d" % (role, socket)][thread_group(name)] += pct / n / 100
    top = []
    for role in sorted({k[0] for k in total}):
        ranked = sorted((k for k in total if k[0] == role), key=lambda k: (-total[k], k[2], k[1]))
        top += [{"name": name, "role": role, "socket": socket, "cores": round(total[(role, socket, name)] / n / 100, 4)}
                for role, socket, name in ranked[:TOP_THREADS]]
    return ({k: {g: round(v, 4) for g, v in groups[k].items()} for k in sorted(groups)}, top)


def summarize(folder, windows, agent_run_id=None):
    """The answer of GET /runs/{agent_run_id}/cpu-summary for one run folder."""
    windows = check_windows(windows)
    for name in REQUIRED:
        if not os.path.isfile(os.path.join(folder, name)):
            raise SummaryError(422, "the run folder has no %s" % name)
    with open(os.path.join(folder, "manifest.json")) as f:
        manifest = json.load(f)
    node = manifest.get("node") or {}
    socket_of = {int(c): v["socket"] for c, v in (node.get("topology") or {}).items()}
    t0 = float(manifest["t0_epoch"])
    cut = {name: _cut(folder, name + ".csv", t0, windows)
           for name in ("cores", "roles", "cpufreq", "threads")}
    reasons, per_window = [], {}
    if cut["threads"] is None:
        reasons.append("the run has no threads.csv")
    if cut["cpufreq"] is None:
        reasons.append("the run has no cpufreq.csv")
    for kind in KINDS:
        cores = cut["cores"][kind]
        win = {"samples": len({r["t_offset_s"] for r in cores}),
               "roles": _roles(cut["roles"][kind]),
               "thread_groups": None, "top_threads": None,
               "packages": _packages(cores, cut["cpufreq"] and cut["cpufreq"][kind], socket_of)}
        if not cores:
            reasons.append("no core samples in the %s window" % kind)
        if cut["threads"] is not None:
            if cut["threads"][kind]:
                win["thread_groups"], win["top_threads"] = _threads(cut["threads"][kind])
            else:
                reasons.append("no thread samples in the %s window" % kind)
        per_window[kind] = win
    counts = defaultdict(int)
    for socket in socket_of.values():
        counts[str(socket)] += 1
    answer = {"agent_run_id": agent_run_id or os.path.basename(os.path.normpath(folder)),
              "node": (manifest.get("config") or {}).get("node") or node.get("hostname"),
              "windows": {k: list(v) for k, v in windows.items()},
              "cores_per_package": dict(sorted(counts.items())),
              "isolated_cores": sorted(node.get("isolated") or []),
              "per_window": per_window,
              "reason": "; ".join(reasons) or None}
    if len(json.dumps(answer)) > MAX_BYTES:
        raise SummaryError(422, "the summary is larger than %d bytes" % MAX_BYTES)
    return answer


def run_folder(runs_dir, agent_run_id):
    """The folder of a closed run in runs_dir."""
    if not RUN_NAME.fullmatch(agent_run_id or ""):
        raise SummaryError(404, "no such run")
    folder = os.path.join(runs_dir, agent_run_id)
    if os.path.isdir(folder) and not os.path.islink(folder):
        if not os.path.exists(os.path.join(folder, "summary.json")):
            raise SummaryError(409, "the run is still open")
        return folder
    if os.path.isfile(folder + SUFFIX):
        raise SummaryError(410, "the run folder is archived")
    raise SummaryError(404, "no such run")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m agent.cpu_summary",
                                description="CPU summary of one copied run folder (agent clock, Unix seconds)")
    p.add_argument("folder")
    p.add_argument("--baseline", nargs=2, type=float, required=True, metavar=("START", "END"))
    p.add_argument("--traffic", nargs=2, type=float, required=True, metavar=("START", "END"))
    args = p.parse_args(argv)
    try:
        answer = summarize(args.folder, {"baseline": args.baseline, "traffic": args.traffic})
    except (SummaryError, OSError, ValueError, KeyError) as e:
        print("cpu_summary: %s" % e, file=sys.stderr)
        return 2
    json.dump(answer, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
