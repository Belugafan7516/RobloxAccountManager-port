"""Start Evanovar RAM when the user logs in (macOS and Linux).

macOS writes a LaunchAgent plist in ~/Library/LaunchAgents.
Linux writes an XDG autostart entry in ~/.config/autostart.
"""

from __future__ import annotations

import os
import plistlib
import sys
from pathlib import Path

from classes.operation_result import OperationResult, unexpected_result
from utils.app_paths import get_app_dir

_LABEL = "com.evanovar.ram"
_LINUX_FILE = "evanovar-ram.desktop"


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def _macos_path() -> Path:
    return _home() / "Library" / "LaunchAgents" / f"{_LABEL}.plist"


def _linux_path() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(config) if config and os.path.isabs(config) else _home() / ".config"
    return base / "autostart" / _LINUX_FILE


def _desktop_quote(arg: str) -> str:
    """Quote one Exec argument as the Desktop Entry spec expects."""
    if not arg or any(ch in arg for ch in ' \t\n"\'\\><~|&;$*?#()`'):
        escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
        return f'"{escaped}"'
    return arg


def startup_file() -> Path | None:
    if sys.platform == "darwin":
        return _macos_path()
    if sys.platform.startswith("linux"):
        return _linux_path()
    return None


def launch_command() -> list[str]:
    """The argv that starts this copy of the app."""
    if getattr(sys, "frozen", False):
        return [os.path.abspath(sys.executable)]
    return [os.path.abspath(sys.executable), str(Path(get_app_dir()) / "src" / "main.py")]


def is_startup_enabled() -> bool:
    path = startup_file()
    return bool(path and path.is_file())


def set_startup_enabled(enabled: bool) -> OperationResult:
    path = startup_file()
    if path is None:
        return OperationResult.failure(
            "PLATFORM_UNSUPPORTED",
            "Unsupported Platform",
            "Start at login is available on macOS and Linux only.",
        )
    try:
        if not enabled:
            path.unlink(missing_ok=True)
            return OperationResult.success()

        command = launch_command()
        path.parent.mkdir(parents=True, exist_ok=True)
        if sys.platform == "darwin":
            plist = {
                "Label": _LABEL,
                "ProgramArguments": command,
                "RunAtLoad": True,
                "ProcessType": "Interactive",
            }
            tmp = path.with_suffix(".plist.tmp")
            with open(tmp, "wb") as handle:
                plistlib.dump(plist, handle)
            os.replace(tmp, path)
        else:
            exec_line = " ".join(_desktop_quote(part) for part in command)
            path.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Evanovar RAM\n"
                "Comment=Manage multiple Roblox accounts\n"
                f"Exec={exec_line}\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        return OperationResult.success()
    except OSError as exc:
        return unexpected_result("Changing start at login", exc)
