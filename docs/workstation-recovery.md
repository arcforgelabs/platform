# X Forge: bounded recovery profiles (platform#699)

**Source preparation only. No install, destructive storage operation or live restore is approved.**
Use the existing Canonical Subiquity generator and golden Ansible software jobs, not a second installer.
An in-place OS upgrade/encryption of the installed setup is a separate task, not disaster recovery.

## Three paths, with honest support limits

[`workstations/recovery.yaml`](../workstations/recovery.yaml) owns operation scopes.
[`devices.yaml`](../workstations/devices.yaml) owns the Linux root selector.

- `linux-beside-windows`: Linux recovery while preserving bare-metal Windows, its EFI and all shared data.
  Generates a secret-free plan or the existing minimal Ubuntu 26.04 installer with safety gates.
- `linux-only`: the same bounded Linux root installation, without requiring bare-metal Windows to exist.
  **Not** permission to erase Windows or any other disk if present. All other disks remain preserved.
- `full-windows-linux`: **unsupported, rejected before prompts/output**. Minimal Windows 11 unattended
  provisioning is not implemented. A full-machine rebuild is a distinct future path needing separate
  reviewed physical approval and exact Windows disk/partition plans; it never means blanket wipe.

Windows snapshots are not a prerequisite or a priority. These profiles do not provision Windows.
The Linux profiles are installer-source support, not completed recovery automation or hardware acceptance.
The existing Ansible golden jobs own software installation; these profiles do not duplicate them.

## Review a plan without secrets or disk access

```sh
python3 -I scripts/workstation/make-autoinstall workstation-01-x-forge --profile linux-beside-windows --plan
python3 -I scripts/workstation/make-autoinstall workstation-01-x-forge --profile linux-only --plan
```

`--plan` writes nothing, asks for no password and performs no hardware probe. Its JSON lists the only
permitted write disk, protected disks, restore paths and pending physical approval. The default X Forge
profile is `linux-beside-windows`; omitting `--profile` cannot bypass the same serial validation/gates.

Only Linux root serial **S6Z2NJ0TA15355W** (Samsung 990 PRO 2 TB) may be selected.
Model-only, largest-disk, glob and `/dev/nvme*` selectors are rejected. The devnode changed between
observations and is not identity. Evidence: read-only hardware inventory, 5 November 2026, 23:54 Adelaide.
Subiquity matches udev `ID_SERIAL`, which can include a vendor/model prefix rather than the bare physical
serial ([upstream selector](https://github.com/canonical/subiquity/blob/5aad030a6727ebf173093ef2af4132e8dd074b4c/subiquity/models/storage.py#L1845-L1846)).
The early-command verifies physical SERIAL, checks udev `ID_SERIAL_SHORT` agrees, then writes the exact
observed `ID_SERIAL` into `/autoinstall.yaml` for Subiquity to re-read. It never guesses the prefix, adds
a wildcard or selects by devnode. Missing/mismatched identities stop before installer storage actions.

Protected whole disks, including every partition:

- FireCuda `7VS011NT`: WIN-METAL and METAL-ESP (Windows and Windows EFI).
- FireCuda `7VS00YNT`: GWIN-MEDIA.
- FireCuda `7VS0106S`: DSAMPLES.
- Samsung 860 QVO `S4CYNF0M415057W`: NEXTCLOUD.
- Every other non-target disk, including unknown replacement/additional disks.

## Physical installation gate — not authorised here

Media generation retains Subiquity encrypted LVM on the exact serial and adds:

1. A mandatory interactive **storage review** in Subiquity. Reviewed physical approval, verified backup
   coverage and a reviewed root-only partition/EFI plan are required before proceeding. Generated media
   and the JSON plan are not approval receipts.
2. An installer **early-command** that requires exactly one writable root disk with the exact serial and
   refuses any other writable block device. Disconnect all other writable storage, including Windows,
   shared data and writable USB data drives. Installer/CIDATA media must be read-only (for example
   optical/virtual ISO or write-protected media). An unknown read-only state fails closed.

The early-command is generated code; generation does not execute it. Keeping other disks absent or
read-only prevents the installer from writing/reusing Windows EFI. Do not reconnect storage during
installation, strip these guards, treat a device path as identity, or use the whole-data-disk formatting
helper from older rebuild instructions. Firmware boot-order/NVRAM effects still need physical review.
This conservative media constraint is intentional; ordinary writable USB installer media is unsupported
by this gate. No live installer, UEFI boot or physical key test has been run for these profiles.

After a separately approved Linux installation, golden Ansible supplies essential software. Restore is
scoped to `/home/samuelrodda` on encrypted Linux root, never Windows disks, Windows EFI, shared data,
`/boot`, `/boot/efi`, system folders or sign-in state. The profile scope is declarative: this patch adds
**no restore executor**, backup export, remote upload, timer activation or credentials workflow. Do not
interpret it as safe permission for an unrestricted `restic restore ... --target /`. A reviewed restore
invocation and backup acceptance remain separate gates.

The maintained TPM+PIN / two physical FIDO2 keys with PIN+touch policy is unchanged. No stored root
passphrase, recovery-code fallback, key access or key enrolment is added.

## Local source proof

```sh
python3 -I scripts/workstation/test-recovery-profiles.py
python3 -I scripts/workstation/test-golden.py
```

The focused test invokes the real generator with synthetic passphrases, checks exact disk selection and
physical-review requirements, exercises the emitted early-command against synthetic block inventories,
checks both Linux scopes and rejects unsupported Windows provisioning. No actual disk is probed or changed.
Subiquity schema validation additionally needs `SUBIQUITY_SCHEMA`, as in the existing workstation CI.
