"""Find, arrange, hide and show Roblox windows.

macOS uses System Events through osascript, which needs the Accessibility
permission for this app. Linux uses wmctrl, which works on X11 only; Wayland
sessions are not supported.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from utils import desktop

ROBLOX_PROCESS = "RobloxPlayer"


@dataclass(frozen=True)
class WindowInfo:
    id: str  # wmctrl window id on Linux; the 1-based index on macOS
    pid: int
    x: int
    y: int
    w: int
    h: int


def grid_cells(count: int, area_w: int, area_h: int, cols: int | None = None) -> list[tuple[int, int, int, int]]:
    """Split an area into equal cells, one per window, filling rows left to right."""
    if count <= 0 or area_w <= 0 or area_h <= 0:
        return []
    cols = max(1, cols or math.ceil(math.sqrt(count)))
    rows = math.ceil(count / cols)
    cell_w, cell_h = area_w // cols, area_h // rows
    return [((i % cols) * cell_w, (i // cols) * cell_h, cell_w, cell_h) for i in range(count)]


def parse_wmctrl(output: str) -> list[WindowInfo]:
    """Parse `wmctrl -l -p -G` lines: id desktop pid x y w h host title."""
    windows = []
    for line in output.splitlines():
        parts = line.split(None, 8)
        if len(parts) < 8:
            continue
        try:
            windows.append(WindowInfo(parts[0], int(parts[2]), *(int(v) for v in parts[3:7])))
        except ValueError:
            continue
    return windows


def parse_osascript_windows(output: str) -> list[WindowInfo]:
    """Parse lines of 'x,y,w,h' from the System Events script."""
    windows = []
    for index, line in enumerate(output.splitlines(), start=1):
        values = line.strip().split(",")
        if len(values) != 4:
            continue
        try:
            x, y, w, h = (int(v) for v in values)
        except ValueError:
            continue
        windows.append(WindowInfo(str(index), 0, x, y, w, h))
    return windows


_MAC_LIST_SCRIPT = f'''tell application "System Events"
  set out to ""
  repeat with w in windows of process "{ROBLOX_PROCESS}"
    set {{px, py}} to position of w
    set {{sx, sy}} to size of w
    set out to out & px & "," & py & "," & sx & "," & sy & linefeed
  end repeat
  return out
end tell'''


def _mac_set_script(index: int, x: int, y: int, w: int, h: int) -> str:
    return f'''tell application "System Events"
  tell process "{ROBLOX_PROCESS}"
    set position of window {index} to {{{x}, {y}}}
    set size of window {index} to {{{w}, {h}}}
  end tell
end tell'''


def list_windows(runner: desktop.Runner = desktop.run) -> list[WindowInfo]:
    if desktop.is_macos():
        code, out = runner(["osascript", "-e", _MAC_LIST_SCRIPT])
        return parse_osascript_windows(out) if code == 0 else []
    if desktop.is_linux():
        code, out = runner(["wmctrl", "-l", "-p", "-G"])
        return parse_wmctrl(out) if code == 0 else []
    return []


def place_window(window: WindowInfo, x: int, y: int, w: int, h: int, runner: desktop.Runner = desktop.run) -> bool:
    if desktop.is_macos():
        code, _ = runner(["osascript", "-e", _mac_set_script(int(window.id), x, y, w, h)])
        return code == 0
    if desktop.is_linux():
        code, _ = runner(["wmctrl", "-i", "-r", window.id, "-e", f"0,{x},{y},{w},{h}"])
        return code == 0
    return False


def arrange_grid(windows: list[WindowInfo], area_w: int, area_h: int, runner: desktop.Runner = desktop.run) -> int:
    """Place each window in its grid cell. Returns how many were placed."""
    placed = 0
    for window, (x, y, w, h) in zip(windows, grid_cells(len(windows), area_w, area_h)):
        if place_window(window, x, y, w, h, runner):
            placed += 1
    return placed


def set_hidden(window: WindowInfo, hidden: bool, runner: desktop.Runner = desktop.run) -> bool:
    """Hide or show a window. Headless mode uses this instead of a visible window."""
    if desktop.is_macos():
        visible = "false" if hidden else "true"
        script = (
            f'tell application "System Events" to tell process "{ROBLOX_PROCESS}" '
            f'to set visible to {visible}'
        )
        code, _ = runner(["osascript", "-e", script])
        return code == 0
    if desktop.is_linux():
        action = "add" if hidden else "remove"
        code, _ = runner(["wmctrl", "-i", "-r", window.id, "-b", f"{action},hidden"])
        return code == 0
    return False
