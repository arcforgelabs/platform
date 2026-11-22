#!/bin/bash
# Provision only the native image reader from signed Ubuntu runner packages.
set -euo pipefail
[[ $RUNNER_ENVIRONMENT == github-hosted && $(id -u) != 0 ]]
if test -x /usr/bin/qemu-img; then /usr/bin/qemu-img --version; exit 0; fi
root="$RUNNER_TEMP/stage-1634/fs/host-tools"
mkdir -m 700 "$root"
cd "$root"
mkdir -p lists/partial debs/partial empty bin root
cat > sources.list <<'SOURCES'
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble main universe
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble-updates main universe
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://security.ubuntu.com/ubuntu noble-security main universe
SOURCES
mkdir -p dpkg/updates
cp /var/lib/dpkg/status dpkg/status
cat > apt.conf <<CONF
Dir::Etc::parts "$root/empty";
Dir::Etc::main "/dev/null";
Dir::Etc::sourcelist "$root/sources.list";
Dir::Etc::sourceparts "$root/empty";
Dir::State::status "$root/dpkg/status";
Dir::State::lists "$root/lists";
Dir::Cache::archives "$root/debs";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
Acquire::Languages "none";
Acquire::Retries "0";
APT::Get::List-Cleanup "false";
CONF
export APT_CONFIG="$root/apt.conf" TMPDIR="$root"
apt-get -qq -o APT::Update::Error-Mode=any update
apt-get -qq -y --no-install-recommends --download-only install qemu-utils
for deb in "$root"/debs/*.deb; do dpkg-deb -x "$deb" "$root/root"; done
# No maintainer script, system package install, or resolver from the guest.
test -x "$root/root/usr/bin/qemu-img"
printf '#!/bin/bash\nexport LD_LIBRARY_PATH=%q\nexec %q "$@"\n' "$root/root/usr/lib/x86_64-linux-gnu:$root/root/lib/x86_64-linux-gnu" "$root/root/usr/bin/qemu-img" > "$root/bin/qemu-img"
chmod 700 "$root/bin/qemu-img"
"$root/bin/qemu-img" --version
rm -r -- "$root/lists" "$root/debs"
