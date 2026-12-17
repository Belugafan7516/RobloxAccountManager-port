import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import roblox_env


class PlatformSwitch:
    def __init__(self, test, name):
        test.enterContext(patch.object(roblox_env.sys, "platform", name))


class MacOSLocationTests(unittest.TestCase):
    def setUp(self):
        PlatformSwitch(self, "darwin")
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(roblox_env, "_home", return_value=self.home))

    def test_process_name_and_logs(self):
        self.assertEqual(roblox_env.roblox_process_names(), frozenset({"robloxplayer"}))
        self.assertEqual(roblox_env.roblox_log_dirs(), [self.home / "Library" / "Logs" / "Roblox"])

    def test_settings_default_to_the_first_candidate_when_none_exists(self):
        first = roblox_env.roblox_settings_candidates()[0]
        self.assertEqual(roblox_env.default_roblox_settings_path(), str(first))

    def test_an_existing_settings_file_wins_over_the_first_candidate(self):
        later = roblox_env.roblox_settings_candidates()[1]
        later.parent.mkdir(parents=True)
        later.write_text("<roblox/>", encoding="utf-8")
        self.assertEqual(roblox_env.default_roblox_settings_path(), str(later))


class LinuxLocationTests(unittest.TestCase):
    def setUp(self):
        PlatformSwitch(self, "linux")
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(roblox_env, "_home", return_value=self.home))
        self.sober = self.home / ".var" / "app" / "org.vinegarhq.Sober" / "data" / "sober"

    def test_sober_locations(self):
        self.assertEqual(roblox_env.roblox_log_dirs(), [self.sober / "sober_logs"])
        self.assertEqual(
            roblox_env.roblox_settings_candidates(),
            [self.sober / "appData" / "GlobalBasicSettings_13.xml"],
        )
        self.assertEqual(roblox_env.roblox_process_names(), frozenset({"sober"}))


class UnsupportedPlatformTests(unittest.TestCase):
    def test_nothing_is_reported_elsewhere(self):
        PlatformSwitch(self, "freebsd14")
        self.assertEqual(roblox_env.roblox_process_names(), frozenset())
        self.assertEqual(roblox_env.roblox_log_dirs(), [])
        self.assertEqual(roblox_env.default_roblox_settings_path(), "")


if __name__ == "__main__":
    unittest.main()
