import unittest
import threading
import contextlib
import io
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from classes.operation_result import OperationResult
from classes.roblox_api import RobloxAPI
from classes.account_manager import RobloxAccountManager

JOB_ID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def launch(**kwargs):
    with mock.patch.object(RobloxAPI, "get_auth_ticket", return_value=OperationResult.success(data="TICKET")), \
            mock.patch.object(RobloxAPI, "_execute_launch", return_value=OperationResult.success()) as run:
        result = RobloxAPI.launch_roblox("alice", "cookie", **kwargs)
    return result, run


class LaunchUrlTests(unittest.TestCase):
    def test_valid_place_and_job_id(self):
        result, run = launch(game_id="1818", job_id=JOB_ID)
        self.assertTrue(result)
        url = run.call_args.args[0]
        self.assertIn("&placeId=1818&", url)
        self.assertIn("&gameId=" + JOB_ID + "+", url)

    def test_whitespace_around_place_id_is_ignored(self):
        result, run = launch(game_id=" 1818 ")
        self.assertTrue(result)
        self.assertIn("&placeId=1818&", run.call_args.args[0])

    def test_numeric_private_server_code(self):
        result, run = launch(game_id="1818", private_server_id="123456789")
        self.assertTrue(result)
        self.assertIn("&linkCode=123456789+", run.call_args.args[0])

    def test_rejects_place_id_with_url_syntax(self):
        for bad in ("123&isPlayTogetherGame=true", "123+launchmode:x", "12 3", "²"):
            with self.subTest(place_id=bad):
                result, run = launch(game_id=bad)
                self.assertFalse(result)
                self.assertEqual(result.code, "PLACE_ID_INVALID")
                run.assert_not_called()

    def test_rejects_job_id_with_url_syntax(self):
        for bad in ("abc+placelauncherurl:https://example.com/x", "abc&x=1", "a b"):
            with self.subTest(job_id=bad):
                result, run = launch(game_id="1818", job_id=bad)
                self.assertFalse(result)
                self.assertEqual(result.code, "JOB_ID_INVALID")
                run.assert_not_called()

    def test_rejects_link_code_from_unexpected_source(self):
        with mock.patch.object(RobloxAPI, "resolve_share_url", return_value=("1818", "bad+code")):
            result, run = launch(private_server_id="https://www.roblox.com/share?code=x&type=Server")
        self.assertFalse(result)
        self.assertEqual(result.code, "PRIVATE_SERVER_INVALID")
        run.assert_not_called()

    def test_home_launch_needs_no_ids(self):
        result, run = launch()
        self.assertTrue(result)
        self.assertIn("launchmode:play+gameinfo:TICKET", run.call_args.args[0])

    def test_success_preserves_sent_tracker_and_launch_time_for_home_and_game(self):
        for game_id in ("", "1818"):
            with self.subTest(game_id=game_id), \
                    mock.patch("classes.roblox_api.secrets.randbelow", return_value=123), \
                    mock.patch("classes.roblox_api.time.time", return_value=100.5):
                result, run = launch(game_id=game_id)
            self.assertEqual(result.data, {
                "browser_tracker_id": "1000000000000123", "launch_time": 100.5})
            self.assertIn("+browsertrackerid:1000000000000123+", run.call_args.args[0])
            self.assertIn("+launchtime:100500+", run.call_args.args[0])

    def test_failed_execution_does_not_supply_launch_evidence(self):
        failure = OperationResult.failure("LAUNCH_FAILED", "Failed", "Test failure")
        with mock.patch.object(RobloxAPI, "get_auth_ticket", return_value=OperationResult.success(data="TICKET")), \
                mock.patch.object(RobloxAPI, "_execute_launch", return_value=failure):
            result = RobloxAPI.launch_roblox("alice", "cookie", game_id="1818")
        self.assertIs(result, failure)
        self.assertIsNone(result.data)


