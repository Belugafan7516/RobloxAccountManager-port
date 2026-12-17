"""Send a harmless key to Roblox windows so the server does not disconnect idle accounts.

macOS sends the key through System Events; this needs the Accessibility
permission. Linux uses xdotool on X11. Wayland is not supported.
"""

from __future__ import annotations

from utils import desktop
from features.window_tools import ROBLOX_PROCESS, WindowInfo

# Key code 49 is Space on macOS. X11 keysym "space" on Linux.
MAC_KEY_CODE = 49
LINUX_KEY = "space"


def keypress_command(window: WindowInfo) -> list[str] | None:
    if desktop.is_macos():
        return [
            "osascript",
            "-e",
            f'tell application "System Events" to tell process "{ROBLOX_PROCESS}" '
            f"to key code {MAC_KEY_CODE}",
        ]
    if desktop.is_linux():
        return ["xdotool", "key", "--window", window.id, LINUX_KEY]
    return None


def send_keepalive(window: WindowInfo, runner: desktop.Runner = desktop.run) -> bool:
    command = keypress_command(window)
    if command is None:
        return False
    code, _ = runner(command)
    return code == 0
