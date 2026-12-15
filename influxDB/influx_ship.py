#!/usr/bin/env python3
"""InfluxDB shipper for telemetry runs. Runs on a host that reaches both the
nodes and InfluxDB. The files on the nodes stay the authoritative record.

    for each source:  rsync <node>:<runs>/  ->  <MIRROR_DIR>/<node>/
    for each closed run that is new or that changed:
        CSV files + manifest -> line protocol -> POST /api/v2/write -> mark

A run is closed when its summary.json exists: the agent writes that file last,
after it closed the CSV files. An open run is never sent, because a reader of
InfluxDB would take the part for the whole run.

Shipping is idempotent. The time of a point is the start of the run plus the
offset of its row, so the same row always gives the same point.

    influx_ship.py once              pull and ship, then exit
    influx_ship.py watch             the same, every SHIP_INTERVAL seconds
    influx_ship.py local             ship from the mirror, without a pull
    influx_ship.py reship [run_id]   ship all marked runs again, or one run

Settings, from the environment. The token is never in the code or in a log:
  INFLUX_URL, INFLUX_ORG, INFLUX_BUCKET, INFLUX_TOKEN
  SHIP_SOURCES    "<node>=<user>@<address>:<runs folder>/ <node>=..."
  MIRROR_DIR      default ./runs-mirror
  SHIP_INTERVAL   default 60
  RSYNC_RSH       optional, the ssh command with the key

Tags of every point: run_id (the agent run ID), node, condition, and the ETHOS
IDs ethos_run_id and job_id when the run's meta holds them. cores.csv is
shipped only when meta.ship_cpu is true.
"""
import csv
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

MARK = ".shipped"           # in the mirror folder of a run
BATCH_LINES = 5000
RUN_FOLDER = re.compile(r"\d{8}T\d{6}Z-.+")


class SettingsError(ValueError):
    pass


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def parse_sources(text):
    """'joule=user@host:/runs/ kepler=...' -> {'joule': 'user@host:/runs/', ...}"""
    out = {}
    for part in (text or "").split():
        node, _, source = part.partition("=")
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", node) or not source or node in out:
            raise SettingsError("SHIP_SOURCES: bad or repeated entry for %r" % node)
        out[node] = source.rstrip("/") + "/"
    if not out:
        raise SettingsError("SHIP_SOURCES is not set")
    return out


class Settings:
    def __init__(self, env):
        missing = [k for k in ("INFLUX_URL", "INFLUX_ORG", "INFLUX_BUCKET", "INFLUX_TOKEN")
                   if not env.get(k)]
        if missing:
            raise SettingsError("missing env: %s" % ", ".join(missing))
        self.url = env["INFLUX_URL"].rstrip("/")
        self.org, self.bucket = env["INFLUX_ORG"], env["INFLUX_BUCKET"]
        self.token = env["INFLUX_TOKEN"]
        self.sources = parse_sources(env.get("SHIP_SOURCES"))
        self.mirror = env.get("MIRROR_DIR") or "./runs-mirror"
        self.interval = float(env.get("SHIP_INTERVAL") or 60)
        if os.path.isdir(self.mirror) and any(
                RUN_FOLDER.fullmatch(n) for n in os.listdir(self.mirror)):
            # Without their marks these runs would be sent a second time.
            raise SettingsError("run folders directly in %s: move them to "
                                "%s/<node>/ first" % (self.mirror, self.mirror))


# ---- line protocol --------------------------------------------------------
def esc_tag(v):
    text = re.sub(r"[\r\n]+", " ", str(v)).rstrip("\\")   # a last \ would escape the separator
    return re.sub(r"([,= ])", r"\\\1", text)


def field_value(v):
    """A number, or a quoted string. None for a value that cannot be stored."""
    if v is None or v == "":
        return None
    try:
        number = float(v)
        return repr(number) if math.isfinite(number) else None
    except (TypeError, ValueError):
        return '"%s"' % str(v).replace("\\", "\\\\").replace('"', '\\"')


def line(measurement, tags, fields, ts_ns):
    """One record, or None without a field or a time. InfluxDB gives a point
    without a time its arrival time, and a second shipment would double it."""
    values = [(k, field_value(v)) for k, v in fields.items()]
    text = ",".join("%s=%s" % (esc_tag(k), v) for k, v in values if v is not None)
    if not text or ts_ns is None:
        return None
    head = "".join(",%s=%s" % (esc_tag(k), esc_tag(v))
                   for k, v in tags.items() if v not in (None, "") and esc_tag(v))
    return "%s%s %s %d" % (measurement, head, text, ts_ns)


