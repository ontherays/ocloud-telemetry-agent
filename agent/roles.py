"""Role resolution: which processes are the workload, and which NF is which.

A capture targets a SET of roles ({DU, CU-UP, CU-CP, ...}), each with its own
matcher. Monolithic is the degenerate one-role case, so nothing about the working
mono path changes.

MEASURED on joule 2026-09-02 (these are the strings, not guesses):

    OCUDU mono    comm=gnb            'gnb -c /tmp/gnb-config.yml'
    OCUDU split   comm=odu            DU        \\
                  comm=ocuup          CU-UP      > vendor liveness probes are
                  comm=ocucp          CU-CP     /  `pgrep odu|ocuup|ocucp`
    OAI mono      comm=nr-softmodem   TWO pids in one container
    OAI split     comm=nr-softmodem   '-O /tmp/du.conf'    DU
                  comm=nr-softmodem   '-O /tmp/cucp.conf'  CU-CP
                  comm=nr-cuup        '-O /tmp/cuup.conf'  CU-UP

The CU and DU charts that ETHOS deploys (2026-12-20):

    OCUDU CU      comm=ocu            OCUDU DU  comm=odu
    OAI CU        comm=nr-softmodem   '-O /opt/oai-gnb/etc/gnb.yaml'
    OAI DU        comm=nr-softmodem   '-O /tmp/gnb.yaml', the same as OAI mono

Three consequences drive the design:

  * OCUDU splits cleanly on comm; OAI CANNOT -- its DU and CU-CP are the same
    binary and differ only in the config path on the cmdline. So both matcher
    kinds are mandatory.
  * A role is a SET of pids. OAI monolithic runs two `nr-softmodem` pids in one
    container, so `expect` means "at least N", never "exactly one".
  * An OAI DU and an OAI mono gNB start with the same command. Only a CU on the
    node tells them apart, so a matcher can ask for another role (with, without).

Why this module exists at all. In the 2026-08-27 split campaign the collector
followed `gnb-adapter` -- the O1 sidecar -- for all 52 runs, because none of
odu/ocuup/ocucp contains the substring "gnb", so the exact-match list was empty
and the substring fallback matched the only process that did. Per-role matching
plus a loud complete/incomplete verdict exist so that cannot recur silently.

The old substring fallback is also replaced. It was written for the kernel's
15-char comm truncation, but `token in comm` is the wrong direction for that: a
17-char configured name truncates to 15 and still does not match. The rule here
is `comm == token[:15]`, which handles truncation and cannot match a sidecar.
"""
import threading
import time
from collections import deque

from .util import proc_pids, read_text, parse_stat

TASK_COMM_LEN = 15          # kernel truncates /proc/<pid>/comm to 15 chars
_ATTRS = ("required", "expect", "kind", "location")


class RoleSpec:
    """One role and the matchers that identify its processes.

    Every declared matcher group must match (AND). Within a group, alternatives
    are OR. A process matching no role is not the workload.
    """

    def __init__(self, name, comm_exact=(), comm_sub=(), cmdline_sub=(),
                 cgroup_sub=(), pids=(), required=True, expect=1,
                 kind="process", location="local", with_role=None, without_role=None):
        self.name = name
        self.comm_exact = tuple(comm_exact)
        self.comm_sub = tuple(comm_sub)
        self.cmdline_sub = tuple(cmdline_sub)
        self.cgroup_sub = tuple(cgroup_sub)
        self.pids = tuple(int(p) for p in pids)
        self.required = bool(required)
        self.expect = int(expect)
        self.kind = kind
        self.location = location
        self.with_role = with_role
        self.without_role = without_role

    def conditional(self):
        return bool(self.with_role or self.without_role)

    def condition_met(self, present):
        """present: names of the roles that run without a condition."""
        return ((not self.with_role or self.with_role in present)
                and self.without_role not in present)

    def needs_cmdline(self):
        return bool(self.cmdline_sub)

    def needs_cgroup(self):
        return bool(self.cgroup_sub)

    def comm_only(self):
        """True if this role can be rejected on comm alone (the cheap path)."""
        return bool(self.comm_exact or self.comm_sub or self.pids)

    def match_comm(self, comm):
        """Returns the rule that matched, or None. Exact beats truncated."""
        if not comm:
            return None
        if self.comm_exact:
            if comm in self.comm_exact:
                return "comm-exact"
            for t in self.comm_exact:
                if len(t) > TASK_COMM_LEN and comm == t[:TASK_COMM_LEN]:
                    return "comm-truncated"
        if self.comm_sub and any(t in comm for t in self.comm_sub):
            return "comm-substring"
        if not self.comm_exact and not self.comm_sub:
            return "any"
        return None

    def matches(self, info):
        """info: {'pid','comm','cmdline','cgroup'} -> matching rule or None."""
        if self.pids and info["pid"] not in self.pids:
            return None
        rule = self.match_comm(info.get("comm"))
        if rule is None:
            return None
        if self.cmdline_sub:
            cl = info.get("cmdline") or ""
            if not all(t in cl for t in self.cmdline_sub):
                return None
            rule = "cmdline" if rule == "any" else rule + "+cmdline"
        if self.cgroup_sub:
            cg = info.get("cgroup") or ""
            if not any(t in cg for t in self.cgroup_sub):
                return None
            rule = rule + "+cgroup"
        if self.pids:
            rule = rule + "+pid"
        return rule

    def as_dict(self):
        return {"name": self.name, "comm_exact": list(self.comm_exact),
                "comm_sub": list(self.comm_sub),
                "cmdline_sub": list(self.cmdline_sub),
                "cgroup_sub": list(self.cgroup_sub),
                "pids": list(self.pids), "required": self.required,
                "expect": self.expect, "kind": self.kind,
                "location": self.location,
                "with": self.with_role, "without": self.without_role}


