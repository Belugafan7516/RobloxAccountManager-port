"""Where Roblox keeps its files on macOS and Linux, and how to start it.

macOS uses the official Roblox app. Linux has no official client, so this
targets Sober (Flatpak id org.vinegarhq.Sober), which registers the
roblox-player: link handler.

Values marked "unverified" have not been checked on a real machine yet.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

SOBER_FLATPAK_ID = "org.vinegarhq.Sober"
MACOS_APP_PATH = "/Applications/Roblox.app"
SETTINGS_FILE_NAME = "GlobalBasicSettings_13.xml"


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def _sober_data_dir() -> Path:
    return _home() / ".var" / "app" / SOBER_FLATPAK_ID / "data" / "sober"


def roblox_process_names() -> frozenset[str]:
    """Lower-case process names that belong to a running Roblox client."""
    if is_macos():
        return frozenset({"robloxplayer"})
    if is_linux():
        return frozenset({"sober"})  # unverified
    return frozenset()


def roblox_log_dirs() -> list[Path]:
    """Folders that hold Roblox client logs, newest location first."""
    if is_macos():
        return [_home() / "Library" / "Logs" / "Roblox"]
    if is_linux():
        return [_sober_data_dir() / "sober_logs"]
    return []


def roblox_settings_candidates() -> list[Path]:
    """Possible locations of GlobalBasicSettings_13.xml, most likely first."""
    if is_macos():  # unverified: the first existing file wins
        return [
            _home() / "Library" / "Preferences" / "Roblox" / SETTINGS_FILE_NAME,
            _home() / "Library" / "Roblox" / SETTINGS_FILE_NAME,
            _home() / "Library" / "Application Support" / "Roblox" / SETTINGS_FILE_NAME,
        ]
    if is_linux():
        return [_sober_data_dir() / "appData" / SETTINGS_FILE_NAME]
    return []


def default_roblox_settings_path() -> str:
    """The existing settings file, or the most likely location if none exists yet."""
    candidates = roblox_settings_candidates()
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return str(candidates[0]) if candidates else ""
