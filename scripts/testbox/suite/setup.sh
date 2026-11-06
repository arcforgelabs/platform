#!/usr/bin/env bash
# Packages and pinned tools. Each download is checked by SHA-256.
set -euo pipefail
NODE_VERSION=24.22.1
NODE_SHA256=6c172a9ab6718f7b801fb5a7bd486af2ee5e32758086a04b84fcce2aa77095e6
OCM_VERSION=v0.2.48
OCM_SHA256=d0bdb49d69fa8bf3c3487ff04f4be82126828876f81690afdc002c427e22c1ac

apt-get update -q
apt-get install -y -q --no-install-recommends sysbench fio 7zip docker.io git ca-certificates curl xz-utils jq
systemctl start docker

fetch() {  # fetch <url> <sha256> <dest>
  curl -fsSL --proto '=https' -o "$3" "$1"
  echo "$2  $3" | sha256sum -c --quiet -
}
fetch "https://nodejs.org/dist/v$NODE_VERSION/node-v$NODE_VERSION-linux-x64.tar.xz" "$NODE_SHA256" /tmp/node.tar.xz
tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1
fetch "https://github.com/openclaw/ocm/releases/download/$OCM_VERSION/ocm-x86_64-unknown-linux-gnu.tar.gz" "$OCM_SHA256" /tmp/ocm.tgz
tar -xzf /tmp/ocm.tgz -C /usr/local/bin ocm
node --version
ocm --version
