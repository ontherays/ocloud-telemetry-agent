"""Run retention: a safety net for the file system that holds the run folders.

A closed run becomes <run>.tar.gz after some days. When all runs together are
above the size limit, the oldest archives go first, then the oldest closed runs.
A run without a summary is open and is never touched, and neither is any name
that is not the name of a run.
"""
import calendar
import json
import os
import re
import shutil
import tarfile
import threading
import time
from collections import deque, namedtuple

from .util import log, utc_from

RUN_NAME = re.compile(r"\d{8}T\d{6}Z-[\w-]+-[0-9a-f]{6}")
SUFFIX = ".tar.gz"
DAY_S = 86400.0
MB = 1024 * 1024
KEEP_DAYS = 7.0             # a younger run is never deleted

FIRST_PASS_S = 60.0
PASS_INTERVAL_S = 3600.0
BUSY_RETRY_S = 60.0

Entry = namedtuple("Entry", "path ended size kind")      # kind: open, closed, archive


def _end_time(folder):
    """End of a closed run, or None for an open one."""
    path = os.path.join(folder, "summary.json")
    try:
        with open(path) as f:
            text = json.load(f).get("t_end_utc")
        try:
            return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ"))
        except (TypeError, ValueError):
            return os.path.getmtime(path)
    except (OSError, ValueError, AttributeError):
        return None


def _files(folder):
    return [os.path.join(d, f) for d, _, names in os.walk(folder) for f in names]


def scan(root):
    """The runs in a folder, oldest first. Foreign names and links are left out."""
    out = []
    try:
        entries = list(os.scandir(root))
    except OSError:
        return out
    for e in entries:
        if RUN_NAME.fullmatch(e.name) and e.is_dir(follow_symlinks=False):
            ended = _end_time(e.path)
            size = sum(os.lstat(f).st_size for f in _files(e.path))
            out.append(Entry(e.path, ended, size, "open" if ended is None else "closed"))
        elif (e.name.endswith(SUFFIX) and RUN_NAME.fullmatch(e.name[:-len(SUFFIX)])
              and e.is_file(follow_symlinks=False)):
            st = e.stat(follow_symlinks=False)
            out.append(Entry(e.path, st.st_mtime, st.st_size, "archive"))
    return sorted(out, key=lambda r: (r.ended or 0.0, r.path))


def _same_content(a, b):
    while True:
        x, y = a.read(65536), b.read(65536)
        if x != y:
            return False
        if not x:
            return True


def _holds(archive, folder):
    """Does the archive hold every file of the folder, byte for byte?"""
    parent = os.path.dirname(folder)
    with tarfile.open(archive, "r:gz") as tar:
        for path in _files(folder):
            try:
                stored = tar.extractfile(os.path.relpath(path, parent))
            except KeyError:
                return False
            with open(path, "rb") as f:
                if stored is None or not _same_content(stored, f):
                    return False
    return True


def compress(run):
    """Replace the folder by its archive. The folder goes only after a check."""
    archive = run.path + SUFFIX
    if not os.path.exists(archive):     # it exists after an interrupted removal
        part = archive + ".part"
        with tarfile.open(part, "w:gz") as tar:
            tar.add(run.path, arcname=os.path.basename(run.path))
        os.utime(part, (run.ended, run.ended))     # the age of the archive
        os.replace(part, archive)
    if not _holds(archive, run.path):
        raise OSError("%s does not match its folder" % archive)
    shutil.rmtree(run.path)


class RunRetention(threading.Thread):
    daemon = True

    def __init__(self, root, max_mb, compress_after_days, busy=lambda: False,
                 now=time.time):
        super().__init__(name="retention")
        self.root = root
        self.max_mb = max(0.0, max_mb)
        self.compress_after_days = max(0.0, compress_after_days)
        self.busy = busy            # a run is active: do no work beside it
        self.now = now
        self._halt = threading.Event()
        self._actions = deque(maxlen=20)
        self._state = {"last_pass_utc": None}

    @property
    def enabled(self):
        return bool(self.max_mb or self.compress_after_days)

    def stop(self):
        self._halt.set()

    def status(self):
        return dict({"enabled": self.enabled, "max_mb": self.max_mb,
                     "compress_after_days": self.compress_after_days},
                    actions=list(self._actions), **self._state)

    def run(self):
        delay = FIRST_PASS_S
        while self.enabled and not self._halt.wait(delay):
            try:
                delay = PASS_INTERVAL_S if self.run_pass() else BUSY_RETRY_S
            except Exception as e:      # the next pass tries again
                log("WARN: retention: %r" % e)
                delay = PASS_INTERVAL_S

    def _act(self, name, action, run):
        path = os.path.basename(run.path)
        try:
            action()
        except (OSError, tarfile.TarError, EOFError) as e:
            name, path = "failed", "%s: %s" % (path, e)
        self._actions.append({"t_utc": utc_from(self.now()), "action": name, "run": path})
        log("retention: %s %s" % (name, path))
        return name != "failed"

    def _older(self, run, days):
        return run.kind != "open" and self.now() - run.ended >= days * DAY_S

    def run_pass(self):
        """One pass. False when an active run stopped it."""
        if self.compress_after_days:
            for run in scan(self.root):
                if run.kind == "closed" and self._older(run, self.compress_after_days):
                    if self.busy():
                        return False
                    self._act("compressed", lambda: compress(run), run)
        runs = scan(self.root)
        used = sum(r.size for r in runs)
        limit = self.max_mb * MB
        if limit and used > limit:
            candidates = [r for kind in ("archive", "closed") for r in runs
                          if r.kind == kind and self._older(r, KEEP_DAYS)]
            for run in candidates:
                if used <= limit:
                    break
                if self.busy():
                    return False
                remove = os.remove if run.kind == "archive" else shutil.rmtree
                if self._act("deleted", lambda: remove(run.path), run):
                    used -= run.size
            runs = scan(self.root)
            used = sum(r.size for r in runs)
            if used > limit:
                log("WARN: retention: the runs use %.1f MB, above RUNS_MAX_MB, and no "
                    "other run can be deleted" % (used / MB))
        self._state = {
            "last_pass_utc": utc_from(self.now()),
            "used_mb": round(used / MB, 2),
            "above_limit": bool(limit) and used > limit,
            "runs": sum(r.kind != "archive" for r in runs),
            "archives": sum(r.kind == "archive" for r in runs),
        }
        return True
