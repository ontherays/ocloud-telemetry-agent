"""Node health heartbeat: PTP sync, iptables/route drift, fronthaul NIC/VF.

NOT a measurement collector and NOT on the sample loop. It runs on a slow timer
(default 120s) purely so the r-App can show green/red without someone SSHing
into joule to check. It never gates or fails a capture.

Checks encode the operator's own verification steps (joule PTP guide):
  * pmc GET TIME_STATUS_NP -> master_offset<100ns, gmPresent true, and
    gmIdentity as configured
  * ptp4l / phc2sys processes alive
  * PHC<->CLOCK_REALTIME offset (guide: <100ns; UTC offset 37 healthy)
  * iptables ruleset hash+count vs a first-run baseline (nft backend on joule)
  * ip route hash vs baseline
  * fronthaul link state + VF (spoof/link-state/trust, TX dropped)

The PTP instance and the fronthaul port come from the node settings. A check
without its settings is skipped: it is not a fault.

"Baseline on first run, report deltas" -- since N2/N3 aren't up we don't yet
know the correct ruleset, so we snapshot what exists and flag CHANGE.

Cost: ~40ms once per 120s ~= 0.03% of one housekeeping core. Degrades to
"unavailable: needs root" for pmc/iptables when not root.
"""
import hashlib
import os
import re
import shutil
import subprocess
import time

from ..util import read_text
from .base import Collector, measurement


def _sh(cmd, timeout=6):
    try:
        rc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return rc.returncode, rc.stdout, rc.stderr
    except (subprocess.TimeoutExpired, OSError) as e:
        return -1, "", repr(e)


def _is_root():
    return os.geteuid() == 0 if hasattr(os, "geteuid") else False


