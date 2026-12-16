"""The outlet map and the settings, from an INI file. Wrong settings stop the start.

The map is data, not code: a server has one or more outlets and a state, an RU
has one outlet. Every outlet must be in allowed_outlets, so a typing error can
never make the collector read the outlet of another team.
"""
import configparser
import os
import stat

STATES = ("connected", "not_connected")
MIN_POLL_S = 1.0


class ConfigError(ValueError):
    pass


class Group:
    def __init__(self, kind, name, outlets, state="connected", floor_w=None):
        self.kind, self.name, self.outlets = kind, name, outlets
        self.state, self.floor_w = state, floor_w


class Config:
    auth_required = True        # the agent's token model; never off here

    def __init__(self, path):
        p = configparser.ConfigParser(interpolation=None)
        if not p.read(path):
            raise ConfigError("cannot read %s" % path)
        self.path = path
        self.host = _need(p, "pdu", "host")
        self.allowed = set(_outlets(_need(p, "pdu", "allowed_outlets")))
        self.poll_s = _number(p.get("pdu", "poll_s", fallback="5"), "poll_s")
        if self.poll_s < MIN_POLL_S:
            raise ConfigError("poll_s %g is below %g s" % (self.poll_s, MIN_POLL_S))
        self.quality_s = _number(p.get("pdu", "quality_s", fallback="60"), "quality_s")
        self.retention_s = _number(p.get("pdu", "retention_s", fallback="21600"), "retention_s")
        self.timeout_s = _number(p.get("pdu", "timeout_s", fallback="4"), "timeout_s")
        self.pin_sha256 = pin(p.get("pdu", "pin_sha256", fallback=""))
        self.credentials_file = _need(p, "pdu", "credentials_file")
        self.listen = [a.strip() for a in p.get("api", "listen", fallback="127.0.0.1").split(",")
                       if a.strip()]
        self.port = int(_number(p.get("api", "port", fallback="5020"), "port"))
        self.auth_token_file = _need(p, "api", "token_file")
        self.groups = _groups(p)
        self._check_outlets()

    @property
    def outlets(self):
        """Every outlet that is read, in order."""
        return sorted({o for g in self.groups for o in g.outlets})

    def _check_outlets(self):
        if not self.groups:
            raise ConfigError("no [server.NAME] or [ru.NAME] section")
        seen = {}
        for g in self.groups:
            for o in g.outlets:
                if o not in self.allowed:
                    raise ConfigError("outlet %d of %s %s is not in allowed_outlets"
                                      % (o, g.kind, g.name))
                if o in seen:
                    raise ConfigError("outlet %d is in %s and in %s" % (o, seen[o], g.name))
                seen[o] = g.name

    def credentials(self):
        """(user, password) from a file that only its owner can read."""
        private_file(self.credentials_file)
        p = configparser.ConfigParser(interpolation=None)
        p.read(self.credentials_file)
        return _need(p, "pdu", "user"), _need(p, "pdu", "password")


def pin(text):
    """The SHA-256 fingerprint of the PDU certificate, as 64 lowercase hex digits."""
    digits = text.strip().split("=")[-1].replace(":", "").lower()
    if len(digits) != 64 or any(c not in "0123456789abcdef" for c in digits):
        raise ConfigError("[pdu] pin_sha256 must be the SHA-256 fingerprint of the PDU "
                          "certificate (docs/3-operations/pdu-collector.md, section 4)")
    return digits


def private_file(path):
    """Refuse a file that a group or other users can read or write."""
    try:
        mode = os.stat(path).st_mode
    except OSError:
        raise ConfigError("%s is missing" % path)
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ConfigError("%s has mode %03o; it must be 600" % (path, mode & 0o777))


def _groups(p):
    out = []
    for section in p.sections():
        kind, _, name = section.partition(".")
        if kind == "server" and name:
            state = p.get(section, "state", fallback="connected")
            if state not in STATES:
                raise ConfigError("[%s] state must be one of %s" % (section, ", ".join(STATES)))
            floor = _number(p.get(section, "floor_w", fallback="50"), section + " floor_w")
            out.append(Group("server", name, _outlets(_need(p, section, "outlets")), state, floor))
        elif kind == "ru" and name:
            out.append(Group("ru", name, _outlets(_need(p, section, "outlet"))))
    return out


def _need(p, section, key):
    value = p.get(section, key, fallback="").strip()
    if not value:
        raise ConfigError("[%s] %s is missing" % (section, key))
    return value


def _outlets(text):
    try:
        out = [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ConfigError("outlets must be numbers: %r" % text)
    if not out or min(out) < 1:
        raise ConfigError("outlets must be numbers from 1: %r" % text)
    return out


def _number(text, name):
    try:
        return float(text)
    except ValueError:
        raise ConfigError("%s must be a number: %r" % (name, text))
