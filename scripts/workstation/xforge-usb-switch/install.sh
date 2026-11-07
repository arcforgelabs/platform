#!/usr/bin/env bash
# Install the X Forge USB switch (CLI, GNOME tray, replug watcher) for the
# current user.
#
# A snapshot is copied to ~/.local/share/xforge-usb-switch, so the live tool
# doesn't change when this checkout switches branch. Re-run after pulling.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/xforge-usb-switch"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
DESKTOP_DST="$AUTOSTART/xforge-usb-switch.desktop"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
UNIT_DST="$UNIT_DIR/xforge-usb-watch.service"

rm -rf "$ROOT.new"
mkdir -p "$ROOT.new"
cp -r "$SRC/bin" "$SRC/tray" "$SRC/icons" "$ROOT.new/"
rm -rf "$ROOT.new/tray/__pycache__"
chmod +x "$ROOT.new/bin/xforge-usb-switch" "$ROOT.new/tray/xforge-usb-tray.py"
rm -rf "$ROOT" && mv "$ROOT.new" "$ROOT"

mkdir -p "$AUTOSTART" "$HOME/.local/bin" "$UNIT_DIR"
ln -sfn "$ROOT/bin/xforge-usb-switch" "$HOME/.local/bin/xforge-usb-switch"
sed "s|@ROOT@|$ROOT|g" "$SRC/packaging/xforge-usb-switch.desktop.in" >"$DESKTOP_DST"
chmod 644 "$DESKTOP_DST"
sed "s|@ROOT@|$ROOT|g" "$SRC/packaging/xforge-usb-watch.service.in" >"$UNIT_DST"
systemctl --user daemon-reload
systemctl --user enable xforge-usb-watch.service >/dev/null 2>&1
systemctl --user restart xforge-usb-watch.service

# Restart the tray from the new snapshot when a desktop session is available.
pkill -f "[x]forge-usb-tray.py" 2>/dev/null || true
if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && command -v gio >/dev/null; then
  sleep 0.5
  (cd "$HOME" && gio launch "$DESKTOP_DST" >/dev/null 2>&1) || true
fi

echo "installed $ROOT (snapshot of $SRC)"
echo "cli       $HOME/.local/bin/xforge-usb-switch"
echo "tray      $DESKTOP_DST"
echo "watcher   $UNIT_DST (re-passes replugged devices)"