def row_time_ns(row, t0_epoch):
    """Start of the run plus the offset of the row. Without them: t_utc, in 1 s."""
    try:
        return int(round((float(t0_epoch) + float(row["t_offset_s"])) * 1e9))
    except (KeyError, TypeError, ValueError):
        pass
    try:
        t = datetime.strptime(row.get("t_utc") or "", "%Y-%m-%dT%H:%M:%SZ")
        return int(t.replace(tzinfo=timezone.utc).timestamp()) * 10**9
    except ValueError:
        return None


# ---- one run --------------------------------------------------------------
#: Labels of the older scripts -> condition IDs of the telemetry contract.
OLD_LABELS = (
    (r"A-.*no-gnb", "A_no_gnb"),
    (r"B-ue-gnb-attached", "C_ue_noTraffic"),
    (r"B-gnb-idle|B-.+-noUE", "B_gnb_noUE"),
    (r"C-iperf", "D_iperf"),
    (r"C-.+-ue-noTraffic", "C_ue_noTraffic"),
    (r"D-.+-iperf.*", "D_iperf"),
)


def condition_of(label):
    for pattern, condition in OLD_LABELS:
        if re.fullmatch(pattern, label or ""):
            return condition
    return (label or "").split("-")[0] or "unknown"


def is_stale(row):
    return str(row.get("idle_stale")).lower() in ("true", "1")


#: (file, measurement, tag columns, field columns). threads, roles, cpufreq and
#: redfish are never shipped (TD-C).
TABLES = (
    ("power.csv", "ocloud_power", ("domain", "name", "socket"), ("watts", "joules")),
    ("cores.csv", "ocloud_cpu", ("cpu", "isolated"), ("ps_busy_pct", "idle_busy_pct")),
    ("perf.csv", "ocloud_perf", (),
     ("ipc", "mpki", "instructions", "cache_misses", "context_switches")),
    ("freq_delivered.csv", "ocloud_freq", (), ("delivered_ratio", "aperf", "mperf")),
    ("cstate_hw.csv", "ocloud_cstate", (), ("c1_residency", "c6_residency")),
    ("membw_socket.csv", "ocloud_membw", ("socket",),
     ("read_mib", "write_mib", "total_mib")),
    ("thermal.csv", "ocloud_thermal", ("zone", "type"), ("temp_c",)),
)


def read_json(path):
    try:
        with open(path) as f:
            content = json.load(f)
        return content if isinstance(content, dict) else None
    except (OSError, ValueError):
        return None


def build_lines(run_dir, node):
    m = read_json(os.path.join(run_dir, "manifest.json")) or {}
    meta = m.get("meta") if isinstance(m.get("meta"), dict) else {}
    # ETHOS IDs (TD-B): a tag without a value is left out by line()
    base = {"run_id": m.get("run_id") or os.path.basename(run_dir), "node": node,
            "condition": condition_of(m.get("label")),
            "ethos_run_id": meta.get("run_id"), "job_id": meta.get("job_id")}
    out = []
    for name, measurement, tags, fields in TABLES:
        path = os.path.join(run_dir, name)
        if not os.path.exists(path) or (name == "cores.csv" and meta.get("ship_cpu") is not True):
            continue
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                values = {k: row.get(k) for k in fields}
                if is_stale(row):
                    values.pop("idle_busy_pct", None)
                out.append(line(measurement, dict(base, **{t: row.get(t) for t in tags}),
                                values, row_time_ns(row, m.get("t0_epoch"))))
    return [x for x in out if x]


def content_of(run_dir):
    """Size and time of each CSV file that is shipped."""
    out = {}
    for name, _, _, _ in TABLES:
        path = os.path.join(run_dir, name)
        if os.path.exists(path):
            st = os.stat(path)
            out[name] = [st.st_size, int(st.st_mtime)]
    return out


def state_of(run_dir):
    """open, new, changed, shipped, or old_mark: sent by the older shipper, whose
    points have other times, so a second shipment would double them."""
    mark = os.path.join(run_dir, MARK)
    if os.path.exists(mark):
        content = read_json(mark)
        if content is None:
            return "old_mark"
        return "shipped" if content.get("files") == content_of(run_dir) else "changed"
    closed = read_json(os.path.join(run_dir, "summary.json")) is not None
    return "new" if closed else "open"


