import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from features import login_startup


class LinuxStartupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(login_startup.sys, "platform", "linux"))
        self.enterContext(patch.object(login_startup, "_home", return_value=self.home))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(login_startup, "launch_command", return_value=["/opt/evanovar-ram/EvanovarRAM"]))

    def test_enable_writes_an_autostart_entry_and_disable_removes_it(self):
        self.assertFalse(login_startup.is_startup_enabled())
        self.assertTrue(login_startup.set_startup_enabled(True))
        path = self.home / ".config" / "autostart" / "evanovar-ram.desktop"
        self.assertTrue(login_startup.is_startup_enabled())
        self.assertIn("Exec=/opt/evanovar-ram/EvanovarRAM", path.read_text(encoding="utf-8"))

        self.assertTrue(login_startup.set_startup_enabled(False))
        self.assertFalse(path.exists())
        self.assertTrue(login_startup.set_startup_enabled(False))  # idempotent

    def test_xdg_config_home_is_used_when_absolute(self):
        custom = self.home / "cfg"
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(custom)}):
            login_startup.set_startup_enabled(True)
        self.assertTrue((custom / "autostart" / "evanovar-ram.desktop").is_file())

    def test_paths_with_spaces_are_quoted_in_exec(self):
        with patch.object(login_startup, "launch_command", return_value=["/opt/My Apps/EvanovarRAM"]):
            login_startup.set_startup_enabled(True)
        text = (self.home / ".config" / "autostart" / "evanovar-ram.desktop").read_text(encoding="utf-8")
        self.assertIn('Exec="/opt/My Apps/EvanovarRAM"', text)


class MacOSStartupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(login_startup.sys, "platform", "darwin"))
        self.enterContext(patch.object(login_startup, "_home", return_value=self.home))
        self.enterContext(patch.object(login_startup, "launch_command", return_value=["/Applications/Evanovar RAM.app/Contents/MacOS/EvanovarRAM"]))

    def test_enable_writes_a_launch_agent_plist(self):
        login_startup.set_startup_enabled(True)
        path = self.home / "Library" / "LaunchAgents" / "com.evanovar.ram.plist"
        with open(path, "rb") as handle:
            plist = plistlib.load(handle)
        self.assertEqual(plist["Label"], "com.evanovar.ram")
        self.assertEqual(plist["ProgramArguments"][0], "/Applications/Evanovar RAM.app/Contents/MacOS/EvanovarRAM")
        self.assertTrue(plist["RunAtLoad"])
        self.assertTrue(login_startup.is_startup_enabled())

        login_startup.set_startup_enabled(False)
        self.assertFalse(path.exists())


class UnsupportedPlatformTests(unittest.TestCase):
    def test_other_platforms_report_unsupported(self):
        with patch.object(login_startup.sys, "platform", "win32"):
            result = login_startup.set_startup_enabled(True)
        self.assertEqual(result.code, "PLATFORM_UNSUPPORTED")
        self.assertFalse(login_startup.is_startup_enabled())


if __name__ == "__main__":
    unittest.main()
