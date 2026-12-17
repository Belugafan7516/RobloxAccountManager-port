"""Check this fork's GitHub releases for a newer macOS or Linux build.

The app does not install updates itself. It reports the newer version and
opens the release page, so the user installs the package they downloaded.
"""

from __future__ import annotations

import re
import sys

import requests

from classes.operation_result import OperationResult
from utils.version import APP_VERSION

REPO = "Belugafan7516/RobloxAccountManager-port"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
_TIMEOUT = 8


def _parts(version: str) -> tuple[int, ...]:
    match = re.match(r"\s*v?(\d+(?:\.\d+)*)", str(version))
    if not match:
        return ()
    return tuple(int(x) for x in match.group(1).split("."))


def is_newer(current: str, latest: str) -> bool:
    current_parts, latest_parts = _parts(current), _parts(latest)
    if not current_parts or not latest_parts:
        return False
    return latest_parts > current_parts


def _asset_suffix() -> str | None:
    if sys.platform == "darwin":
        return "-macos-arm64.zip"
    if sys.platform.startswith("linux"):
        return "_amd64.deb"
    return None


def select_asset(assets: list[dict]) -> dict | None:
    suffix = _asset_suffix()
    if not suffix:
        return None
    for asset in assets:
        name = str(asset.get("name", ""))
        if name.endswith(suffix) and asset.get("browser_download_url"):
            return asset
    return None


def check_for_update(current: str = APP_VERSION) -> OperationResult:
    """Return data with latest, update_available, url and asset_url."""
    try:
        response = requests.get(
            API_URL,
            timeout=_TIMEOUT,
            headers={"Accept": "application/vnd.github+json"},
        )
        if response.status_code != 200:
            return OperationResult.failure(
                "UPDATE_CHECK_FAILED",
                "Update Check Failed",
                "GitHub did not return the latest release.",
                detail=f"HTTP {response.status_code}",
            )
        release = response.json()
    except (requests.RequestException, ValueError) as exc:
        return OperationResult.failure(
            "UPDATE_CHECK_FAILED",
            "Update Check Failed",
            "Could not reach GitHub to check for updates.",
            detail=f"{type(exc).__name__}: {exc}",
        )

    latest = str(release.get("tag_name", "")).lstrip("v").strip()
    if not latest:
        return OperationResult.failure(
            "UPDATE_CHECK_FAILED",
            "Update Check Failed",
            "The latest release has no version tag.",
        )

    asset = select_asset(release.get("assets") or [])
    return OperationResult.success(
        data={
            "current": current,
            "latest": latest,
            "update_available": is_newer(current, latest),
            "url": release.get("html_url") or RELEASES_PAGE,
            "asset_url": asset["browser_download_url"] if asset else "",
            "asset_name": asset["name"] if asset else "",
        }
    )
