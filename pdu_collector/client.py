"""Read-only JSON-RPC client of the Raritan PDU (PX4, firmware 4.3).

The PDU can switch outlets off, and other teams' servers are on it. This client
can only read:

  * a fixed allowlist of read methods, checked BEFORE a request is sent;
  * performBulk only with getReading inside, checked the same way;
  * the account is a view-only role (operations guide), so a bug still cannot
    switch or configure anything;
  * the PDU certificate must match a pinned SHA-256 fingerprint before anything
    is sent. Its self-signed certificate does not name the address, so the pin,
    not a CA, is the trust.

Paths and answer shapes follow the Raritan JSON-RPC documentation 4.3.11: a
call is a JSON-RPC 2.0 POST to the object URI, the value is in result._ret_,
and /bulk answers result.responses[].json. The credentials are never logged or
returned.
"""
import base64
import hashlib
import http.client
import json
import ssl

READ_METHODS = frozenset({"getOutlets", "getMetaData", "getSensors", "getReading"})
SESSION_PATH, SESSION_METHOD = "/session", "newSession"
BULK_PATH, BULK_METHOD = "/bulk", "performBulk"
ROOT = "/model/pdu/0"
POWER = "activePower"
QUALITY = ("voltage", "current", "powerFactor", "activeEnergy")


class NotAllowed(RuntimeError):
    """A call that is not a read call. Raised before anything is sent."""


class PduError(RuntimeError):
    """The PDU did not answer as expected. The text holds no credential."""


def check_call(path, method, inner=()):
    """The allowlist. Every request passes here first."""
    if path == SESSION_PATH and method == SESSION_METHOD and not inner:
        return
    if path == BULK_PATH and method == BULK_METHOD and inner:
        for m in inner:
            if m != "getReading":
                raise NotAllowed("%s is not allowed inside %s" % (m, BULK_METHOD))
        return
    if method in READ_METHODS and path not in (SESSION_PATH, BULK_PATH) and not inner:
        return
    raise NotAllowed("%s on %s is not a read call" % (method, path))


class PinMismatch(PduError):
    """The PDU certificate is not the pinned one. Nothing was sent."""


def pinned_context():
    """TLS without a CA check: the pin is checked on the connected socket instead."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class HttpsTransport:
    """One kept-alive HTTPS connection to the PDU, opened only to the pinned certificate."""

    def __init__(self, host, timeout, pin_sha256, connection=http.client.HTTPSConnection):
        self.host, self.timeout, self.pin = host, timeout, pin_sha256
        self.ctx = pinned_context()
        self.connection = connection
        self.conn = None

    def _open(self):
        conn = self.connection(self.host, timeout=self.timeout, context=self.ctx)
        conn.connect()
        der = conn.sock.getpeercert(binary_form=True) or b""
        seen = hashlib.sha256(der).hexdigest()
        if seen != self.pin:
            conn.close()
            raise PinMismatch("the PDU certificate (SHA-256 %s) does not match pin_sha256; "
                              "nothing was sent" % seen)
        return conn

    def __call__(self, path, body, headers):
        for attempt in (0, 1):      # a kept-alive connection can be closed by the PDU
            if self.conn is None:
                self.conn = self._open()
            try:
                self.conn.request("POST", path, body, headers)
                response = self.conn.getresponse()
                return response.status, response.read()
            except (OSError, http.client.HTTPException) as e:
                self.close()
                if attempt:
                    raise PduError("no answer from the PDU: %s" % type(e).__name__)

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None


class PduClient:
    def __init__(self, transport, user, password):
        self._send = transport
        self._basic = "Basic " + base64.b64encode(("%s:%s" % (user, password)).encode()).decode()
        self._token = None
        self._id = 0
        self.power_rids = {}        # outlet number -> activePower sensor URI
        self.quality_rids = {}      # (outlet number, quantity) -> sensor URI

    # ---------------------------------------------------------------- reads
    def resolve(self, outlets):
        """Find the sensor URIs of the outlets once, with read calls only."""
        listed = self._ret(ROOT, "getOutlets")
        for n in outlets:
            if n > len(listed):
                raise PduError("outlet %d does not exist (the PDU has %d)" % (n, len(listed)))
            rid = listed[n - 1]["rid"]
            label = str(self._ret(rid, "getMetaData").get("label", ""))
            if label != str(n):
                raise PduError("outlet %d has the label %r on the PDU" % (n, label))
            sensors = self._ret(rid, "getSensors")
            if not (sensors.get(POWER) or {}).get("rid"):
                raise PduError("outlet %d has no %s sensor" % (n, POWER))
            self.power_rids[n] = sensors[POWER]["rid"]
            for q in QUALITY:
                if (sensors.get(q) or {}).get("rid"):
                    self.quality_rids[(n, q)] = sensors[q]["rid"]

    def read_power(self):
        """{outlet: reading} of activePower, in one bulk request."""
        return self._readings(self.power_rids)

    def read_quality(self):
        """{(outlet, quantity): reading} of the slower quantities."""
        return self._readings(self.quality_rids)

    # -------------------------------------------------------------- requests
    def _readings(self, rids):
        keys = list(rids)
        calls = [{"rid": rids[k], "json": self._message("getReading", {})} for k in keys]
        result = self._call(BULK_PATH, BULK_METHOD, {"requests": calls},
                            inner=["getReading"] * len(calls))
        responses = result.get("responses") or []
        if len(responses) != len(keys):
            raise PduError("the bulk answer has %d parts, not %d" % (len(responses), len(keys)))
        out = {}
        for key, part in zip(keys, responses):
            body = part.get("json") or {}
            if part.get("statcode") == 200 and "result" in body:
                out[key] = body["result"].get("_ret_")
        return out

    def _ret(self, path, method):
        return self._call(path, method, {}).get("_ret_")

    def _call(self, path, method, params, inner=()):
        check_call(path, method, inner)
        if self._token is None:
            self._token = self._new_session()
        status, body = self._post(path, method, params, {"X-SessionToken": self._token})
        if status == 401:           # the session ended: one new session, then fail
            self._token = self._new_session()
            status, body = self._post(path, method, params, {"X-SessionToken": self._token})
        return self._result(status, body, method)

    def _new_session(self):
        check_call(SESSION_PATH, SESSION_METHOD)
        status, body = self._post(SESSION_PATH, SESSION_METHOD, {},
                                  {"Authorization": self._basic})
        token = (self._result(status, body, SESSION_METHOD) or {}).get("token")
        if not token:
            raise PduError("the PDU gave no session")
        return token

    def _post(self, path, method, params, headers):
        data = json.dumps(self._message(method, params)).encode()
        return self._send(path, data, dict(headers, **{"Content-Type": "application/json"}))

    def _message(self, method, params):
        self._id += 1
        return {"jsonrpc": "2.0", "method": method, "params": params, "id": self._id}

    @staticmethod
    def _result(status, body, method):
        if status != 200:
            raise PduError("%s: HTTP %d" % (method, status))
        try:
            answer = json.loads(body)
        except ValueError:
            raise PduError("%s: the answer is not JSON" % method)
        if "error" in answer:
            raise PduError("%s: JSON-RPC error %s" % (method, (answer["error"] or {}).get("code")))
        return answer.get("result") or {}
