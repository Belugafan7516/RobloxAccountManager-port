import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from features import anti_afk, multi_instance, window_tools
from features.window_tools import WindowInfo
from utils import desktop


class GridTests(unittest.TestCase):
    def test_grid_covers_the_area_without_overlap(self):
        cells = window_tools.grid_cells(4, 800, 600)
        self.assertEqual(cells, [(0, 0, 400, 300), (400, 0, 400, 300), (0, 300, 400, 300), (400, 300, 400, 300)])

    def test_grid_handles_zero_and_one_window(self):
        self.assertEqual(window_tools.grid_cells(0, 800, 600), [])
        self.assertEqual(window_tools.grid_cells(1, 800, 600), [(0, 0, 800, 600)])

    def test_explicit_column_count_is_used(self):
        cells = window_tools.grid_cells(3, 900, 300, cols=3)
        self.assertEqual([c[0] for c in cells], [0, 300, 600])


class ParserTests(unittest.TestCase):
    def test_wmctrl_lines_are_parsed_including_titles_with_spaces(self):
        output = "0x0a00001  0 1234 10 20 800 600 host Roblox Player\n0x0a00002  0 99 0 0 1 1 host x\n"
        windows = window_tools.parse_wmctrl(output)
        self.assertEqual(windows[0], WindowInfo("0x0a00001", 1234, 10, 20, 800, 600))
        self.assertEqual(len(windows), 2)

    def test_malformed_wmctrl_lines_are_skipped(self):
        self.assertEqual(window_tools.parse_wmctrl("garbage\n0x1 0 abc 0 0 1 1 h t\n"), [])

    def test_osascript_bounds_are_parsed(self):
        windows = window_tools.parse_osascript_windows("10,20,800,600\nbad\n0,0,400,300\n")
        self.assertEqual([(w.x, w.y, w.w, w.h) for w in windows], [(10, 20, 800, 600), (0, 0, 400, 300)])


class LinuxWindowToolTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(desktop, "is_macos", return_value=False))
        self.enterContext(patch.object(desktop, "is_linux", return_value=True))

    def test_arrange_moves_each_window_into_its_cell(self):
        calls = []
        windows = [WindowInfo("0x1", 1, 0, 0, 1, 1), WindowInfo("0x2", 2, 0, 0, 1, 1)]
        placed = window_tools.arrange_grid(windows, 800, 600, runner=lambda cmd: (calls.append(cmd) or (0, "")))
        self.assertEqual(placed, 2)
        self.assertEqual(calls[1], ["wmctrl", "-i", "-r", "0x2", "-e", "0,400,0,400,600"])

    def test_hide_and_show_use_wmctrl_hidden_state(self):
        window = WindowInfo("0x1", 1, 0, 0, 1, 1)
        seen = []
        window_tools.set_hidden(window, True, runner=lambda cmd: (seen.append(cmd) or (0, "")))
        window_tools.set_hidden(window, False, runner=lambda cmd: (seen.append(cmd) or (0, "")))
        self.assertIn("add,hidden", seen[0][-1])
        self.assertIn("remove,hidden", seen[1][-1])

    def test_failed_commands_are_not_counted(self):
        windows = [WindowInfo("0x1", 1, 0, 0, 1, 1)]
        self.assertEqual(window_tools.arrange_grid(windows, 800, 600, runner=lambda cmd: (1, "")), 0)


class MacWindowToolTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(desktop, "is_macos", return_value=True))
        self.enterContext(patch.object(desktop, "is_linux", return_value=False))

    def test_list_uses_system_events(self):
        seen = []
        windows = window_tools.list_windows(runner=lambda cmd: (seen.append(cmd) or (0, "1,2,3,4\n")))
        self.assertEqual(windows[0].w, 3)
        self.assertIn("RobloxPlayer", seen[0][2])

    def test_hide_targets_the_roblox_process(self):
        seen = []
        window_tools.set_hidden(WindowInfo("1", 0, 0, 0, 1, 1), True, runner=lambda cmd: (seen.append(cmd) or (0, "")))
        self.assertIn("set visible to false", seen[0][2])


