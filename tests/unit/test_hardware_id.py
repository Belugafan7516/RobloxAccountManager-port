import subprocess
import unittest
from unittest.mock import mock_open, patch

from utils import hardware_id

IOREG_OUTPUT = (
    "+-o Root  <class IORegistryEntry>\n"
    "  +-o MacBookPro  <class IOPlatformExpertDevice>\n"
    "    {\n"
    '      "IOPlatformSerialNumber" = "SERIAL"\n'
    '      "IOPlatformUUID" = "11111111-2222-3333-4444-555555555555"\n'
    "    }\n"
)


class MacOSHardwareIdTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(hardware_id.sys, "platform", "darwin"))

    def test_reads_the_platform_uuid(self):
        with patch.object(hardware_id.subprocess, "check_output", return_value=IOREG_OUTPUT):
            self.assertEqual(
                hardware_id.get_hardware_id(), "11111111-2222-3333-4444-555555555555"
            )

    def test_missing_uuid_line_returns_none(self):
        with patch.object(hardware_id.subprocess, "check_output", return_value="nothing here\n"):
            self.assertIsNone(hardware_id.get_hardware_id())

    def test_ioreg_failures_return_none(self):
        for error in (
            OSError("no ioreg"),
            subprocess.TimeoutExpired("ioreg", 10),
            subprocess.CalledProcessError(1, "ioreg"),
        ):
            with self.subTest(error=type(error).__name__):
                with patch.object(hardware_id.subprocess, "check_output", side_effect=error):
                    self.assertIsNone(hardware_id.get_hardware_id())


class LinuxHardwareIdTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(hardware_id.sys, "platform", "linux"))

    def test_reads_the_machine_id(self):
        with patch("builtins.open", mock_open(read_data="abcdef0123456789\n")):
            self.assertEqual(hardware_id.get_hardware_id(), "abcdef0123456789")

    def test_falls_back_to_the_dbus_machine_id(self):
        def fake_open(path, *args, **kwargs):
            if path == "/etc/machine-id":
                raise FileNotFoundError(path)
            return mock_open(read_data="dbus-id\n")()

        with patch("builtins.open", side_effect=fake_open):
            self.assertEqual(hardware_id.get_hardware_id(), "dbus-id")

    def test_empty_or_unreadable_files_return_none(self):
        with patch("builtins.open", mock_open(read_data="  \n")):
            self.assertIsNone(hardware_id.get_hardware_id())
        with patch("builtins.open", side_effect=OSError("denied")):
            self.assertIsNone(hardware_id.get_hardware_id())


class UnsupportedPlatformTests(unittest.TestCase):
    def test_other_platforms_return_none(self):
        with patch.object(hardware_id.sys, "platform", "freebsd14"):
            self.assertIsNone(hardware_id.get_hardware_id())
