#!/bin/sh
# Install the Bitwarden update check into apt. Run with sudo.
set -eu
cd "$(dirname "$0")"
install -m 0755 -o root -g root bitwarden-update-check /usr/local/sbin/bitwarden-update-check
install -m 0644 -o root -g root 99bitwarden-update-check /etc/apt/apt.conf.d/99bitwarden-update-check
echo "Installed. Run 'sudo apt update' to see it."
