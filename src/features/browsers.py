"""
Browser selection and executable resolution.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import shutil
import sys

from classes.operation_result import OperationResult


@dataclass(frozen=True)
class BrowserDescriptor:
    key: str
    label: str
    driver_type: str
    executable_path: str
    driver_path: str = ""
    bundled: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "label": self.label,
            "driver_type": self.driver_type,
            "executable_path": self.executable_path,
            "driver_path": self.driver_path,
            "bundled": self.bundled,
        }


SUPPORTED_BROWSERS = (
    ("chrome", "Google Chrome"),
    ("firefox", "Mozilla Firefox"),
    ("edge", "Microsoft Edge"),
    ("chromium", "Chromium"),
)


_MACOS_APPS = {
    "chrome": ("Google Chrome.app", "Google Chrome"),
    "firefox": ("Firefox.app", "firefox"),
    "edge": ("Microsoft Edge.app", "Microsoft Edge"),
    "chromium": ("Chromium.app", "Chromium"),
}

_LINUX_COMMANDS = {
    "chrome": ("google-chrome", "google-chrome-stable", "chrome"),
    "firefox": ("firefox",),
    "edge": ("microsoft-edge", "microsoft-edge-stable", "msedge"),
    "chromium": ("chromium", "chromium-browser"),
}


def _standard_paths(browser_type: str) -> list[str]:
    candidates: list[str] = []
    if sys.platform == "darwin":
        app = _MACOS_APPS.get(browser_type)
        if app:
            bundle, executable = app
            for root in ("/Applications", os.path.expanduser("~/Applications")):
                candidates.append(os.path.join(root, bundle, "Contents", "MacOS", executable))
    for name in _LINUX_COMMANDS.get(browser_type, ()):
        path_candidate = shutil.which(name)
        if path_candidate:
            candidates.append(path_candidate)
    return list(dict.fromkeys(path for path in candidates if path))


def _missing_result(browser_type: str, checked_paths: list[str]) -> OperationResult:
    labels = dict(SUPPORTED_BROWSERS)
    key = browser_type.upper()
    label = labels.get(browser_type, "Selected browser")
    return OperationResult.failure(
        f"{key}_NOT_INSTALLED" if browser_type in labels else "BROWSER_SELECTION_INVALID",
        f"{label} Not Found" if browser_type in labels else "Invalid Browser Selection",
        (
            f"{label} could not be found. Install it or select another browser "
            "under Settings -> Misc."
            if browser_type in labels
            else "Select Chrome, Firefox, Edge, or Chromium in Browser Engine settings."
        ),
        detail=(
            "Only standard install locations and PATH were checked. Checked paths:\n"
            + "\n".join(checked_paths)
        ),
    )


def resolve_browser(browser_type: str) -> OperationResult:
    selected = str(browser_type or "chrome").strip().lower()
    labels = dict(SUPPORTED_BROWSERS)
    if selected not in labels:
        return _missing_result(selected, [])

    checked_paths = _standard_paths(selected)
    for candidate in checked_paths:
        if os.path.isfile(candidate):
            driver_type = "firefox" if selected == "firefox" else selected
            return OperationResult.success(data={
                "browser": BrowserDescriptor(
                    key=selected,
                    label=labels[selected],
                    driver_type=driver_type,
                    executable_path=candidate,
                ).as_dict(),
            })

    return _missing_result(selected, checked_paths)
