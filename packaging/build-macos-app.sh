#!/usr/bin/env bash
# Build "Evanovar RAM.app" for Apple Silicon, ad-hoc sign it, and zip it.
# Run on macOS 14 or newer. PyInstaller cannot cross-build a macOS bundle.
set -euo pipefail

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "Run this on an Apple Silicon Mac (arm64)." >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(uv run --no-project python -c 'import sys; sys.path.insert(0,"src"); from utils.version import APP_VERSION; print(APP_VERSION)')"
export RAM_APP_VERSION="$VERSION"

uv sync --locked --group build

# Build the .icns from the 128px PNG, then the 256 and 512 variants.
ICONSET="build/EvanovarRAM.iconset"
rm -rf "$ICONSET" && mkdir -p "$ICONSET"
for size in 16 32 128 256 512; do
  sips -z "$size" "$size" assets/icon.png --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  double=$((size * 2))
  sips -z "$double" "$double" assets/icon.png --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o build/EvanovarRAM.icns

uv run --group build pyinstaller --noconfirm --clean \
  --distpath build/dist --workpath build/work \
  packaging/EvanovarRAM-posix.spec

APP="build/dist/Evanovar RAM.app"
# Ad-hoc signature: enough for the app to launch on this Mac. Users will
# still need to right-click > Open the first time, because the app is not
# notarised.
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

ZIP="build/Evanovar-RAM-${VERSION}-macos-arm64.zip"
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"
echo "Built $ZIP"
