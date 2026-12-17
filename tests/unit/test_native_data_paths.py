import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import app_paths


class NativeDataPathsTests(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(
            patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home}, clear=True)
        )
        self.enterContext(patch.object(app_paths, "_active_data_dir", None))

    def expected_default(self, root):
        return os.path.join(root, "Evanovar", "RobloxAccountManager", "AccountManagerData")

    def test_macos_uses_application_support_even_with_xdg_set(self):
        os.environ["XDG_DATA_HOME"] = "/xdg/data"
        with patch.object(app_paths.sys, "platform", "darwin"):
            self.assertEqual(
                app_paths.get_default_data_dir(),
                self.expected_default(os.path.join(self.home, "Library", "Application Support")),
            )

    def test_linux_uses_absolute_xdg_path_and_trims_whitespace(self):
        custom = os.path.join(self.home, "custom", "data")
        os.environ["XDG_DATA_HOME"] = f"  {custom}  "
        with patch.object(app_paths.sys, "platform", "linux2"):
            self.assertEqual(app_paths.get_default_data_dir(), self.expected_default(custom))

    def test_linux_ignores_missing_blank_and_relative_xdg_paths(self):
        for value in (None, "", " \t", "relative/data", "~/data"):
            with self.subTest(value=value):
                if value is None:
                    os.environ.pop("XDG_DATA_HOME", None)
                else:
                    os.environ["XDG_DATA_HOME"] = value
                with patch.object(app_paths.sys, "platform", "linux"):
                    self.assertEqual(
                        app_paths.get_default_data_dir(),
                        self.expected_default(os.path.join(self.home, ".local", "share")),
                    )

    def test_other_platform_keeps_original_local_appdata_fallback(self):
        with patch.object(app_paths.sys, "platform", "other"):
            self.assertEqual(
                app_paths.get_default_data_dir(),
                self.expected_default(os.path.join(self.home, "AppData", "Local")),
            )

    def test_localappdata_takes_precedence_on_each_platform(self):
        os.environ["LOCALAPPDATA"] = os.path.join(self.home, "legacy")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.home, "xdg")
        for platform in ("darwin", "linux", "other"):
            with self.subTest(platform=platform), patch.object(app_paths.sys, "platform", platform):
                self.assertEqual(app_paths.get_default_data_dir(), self.expected_default(os.environ["LOCALAPPDATA"]))

    def test_empty_localappdata_falls_back_to_native_root(self):
        os.environ["LOCALAPPDATA"] = ""
        with patch.object(app_paths.sys, "platform", "darwin"):
            self.assertEqual(
                app_paths.get_default_data_dir(),
                self.expected_default(os.path.join(self.home, "Library", "Application Support")),
            )

    def test_native_profile_config_and_explicit_override_are_respected(self):
        os.environ["XDG_DATA_HOME"] = os.path.join(self.home, "xdg")
        profile_dir = Path(os.environ["XDG_DATA_HOME"], "Evanovar", "RobloxAccountManager")
        profile_dir.mkdir(parents=True)
        preferred = os.path.join(self.home, "preferred")
        (profile_dir / "profile.json").write_text(json.dumps({"data_dir": preferred}), encoding="utf-8")
        with patch.object(app_paths.sys, "platform", "linux"):
            self.assertEqual(app_paths.resolve_data_dir(), preferred)
            os.environ[app_paths.DATA_DIR_ENV] = os.path.join(self.home, "override")
            self.assertEqual(app_paths.resolve_data_dir(), os.environ[app_paths.DATA_DIR_ENV])


if __name__ == "__main__":
    unittest.main()
