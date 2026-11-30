"""dagi RPA script helpers: desktop lock (one holder of the real mouse and keyboard).

Same file and format as rpa/lock.py, `~/.dagi/rpa/desktop.lock` with `{pid, agent, since}`, so
a script and a dagi agent never drive the desktop at the same time. A holder whose PID is
dead is taken over.
"""
# requires: psutil
TEMPLATE_VERSION = 1

import datetime as _dt
import json
import os
import pathlib
import time


class DesktopBusy(Exception):
    """Another (pid, agent) holds the desktop lock."""

    def __init__(self, holder_agent, since):
        super().__init__(f"desktop is locked by {holder_agent!r} since {since}")
        self.holder_agent = holder_agent
        self.since = since


class DesktopLock:
    grace_s = 2.0  # an unreadable file younger than this may be mid-write

    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path is not None else pathlib.Path.home() / ".dagi" / "rpa" / "desktop.lock"

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or not {"pid", "agent", "since"} <= data.keys():
            return None
        return data

    def _write(self, agent):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"pid": os.getpid(), "agent": agent,
                              "since": _dt.datetime.now(_dt.timezone.utc).isoformat()}).encode("utf-8")
        fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)

    def _age(self):
        try:
            return time.time() - self.path.stat().st_mtime
        except OSError:
            return self.grace_s

    def acquire(self, agent):
        import psutil

        try:
            self._write(agent)
            return
        except FileExistsError:
            pass
        holder = self._read()
        if holder is not None:
            if holder["pid"] == os.getpid() and holder["agent"] == agent:
                return
            if psutil.pid_exists(holder["pid"]):
                raise DesktopBusy(holder["agent"], holder["since"])
        elif self._age() < self.grace_s:
            raise DesktopBusy("<starting>", "just now")
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        try:
            self._write(agent)
        except FileExistsError:
            holder = self._read() or {"agent": "<unknown>", "since": "just now"}
            raise DesktopBusy(holder["agent"], holder["since"]) from None

    def release(self, agent):
        holder = self._read()
        if holder is not None and holder["pid"] == os.getpid() and holder["agent"] == agent:
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass

    def holder(self):
        return self._read()
