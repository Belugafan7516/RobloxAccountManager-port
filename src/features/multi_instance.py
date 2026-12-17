"""Run several Roblox clients at once, one per account.

macOS: copy /Applications/Roblox.app for each account, give the copy its own
bundle identifier, ad-hoc sign it, and open it.

Linux: give each account its own data folder and launch Sober (Flatpak
org.vinegarhq.Sober) with that folder.

UNVERIFIED on a real machine: whether Roblox accepts a cloned bundle, whether
the roblox-player: link reaches the right clone, and whether Sober honours a
per-instance XDG_DATA_HOME inside the Flatpak sandbox. Test these before
relying on this.
"""

from __future__ import annotations

import hashlib
import os
import plistlib
import re
import shutil
from pathlib import Path

from classes.operation_result import OperationResult
from utils import desktop

ROBLOX_APP = Path("/Applications/Roblox.app")
SOBER_FLATPAK_ID = "org.vinegarhq.Sober"
_BUNDLE_PREFIX = "com.roblox.RobloxPlayer.ram."


def instance_slug(account: str) -> str:
    """A filesystem- and bundle-safe name, with a hash so similar names do not collide."""
    base = re.sub(r"[^a-z0-9]+", "-", account.lower()).strip("-")[:40] or "account"
    digest = hashlib.sha1(account.encode("utf-8")).hexdigest()[:8]
    return f"{base}-{digest}"


def mac_clone_dir(account: str) -> Path:
    return Path(os.path.expanduser("~/Applications/Evanovar RAM Instances")) / instance_slug(account)


def mac_bundle_id(account: str) -> str:
    return _BUNDLE_PREFIX + instance_slug(account).replace("-", "")


def linux_instance_dir(account: str) -> Path:
    base = Path(os.path.expanduser("~/.local/share/evanovar-ram/instances"))
    return base / instance_slug(account)


def build_linux_launch_command(account: str, url: str) -> list[str]:
    data_dir = str(linux_instance_dir(account))
    return [
        "flatpak",
        "run",
        f"--env=XDG_DATA_HOME={data_dir}",
        f"--filesystem={data_dir}",
        SOBER_FLATPAK_ID,
        url,
    ]


def prepare_mac_clone(account: str, source: Path = ROBLOX_APP, runner: desktop.Runner = desktop.run) -> OperationResult:
    """Create or refresh this account's Roblox clone."""
    if not source.is_dir():
        return OperationResult.failure(
            "ROBLOX_NOT_INSTALLED",
            "Roblox Not Installed",
            "Install the Roblox app in /Applications before using multiple accounts.",
        )
    clone = mac_clone_dir(account) / "Roblox.app"
    try:
        if not clone.exists():
            clone.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source, clone, symlinks=True)

        plist_path = clone / "Contents" / "Info.plist"
        with open(plist_path, "rb") as handle:
            plist = plistlib.load(handle)
        plist["CFBundleIdentifier"] = mac_bundle_id(account)
        tmp = plist_path.with_suffix(".plist.tmp")
        with open(tmp, "wb") as handle:
            plistlib.dump(plist, handle)
        os.replace(tmp, plist_path)

        code, _ = runner(["codesign", "--force", "--deep", "--sign", "-", str(clone)])
        if code != 0:
            return OperationResult.failure(
                "CLONE_SIGN_FAILED",
                "Could Not Sign Roblox Copy",
                "macOS refused to sign the Roblox copy for this account.",
            )
        return OperationResult.success(data={"path": str(clone)})
    except OSError as exc:
        return OperationResult.failure(
            "CLONE_FAILED",
            "Could Not Create Roblox Copy",
            "Copying Roblox for this account failed.",
            detail=f"{type(exc).__name__}: {exc}",
        )


def launch_for_account(account: str, url: str, runner: desktop.Runner = desktop.run) -> OperationResult:
    """Open a Roblox link in this account's own client."""
    if desktop.is_macos():
        prepared = prepare_mac_clone(account, runner=runner)
        if not prepared:
            return prepared
        code, _ = runner(["open", "-n", "-a", prepared.data["path"], "--args", url])
    elif desktop.is_linux():
        instance_dir = linux_instance_dir(account)
        instance_dir.mkdir(parents=True, exist_ok=True)
        code, _ = runner(build_linux_launch_command(account, url))
    else:
        return OperationResult.failure("PLATFORM_UNSUPPORTED", "Unsupported Platform", "Multi-instance is available on macOS and Linux only.")

    if code != 0:
        return OperationResult.failure(
            "INSTANCE_LAUNCH_FAILED",
            "Could Not Start Roblox For This Account",
            "The launcher did not start this account's Roblox client.",
            detail=f"exit code {code}",
        )
    return OperationResult.success()