class AntiAfkTests(unittest.TestCase):
    def test_linux_uses_xdotool_against_the_window(self):
        with patch.object(desktop, "is_macos", return_value=False), patch.object(desktop, "is_linux", return_value=True):
            self.assertEqual(anti_afk.keypress_command(WindowInfo("0xabc", 1, 0, 0, 1, 1)), ["xdotool", "key", "--window", "0xabc", "space"])

    def test_macos_uses_system_events_key_code(self):
        with patch.object(desktop, "is_macos", return_value=True), patch.object(desktop, "is_linux", return_value=False):
            command = anti_afk.keypress_command(WindowInfo("1", 0, 0, 0, 1, 1))
        self.assertIn(f"key code {anti_afk.MAC_KEY_CODE}", command[2])

    def test_unsupported_platform_sends_nothing(self):
        with patch.object(desktop, "is_macos", return_value=False), patch.object(desktop, "is_linux", return_value=False):
            self.assertFalse(anti_afk.send_keepalive(WindowInfo("1", 0, 0, 0, 1, 1), runner=lambda c: (0, "")))


class MultiInstanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.tmp / "home"
        self.enterContext(patch.dict("os.environ", {"HOME": str(self.home)}))

    def test_slugs_are_safe_and_do_not_collide(self):
        self.assertNotEqual(multi_instance.instance_slug("Ann Lee"), multi_instance.instance_slug("ann-lee"))
        slug = multi_instance.instance_slug("ÄÖ / ../evil")
        self.assertRegex(slug, r"^[a-z0-9-]+$")

    def test_bundle_identifiers_are_valid(self):
        bundle = multi_instance.mac_bundle_id("Ann Lee")
        self.assertRegex(bundle, r"^[A-Za-z0-9.-]+$")
        self.assertTrue(bundle.startswith("com.roblox.RobloxPlayer.ram."))

    def test_mac_clone_gets_its_own_bundle_id_and_is_signed(self):
        source = self.tmp / "Roblox.app"
        (source / "Contents").mkdir(parents=True)
        with open(source / "Contents" / "Info.plist", "wb") as handle:
            plistlib.dump({"CFBundleIdentifier": "com.roblox.RobloxPlayer"}, handle)
        seen = []
        result = multi_instance.prepare_mac_clone("Ann", source=source, runner=lambda c: (seen.append(c) or (0, "")))
        self.assertTrue(result)
        with open(Path(result.data["path"]) / "Contents" / "Info.plist", "rb") as handle:
            self.assertEqual(plistlib.load(handle)["CFBundleIdentifier"], multi_instance.mac_bundle_id("Ann"))
        self.assertEqual(seen[0][:4], ["codesign", "--force", "--deep", "--sign"])
        self.assertTrue((source / "Contents" / "Info.plist").is_file())

    def test_missing_roblox_is_reported(self):
        result = multi_instance.prepare_mac_clone("Ann", source=self.tmp / "absent.app", runner=lambda c: (0, ""))
        self.assertEqual(result.code, "ROBLOX_NOT_INSTALLED")

    def test_failed_signing_is_reported(self):
        source = self.tmp / "Roblox.app"
        (source / "Contents").mkdir(parents=True)
        with open(source / "Contents" / "Info.plist", "wb") as handle:
            plistlib.dump({"CFBundleIdentifier": "x"}, handle)
        result = multi_instance.prepare_mac_clone("Ann", source=source, runner=lambda c: (1, ""))
        self.assertEqual(result.code, "CLONE_SIGN_FAILED")

    def test_linux_launch_gives_each_account_its_own_data_dir(self):
        with patch.object(desktop, "is_macos", return_value=False), patch.object(desktop, "is_linux", return_value=True):
            seen = []
            result = multi_instance.launch_for_account("Ann", "roblox-player:1", runner=lambda c: (seen.append(c) or (0, "")))
            self.assertTrue(result)
            command = seen[0]
            self.assertIn(f"--env=XDG_DATA_HOME={multi_instance.linux_instance_dir('Ann')}", command)
            self.assertEqual(command[-1], "roblox-player:1")
            self.assertNotEqual(
                multi_instance.linux_instance_dir("Ann"), multi_instance.linux_instance_dir("Bob")
            )

    def test_launch_failure_is_reported(self):
        with patch.object(desktop, "is_macos", return_value=False), patch.object(desktop, "is_linux", return_value=True):
            result = multi_instance.launch_for_account("Ann", "roblox-player:1", runner=lambda c: (2, ""))
        self.assertEqual(result.code, "INSTANCE_LAUNCH_FAILED")


if __name__ == "__main__":
    unittest.main()