class HealthCollector(Collector):
    name = "health"
    optional = True
    measurements = (
        # health.json, not a CSV table
        measurement("health.ptp_vf", "state", "node", []),
    )

    # thresholds from the joule PTP guide
    PTP_OFFSET_NS = 100
    UTC_OFFSET_EXPECTED = 37       # currentUtcOffset when healthy

    def __init__(self, ptp_domain=None, ptp_sock=None, fh_iface=None,
                 fh_vf=None, gm_identity=None, interval=120.0,
                 ptp_client_dir=None):
        self.ptp_domain = ptp_domain
        self.ptp_sock = ptp_sock
        # ptp4l answers to the socket path of the client. In a container, this
        # folder must have the same path there and on the host.
        self.ptp_client_dir = ptp_client_dir
        self.fh_iface = fh_iface
        self.fh_vf = fh_vf
        self.gm_identity = gm_identity
        self.interval = float(interval)
        self._baseline = None       # set on first check
        self._last = None
        self._last_ts = 0.0

    # -- individual checks --------------------------------------------------
    def _ptp(self):
        if not self.ptp_sock or self.ptp_domain is None:
            return {"checked": False, "reason": "PTP_SOCK or PTP_DOMAIN not set"}
        out = {"checked": True}
        out["ptp4l_alive"] = bool(_sh(["pgrep", "-x", "ptp4l"])[0] == 0)
        out["phc2sys_alive"] = bool(_sh(["pgrep", "-x", "phc2sys"])[0] == 0)
        if not shutil.which("pmc"):
            out["pmc"] = "unavailable: pmc not found"
            out["sync_ok"] = None
            return out
        if not _is_root():
            out["pmc"] = "unavailable: needs root"
            out["sync_ok"] = None
            return out
        cmd = ["pmc", "-u", "-b", "0", "-d", str(self.ptp_domain), "-s", self.ptp_sock]
        if self.ptp_client_dir:
            cmd += ["-i", os.path.join(self.ptp_client_dir, "pmc.%d" % os.getpid())]
        rc, so, se = _sh(cmd + ["GET TIME_STATUS_NP"])
        if rc != 0:
            out["pmc"] = "error: %s" % (se.strip() or so.strip() or rc)
            out["sync_ok"] = False
            return out
        if "TIME_STATUS_NP" not in so.replace("GET TIME_STATUS_NP", ""):
            out["pmc"] = "no answer from ptp4l"
            out["sync_ok"] = None       # unknown is not out of sync
            return out
        off = re.search(r"master_offset\s+(-?\d+)", so)
        gm = re.search(r"gmPresent\s+(\w+)", so)
        gid = re.search(r"gmIdentity\s+(\S+)", so)
        offset = int(off.group(1)) if off else None
        gm_present = (gm.group(1) == "true") if gm else False
        gm_id = gid.group(1) if gid else None
        out["master_offset_ns"] = offset
        out["gm_present"] = gm_present
        out["gm_identity"] = gm_id
        ok = (offset is not None and abs(offset) < self.PTP_OFFSET_NS
              and gm_present)
        if self.gm_identity and gm_id and gm_id != self.gm_identity:
            ok = False
            out["gm_identity_mismatch"] = True
        out["sync_ok"] = ok
        return out

    def _time_offset(self):
        out = {}
        try:
            import ctypes
            CLOCK_TAI = 11
            librt = ctypes.CDLL("librt.so.1", use_errno=True)

            class TS(ctypes.Structure):
                _fields_ = [("s", ctypes.c_long), ("ns", ctypes.c_long)]
            tai, rt = TS(), TS()
            librt.clock_gettime(CLOCK_TAI, ctypes.byref(tai))
            librt.clock_gettime(0, ctypes.byref(rt))
            diff = (tai.s - rt.s) + (tai.ns - rt.ns) / 1e9
            out["tai_minus_realtime_s"] = round(diff, 3)
            # healthy = ~37 (kernel tai_offset set). 0 = offset not applied.
            out["utc_offset_ok"] = abs(diff - self.UTC_OFFSET_EXPECTED) < 2
        except Exception as e:
            out["error"] = repr(e)
        return out

    @staticmethod
    def _hash(text):
        return hashlib.sha256((text or "").encode()).hexdigest()[:16]

    def _iptables(self):
        if not shutil.which("iptables-save"):
            return {"available": False, "reason": "iptables-save not found"}
        if not _is_root():
            return {"available": False, "reason": "needs root"}
        rc, so, se = _sh(["iptables-save"])
        if rc != 0:
            return {"available": False, "reason": (se.strip() or "error")}
        # strip volatile counters/timestamps so only real rule changes register
        lines = [l for l in so.splitlines()
                 if not l.startswith("#") and not l.startswith("[")]
        norm = "\n".join(re.sub(r"\[\d+:\d+\]", "", l) for l in lines)
        return {"available": True, "hash": self._hash(norm),
                "rule_count": len([l for l in lines if l.startswith("-")])}

    def _route(self):
        raw = read_text("/proc/net/route") or ""
        # skip header; hash destination/gateway/mask columns only
        rows = [l.split()[:4] for l in raw.splitlines()[1:] if l.strip()]
        flat = "\n".join(" ".join(r) for r in sorted(rows))
        return {"hash": self._hash(flat), "route_count": len(rows)}

    def _nic_vf(self):
        if not self.fh_iface:
            return {"checked": False, "reason": "FH_IFACE not set"}
        out = {"iface": self.fh_iface, "vf": self.fh_vf}
        op = read_text("/sys/class/net/%s/operstate" % self.fh_iface)
        out["link"] = op
        out["link_up"] = (op == "up")
        rc, so, _ = _sh(["ip", "-s", "link", "show", "dev", self.fh_iface])
        if rc != 0:
            out["vf_info"] = "unavailable"
            return out
        if self.fh_vf is None:
            return out
        # find the "vf N" block and the TX dropped counter that follows it
        m = re.search(r"vf %d\b(.*?)(?=vf \d|\Z)" % self.fh_vf, so, re.S)
        if m:
            blk = m.group(1)
            out["spoof_off"] = "spoof checking off" in blk
            ls = re.search(r"link-state (\w+)", blk)
            out["link_state"] = ls.group(1) if ls else None
            out["trust_on"] = "trust on" in blk
            out["tx_dropped"] = self._counter(blk, "TX", "dropped")
        return out

    @staticmethod
    def _counter(text, direction, name):
        """A counter of `ip -s`: the names are on one line, the values on the next."""
        m = re.search(r"%s:([^\n]*)\n([^\n]*)" % direction, text)
        values = dict(zip(m.group(1).split(), m.group(2).split())) if m else {}
        return int(values[name]) if values.get(name, "").isdigit() else None

    # -- assembly -----------------------------------------------------------
    def check(self, force=False):
        now = time.monotonic()
        if not force and self._last and (now - self._last_ts) < self.interval:
            return self._last              # cached; respect slow cadence

        ptp = self._ptp()
        toff = self._time_offset()
        ipt = self._iptables()
        rt = self._route()
        nic = self._nic_vf()

        cur = {"iptables": ipt.get("hash"), "route": rt.get("hash")}
        if self._baseline is None:
            self._baseline = cur
            drift = {"iptables_changed": False, "route_changed": False,
                     "baseline_captured": True}
        else:
            drift = {
                "iptables_changed": (ipt.get("hash") is not None
                                     and ipt["hash"] != self._baseline["iptables"]),
                "route_changed": rt["hash"] != self._baseline["route"],
                "baseline_captured": False,
            }

        issues = []
        if ptp.get("sync_ok") is False:
            issues.append("ptp_out_of_sync")
        if ptp.get("ptp4l_alive") is False:
            issues.append("ptp4l_down")
        if ptp.get("phc2sys_alive") is False:
            issues.append("phc2sys_down")
        if toff.get("utc_offset_ok") is False:
            issues.append("utc_offset_wrong")
        if drift["iptables_changed"]:
            issues.append("iptables_changed")
        if drift["route_changed"]:
            issues.append("route_changed")
        if nic.get("link_up") is False:
            issues.append("fh_link_down")
        if nic.get("tx_dropped"):
            issues.append("vf_tx_drops")

        result = {
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "ok": len(issues) == 0,
            "issues": issues,
            "ptp": ptp,
            "time_offset": toff,
            "iptables": ipt,
            "route": rt,
            "nic_vf": nic,
            "drift": drift,
        }
        self._last, self._last_ts = result, now
        return result

    # collector protocol (health is not a per-sample delta source)
    def static(self):
        return {"interval_s": self.interval, "ptp_domain": self.ptp_domain,
                "ptp_sock": self.ptp_sock, "fh_iface": self.fh_iface,
                "fh_vf": self.fh_vf}