class ExecuteLaunchTests(unittest.TestCase):
    URL = "roblox-player:1+launchmode:play+gameinfo:SYNTHETIC-TICKET+placelauncherurl:https://example.com/?linkCode=PRIVATE-CODE"

    def on_platform(self, name):
        macos = name == "macos"
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_macos", return_value=macos))
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_linux", return_value=not macos))
        self.enterContext(mock.patch("classes.roblox_api.shutil.which", side_effect=lambda tool: f"/usr/bin/{tool}"))

    def assert_no_secrets(self, result, output):
        for text in (result.detail, result.message, output):
            self.assertNotIn("SYNTHETIC-TICKET", text)
            self.assertNotIn("PRIVATE-CODE", text)

    def run_default(self, **run_kwargs):
        output = io.StringIO()
        with mock.patch("classes.roblox_api.subprocess.run", **run_kwargs) as run, \
                contextlib.redirect_stdout(output):
            result = RobloxAPI._execute_launch(self.URL, "default")
        self.assert_no_secrets(result, output.getvalue())
        return result, run

    def completed(self, returncode=0, stdout="", stderr=""):
        return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)

    def test_macos_opens_the_original_link_with_open(self):
        self.on_platform("macos")
        result, run = self.run_default(return_value=self.completed())
        self.assertTrue(result)
        self.assertEqual(run.call_args.args[0], ["open", self.URL])

    def test_linux_opens_the_original_link_with_xdg_open(self):
        self.on_platform("linux")
        result, run = self.run_default(return_value=self.completed())
        self.assertTrue(result)
        self.assertEqual(run.call_args.args[0], ["xdg-open", self.URL])

    def test_a_link_with_no_handler_explains_how_to_install_roblox(self):
        for platform_name, expected in (("macos", "Roblox app"), ("linux", "Sober")):
            with self.subTest(platform=platform_name):
                self.on_platform(platform_name)
                result, _ = self.run_default(
                    return_value=self.completed(returncode=3, stderr=f"no handler for {self.URL}")
                )
                self.assertEqual(result.code, "ROBLOX_PROTOCOL_UNAVAILABLE")
                self.assertIn(expected, result.message)
                self.assertIn("exited with 3", result.detail)

    def test_a_missing_link_opener_is_reported(self):
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_macos", return_value=False))
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_linux", return_value=True))
        self.enterContext(mock.patch("classes.roblox_api.shutil.which", return_value=None))
        with mock.patch("classes.roblox_api.subprocess.run") as run:
            result = RobloxAPI._execute_launch(self.URL, "default")
        self.assertEqual(result.code, "LAUNCHER_NOT_FOUND")
        run.assert_not_called()

    def test_unsupported_platforms_are_rejected(self):
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_macos", return_value=False))
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_linux", return_value=False))
        with mock.patch("classes.roblox_api.subprocess.run") as run:
            result = RobloxAPI._execute_launch(self.URL, "default")
        self.assertEqual(result.code, "PLATFORM_UNSUPPORTED")
        run.assert_not_called()

    def test_other_failures_keep_their_error_categories_without_leaking_the_url(self):
        self.on_platform("linux")
        cases = (
            (PermissionError(13, "Denied", self.URL), "LAUNCH_PERMISSION_DENIED"),
            (FileNotFoundError(2, "Missing", self.URL), "LAUNCHER_NOT_FOUND"),
            (OSError(123, "Other failure", self.URL), "ROBLOX_LAUNCH_FAILED"),
            (subprocess.TimeoutExpired(["xdg-open", self.URL], 30), "ROBLOX_LAUNCH_FAILED"),
            (RuntimeError(f"Unexpected failure: {self.URL}"), "UNEXPECTED_ERROR"),
        )
        for error, code in cases:
            with self.subTest(code=code, error=type(error).__name__):
                result, _ = self.run_default(side_effect=error)
                self.assertEqual(result.code, code)

    def test_unknown_launchers_are_rejected(self):
        for name in ("bloxstrap", "client", ""):
            with self.subTest(name=name):
                result = RobloxAPI._execute_launch(self.URL, name)
                self.assertEqual(result.code, "LAUNCHER_INVALID")


class CustomLauncherTests(unittest.TestCase):
    URL = ExecuteLaunchTests.URL

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_macos", return_value=False))
        self.enterContext(mock.patch("classes.roblox_api.roblox_env.is_linux", return_value=True))

    def launch(self, path):
        with mock.patch("classes.roblox_api.subprocess.Popen") as popen, \
                mock.patch("classes.roblox_api.subprocess.run") as run, \
                contextlib.redirect_stdout(io.StringIO()):
            result = RobloxAPI._execute_launch(self.URL, "custom", str(path))
        run.assert_not_called()
        return result, popen

    def test_an_executable_receives_the_link_as_its_argument(self):
        program = self.folder / "launcher"
        program.write_text("#!/bin/sh\n")
        program.chmod(0o755)
        result, popen = self.launch(program)
        self.assertTrue(result)
        self.assertEqual(popen.call_args.args[0], [str(program), self.URL])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_a_blank_path_is_rejected(self):
        result, popen = self.launch("")
        self.assertEqual(result.code, "CUSTOM_LAUNCHER_NOT_SET")
        popen.assert_not_called()

    def test_a_missing_file_is_rejected(self):
        result, popen = self.launch(self.folder / "absent")
        self.assertEqual(result.code, "LAUNCHER_NOT_FOUND")
        popen.assert_not_called()

    def test_a_file_that_cannot_be_executed_is_rejected(self):
        program = self.folder / "not-executable"
        program.write_text("data")
        program.chmod(0o644)
        result, popen = self.launch(program)
        self.assertEqual(result.code, "CUSTOM_LAUNCHER_INVALID")
        popen.assert_not_called()

    def test_macos_app_bundles_are_opened_with_the_link(self):
        bundle = self.folder / "Launcher.app"
        bundle.mkdir()
        with mock.patch("classes.roblox_api.roblox_env.is_macos", return_value=True):
            result, popen = self.launch(bundle)
        self.assertTrue(result)
        self.assertEqual(popen.call_args.args[0], ["open", "-a", str(bundle), self.URL])

    def test_start_failures_do_not_leak_the_link_or_fall_back_to_the_default(self):
        program = self.folder / "launcher"
        program.write_text("#!/bin/sh\n")
        program.chmod(0o755)
        with mock.patch("classes.roblox_api.subprocess.Popen", side_effect=OSError(8, "Exec format error", self.URL)), \
                mock.patch("classes.roblox_api.subprocess.run") as run, \
                contextlib.redirect_stdout(io.StringIO()):
            result = RobloxAPI._execute_launch(self.URL, "custom", str(program))
        self.assertEqual(result.code, "ROBLOX_LAUNCH_FAILED")
        self.assertNotIn("SYNTHETIC-TICKET", result.detail)
        run.assert_not_called()


