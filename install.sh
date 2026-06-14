#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
SUPPORT="${SUPPORT_DIR:-$HOME/Library/Application Support/AceStreamPlayer}"
APP="${INSTALL_DIR:-$HOME/Applications}/AceStream.app"

echo "Installing AceStream engine to:"
echo "  $SUPPORT"
mkdir -p "$SUPPORT"
cp "$ROOT/src/acestream_play.py" "$SUPPORT/"
cp "$ROOT/src/cli.py" "$SUPPORT/"
rm -f "$SUPPORT/AceStream.applescript"

echo "Building AceStream.app at:"
echo "  $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$ROOT/app/launcher" "$APP/Contents/MacOS/launcher"
cp "$ROOT/app/Info.plist" "$APP/Contents/Info.plist"
cp "$ROOT/app/icons/Castream.icns" "$APP/Contents/Resources/Castream.icns"
chmod +x "$APP/Contents/MacOS/launcher"

/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true

echo
echo "Done. Open AceStream from ~/Applications or run:"
echo "  open \"$APP\""
