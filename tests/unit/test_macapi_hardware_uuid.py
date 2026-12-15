import subprocess
import unittest
from unittest.mock import call, mock_open, patch

import macapi


ZERO_UUID = "00000000-0000-0000-0000-000000000000"
MACHINE_ID_PATHS = ("/etc/machine-id", "/var/lib/dbus/machine-id")


class HardwareUuidTests(unittest.TestCase):
    def test_linux_reads_and_trims_primary_machine_id(self):
        with patch.object(macapi.sys, "platform", "linux"), patch(
            "builtins.open", mock_open(read_data="  primary-id\n")
        ) as open_file:
            self.assertEqual(macapi.get_hardware_uuid(), "primary-id")
        open_file.assert_called_once_with(MACHINE_ID_PATHS[0], encoding="utf-8")

    def test_linux_falls_back_when_primary_is_unreadable_or_blank(self):
        for primary in (FileNotFoundError(), PermissionError(), "", " \n\t"):
            with self.subTest(primary=primary):
                def open_path(path, **kwargs):
                    if path == MACHINE_ID_PATHS[0] and isinstance(primary, Exception):
                        raise primary
                    data = primary if path == MACHINE_ID_PATHS[0] else " backup-id\n"
                    return mock_open(read_data=data)(path, **kwargs)

                with patch.object(macapi.sys, "platform", "linux2"), patch(
                    "builtins.open", side_effect=open_path
                ) as open_file:
                    self.assertEqual(macapi.get_hardware_uuid(), "backup-id")
                self.assertEqual(open_file.call_args_list, [
                    call(MACHINE_ID_PATHS[0], encoding="utf-8"),
                    call(MACHINE_ID_PATHS[1], encoding="utf-8"),
                ])

    def test_linux_returns_zero_uuid_when_no_machine_id_is_available(self):
        for responses in ((FileNotFoundError(), PermissionError()), ("\n", "  ")):
            with self.subTest(responses=responses):
                def open_path(path, **kwargs):
                    response = responses[MACHINE_ID_PATHS.index(path)]
                    if isinstance(response, Exception):
                        raise response
                    return mock_open(read_data=response)(path, **kwargs)

                with patch.object(macapi.sys, "platform", "linux"), patch(
                    "builtins.open", side_effect=open_path
                ):
                    self.assertEqual(macapi.get_hardware_uuid(), ZERO_UUID)

    def test_macos_extracts_uuid_from_ioreg_output(self):
        output = 'other information\n    "IOPlatformUUID" = "ABC-123"\n'
        with patch.object(macapi.sys, "platform", "darwin"), patch.object(
            macapi.subprocess, "check_output", return_value=output
        ) as run:
            self.assertEqual(macapi.get_hardware_uuid(), "ABC-123")
        run.assert_called_once_with(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], text=True
        )

    def test_macos_returns_zero_uuid_when_ioreg_fails_or_has_no_uuid(self):
        for output in ("unrelated output", '"IOPlatformUUID"', '"IOPlatformUUID" = ""'):
            with self.subTest(output=output), patch.object(macapi.sys, "platform", "darwin"), patch.object(
                macapi.subprocess, "check_output", return_value=output
            ):
                self.assertEqual(macapi.get_hardware_uuid(), ZERO_UUID)
        for error in (FileNotFoundError(), subprocess.CalledProcessError(1, "ioreg")):
            with self.subTest(error=error), patch.object(macapi.sys, "platform", "darwin"), patch.object(
                macapi.subprocess, "check_output", side_effect=error
            ):
                self.assertEqual(macapi.get_hardware_uuid(), ZERO_UUID)

    def test_other_platform_does_not_query_hardware(self):
        with patch.object(macapi.sys, "platform", "freebsd"), patch.object(
            macapi, "_macos_platform_uuid"
        ) as mac, patch.object(macapi, "_linux_machine_id") as linux:
            self.assertEqual(macapi.get_hardware_uuid(), ZERO_UUID)
        mac.assert_not_called()
        linux.assert_not_called()

    def test_wmi_adapter_exposes_selected_hardware_id(self):
        with patch.object(macapi.sys, "platform", "linux"), patch(
            "builtins.open", mock_open(read_data="machine-123\n")
        ):
            item = macapi.win32com.client.Dispatch("WbemScripting.SWbemLocator").ConnectServer().ExecQuery("query")[0]
        self.assertEqual(item.UUID, "machine-123")
        self.assertEqual(item.SerialNumber, "machine-123")


if __name__ == "__main__":
    unittest.main()
