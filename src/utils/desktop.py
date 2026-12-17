"""Run desktop helper commands with a timeout.

Every feature that drives Roblox windows takes a runner so tests can replace
the real commands. Commands are passed as argument lists, never through a shell.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Callable

Runner = Callable[[list[str]], tuple[int, str]]
_TIMEOUT = 10


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def run(command: list[str]) -> tuple[int, str]:
    """Run a command. Returns (exit code, stdout). A missing tool returns (127, "")."""
    if shutil.which(command[0]) is None:
        return 127, ""
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return completed.returncode, completed.stdout