class LaunchRecordTests(unittest.TestCase):
    def setUp(self):
        self.manager = RobloxAccountManager.__new__(RobloxAccountManager)
        self.manager._accounts_lock = threading.RLock()
        self.manager._launch_records = {}
        self.manager._pre_launch_hook = None
        self.manager.accounts = {"alice": {
            "cookie": "TEST_COOKIE", "user_id": "42", "cookie_valid": True}}
        self.manager.save_accounts = mock.Mock()
        self.launcher = self.enterContext(mock.patch.object(RobloxAPI, "launch_roblox"))

    def test_successful_launch_records_only_identity_and_time(self):
        self.launcher.return_value = OperationResult.success(data={
            "browser_tracker_id": "987", "launch_time": 100.0})
        self.manager.launch_roblox("alice", "1818")
        self.assertEqual(self.manager.get_launch_records(), {"987": ("42", 100.0)})
        self.manager.save_accounts.assert_not_called()

    def test_failed_launch_records_nothing(self):
        self.launcher.return_value = OperationResult.failure("FAILED", "Failed", "Test failure")
        self.assertFalse(self.manager.launch_roblox("alice", "1818"))
        self.assertFalse(self.manager.get_launch_records())

    def test_successful_launch_clears_saved_invalid_status(self):
        self.manager.accounts["alice"]["cookie_valid"] = False
        self.launcher.return_value = OperationResult.success()
        self.assertTrue(self.manager.launch_roblox("alice", "1818"))
        self.assertTrue(self.manager.accounts["alice"]["cookie_valid"])
        self.manager.save_accounts.assert_called_once()

    def test_launch_does_not_mark_a_replaced_cookie_valid(self):
        self.manager.accounts["alice"]["cookie_valid"] = False

        def launch(*_args):
            self.manager.accounts["alice"]["cookie"] = "synthetic-replacement"
            return OperationResult.success()

        self.launcher.side_effect = launch
        self.assertTrue(self.manager.launch_roblox("alice", "1818"))
        self.assertFalse(self.manager.accounts["alice"]["cookie_valid"])
        self.manager.save_accounts.assert_not_called()

    def test_launch_without_account_id_records_nothing(self):
        self.manager.accounts["alice"].pop("user_id")
        self.launcher.return_value = OperationResult.success(data={
            "browser_tracker_id": "987", "launch_time": 100.0})
        self.manager.launch_roblox("alice", "1818")
        self.assertFalse(self.manager.get_launch_records())

    def test_record_snapshot_cannot_mutate_shared_state(self):
        self.manager._launch_records["987"] = ("42", 100.0)
        self.manager.get_launch_records().clear()
        self.assertEqual(self.manager.get_launch_records(), {"987": ("42", 100.0)})

    def test_records_are_bounded_when_renamer_is_disabled(self):
        self.manager._launch_records = {str(index): ("42", 100.0) for index in range(256)}
        self.launcher.return_value = OperationResult.success(data={
            "browser_tracker_id": "987", "launch_time": 200.0})
        self.manager.launch_roblox("alice", "1818")
        self.assertEqual(len(self.manager.get_launch_records()), 256)
        self.assertNotIn("0", self.manager.get_launch_records())
        self.assertEqual(self.manager.get_launch_records()["987"], ("42", 200.0))


if __name__ == "__main__":
    unittest.main()
