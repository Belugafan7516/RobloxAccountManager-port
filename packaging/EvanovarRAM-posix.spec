# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for macOS (.app bundle) and Linux (onedir folder).
# Run through packaging/build-macos-app.sh or packaging/build-linux-deb.sh.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

PROJECT_ROOT = Path(SPECPATH).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
ASSETS_ROOT = PROJECT_ROOT / "assets"
BUILD_ROOT = PROJECT_ROOT / "build"

datas = [
    (str(ASSETS_ROOT / "icon.png"), "assets"),
    (str(ASSETS_ROOT / "discordlogo.png"), "assets"),
]
hiddenimports = ["requests", "Crypto", "psutil", "websockets"]

selenium_data, selenium_binaries, selenium_imports = collect_all("selenium")
datas += selenium_data
binaries = list(selenium_binaries)
hiddenimports += selenium_imports

a = Analysis(
    [str(SOURCE_ROOT / "main.py")],
    pathex=[str(SOURCE_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EvanovarRAM",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="arm64" if sys.platform == "darwin" else None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="EvanovarRAM",
)

if sys.platform == "darwin":
    import os

    version = os.environ.get("RAM_APP_VERSION", "0.0.0")
    app = BUNDLE(
        coll,
        name="Evanovar RAM.app",
        icon=str(BUILD_ROOT / "EvanovarRAM.icns"),
        bundle_identifier="com.evanovar.ram.port",
        info_plist={
            "CFBundleName": "Evanovar RAM",
            "CFBundleDisplayName": "Evanovar RAM",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "14.0",
            "LSApplicationCategoryType": "public.app-category.utilities",
        },
    )
