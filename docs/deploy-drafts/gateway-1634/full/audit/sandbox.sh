#!/bin/bash
# Hosted provisioning only. Never boot/mount the input disk or install a deb.
# The parser gets a separate signed Noble userland, not the host's /usr or /etc.
set -euo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
[[ $# == 2 && ${RUNNER_ENVIRONMENT:-} == github-hosted && $EUID != 0 ]]
[[ $(uname -m) == x86_64 && -x /usr/bin/runc ]]
. /usr/lib/os-release
[[ $ID == ubuntu && $VERSION_CODENAME == noble ]]
audit=$(realpath -e -- "$(dirname -- "$0")")
scratch=$1
reader=$2
[[ $scratch == "$RUNNER_TEMP/audit-1634/fs" && $scratch =~ ^/[a-zA-Z0-9/_.-]+$ && $reader == "$scratch/reader" ]]
[[ $(realpath -e -- "$reader") == "$reader" && $(findmnt -n -M "$scratch" -o FSTYPE) == ext4 ]]
/usr/bin/python3 -B "$audit/intake.py" admit
/usr/bin/python3 -IB "$audit/../stage/keyrings.py" verify
/usr/bin/python3 -IB "$audit/sandbox.py" check "$scratch"
cd "$scratch"
mkdir -m 0700 provision bundle work
mkdir -p provision/{empty,lists/partial,archives/partial} bundle/rootfs
# All APT sources, key selection, config fragments, status, credentials and
# caches are private. Do not run apt hooks, maintainer scripts, or guest code.
cat > provision/sources.list <<'SOURCES'
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble main universe
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://archive.ubuntu.com/ubuntu noble-updates main universe
deb [arch=amd64 signed-by=/run/gateway-1634-keyrings/ubuntu-archive-keyring.gpg] https://security.ubuntu.com/ubuntu noble-security main universe
SOURCES
touch provision/status
cat > provision/apt.conf <<CONF
Dir::Etc "$scratch/provision";
Dir::Etc::parts "empty"; Dir::Etc::main "/dev/null";
Dir::State "$scratch/provision"; Dir::State::status "$scratch/provision/status";
Dir::Cache "$scratch/provision"; Dir::Log "$scratch/provision";
Dir::Cache::pkgcache ""; Dir::Cache::srcpkgcache "";
Acquire::Languages "none"; Acquire::Retries "0";
APT::Architecture "amd64";
CONF
apt=(env -i PATH=/usr/bin:/bin HOME=/nonexistent LC_ALL=C TMPDIR="$scratch/provision" APT_CONFIG="$scratch/provision/apt.conf" /usr/bin/apt-get)
"${apt[@]}" -qq -o APT::Update::Error-Mode=any update
"${apt[@]}" -qq -y --download-only --no-install-recommends install coreutils python3 python3-apt python3-yaml git gpgv apt dpkg tar dash xz-utils qemu-utils e2fsprogs fdisk
root=$scratch/bundle/rootfs
# Noble is merged-/usr; we extract data archives only. No host conffiles or
# package database. All native programs AND shared libraries come from APT.
for name in bin sbin lib lib64; do ln -s "usr/$name" "$root/$name"; done
for deb in provision/archives/*.deb; do dpkg-deb -x "$deb" "$root"; done
rm -r -- provision
# Only discard documentation/translations and empty runtime paths from this new signed
# tool userland. They are not parser inputs; keep C/POSIX locale, libs and APT methods.
rm -rf -- "$root/usr/share/doc" "$root/usr/share/man" "$root/usr/share/locale" "$root/run"
mkdir -p "$root"/{run,dev,proc,work,input,src,var/lib/dpkg}
mkdir -p "$root/run/gateway-1634-keyrings"
touch "$root/var/lib/dpkg/status"
# Some tools expect a passwd entry for their uid; this is synthetic, never
# copied from the host. Install a POSIX shell link without maintainer scripts.
printf 'root:x:0:0::/nonexistent:/bin/dash\nreader:x:%s:%s::/nonexistent:/bin/dash\n' "$(id -u)" "$(id -g)" > "$root/etc/passwd"
printf 'root:x:0:\nreader:x:%s:\n' "$(id -g)" > "$root/etc/group"
ln -sf dash "$root/usr/bin/sh"
# Old apt/dpkg helpers using /tmp must charge the same capped work filesystem.
rmdir --ignore-fail-on-non-empty "$root/tmp" 2>/dev/null || :
[[ ! -e $root/tmp ]]; ln -s /work "$root/tmp"
chmod 0755 "$root" "$root/run"
sudo -n chown 0:0 "$root" "$root/run"
# Only this trusted helper emits OCI configuration, never any input document.
# No daemon, image registry, host proc/sys/dev mounts, terminal, extra FDs,
# inherited variables, guest namespace privileges or network. Fail closed.
run=(sudo -n env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin /usr/bin/runc run --bundle "$scratch/bundle")
/usr/bin/python3 -IB "$audit/sandbox.py" probe "$scratch" >bundle/config.json
"${run[@]}" gateway-1634-probe </dev/null
/usr/bin/python3 -IB "$audit/sandbox.py" config "$scratch" >bundle/config.json
# Stderr stays disconnected. Bound even a misbehaving child; never echo stdout.
# The host decodes a literal checkpoint prefix; only a zero exit with a complete
# sequence and a validated typed receipt can succeed (including under pipefail).
result=complete
"${run[@]}" gateway-1634-audit </dev/null 2>/dev/null | head -c 16385 >bundle/receipt || result=failed
/usr/bin/python3 -IB "$audit/sandbox.py" "$result" <bundle/receipt
