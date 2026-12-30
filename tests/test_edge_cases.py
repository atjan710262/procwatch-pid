import tempfile
import unittest
from pathlib import Path

from src.procwatch import RESTARTED, EventStore, Watcher, pid_alive, read_pid


class EdgeCaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_blank_pid_file_reads_as_none(self):
        path = self.root / "blank.pid"
        path.write_text("\n\n", encoding="utf-8")
        self.assertIsNone(read_pid(path))

    def test_negative_pid_is_never_alive(self):
        self.assertFalse(pid_alive(-1))

    def test_garbage_pid_file_triggers_restart(self):
        path = self.root / "junk.pid"
        path.write_text("not-a-pid\n", encoding="utf-8")
        store = EventStore(self.root / "events.db")
        self.addCleanup(store.close)
        watcher = Watcher(path, ["run/app"], store=store,
                          probe=lambda pid: True, runner=lambda cmd: 0)
        self.assertEqual(watcher.tick(), RESTARTED)
        self.assertEqual(store.counts(path, RESTARTED), 1)


if __name__ == "__main__":
    unittest.main()
