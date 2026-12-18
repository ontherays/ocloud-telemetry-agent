"""REST API of the collector, in the style of the agent.

    GET /healthz    open: ts, version, poll_s, newest sample age
    GET /window     token: server and RU power between two Unix times
    GET /metrics    token: Prometheus text format, prefix ocloud_telemetry_pdu_
"""
import json
import math
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from agent.api.auth import allowed
from agent.util import log

from .collector import WindowError, WindowTooOld, poll_interval

PREFIX = "ocloud_telemetry_pdu_"


def healthz(app, query):
    c = app.collector
    return 200, {"ok": True, "ts": c.clock(), "version": app.version,
                 "poll_s": poll_interval(c.cfg.poll_s, c.errors),
                 "newest_sample_age_s": c.newest_age_s()}, "json"


def window(app, query):
    try:
        start, end = _seconds(query, "from"), _seconds(query, "to")
        return 200, app.collector.window(start, end), "json"
    except WindowTooOld as e:
        return 410, {"error": str(e)}, "json"
    except WindowError as e:
        return 422, {"error": str(e)}, "json"


def metrics(app, query):
    return 200, exposition(app), "text"


ROUTES = {"/healthz": healthz, "/window": window, "/metrics": metrics}


def exposition(app):
    c, lines = app.collector, []
    owner = {n: g for g in c.cfg.groups for n in g.outlets}

    def family(name, kind, text, samples, polled=None):
        """polled(sample) gives the poll time of the reading, or None for no timestamp."""
        lines.extend(["# HELP %s%s %s" % (PREFIX, name, text),
                      "# TYPE %s%s %s" % (PREFIX, name, kind)])
        for sample in samples:
            labels, v = sample[:2]
            line = "%s%s{%s} %s" % (PREFIX, name, labels, _number(v))
            ms = _poll_ms(polled(sample), c.clock()) if polled else None
            lines.append(line if ms is None else "%s %d" % (line, ms))

    def outlet_labels(n):
        g = owner[n]
        return 'outlet="%d",server="%s",ru="%s"' % (
            n, g.name if g.kind == "server" else "", g.name if g.kind == "ru" else "")

    def wall(sample):
        return sample[2]

    outlets = sorted(c.outlets.items())
    # Energy and power carry the poll time of their reading, as in /window
    family("outlet_energy_joules_total", "counter",
           "Energy integrated from the outlet power samples since the collector started.",
           [(outlet_labels(n), o.series.copy().columns["j"][-1], o.wall)
            for n, o in outlets if o.series.span()], wall)
    family("outlet_power_watts", "gauge", "Newest outlet power sample.",
           [(outlet_labels(n), o.watts, o.wall) for n, o in outlets if o.watts is not None], wall)
    family("outlet_last_sample_timestamp_seconds", "gauge",
           "Unix time of the newest outlet power sample, from the collector clock.",
           [(outlet_labels(n), o.wall) for n, o in outlets if o.wall is not None])
    family("outlet_meter_energy_ratio", "gauge",
           "Integrated energy divided by the PDU Wh counter, over gap-free spans.",
           [(outlet_labels(n), c.check[n].ratio()) for n, _ in outlets
            if c.check[n].ratio() is not None])
    family("server_connected", "gauge", "1 when the server power is metered.",
           [('server="%s"' % g.name, 1 if g.state == "connected" else 0, _newest(c, g))
            for g in c.cfg.groups if g.kind == "server"], wall)
    family("poll_errors_total", "counter", "Failed polls of the PDU.",
           [("", c.errors_total)])
    family("info", "gauge", "Collector version.",
           [('version="%s"' % app.version, 1)])
    return "\n".join(lines) + "\n"


class App:
    def __init__(self, collector, token, version):
        self.collector, self.token, self.version = collector, token, version


class Handler(BaseHTTPRequestHandler):
    app = None

    def do_GET(self):
        url = urlsplit(self.path)
        route = ROUTES.get(url.path)
        try:
            if route is None:
                status, content, kind = 404, {"error": "no such route"}, "json"
            elif url.path != "/healthz" and not allowed(self.app.token,
                                                        self.headers.get("Authorization")):
                status, content, kind = 401, {"error": "a valid bearer token is required"}, "json"
            else:
                status, content, kind = route(self.app, parse_qs(url.query))
        except Exception as e:
            log("ERROR: GET %s: %s" % (url.path, type(e).__name__))
            status, content, kind = 500, {"error": "internal error"}, "json"
        self._send(status, content, kind)

    def _send(self, status, content, kind):
        if kind == "json":
            data, ctype = json.dumps(content).encode(), "application/json"
        else:
            data, ctype = content.encode(), "text/plain; version=0.0.4"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True


def make_servers(app, addresses, port):
    """One server for each listen address, so no other interface is served."""
    handler = type("PduHandler", (Handler,), {"app": app})
    return [Server((a, port), handler) for a in addresses]


def serve_all(servers):
    threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in servers]
    for t in threads:
        t.start()
    return threads


def _seconds(query, name):
    try:
        value = float(query[name][0])
    except (KeyError, ValueError):
        raise WindowError("%s must be a time in Unix seconds" % name)
    if not math.isfinite(value):
        raise WindowError("%s must be a time in Unix seconds" % name)
    return value


def _newest(collector, group):
    """The newest poll time of the group's outlets, or None before the first reading."""
    walls = [collector.outlets[n].wall for n in group.outlets if collector.outlets[n].wall is not None]
    return max(walls) if walls else None


def _poll_ms(wall, now):
    """Milliseconds of the poll time, never later than now (a clock step back)."""
    if wall is None:
        return None
    return math.floor(min(wall, now) * 1000)


def _number(v):
    return str(v) if isinstance(v, int) else repr(float(v))