class RoleSpecError(ValueError):
    pass


def parse_roles(spec):
    """'du:comm=odu;cu-up:comm=ocuup,required=0' -> [RoleSpec, ...]

    Roles are ';'-separated, matchers ','-separated, `key=value` (exact) or
    `key~value` (substring). Whitespace and backslash-newline are ignored so a
    spec can be wrapped in a shell script. Matcher VALUES may not contain ',',
    ';' or the operator characters.

    Recognised keys: comm, cmdline, cgroup, pid, plus the attributes
    required/expect/kind/location. comm accepts 'a|b' alternatives.

    '||' separates alternative matcher groups of one role, and gives one RoleSpec
    for each group. with=ROLE and without=ROLE limit a group to a node where
    ROLE runs, or does not run. The attributes hold for the whole role.
    """
    if not spec or not spec.strip():
        return []
    out, seen = [], set()
    for chunk in spec.replace("\\\n", " ").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" not in chunk:
            raise RoleSpecError("role %r has no ':' (want name:matcher=value)" % chunk)
        name, rest = chunk.split(":", 1)
        name = name.strip()
        if not name:
            raise RoleSpecError("empty role name in %r" % chunk)
        if name in seen:
            raise RoleSpecError("duplicate role %r" % name)
        seen.add(name)
        attrs = {}
        groups = [_parse_group(name, group, attrs) for group in rest.split("||")]
        required = attrs.get("required", "1").lower() not in ("0", "false", "no")
        try:
            expect = int(attrs.get("expect", 1))
        except ValueError:
            raise RoleSpecError("expect= must be an integer in role %r" % name)
        out.extend(RoleSpec(name, required=required, expect=expect,
                            kind=attrs.get("kind", "process"),
                            location=attrs.get("location", "local"), **kw)
                   for kw in groups)
    _check_conditions(out)
    return out


def _parse_group(name, text, attrs):
    """One matcher group -> RoleSpec arguments. Role attributes go into attrs."""
    kw = {"comm_exact": [], "comm_sub": [], "cmdline_sub": [],
          "cgroup_sub": [], "pids": []}
    conditions = {}
    for tok in text.split(","):
        tok = tok.strip()
        if not tok:
            continue
        ie, isub = tok.find("="), tok.find("~")
        if ie < 0 and isub < 0:
            raise RoleSpecError("matcher %r in role %r has no '=' or '~'"
                                % (tok, name))
        if isub >= 0 and (ie < 0 or isub < ie):
            key, op, val = tok[:isub].strip(), "~", tok[isub + 1:].strip()
        else:
            key, op, val = tok[:ie].strip(), "=", tok[ie + 1:].strip()
        if not val:
            raise RoleSpecError("matcher %r in role %r has no value" % (tok, name))
        if key == "comm":
            alts = [a.strip() for a in val.split("|") if a.strip()]
            (kw["comm_sub"] if op == "~" else kw["comm_exact"]).extend(alts)
        elif key == "cmdline":
            kw["cmdline_sub"].append(val)
        elif key == "cgroup":
            kw["cgroup_sub"].append(val)
        elif key == "pid":
            kw["pids"].extend(int(p) for p in val.split("|") if p.strip())
        elif key in ("with", "without"):
            conditions[key + "_role"] = val
        elif key in _ATTRS:
            attrs[key] = val
        else:
            raise RoleSpecError("unknown matcher %r in role %r" % (key, name))
    if not any(kw.values()):
        # A role with no matchers would match every process on the node.
        raise RoleSpecError("role %r declares no matcher (want comm=, "
                            "cmdline~, cgroup~ or pid=)" % name)
    return dict(kw, **conditions)


