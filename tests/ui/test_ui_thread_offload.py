import unittest
from unittest.mock import patch

from PySide6.QtCore import QObject, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from utils import ui


def wait_until(condition, limit_ms=3000):
    waited = 0
    while not condition() and waited < limit_ms:
        QTest.qWait(20)
        waited += 20
    return condition()


class WaitForRobloxExitTests(unittest.TestCase):
    def setUp(self):
        QApplication.instance() or QApplication([])
        self.owner = QObject()
        self.calls = []

    def wait(self, timeout):
        ui.AccountManagerUIQt._wait_for_roblox_exit(self.owner, timeout, lambda: self.calls.append("done"))

    def test_callback_runs_once_roblox_has_exited(self):
        with patch.object(ui.actions, "is_roblox_running", side_effect=[True, True, False, False]):
            self.wait(3.0)
            self.assertTrue(wait_until(lambda: self.calls))
        self.assertEqual(self.calls, ["done"])

    def test_callback_runs_when_the_timeout_passes(self):
        with patch.object(ui.actions, "is_roblox_running", return_value=True):
            self.wait(0.3)
            self.assertTrue(wait_until(lambda: self.calls))
        self.assertEqual(self.calls, ["done"])

    def test_callback_is_only_called_once(self):
        with patch.object(ui.actions, "is_roblox_running", return_value=False):
            self.wait(3.0)
            wait_until(lambda: self.calls)
            QTest.qWait(500)
        self.assertEqual(self.calls, ["done"])

    def test_the_event_loop_keeps_running_while_waiting(self):
        ticks = []
        ticker = QTimer()
        ticker.setInterval(30)
        ticker.timeout.connect(lambda: ticks.append(1))
        ticker.start()
        with patch.object(ui.actions, "is_roblox_running", return_value=True):
            self.wait(0.6)
            wait_until(lambda: self.calls)
        ticker.stop()
        self.assertGreaterEqual(len(ticks), 8)


if __name__ == "__main__":
    unittest.main()
