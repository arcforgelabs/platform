# Guest-root fixture (#1572)

Run on a disposable, secretless Ubuntu amd64 test runner as an ordinary user.
Requires GNU cpio/coreutils, `/bin/busybox` from busybox-static, QEMU system
x86 with seccomp and PC firmware, and a **readable trusted** Linux x86 boot
kernel with built-in serial console, devtmpfs, procfs, sysfs and initrd support.
Do not use a customer image, host initrd, shared folder or cloud credentials.

```
scripts/guest-root/test-guest-root --opt-in /path/to/test-kernel
```

One invocation checks three independent cold boots: default UID 1000 cannot
write the root-private fixture, opt-in UID 0 writes and reads it, and a fresh
default boot sees no previous result. Success prints three serial receipts
with UIDs `1000`, `0`, `1000`. The boot flag selects a Linux account, not a
command allowlist. The workload is deliberately fixed; there is no login or
interactive control channel. The opt-in flag is synthetic, not owner authentication.

On an Ubuntu 24.04 amd64 disposable runner, install `qemu-system-x86`,
`busybox-static`, and `cpio` from Ubuntu before the run. If the runner's
`/boot` kernel is not readable, extract the signed Ubuntu image package
without installing it. Run this from the repository root as an ordinary user:

```bash
set -e
repo=$PWD
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
pkg=$(apt-cache depends linux-image-generic | awk '/Depends: linux-image-[0-9]/{print $2; exit}')
test -n "$pkg"
apt-get download "$pkg"
dpkg-deb -x ./*.deb kernel
kernel="$work/kernel/boot/vmlinuz-${pkg#linux-image-}"
test -r "$kernel"
"$repo/scripts/guest-root/test-guest-root" --opt-in "$kernel"
```

Keep the runner log with the source commit, kernel version, QEMU version,
and all three serial receipts. A missing receipt is not a pass.

The launcher supplies RAM, kernel and an allowlisted initramfs, but no NIC,
block storage, host share, guest agent or monitor. QEMU runs unprivileged under
TCG (no KVM or runner sudo). The guest checks for loopback only; no network
probe is needed. Recreating the VM discards RAM. This is not an adversarial
hypervisor assessment, production fleet isolation proof or tenant control plane.

To inspect packaging without starting QEMU, run `test-guest-root --build-image
NEW_ARCHIVE` and `cpio -itv < NEW_ARCHIVE`. This does not test guest behaviour.
