# #1607 baseline guest for #1634

This prepares the **prestate only**, inside a throwaway Ubuntu 26.04 amd64 systemd VM. No playbook, inventory lookup, live target, SSH, password, token, guest agent, NIC or host share. There is **no workflow**. Running this on Actions and any spend need separate approval. Nothing here changes a CI route, dispatches a job, or prepares a deploy.

## What gets checked

`prepare.py` reads [the pinned source manifest](../manifest.json) and only the #1607 Git blobs it lists. It checks the manifest digest, source bytes (including the offline sudoers render), and produces a private [NoCloud seed](https://docs.cloud-init.io/en/latest/reference/datasources/nocloud.html). The runner never extracts Platform programs to host paths. The guest gets the seed as a read-only block device, **not** the checkout, Git database, runner environment, SSH directory, shared folder, socket or provider inventory. The private seed contains real source code and register **metadata**; do not publish, cache or upload it.

`guest.py` requires the synthetic DMI serial/hostname, loopback only, systemd PID 1, Ubuntu version/arch and no operator account/SSH host key. It creates the modeled #1607 paths on a new guest disk, refuses pre-existing files/links, then separately reads back bytes, mode, root:root (including links), literal link targets, complete shelf membership and required absence. This is 45 shelf files, 42 fixed links, three fixed copies, `current`, ten non-shelf files (including the exact user-sync pin + LF) and no new reader, target shelf or cutover map.

Both modeled timers are enabled and started in the **guest only**. Their #1607 unit files are exact; extra guest-only service drop-ins require an impossible path under `/dev/null` so neither workload can execute. The pre-existing metrics path holds a comment, not real measurements (the role distinguishes file absence from unchanged). The service-account policy has no corresponding operator identity. These substitutions deliberately isolate timer/byte checks from permission or production service acceptance.

## Local preparation (no VM required)

From this directory, with Python 3.11+, Git, Jinja2 and PyYAML installed, in a trusted checkout with the pinned Git objects:

```sh
python3 -B ../verify.py
python3 -B test_fixture.py -v
work=$(mktemp -d)
python3 -B prepare.py "$work/seed"
cloud-init schema --config-file "$work/seed/user-data"   # optional host schema check
# Optional ISO round-trip with distro genisoimage / isoinfo, no root or mounts:
genisoimage -quiet -volid cidata -joliet -rock -o "$work/seed.iso" "$work/seed"
isoinfo -R -i "$work/seed.iso" -x /user-data | cmp - "$work/seed/user-data"
rm -r -- "$work"  # only this command's disposable seed + ISO
```

The local test installs/verifies within a private temporary directory as its invoking user, tests drift and dangling links, and decodes the actual generated seed. This proves neither guest root ownership nor actual timers; those are checked **at boot**.

## Shortest bounded smoke, after separate approval

1. Use one private Actions job on **`blacksmith-2vcpu-ubuntu-2404`**. This exact hosted x64 label already appears alongside `ubuntu-24.04` in [CI](../../../../.github/workflows/ci.yml) (`checks-security-monitoring`). [Blacksmith's instance documentation](https://docs.blacksmith.sh/blacksmith-runners/overview.md) specifies ephemeral microVMs, 2 vCPU/8 GB for this label and explicitly supports nested KVM on x64 Linux. The host release need not match the guest; the [gateway definition](../../../../tofu/prod-forge-gateway/README.md) calls for Ubuntu 26.04. Do not copy the existing CI selector: it also permits self-hosted machines. Standard [GitHub-hosted Linux](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) documents Android hardware acceleration, not a guarantee for this guest; no automatic fallback, retry or provisioned machine.
2. Review a private one-shot/manual job specification before enabling it: direct literal hosted label, reviewed commit, one attempt, `timeout-minutes: 10`, `contents: read` only, checkout action pinned as in Platform CI with `persist-credentials: false`. Stage the pinned historical trees/blobs during checkout (a shallow HEAD alone is insufficient). No job/environment secrets, OIDC, cache, artifact, external VM action, or cleanup touching shared runner directories. Use distro `qemu-system-x86`, `ovmf`, `genisoimage`, `python3-yaml`, `python3-jinja2`; verify non-root access to `/dev/kvm` as supplied or stop. No modifying device permissions. Record package versions for the run: they are runner dependencies, **not** part of the pinned guest.
3. Runner-side staging only: use Canonical's [release-20261108 directory](https://cloud-images.ubuntu.com/releases/resolute/release-20261108/), `ubuntu-26.04-server-cloudimg-amd64.img`. Its `SHA256SUMS.gpg` verified with `gpgv --keyring /usr/share/keyrings/ubuntu-cloudimage-keyring.gpg SHA256SUMS.gpg SHA256SUMS`, signer `D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81`. The [boot launcher](boot.py) insists on `7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9` for the actual private copy it boots. No moving `current`/`latest` image, guest packages, install from network or host mounts. If the dated image is unavailable, stop; don't substitute.
4. From this directory run `python3 -B boot.py "$RUNNER_TEMP/ubuntu-26.04-server-cloudimg-amd64.img"`. One [upstream QEMU](https://www.qemu.org/docs/master/system/invocation.html) KVM guest, 2 vCPU, 2 GiB, UEFI, private writable disk and firmware vars, no NIC, monitor or interactive console. PASS requires the guest's exact serial marker and QEMU exit within **300 seconds**. Temp disk, seed and serial log are discarded; retain only commit, tool versions, verdict and elapsed time. Stop on failure; no emulation fallback. The job owner can review adding a fixed non-sensitive diagnostic for a failed stage, not exporting serial/user-data wholesale.

Canonical lists an **822 MiB** download: about 70 s at 100 Mbit/s before protocol, disk and hash costs (transfer estimate, not observed runner throughput). Budget up to five minutes for guest boot/check/shutdown, with the ten-minute job cap also covering checkout, host packages and image staging. No measured CI guest duration. This preparatory host has no `/dev/kvm` or QEMU binary: local tests, schema and ISO round-trip succeeded but **no guest boot or CI run is claimed**.

## Remaining proof

This is a source-derived starting point, **not** the whole-role rehearsal or a filesystem observation of #1607. No operator login or real grant, old historical shelves, live register metrics, toolchain, installed role floor, pycache exception, external dependency or customer operation is modeled. Do not infer or reset the floor from the user-sync pin. The [parent draft](../README.md) describes the remaining acceptance boundary. To rehearse the combined selector, separately review a guest-local driver and its explicit synthetic inventory, offline dependencies, inert prerequisite substitutes and expected recap before inserting it after `verify` and timer setup. No repository mount, production inventory default, actual key placement, external calls, or automatic trigger. A boot pass alone is not deployment approval.
