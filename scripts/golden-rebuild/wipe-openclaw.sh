#!/usr/bin/env bash
# Held #122 source: rebuild.sh does not call this; no installed approved root wipe route exists.
# Remove the OpenClaw layer from the golden TEST host, so the openclaw-gateway
# role can install it again from scratch (platform#122). It runs ON the test
# host as root; rebuild.sh pipes it over SSH.
#
#   sudo bash wipe-openclaw.sh <expected-hostname>
#
# Removed: the openclaw service user with its home and data, its linger and
# user services, Node and the NodeSource repo, the installer cache, the
# sandbox image, the cloudflared unit and token, and the swap file the role
# makes.
# Kept: Ubuntu, sshd on 2222, the arcforge user, Docker, Tailscale and the
# cloudflared package (cloud-init installed it; the role does not).
#
# The test host holds no customer data. The script stops unless the host's
# own name is the one given and is the test host prod-gw-c0test-01.
set -euo pipefail

want="${1:-}"
[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
[ -n "$want" ] || { echo "usage: wipe-openclaw.sh <expected-hostname>" >&2; exit 2; }
case "$want" in prod-gw-c0test-01) ;; *) echo "refusing: $want is not a golden test host" >&2; exit 1 ;; esac
[ "$(hostname -s)" = "$want" ] || { echo "refusing: this host is $(hostname -s), not $want" >&2; exit 1; }

if id openclaw >/dev/null 2>&1; then
  uid="$(id -u openclaw)"
  # The Gateway is a user service under linger; stop it before the user goes.
  runuser -u openclaw -- env XDG_RUNTIME_DIR="/run/user/$uid" \
    systemctl --user stop 'openclaw*' 2>/dev/null || true
  loginctl disable-linger openclaw 2>/dev/null || true
  loginctl terminate-user openclaw 2>/dev/null || true
  pkill -KILL -u openclaw 2>/dev/null || true
  if command -v docker >/dev/null; then
    docker ps -aq --filter "ancestor=openclaw-sandbox:bookworm-slim" | xargs -r docker rm -f >/dev/null
  fi
  userdel -r openclaw 2>/dev/null || userdel openclaw
fi
rm -rf /home/openclaw

docker image rm -f openclaw-sandbox:bookworm-slim >/dev/null 2>&1 || true

systemctl disable --now cloudflared.service 2>/dev/null || true
rm -f /etc/systemd/system/cloudflared.service
rm -rf /etc/cloudflared
systemctl daemon-reload

DEBIAN_FRONTEND=noninteractive apt-get -qq purge -y nodejs >/dev/null 2>&1 || true
rm -f /etc/apt/sources.list.d/nodesource.sources /etc/apt/sources.list.d/nodesource.list
rm -rf /var/cache/openclaw-gateway

if [ -f /swapfile ]; then
  swapoff /swapfile 2>/dev/null || true
  rm -f /swapfile
  sed -i '\#^/swapfile #d' /etc/fstab
fi

echo "wiped $want"
