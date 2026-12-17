"""Machine identifier used to tie the account vault to this computer.

macOS reads IOPlatformUUID and Linux reads the systemd machine ID. Both are
readable by other local processes, so they bind the vault to this machine
(copying the file elsewhere will not decrypt it); they are not secret.
"""

from __future__ import annotations

import subprocess
import sys

_LINUX_MACHINE_ID_PATHS = ("/etc/machine-id", "/var/lib/dbus/machine-id")


def _macos_platform_uuid() -> str | None:
    try:
        output = subprocess.check_output(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in output.splitlines():
        if "IOPlatformUUID" in line and "=" in line:
            value = line.split("=", 1)[1].strip().strip('"').strip()
            if value:
                return value
    return None


def _linux_machine_id() -> str | None:
    for path in _LINUX_MACHINE_ID_PATHS:
        try:
            with open(path, encoding="utf-8") as handle:
                value = handle.read().strip()
        except OSError:
            continue
        if value:
            return value
    return None


def get_hardware_id() -> str | None:
    """Return a stable per-machine identifier, or None when none is available."""
    if sys.platform == "darwin":
        return _macos_platform_uuid()
    if sys.platform.startswith("linux"):
        return _linux_machine_id()
    return None
