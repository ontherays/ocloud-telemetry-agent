"""REST API. ETHOS drives this.

    GET  /healthz            open, all other routes need the token
    GET  /catalog
    GET  /window?from=&to=&measurements=
    GET  /runs/{agent_run_id}/cpu-summary?baseline_start=&baseline_end=&traffic_start=&traffic_end=
    POST /experiment/start   {"label": "...", "meta": {...}, "measurements": [...]}
    POST /experiment/stop
    GET  /experiment/status
    GET  /health
    GET  /metrics            Prometheus text format
"""
import json
import math
import re
import signal
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from ..catalog import UnknownMeasurement
from ..cpu_summary import SummaryError
from ..service import RunConflict, WindowError, WindowTooOld
from ..util import log
from .auth import TokenError, allowed, load_token
from .metrics import CONTENT_TYPE, exposition

MAX_BODY = 64 * 1024


class ApiError(Exception):
    def __init__(self, status, message, **extra):
        super().__init__(message)
        self.status = status
        self.body = dict({"error": message}, **extra)


class Text(str):
    """An answer that is sent as it is, not as JSON."""


class Request:
    def __init__(self, query, body):
        self.query, self._body = query, body

    def json_object(self):
        try:
            body = json.loads(self._body) if self._body.strip() else {}
        except ValueError:
            raise ApiError(400, "the body is not valid JSON")
        if not isinstance(body, dict):
            raise ApiError(400, "the body must be a JSON object")
        return body

    def seconds(self, name):
        try:
            value = float(self.query[name][0])
        except (KeyError, ValueError):
            raise ApiError(422, "%s must be a time in Unix seconds" % name)
        if not math.isfinite(value):
            raise ApiError(422, "%s must be a time in Unix seconds" % name)
        return value


def get_window(agent, request):
    names = ",".join(request.query.get("measurements", [])).split(",")
    try:
        return 200, agent.window(request.seconds("from"), request.seconds("to"),
                                 [n.strip() for n in names if n.strip()])
    except WindowTooOld as e:
        raise ApiError(410, str(e), oldest=e.oldest)
    except (WindowError, UnknownMeasurement) as e:
        raise ApiError(422, str(e))


def get_cpu_summary(agent, request, run_id):
    windows = {kind: (request.seconds(kind + "_start"), request.seconds(kind + "_end"))
               for kind in ("baseline", "traffic")}
    try:
        return 200, agent.cpu_summary(run_id, windows)
    except SummaryError as e:
        raise ApiError(e.status, str(e))


def post_start(agent, request):
    body = request.json_object()
    meta, measurements = body.get("meta") or {}, body.get("measurements")
    if not isinstance(meta, dict):
        raise ApiError(400, "meta must be a JSON object")
    if measurements is not None and not (
            isinstance(measurements, list)
            and all(isinstance(m, str) for m in measurements)):
        raise ApiError(400, "measurements must be a list of IDs")
    try:
        return 201, agent.start(str(body.get("label") or "run"), meta, measurements)
    except RunConflict as e:
        raise ApiError(409, str(e))
    except UnknownMeasurement as e:
        raise ApiError(422, str(e))


def post_stop(agent, request):
    try:
        return 200, agent.stop()
    except RunConflict as e:
        raise ApiError(409, str(e))


def get_health(agent, request):
    report = agent.health_report()
    if not agent.health:
        raise ApiError(404, "the health collector is off", **report)
    return 200, report


ROUTES = {
    ("GET", "/healthz"): lambda agent, request: (200, agent.healthz()),
    ("GET", "/catalog"): lambda agent, request: (200, agent.catalog_report()),
    ("GET", "/window"): get_window,
    ("POST", "/experiment/start"): post_start,
    ("POST", "/experiment/stop"): post_stop,
    ("GET", "/experiment/status"): lambda agent, request: (200, agent.status()),
    ("GET", "/health"): get_health,
    ("GET", "/metrics"): lambda agent, request: (200, Text(exposition(agent))),
}
PATTERNS = {re.compile(r"/runs/([^/]+)/cpu-summary"): ("GET", get_cpu_summary)}


def find_route(method, path):
    """(handler, path arguments); ApiError 404 or 405 when no route fits."""
    route = ROUTES.get((method, path))
    if route is not None:
        return route, ()
    for pattern, (allowed_method, handler) in PATTERNS.items():
        match = pattern.fullmatch(path)
        if match:
            if method != allowed_method:
                raise ApiError(405, "no such route")
            return handler, match.groups()
    known = any(p == path for _, p in ROUTES)
    raise ApiError(405 if known else 404, "no such route")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30
    agent = None
    token = None

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self.close_connection = True     # the unread body would follow
            raise ApiError(413 if length > 0 else 400, "the body size is not accepted")
        return self.rfile.read(length)

    def _handle(self):
        url = urlsplit(self.path)
        try:
            body = self._read_body()
            if url.path != "/healthz" and not allowed(
                    self.token, self.headers.get("Authorization")):
                raise ApiError(401, "a valid bearer token is required")
            route, args = find_route(self.command, url.path)
            status, content = route(self.agent, Request(parse_qs(url.query), body), *args)
        except ApiError as e:
            status, content = e.status, e.body
        except Exception as e:
            log("ERROR: %s %s: %r" % (self.command, url.path, e))
            status, content = 500, {"error": "internal error"}
        self._send(status, content)

    do_GET = do_POST = _handle

    def _send(self, status, content):
        if isinstance(content, Text):
            data, kind = content.encode(), CONTENT_TYPE
        else:
            data, kind = json.dumps(content, default=str).encode(), "application/json"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True


def make_server(agent, host, port, token):
    handler = type("AgentHandler", (Handler,), {"agent": agent, "token": token})
    return Server((host, port), handler)


def serve(make_agent, cfg):
    """Run until a signal. The agent is made only after the port is ours."""
    try:
        token = load_token(cfg)
        server = make_server(None, cfg.api_host, cfg.api_port, token)
    except (TokenError, OSError) as e:
        log("ERROR: cannot serve: %s" % e)
        return 2
    if token is None:
        log("WARN: AUTH_REQUIRED is false: every client can start a run")
    agent = server.RequestHandlerClass.agent = make_agent()
    agent.start_sampling()
    agent.retention.start()

    def end(signum, frame):
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, end)
    signal.signal(signal.SIGINT, end)
    log("serving on %s:%d" % (cfg.api_host, cfg.api_port))
    server.serve_forever()
    try:
        agent.stop()             # an active run still gets its summary
    except RunConflict:
        pass
    agent.stop_sampling()
    agent.retention.stop()
    server.server_close()
    return 0
