#!/usr/bin/env bash
# Install X Forge audio routing for the current user.
#
#   install.sh                  WirePlumber priority rules, retire audio-auto-switch
#   install.sh --reset-defaults also forget stale configured defaults (one-off)
#   install.sh --system         also install the udev rule (sudo)
#
# Config is copied, not symlinked: WirePlumber reads it only at start, and a
# copy survives worktree cleanup. Re-run after pulling changes.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}"
WP_DST="$CONF/wireplumber"
UNIT_DIR="$CONF/systemd/user"
UDEV_RULE="89-xforge-pcmless-sound-acp-ignore.rules"

reset_defaults=0
system=0
for arg in "$@"; do
  case "$arg" in
    --reset-defaults) reset_defaults=1 ;;
    --system) system=1 ;;
    *) echo "usage: $0 [--reset-defaults] [--system]" >&2; exit 1 ;;
  esac
done

# Retire the pw-mon + `wpctl set-default` loop; it fought WirePlumber and
# rewrote the configured defaults on every node event.
if [[ -e "$UNIT_DIR/audio-auto-switch.service" ]]; then
  systemctl --user disable --now audio-auto-switch.service 2>/dev/null || true
  rm -f "$UNIT_DIR/audio-auto-switch.service"
  systemctl --user daemon-reload
  echo "removed   audio-auto-switch.service"
fi
if [[ -e "$HOME/.local/bin/audio-auto-switch.sh" ]]; then
  rm -f "$HOME/.local/bin/audio-auto-switch.sh"
  echo "removed   ~/.local/bin/audio-auto-switch.sh"
fi

for sub in main.lua.d bluetooth.lua.d; do
  install -D -m 0644 "$ROOT/wireplumber/$sub/51-xforge-audio-priority.lua" \
    "$WP_DST/$sub/51-xforge-audio-priority.lua"
  echo "installed $WP_DST/$sub/51-xforge-audio-priority.lua"
done

if (( system )); then
  sudo install -m 0644 "$ROOT/udev/$UDEV_RULE" "/etc/udev/rules.d/$UDEV_RULE"
  sudo udevadm control --reload
  echo "installed /etc/udev/rules.d/$UDEV_RULE"
fi

# Restart so the rules apply (and PipeWire's ALSA card list starts clean).
systemctl --user restart wireplumber.service

if (( reset_defaults )); then
  # Deleting the key also clears WirePlumber's remembered-defaults history,
  # which otherwise outranks priority.session.
  sleep 2
  pw-metadata -n default -d 0 default.configured.audio.sink >/dev/null
  pw-metadata -n default -d 0 default.configured.audio.source >/dev/null
  echo "cleared   configured default sink/source (priority rules decide until you pick one)"
fi

if [[ ! -e "/etc/udev/rules.d/$UDEV_RULE" ]]; then
  echo "note: udev rule not installed; run: $0 --system"
fi
