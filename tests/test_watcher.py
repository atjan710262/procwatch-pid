import tempfile
import unittest
from pathlib import Path

from src.procwatch import ALIVE, LIMIT, RESTARTED, EventStore, Watcher


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pid_file = self.root / "app.pid"
        self.store = EventStore(self.root / "events.db")
        self.addCleanup(self.store.close)

    def write_pid(self, value):
        self.pid_file.write_text(f"{value}\n", encoding="utf-8")

    def make_watcher(self, **kwargs):
        calls = []
        kwargs.setdefault("runner", calls.append)
        watcher = Watcher(self.pid_file, ["run/app"], store=self.store, **kwargs)
        return watcher, calls

    def test_live_pid_is_left_alone(self):
        self.write_pid(4242)
        watcher, calls = self.make_watcher(probe=lambda pid: True)
        self.assertEqual(watcher.tick(), ALIVE)
        self.assertEqual(calls, [])
        self.assertEqual(self.store.counts(self.pid_file, RESTARTED), 0)

    def test_missing_pid_triggers_restart(self):
        watcher, calls = self.make_watcher(probe=lambda pid: False)
        self.assertEqual(watcher.tick(), RESTARTED)
        self.assertEqual(calls, [["run/app"]])
        self.assertEqual(self.store.counts(self.pid_file, RESTARTED), 1)

    def test_dry_run_skips_runner(self):
        self.write_pid(99)
        watcher, calls = self.make_watcher(probe=lambda pid: False, dry_run=True)
        self.assertEqual(watcher.tick(), RESTARTED)
        self.assertEqual(calls, [])
        self.assertEqual(self.store.counts(self.pid_file, RESTARTED), 1)

    def test_restart_budget_stops_loop(self):
        self.write_pid(1)
        watcher, calls = self.make_watcher(probe=lambda pid: False, max_restarts=2)
        self.assertEqual(watcher.run(iterations=5), LIMIT)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.store.counts(self.pid_file, RESTARTED), 2)

    def test_once_returns_after_one_cycle(self):
        self.write_pid(1)
        watcher, calls = self.make_watcher(probe=lambda pid: True)
        self.assertEqual(watcher.run(iterations=1), ALIVE)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
