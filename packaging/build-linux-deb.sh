#!/usr/bin/env bash
# Build build/dist/EvanovarRAM (PyInstaller onedir) and wrap it in an amd64 .deb.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(uv run --no-project python -c 'import sys; sys.path.insert(0,"src"); from utils.version import APP_VERSION; print(APP_VERSION)')"
ARCH="$(dpkg --print-architecture)"
if [[ "$ARCH" != "amd64" ]]; then
  echo "This script builds amd64 packages; this machine is $ARCH." >&2
  exit 1
fi

uv sync --locked --group build
uv run --group build pyinstaller --noconfirm --clean \
  --distpath build/dist --workpath build/work \
  packaging/EvanovarRAM-posix.spec

PKG="build/deb/evanovar-ram_${VERSION}_${ARCH}"
rm -rf "$PKG"
install -d "$PKG/DEBIAN" "$PKG/opt/evanovar-ram" "$PKG/usr/bin" \
  "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/128x128/apps"

cp -a build/dist/EvanovarRAM/. "$PKG/opt/evanovar-ram/"
ln -s /opt/evanovar-ram/EvanovarRAM "$PKG/usr/bin/evanovar-ram"
install -m 0644 assets/icon.png "$PKG/usr/share/icons/hicolor/128x128/apps/evanovar-ram.png"

cat > "$PKG/usr/share/applications/evanovar-ram.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Evanovar RAM
Comment=Manage multiple Roblox accounts
Exec=/usr/bin/evanovar-ram
Icon=evanovar-ram
Terminal=false
Categories=Utility;Game;
DESKTOP

cat > "$PKG/DEBIAN/control" <<CONTROL
Package: evanovar-ram
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: Belugafan7516 <146943549+Belugafan7516@users.noreply.github.com>
Depends: libc6 (>= 2.39), libgl1, libegl1, libxkbcommon0, libdbus-1-3, libfontconfig1, libxcb-cursor0
Recommends: xdg-utils
Homepage: https://github.com/Belugafan7516/RobloxAccountManager-port
Description: Roblox account manager (macOS and Linux port)
 Evanovar RAM organises Roblox accounts, stores them encrypted, and opens
 roblox-player: links. On Linux, install Sober (Flatpak org.vinegarhq.Sober)
 so that links open Roblox. Multi-instance launching is not yet implemented.
CONTROL

dpkg-deb --build --root-owner-group "$PKG" "build/deb/evanovar-ram_${VERSION}_${ARCH}.deb"
echo "Built build/deb/evanovar-ram_${VERSION}_${ARCH}.deb"
