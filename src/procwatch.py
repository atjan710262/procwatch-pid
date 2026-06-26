"""Watch a PID file and restart a command when the process disappears."""

import os
from pathlib import Path

DEFAULT_INTERVAL = 2.0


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
