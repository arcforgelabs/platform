#!/bin/bash
# Hosted only. Do not execute this script as root; reviewed data only crosses sudo install.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
/usr/bin/python3 -IB "$here/admit.py"
keys=/run/gateway-1634-keyrings
aptroot=/var/lib/gateway-1634-observe-apt
sudo mkdir -m 0755 "$keys"
for ring in ubuntu-archive-keyring.gpg ubuntu-cloudimage-keyring.gpg; do
  /usr/bin/python3 -IB "$here/keyrings.py" emit "$ring" | sudo install -o root -g root -m 0444 /dev/stdin "$keys/$ring"
done
/usr/bin/python3 -IB "$here/keyrings.py" verify
sudo mkdir -m 0755 "$aptroot" "$aptroot/empty" "$aptroot/lists" "$aptroot/debs"
sudo install -o root -g root -m 0444 "$here/host.sources.list" "$aptroot/sources.list"
sudo install -o root -g root -m 0444 "$here/host.apt.conf" "$aptroot/apt.conf"
apt=(sudo /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C DEBIAN_FRONTEND=noninteractive "APT_CONFIG=$aptroot/apt.conf" /usr/bin/apt-get -qq)
"${apt[@]}" update
"${apt[@]}" -y --no-remove --no-upgrade --no-install-recommends install qemu-system-x86 qemu-utils ovmf genisoimage python3-yaml python3-jinja2 fdisk e2fsprogs