def _check_conditions(specs):
    """A condition names a declared role that has no condition itself."""
    plain = {s.name for s in specs} - {s.name for s in specs if s.conditional()}
    for s in specs:
        for other in (s.with_role, s.without_role):
            if other and other not in plain:
                raise RoleSpecError("role %r depends on %r, which is not a role "
                                    "without a condition" % (s.name, other))


#: Every mode that ETHOS deploys. The cu role is the OAI or the OCUDU CU.
GNB_COMMS = "gnb,nr-softmodem"
DEPLOYED_ROLES = (
    "cu:comm=ocu||comm=nr-softmodem,cmdline~-O /opt/oai-gnb/etc/gnb.yaml,required=0;"
    "du:comm=odu||comm=nr-softmodem,cmdline~-O /tmp/gnb.yaml,with=cu,required=0;"
    "gnb:comm=gnb||comm=nr-softmodem,without=cu,required=0")


def mono_roles(comms):
    """The degenerate one-role case: a site's own GNB_COMM list, one role named 'gnb'.

    required=False because the A/no-gNB condition legitimately has no process,
    and the thread collector must stay optional there exactly as it is today.
    """
    return [RoleSpec("gnb", comm_exact=tuple(comms), required=False, expect=1)]


def container_of_cgroup(raw):
    """cgroup text -> container id. Works for cgroup v1 and v2."""
    if not raw:
        return None
    for line in raw.splitlines():
        parts = line.split(":", 2)
        if len(parts) != 3:
            continue
        for token in reversed(parts[2].strip("/").split("/")):
            t = token
            for pre in ("docker-", "crio-", "cri-containerd-"):
                if t.startswith(pre):
                    t = t[len(pre):]
            if t.endswith(".scope"):
                t = t[:-len(".scope")]
            if len(t) >= 32 and all(ch in "0123456789abcdef" for ch in t[:32]):
                return t[:64]
    return None


