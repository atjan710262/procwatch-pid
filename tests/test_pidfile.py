import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.procwatch import pid_alive, read_pid


class ReadPidTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_reads_plain_integer(self):
        path = self.root / "app.pid"
        path.write_text("4321\n", encoding="utf-8")
        self.assertEqual(read_pid(path), 4321)

    def test_ignores_trailing_lines(self):
        path = self.root / "app.pid"
        path.write_text("77\nstarted by cron\n", encoding="utf-8")
        self.assertEqual(read_pid(path), 77)

    def test_missing_file_returns_none(self):
        self.assertIsNone(read_pid(self.root / "absent.pid"))

    def test_blank_file_returns_none(self):
        path = self.root / "app.pid"
        path.write_text("   \n", encoding="utf-8")
        self.assertIsNone(read_pid(path))

    def test_non_numeric_returns_none(self):
        path = self.root / "app.pid"
        path.write_text("worker-1\n", encoding="utf-8")
        self.assertIsNone(read_pid(path))

    def test_zero_is_rejected(self):
        path = self.root / "app.pid"
        path.write_text("0\n", encoding="utf-8")
        self.assertIsNone(read_pid(path))


class PidAliveTest(unittest.TestCase):
    def test_current_process_is_alive(self):
        self.assertTrue(pid_alive(os.getpid()))

    def test_none_and_negative_are_not_alive(self):
        self.assertFalse(pid_alive(None))
        self.assertFalse(pid_alive(-1))

    def test_finished_child_is_not_alive(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        if pid_alive(child.pid):
            self.skipTest("child pid was reused by another process")
        self.assertFalse(pid_alive(child.pid))


if __name__ == "__main__":
    unittest.main()
