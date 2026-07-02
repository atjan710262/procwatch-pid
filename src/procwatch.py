"""Watch a PID file and restart a command when the process disappears."""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_INTERVAL = 2.0
DEFAULT_MAX_RESTARTS = 5
EXIT_OK = 0
EXIT_LIMIT = 3

ALIVE = "alive"
RESTARTED = "restarted"
LIMIT = "limit"


def read_pid(path):
    """Return the integer PID stored in *path*, or None when it is unusable."""
    try:
        text = Path(path).read_text(encoding="utf-8").strip()
    except (FileNotFoundError, IsADirectoryError, PermissionError):
        return None
    if not text:
        return None
    try:
        pid = int(text.splitlines()[0].strip())
    except ValueError:
        return None
    return pid if pid > 0 else None


def pid_alive(pid):
    """Return True when a signal can be delivered to *pid*."""
    if pid is None or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class EventStore:
    """Append-only sqlite3 log of the transitions the watcher sees."""

    def __init__(self, path):
        self.path = str(path)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " pid_file TEXT NOT NULL,"
            " kind TEXT NOT NULL,"
            " pid INTEGER,"
            " at REAL NOT NULL)"
        )
        self._conn.commit()

    def record(self, pid_file, kind, pid, at=None):
        """Store one observation and commit it immediately."""
        self._conn.execute(
            "INSERT INTO events (pid_file, kind, pid, at) VALUES (?, ?, ?, ?)",
            (str(pid_file), kind, pid, time.time() if at is None else float(at)),
        )
        self._conn.commit()

    def counts(self, pid_file, kind):
        """Return how many rows of *kind* exist for *pid_file*."""
        row = self._conn.execute(
            "SELECT COUNT(*) FROM events WHERE pid_file = ? AND kind = ?",
            (str(pid_file), kind),
        ).fetchone()
        return int(row[0])

    def close(self):
        """Close the underlying connection."""
        self._conn.close()


class Watcher:
    """Poll a PID file and restart the command when the owner is gone."""

    def __init__(self, pid_file, restart_cmd, interval=DEFAULT_INTERVAL,
                 max_restarts=DEFAULT_MAX_RESTARTS, store=None,
                 probe=pid_alive, runner=None, sleep=time.sleep, dry_run=False):
        self.pid_file = Path(pid_file)
        self.restart_cmd = list(restart_cmd)
        self.interval = float(interval)
        self.max_restarts = int(max_restarts)
        self.store = store
        self.probe = probe
        self.runner = runner or _run_command
        self.sleep = sleep
        self.dry_run = dry_run

    def _record(self, kind, pid):
        if self.store is not None:
            self.store.record(self.pid_file, kind, pid)

    def restarts_used(self):
        """Return how many restarts this PID file already consumed."""
        if self.store is None:
            return 0
        return self.store.counts(self.pid_file, RESTARTED)

    def tick(self):
        """Run one observation cycle and report the outcome."""
        pid = read_pid(self.pid_file)
        if pid is not None and self.probe(pid):
            self._record(ALIVE, pid)
            return ALIVE
        if self.restarts_used() >= self.max_restarts:
            self._record(LIMIT, pid)
            return LIMIT
        if not self.dry_run:
            self.runner(self.restart_cmd)
        self._record(RESTARTED, pid)
        return RESTARTED

    def run(self, iterations=None):
        """Poll until the budget is spent or *iterations* cycles have run."""
        seen = 0
        while iterations is None or seen < iterations:
            outcome = self.tick()
            seen += 1
            if outcome == LIMIT:
                return LIMIT
            if iterations is None:
                self.sleep(self.interval)
        return ALIVE


def _run_command(command):
    """Spawn *command* without a shell and return its exit status."""
    return subprocess.run(command, check=False).returncode


def build_parser():
    """Build the argparse parser for the ``procwatch`` command."""
    parser = argparse.ArgumentParser(
        prog="procwatch",
        description="Restart a command when the PID file it owns goes stale.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="watch a PID file")
    run.add_argument("pid_file", help="path to the PID file to watch")
    run.add_argument("--restart", nargs="+", required=True, metavar="CMD",
                     help="command to run when the PID is gone")
    run.add_argument("--interval", type=float, default=DEFAULT_INTERVAL,
                     help="seconds between checks (default: %(default)s)")
    run.add_argument("--max-restarts", type=int, default=DEFAULT_MAX_RESTARTS,
                     help="spawns allowed per database (default: %(default)s)")
    run.add_argument("--db", default="procwatch.db", help="sqlite3 log path")
    run.add_argument("--once", action="store_true", help="run a single cycle")
    run.add_argument("--dry-run", action="store_true",
                     help="record restarts without spawning")
    return parser


def main(argv=None):
    """Entry point; returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.interval <= 0 or args.max_restarts < 0:
        parser.error("interval must be positive and max-restarts non-negative")
    store = EventStore(args.db)
    watcher = Watcher(
        args.pid_file,
        args.restart,
        interval=args.interval,
        max_restarts=args.max_restarts,
        store=store,
        dry_run=args.dry_run,
    )
    try:
        outcome = watcher.run(iterations=1 if args.once else None)
    finally:
        store.close()
    if outcome == LIMIT:
        print("restart budget exhausted", file=sys.stderr)
        return EXIT_LIMIT
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
