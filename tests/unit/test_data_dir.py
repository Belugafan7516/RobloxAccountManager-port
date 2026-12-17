import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils import app_paths


_DATA_ROOT = {"path": ""}


def default_dir():
    return os.path.join(_DATA_ROOT["path"], "Evanovar", "RobloxAccountManager", "AccountManagerData")


class ResolveDataDirTests(unittest.TestCase):
    def setUp(self):
        self.local = self.enterContext(tempfile.TemporaryDirectory())
        _DATA_ROOT["path"] = self.local
        self.enterContext(patch.object(app_paths, "_native_user_data_root", return_value=self.local))
        self.enterContext(patch.object(app_paths, "_active_data_dir", None))
        os.environ.pop(app_paths.DATA_DIR_ENV, None)

    def test_default_folder_is_in_the_native_user_data_root(self):
        self.assertEqual(app_paths.resolve_data_dir(), default_dir())

    def test_folder_choice_applies_on_next_launch_and_override_takes_precedence(self):
        app_paths.initialize_data_dir()
        with tempfile.TemporaryDirectory() as custom, tempfile.TemporaryDirectory() as override:
            app_paths.set_preferred_data_dir(custom)
            self.assertEqual(app_paths._active_data_dir, default_dir())
            self.assertEqual(app_paths.resolve_data_dir(), custom)
            os.environ[app_paths.DATA_DIR_ENV] = override
            self.assertEqual(app_paths.resolve_data_dir(), override)
            os.environ.pop(app_paths.DATA_DIR_ENV)
            app_paths.initialize_data_dir()
            self.assertEqual(app_paths._active_data_dir, custom)
            app_paths.set_preferred_data_dir(None)
            self.assertEqual(app_paths.resolve_data_dir(), default_dir())

    def test_legacy_profile_is_copied_once_and_original_is_retained(self):
        with tempfile.TemporaryDirectory() as app_dir, patch.object(app_paths, "get_project_root", return_value=app_dir):
            legacy = Path(app_dir, "AccountManagerData")
            legacy.mkdir()
            settings = legacy / "ui_settings.json"
            settings.write_text('{"anti_afk_enabled": true}', encoding="utf-8")
            self.assertIsNone(app_paths.initialize_data_dir())
            imported = Path(default_dir(), settings.name)
            self.assertEqual(imported.read_bytes(), settings.read_bytes())
            self.assertTrue(settings.exists())
            imported.unlink()
            imported.parent.rmdir()
            self.assertIsNone(app_paths.initialize_data_dir())
            self.assertFalse(imported.exists())

    def test_failed_import_uses_legacy_and_can_be_retried(self):
        with tempfile.TemporaryDirectory() as app_dir, patch.object(app_paths, "get_project_root", return_value=app_dir):
            legacy = Path(app_dir, "AccountManagerData")
            legacy.mkdir()
            with patch.object(app_paths.shutil, "copytree", side_effect=PermissionError("test failure")):
                self.assertIn("test failure", app_paths.initialize_data_dir())
            self.assertEqual(app_paths._active_data_dir, str(legacy))
            self.assertFalse(Path(default_dir()).exists())
            self.assertIsNone(app_paths.initialize_data_dir())
            self.assertTrue(Path(default_dir()).is_dir())

    def test_blank_override_uses_the_default(self):
        for value in ("", "   "):
            with self.subTest(value=value):
                os.environ[app_paths.DATA_DIR_ENV] = value
                self.assertEqual(app_paths.resolve_data_dir(), default_dir())

    def test_absolute_override_is_used(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ[app_paths.DATA_DIR_ENV] = folder
            self.assertEqual(app_paths.resolve_data_dir(), os.path.abspath(folder))

    def test_relative_home_and_variable_paths_are_expanded(self):
        os.environ["RAM_TEST_BASE"] = os.path.join(tempfile.gettempdir(), "ram-base")
        os.environ[app_paths.DATA_DIR_ENV] = os.path.join("$RAM_TEST_BASE", "profile")
        expanded = app_paths.resolve_data_dir()
        self.assertTrue(os.path.isabs(expanded))
        self.assertTrue(expanded.endswith(os.path.join("ram-base", "profile")))

        os.environ[app_paths.DATA_DIR_ENV] = os.path.join("~", "RamProfile")
        self.assertEqual(app_paths.resolve_data_dir(), os.path.join(os.path.expanduser("~"), "RamProfile"))

        os.environ[app_paths.DATA_DIR_ENV] = "relative-profile"
        self.assertEqual(app_paths.resolve_data_dir(), os.path.abspath("relative-profile"))


class DataDirArgumentTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop(app_paths.DATA_DIR_ENV, None)

    def test_separate_value_is_applied_and_removed(self):
        remaining = app_paths.apply_data_dir_argument(["ram.exe", "--data-dir", r"D:\Profiles\Alt", "--other"])
        self.assertEqual(os.environ[app_paths.DATA_DIR_ENV], r"D:\Profiles\Alt")
        self.assertEqual(remaining, ["ram.exe", "--other"])

    def test_equals_form_is_applied_and_removed(self):
        remaining = app_paths.apply_data_dir_argument(["ram.exe", r"--data-dir=D:\Profiles\Alt"])
        self.assertEqual(os.environ[app_paths.DATA_DIR_ENV], r"D:\Profiles\Alt")
        self.assertEqual(remaining, ["ram.exe"])

    def test_without_the_option_nothing_changes(self):
        argv = ["ram.exe", "--style", "fusion"]
        self.assertEqual(app_paths.apply_data_dir_argument(argv), argv)
        self.assertNotIn(app_paths.DATA_DIR_ENV, os.environ)

    def test_a_missing_value_is_ignored_with_a_warning(self):
        with patch.object(sys, "stderr") as stderr:
            remaining = app_paths.apply_data_dir_argument(["ram.exe", "--data-dir"])
        self.assertEqual(remaining, ["ram.exe"])
        self.assertNotIn(app_paths.DATA_DIR_ENV, os.environ)
        self.assertTrue(stderr.write.called)

    def test_the_last_value_wins(self):
        app_paths.apply_data_dir_argument(["ram.exe", "--data-dir", "one", "--data-dir=two"])
        self.assertEqual(os.environ[app_paths.DATA_DIR_ENV], "two")

    def test_the_value_feeds_resolve_data_dir(self):
        with tempfile.TemporaryDirectory() as folder:
            app_paths.apply_data_dir_argument(["ram.exe", "--data-dir", folder])
            self.assertEqual(app_paths.resolve_data_dir(), os.path.abspath(folder))


class NativeUserDataRootTests(unittest.TestCase):
    def test_macos_uses_application_support(self):
        with patch.object(app_paths.sys, "platform", "darwin"):
            self.assertEqual(
                app_paths._native_user_data_root(),
                os.path.expanduser("~/Library/Application Support"),
            )

    def test_linux_honours_an_absolute_xdg_data_home(self):
        with patch.object(app_paths.sys, "platform", "linux"), patch.dict(
            os.environ, {"XDG_DATA_HOME": "/custom/data"}
        ):
            self.assertEqual(app_paths._native_user_data_root(), "/custom/data")

    def test_linux_ignores_a_relative_xdg_data_home(self):
        with patch.object(app_paths.sys, "platform", "linux"), patch.dict(
            os.environ, {"XDG_DATA_HOME": "relative/path"}
        ):
            self.assertEqual(
                app_paths._native_user_data_root(), os.path.expanduser("~/.local/share")
            )

    def test_linux_defaults_to_local_share(self):
        environment = {key: value for key, value in os.environ.items() if key != "XDG_DATA_HOME"}
        with patch.object(app_paths.sys, "platform", "linux"), patch.dict(
            os.environ, environment, clear=True
        ):
            self.assertEqual(
                app_paths._native_user_data_root(), os.path.expanduser("~/.local/share")
            )

    def test_other_platforms_are_rejected(self):
        with patch.object(app_paths.sys, "platform", "win32"):
            with self.assertRaises(OSError):
                app_paths._native_user_data_root()


if __name__ == "__main__":
    unittest.main()