def write_mark(run_dir, points, files):
    part = os.path.join(run_dir, MARK + ".part")
    with open(part, "w") as f:
        json.dump({"shipped_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "points": points, "files": files}, f)
    os.replace(part, os.path.join(run_dir, MARK))


# ---- the shipper ----------------------------------------------------------
class Shipper:
    def __init__(self, settings):
        self.s = settings
        self._said = {}

    def say_once(self, key, text):
        """Log a lasting state only when it changes."""
        if self._said.get(key) != text:
            self._said[key] = text
            if text:
                log(text)

    def pull(self, node, source):
        target = os.path.join(self.s.mirror, node)
        os.makedirs(target, exist_ok=True)
        # gnb-config.yml is never shipped, and older runs hold copies that the
        # SSH user cannot read. Any other rsync error still blocks the node.
        cmd = ["rsync", "-a", "--timeout=30", "--exclude=*.tar.gz", "--exclude=*.part",
               "--exclude=gnb-config.yml"]
        if not os.environ.get("RSYNC_RSH"):
            # BatchMode: a missing key fails at once, without a password prompt
            cmd += ["-e", "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new"]
        rc = subprocess.run(cmd + [source, target + "/"], capture_output=True, text=True)
        failed = rc.returncode != 0
        self.say_once(("pull", node), "%s: rsync failed: %s" % (
            node, rc.stderr.strip() or rc.returncode) if failed else "")
        return not failed

    def send(self, lines):
        """(ok, message). Nothing to send is ok."""
        url = "%s/api/v2/write?%s" % (self.s.url, urllib.parse.urlencode(
            {"org": self.s.org, "bucket": self.s.bucket, "precision": "ns"}))
        for i in range(0, len(lines), BATCH_LINES):
            req = urllib.request.Request(
                url, data="\n".join(lines[i:i + BATCH_LINES]).encode(), method="POST")
            req.add_header("Authorization", "Token " + self.s.token)
            req.add_header("Content-Type", "text/plain; charset=utf-8")
            try:
                with urllib.request.urlopen(req, timeout=30):
                    pass
            except urllib.error.HTTPError as e:
                return False, "HTTP %s: %s" % (e.code, e.read(300).decode("utf-8", "replace"))
            except (urllib.error.URLError, OSError) as e:
                return False, repr(e)
        return True, "ok"

    def runs(self, node):
        folder = os.path.join(self.s.mirror, node)
        if not os.path.isdir(folder):
            return []
        return [d for d in (os.path.join(folder, n) for n in sorted(os.listdir(folder)))
                if os.path.isdir(d)]

    def ship_run(self, run_dir, node):
        name = os.path.basename(run_dir)
        files = content_of(run_dir)        # before the read: a later change ships again
        try:
            lines = build_lines(run_dir, node)
            ok, message = self.send(lines)
            if ok:
                write_mark(run_dir, len(lines), files)
        except (OSError, ValueError, csv.Error) as e:
            ok, message = False, repr(e)
        if ok:
            log("shipped %s from %s (%d points) -> %s" % (name, node, len(lines), self.s.bucket))
        else:
            log("FAILED %s: %s" % (name, message))
        return ok

    def ship_node(self, node, wanted=("new", "changed")):
        states = {}
        for run_dir in self.runs(node):
            state = state_of(run_dir)
            states[state] = states.get(state, 0) + 1
            if state in wanted:
                self.ship_run(run_dir, node)
        self.say_once(("open", node), "%s: %d run(s) without summary.json wait"
                      % (node, states["open"]) if states.get("open") else "")
        return states

    def cycle(self):
        for node, source in self.s.sources.items():
            if self.pull(node, source):
                self.ship_node(node)

    def reship(self, run_id=None):
        if run_id is None:
            for node in self.s.sources:
                states = self.ship_node(node, ("new", "changed", "shipped"))
                if states.get("old_mark"):
                    log("%s: left out %d run(s) of the older shipper" % (node, states["old_mark"]))
            return True
        found = [(d, node) for node in self.s.sources for d in self.runs(node)
                 if os.path.basename(d) == run_id]
        if not found:
            log("no run %s in %s" % (run_id, self.s.mirror))
        return bool(found) and all([self.ship_run(d, node) for d, node in found])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    mode = args[0] if args else "once"
    if mode not in ("once", "watch", "local", "reship") or len(args) > 1 + (mode == "reship"):
        log("usage: influx_ship.py [once|watch|local|reship [run_id]]")
        return 1
    try:
        shipper = Shipper(Settings(os.environ))
    except SettingsError as e:
        log("ERROR: %s" % e)
        return 2
    if mode == "reship":
        return 0 if shipper.reship(*args[1:]) else 1
    if mode == "local":
        for node in shipper.s.sources:
            shipper.ship_node(node)
        return 0
    if mode == "watch":
        log("watch mode, every %gs, sources: %s"
            % (shipper.s.interval, ", ".join(shipper.s.sources)))
    while True:
        shipper.cycle()
        if mode == "once":
            return 0
        time.sleep(shipper.s.interval)


if __name__ == "__main__":
    sys.exit(main())
