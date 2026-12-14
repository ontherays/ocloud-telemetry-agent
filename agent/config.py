"""Settings of one node.

Order: process environment, then the node file, then the default here. The node
file is <NODE_CONFIG_DIR>/<NODE_NAME>.env, with the same KEY=VALUE lines that a
systemd EnvironmentFile has. Lab values never have a default in the code.
"""
import os
import socket

from .roles import mono_roles, parse_roles
from .util import read_text


def parse_env_file(text):
    out = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def load_settings(environ):
    """The environment over the node file. Returns (settings, file, node)."""
    node = environ.get("NODE_NAME") or socket.gethostname()
    folder = environ.get("NODE_CONFIG_DIR", "")
    path = os.path.join(folder, "%s.env" % node) if folder else ""
    text = read_text(path) if path else None
    settings = parse_env_file(text)
    settings.update(environ)
    return settings, (path if text is not None else ""), node


class _Settings:
    def __init__(self, values):
        self.values = values

    def text(self, key, default=""):
        return self.values.get(key, default)

    def flag(self, key, default=False):
        v = self.values.get(key)
        return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")

    def number(self, key, default):
        try:
            return float(self.values.get(key, default))
        except (TypeError, ValueError):
            return default

    def integer(self, key):
        """An int, or None when the value is empty or not set."""
        try:
            return int(self.values.get(key, ""))
        except ValueError:
            return None

    def names(self, key, default=""):
        return tuple(x.strip() for x in self.text(key, default).split(",") if x.strip())


class Config:
    def __init__(self, environ=None):
        values, self.node_config_file, self.node = load_settings(
            os.environ if environ is None else environ)
        s = _Settings(values)
        self.interval = max(0.2, s.number("SAMPLE_INTERVAL", 1.0))
        self.retention_s = s.number("RETENTION_S", 21600.0)
        self.runs_dir = s.text("RUNS_DIR", "/mnt/debugging-logs/runs")
        # safety net for the file system of the runs, see retention.py. 0 = off
        self.runs_max_mb = s.number("RUNS_MAX_MB", 2048.0)
        self.runs_compress_after_days = s.number("RUNS_COMPRESS_AFTER_DAYS", 30.0)
        self.powercap_root = s.text("POWERCAP_ROOT", "/sys/class/powercap")
        self.gnb_comms = s.names("GNB_COMM", "gnb,nr-softmodem")
        # A capture targets a SET of roles. GNB_ROLES unset -> one role built from
        # GNB_COMM, i.e. exactly today's monolithic behaviour.
        #   split OCUDU: GNB_ROLES="du:comm=odu;cu-up:comm=ocuup"
        #   split OAI:   GNB_ROLES="du:comm=nr-softmodem,cmdline~/tmp/du.conf;..."
        self.roles_spec = s.text("GNB_ROLES")
        self.roles = parse_roles(self.roles_spec) or mono_roles(self.gnb_comms)
        self.role_refresh_s = s.number("ROLE_REFRESH_S", 5.0)
        self.deployment = "split" if len(self.roles) > 1 else "monolithic"
        self.pmu_owner_comms = s.names("PMU_OWNER_COMMS", "nr-softmodem,nr-cuup")
        self.pmu_shared_comms = s.names("PMU_SHARED_COMMS", "gnb,odu,ocuup,ocucp")
        self.min_samples = int(s.number("MIN_SAMPLES", 3))
        # Rendered config the gNB actually ran. Archived per run: two joule
        # deployments differed by 10 W and only the config explained it.
        self.gnb_config_path = s.text("GNB_CONFIG_PATH", "/mnt/debugging-logs/gnb-config.yml")
        # serve: a run can ask for them. once: they run when they are on.
        self.enable_perf = s.flag("ENABLE_PERF")
        self.perf_window = s.number("PERF_WINDOW", 1.0)
        self.enable_uncore = s.flag("ENABLE_UNCORE")
        self.uncore_window = s.number("UNCORE_WINDOW", 1.0)
        self.uncore_probe = s.flag("UNCORE_PROBE")  # UPI/AVX512
        self.enable_threads = s.flag("ENABLE_THREADS", True)
        self.enable_cpufreq = s.flag("ENABLE_CPUFREQ", True)
        self.enable_numa = s.flag("ENABLE_NUMA", True)
        self.enable_health = s.flag("ENABLE_HEALTH", True)
        self.health_interval = s.number("HEALTH_INTERVAL", 120.0)
        self.ptp_sock = s.text("PTP_SOCK")
        self.ptp_domain = s.integer("PTP_DOMAIN")
        self.ptp_client_dir = s.text("PTP_CLIENT_DIR")
        self.ptp_gm_identity = s.text("PTP_GM_IDENTITY")
        self.clock_source = s.text("CLOCK_SOURCE") or "unknown"
        self.fh_iface = s.text("FH_IFACE")
        self.fh_vf = s.integer("FH_VF")
        self.watch_pci = s.names("WATCH_PCI")  # PCI addresses, for the NUMA node
        self.thread_min_pct = s.number("THREAD_MIN_PCT", 0.0)
        self.redfish_url = s.text("REDFISH_URL")
        self.redfish_user = s.text("REDFISH_USER")
        self.redfish_pass = s.text("REDFISH_PASSWORD")
        self.redfish_chassis = s.text("REDFISH_CHASSIS", "1")
        self.redfish_verify_tls = s.flag("REDFISH_VERIFY_TLS", True)
        self.redfish_ca_file = s.text("REDFISH_CA_FILE")
        self.api_host = s.text("API_HOST", "0.0.0.0")
        self.api_port = int(s.number("API_PORT", 5010))
        self.auth_required = s.flag("AUTH_REQUIRED", True)
        self.auth_token_file = s.text("AUTH_TOKEN_FILE")

    def as_dict(self):
        d = dict(self.__dict__)
        if d.get("redfish_pass"):
            d["redfish_pass"] = "***redacted***"
        d["roles"] = [r.as_dict() for r in self.roles]
        return d