class RoleResolver:
    """Resolves role -> pids from /proc, with caching and churn detection.

    Caching is not an optimisation detail: the old collector walked all of /proc
    twice per sample (snapshot is called twice per window), and adding cmdline +
    cgroup reads to that would make measurement overhead grow with process count
    -- the exact failure the file sink was written to avoid. So: one walk per
    refresh_s, cmdline/cgroup read only for processes that already passed the
    comm filter, and per-(pid,starttime) caching of the immutable parts.

    Churn detection falls out of the same data. A role whose (pid, starttime) set
    changes mid-run means the NF restarted, and a run that averages across a
    restart is not a measurement.
    """

    def __init__(self, specs, refresh_s=5.0, clock=time.monotonic):
        self.specs = list(specs)
        self.refresh_s = float(refresh_s)
        self._clock = clock
        self._info = {}          # (pid, starttime) -> immutable info
        self._by_role = {}       # role -> [pid]
        self._rules = {}         # role -> matching rule that fired
        self._ident = {}         # role -> {(pid, starttime)}
        self._first_ident = {}   # role -> first non-empty identity set seen
        self.churn = {}          # role -> "pids changed: ... -> ..."
        self._last = None
        self.changes = deque(maxlen=1000)   # (clock time, role)
        self._lock = threading.RLock()      # sampler and API threads both ask

    # ------------------------------------------------------------- scanning
    def _needs_full_read(self):
        """True if some role cannot be rejected on comm alone."""
        return any(not s.comm_only() for s in self.specs)

    @staticmethod
    def _starttime(pid):
        raw = read_text("/proc/%d/stat" % pid)
        _, f = parse_stat(raw)
        try:
            return int(f[19])       # field 22 (starttime), 0-based at 19
        except (TypeError, IndexError, ValueError):
            return None

    def _read_info(self, pid, comm):
        st = self._starttime(pid)
        key = (pid, st)
        cached = self._info.get(key)
        if cached is not None:
            return cached
        cmdline = (read_text("/proc/%d/cmdline" % pid) or "")
        cmdline = cmdline.replace("\x00", " ").strip()
        cgroup = read_text("/proc/%d/cgroup" % pid) or ""
        info = {"pid": pid, "comm": comm, "cmdline": cmdline, "cgroup": cgroup,
                "container": container_of_cgroup(cgroup), "starttime": st}
        self._info[key] = info
        return info

    def _scan(self):
        full = self._needs_full_read()
        by_role, rules, ident, info_by_pid = {}, {}, {}, {}
        found = []          # (spec, pid, rule, info)
        for spec in self.specs:
            by_role[spec.name] = []
            ident[spec.name] = set()
        for pid in proc_pids():
            comm = read_text("/proc/%d/comm" % pid)
            if not comm:
                continue
            # cheap pass: does any role even consider this comm?
            candidates = [s for s in self.specs
                          if full or s.match_comm(comm) is not None]
            if not candidates:
                continue
            info = self._read_info(pid, comm)
            for spec in candidates:
                rule = spec.matches(info)
                if rule is not None:
                    found.append((spec, pid, rule, info))
        present = {spec.name for spec, _, _, _ in found if not spec.conditional()}
        for spec, pid, rule, info in found:
            if not spec.condition_met(present) or pid in by_role[spec.name]:
                continue
            by_role[spec.name].append(pid)
            rules.setdefault(spec.name, rule)
            ident[spec.name].add((pid, info["starttime"]))
            info_by_pid[pid] = info
        # prune the immutable cache to what still exists
        live = {(i["pid"], i["starttime"]) for i in info_by_pid.values()}
        self._info = {k: v for k, v in self._info.items() if k in live}
        return by_role, rules, ident, info_by_pid

    def begin_run(self):
        """Forget older restarts: churn is a property of one run."""
        with self._lock:
            self.refresh(force=True)
            self.churn = {}
            self._first_ident = {n: set(i) for n, i in self._ident.items() if i}

    def refresh(self, force=False):
        with self._lock:
            return self._refresh(force)

    def _refresh(self, force):
        now = self._clock()
        if not force and self._last is not None and (now - self._last) < self.refresh_s:
            return self._by_role
        by_role, rules, ident, info_by_pid = self._scan()
        for name, cur in ident.items():
            if self._last is not None and cur != self._ident.get(name):
                self.changes.append((now, name))
            first = self._first_ident.get(name)
            if not cur:
                continue
            if first is None:
                self._first_ident[name] = set(cur)
            elif cur != first:
                self.churn[name] = ("identity changed: %s -> %s"
                                    % (sorted(first), sorted(cur)))
        self._by_role, self._rules, self._ident = by_role, rules, ident
        self._info_by_pid = info_by_pid
        self._last = now
        return self._by_role

    # -------------------------------------------------------------- queries
    def pids_by_role(self):
        return self.refresh()

    def all_pids(self):
        out = []
        for pids in self.refresh().values():
            out.extend(pids)
        return sorted(set(out))

    def info(self, pid):
        self.refresh()
        return getattr(self, "_info_by_pid", {}).get(pid, {})

    def status(self):
        # Honours the refresh cache: /status can be polled without turning every
        # poll into a full /proc walk. `roles` CLI uses refresh_s=0 for freshness.
        by_role = self.refresh()
        out = {}
        for spec in self.specs:
            pids = sorted(by_role.get(spec.name, []))
            infos = [self.info(p) for p in pids]
            ok = len(pids) >= spec.expect if spec.required else True
            if pids:
                why = "matched by %s" % self._rules.get(spec.name, "?")
            elif spec.required:
                why = "NOT FOUND (required, expect>=%d)" % spec.expect
            else:
                why = "not found (optional)"
            out[spec.name] = {
                "pids": pids,
                "n_procs": len(pids),
                "expect": spec.expect,
                "required": spec.required,
                "kind": spec.kind,
                "location": spec.location,
                "ok": ok,
                "why": why,
                "matched_by": self._rules.get(spec.name),
                "comms": sorted({i.get("comm") for i in infos if i.get("comm")}),
                "cmdlines": sorted({i.get("cmdline") for i in infos if i.get("cmdline")}),
                "containers": sorted({i.get("container") for i in infos
                                      if i.get("container")}),
                "starttimes": sorted(i.get("starttime") for i in infos
                                     if i.get("starttime") is not None),
                "restarted": spec.name in self.churn,
            }
        return out

    def complete(self):
        """All REQUIRED roles satisfied. A declared-but-absent role is missing --
        never 'missing by design'."""
        st = self.status()
        return all(v["ok"] for v in st.values())

    def missing(self):
        return sorted(n for n, v in self.status().items() if not v["ok"])

    def _deployment(self, status):
        """With conditions, the running processes decide. Without, the roles do."""
        names = set(status)
        if any(s.conditional() for s in self.specs):
            names = {n for n, v in status.items() if v["pids"]}
        return "split" if len(names) > 1 else "monolithic"

    def report(self):
        st = self.status()
        return {
            "spec": [s.as_dict() for s in self.specs],
            "expected": list(dict.fromkeys(s.name for s in self.specs if s.required)),
            "deployment": self._deployment(st),
            "resolved": st,
            "missing": sorted(n for n, v in st.items() if not v["ok"]),
            "complete": all(v["ok"] for v in st.values()),
            "churn": dict(self.churn),
        }
