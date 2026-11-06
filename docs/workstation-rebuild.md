# Golden workstation: wipe and rebuild

Asked by Samuel, 26 Oct 2026 (platform#201): if a workstation crashes, its hardware dies or it is compromised, we wipe it and build it again from code. Every workstation follows one standard. The hardware sets only the differences.

Status: **plan and code, not run on a real machine.** Every live step below needs Samuel's go.

## Parts

| Part | File |
|---|---|
| The standard: 21 controls, each with the fact to read and the value it must have | [`workstations/golden.yaml`](../workstations/golden.yaml) |
| Each device: login account, hardware, install disk, allowed listeners, dated exceptions, and push or local apply | [`workstations/devices.yaml`](../workstations/devices.yaml); tailnet tags and pushed jobs in [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml) |
| Read-only audit, no sudo needed | [`scripts/workstation/audit-linux`](../scripts/workstation/audit-linux), [`audit-windows.ps1`](../scripts/workstation/audit-windows.ps1) |
| Compare audit with standard; exit 1 on a failed "must" | [`scripts/workstation/golden-check.py`](../scripts/workstation/golden-check.py) |
| Nightly drift check from the forge server | [`ansible/playbooks/workstation-audit.yml`](../ansible/playbooks/workstation-audit.yml) |
| Install file: Ubuntu 26.04, LUKS2 on LVM, OpenSSH keys only | [`workstations/autoinstall/user-data.template.yaml`](../workstations/autoinstall/user-data.template.yaml), filled by [`scripts/workstation/make-autoinstall`](../scripts/workstation/make-autoinstall) |
| Disk keys: chip + PIN and two YubiKeys, no recovery key | [`scripts/workstation/enrol-disk-keys`](../scripts/workstation/enrol-disk-keys) |
| Host settings: jobs `baseline`, `toolchain`, `dotfiles`, `backup`, `remote-desktop` | [`ansible/roles/workstation`](../ansible/roles/workstation) |
| Wazuh agent + Alloy | `security-agent` role (platform#185), added as a job when it merges |

## Disk unlock

| Way in | When | Notes |
|---|---|---|
| Trusted platform chip + PIN | Every boot | Bound to the Secure Boot state (PCR 7). Boot order changes for the Windows dual boot do not break it. |
| YubiKey (FIDO2, PIN + touch), two keys | After a firmware or Secure Boot change, or a lost PIN | Each key is enrolled. One lost key does not lose the disk. |

There is **no recovery key, paper code or stored passphrase** (Samuel's rule, 26 Oct 2026: nothing may bypass the YubiKeys). `enrol-disk-keys finish` removes the typed install passphrase and any recovery code; the `disk-no-recovery-code` control fails if one comes back. A data disk (workstation-01 has four) gets a random key file on the encrypted root and the same two YubiKeys.

**The trade-off, accepted by Samuel:** if the chip and both YubiKeys are lost (one key goes offsite), the disk cannot be opened. The machine is then wiped and rebuilt from code (below), and the home folder comes back from the R2 backup. What is lost: files changed since the last nightly backup, and the content of data disks, which is not backed up (media, samples, virtual machine images). Put anything on a data disk that must survive into git or the backup.

## Rebuild (wipe to golden)

Time it. The laptop is the pilot.

1. **Before (agent).** Run the audit playbook. Check that the last backup to R2 is under 26 hours old. List the local files that are not in git or the backup, and show the list to Samuel.
2. **Revoke (agent, with Samuel's go).** For a compromise: remove the device from the tailnet, revoke its Remote Control pairings and SSH keys from another machine. Do not trust anything on the old disk.
3. **Install (Samuel's hands).** On a clean machine: `python3 -I scripts/workstation/make-autoinstall <device> <dir outside the repo>`. Copy `user-data` and `meta-data` to a USB drive labelled `CIDATA`. In firmware: TPM on, Secure Boot on. Boot the Ubuntu 26.04 Desktop USB with the `CIDATA` drive in. The install wipes the disk in `devices.yaml` `install.disk`.
4. **Disk keys (Samuel's hands).** Reboot once (the first boot after the install changes PCR 7; the script refuses the chip until the second boot). `sudo scripts/workstation/enrol-disk-keys enrol /dev/<root LUKS partition>`, then `boot`. Reboot and unlock with the PIN. Reboot and unlock with a YubiKey. Then `finish`.
5. **Tailscale (Samuel's hands).** `sudo tailscale up --hostname=<device>`. A pushed device gets its tags from `tofu/tailscale/devices.yaml` on the next apply. The laptop has no tag: it acts as Samuel (platform#194).
6. **Bootstrap (Samuel's hands, once).** `sudo scripts/workstation/bootstrap-linux` makes the `platform-deploy` login for the forge server (docs/workstations.md).
7. **Apply.** A pushed device (agent, forge server): `ansible-playbook playbooks/workstation.yml --check --diff --limit <device>`, then without `--check`. The laptop (`apply: local`, Samuel's hands, as nothing deploys to it): `sudo ansible-playbook playbooks/workstation-local.yml -e device=samuel-laptop`. Step 6 is for pushed devices only.
8. **Restore (agent).** Use an explicit snapshot ID and restore selected files into separate staging first. Compare files before application. Do not run an unrestricted restore to `/`. Never restore old sign-in state as configuration.
9. **Sign in (Samuel's hands).** Claude, Codex, GitHub, browser. Pair Remote Control again. Never copy tokens from the old disk.
10. **Prove (agent).** Run the audit playbook. Every "must" control is PASS. Record the time per step on platform#201.

## Per-machine targets

| Device | Disk today | Target | Machine-only limits |
|---|---|---|---|
| samuel-laptop (Framework) | Not read yet (offline) | Full golden standard. Pilot. | Leaves the desk: never an unlock without PIN or YubiKey. i915 display fix in its dotfiles. |
| workstation-01-x-forge | 0 of 5 drives encrypted, Secure Boot off, Ubuntu 24.04.5 | Full golden standard after a planned reinstall. Exceptions until 18 Dec 2026. | RTX 4090 by vfio: check the NVIDIA and vfio modules load with Secure Boot on. 4 data disks get key files. A reboot needs a PIN at the desk. |
| xforge-windows | D, G, H not encrypted on purpose (shared) | BitLocker on its own C: (chip + PIN). D, G, H: see X Forge below. | Same machine as workstation-01. |
| win11-gpu | Image on the host disk | Covered by the host's LUKS2 when workstation-01 is rebuilt. | A libvirt guest; OVMF Secure Boot and swtpm already. |

## X Forge: the shared Windows drives

D, G and H are read by two Windows installs: the win11-gpu guest and bare-metal Windows. A chip protector in one locks the other out (infrastructure `docs/install/x-forge-gpu-modes.md`). Proposal, to test on a spare drive first: BitLocker with a **smart card protector** on each shared drive, using a certificate on each YubiKey (PIV), so a YubiKey opens it in either install, and auto-unlock turned on in each install (its key is kept on that install's encrypted C:). No password protector and no recovery password, by the same rule. The test also checks that Windows lets the drive be encrypted without a recovery password. Until the test passes, the exception in `devices.yaml` stays.

## Backups

The role's `backup` job now starts with selected configurations and package records, not the whole home tree.
It remains disabled until explicit activation and both private secret files pass the ownership checks.
The source supports reviewed data roots later.
No workstation bucket, cloud upload or timer was deployed by this patch.
Bucket provisioning and independent key custody remain activation prerequisites.
See [workstation backups](workstation-backups.md) for coverage, costs, restore proof and Ubuntu snapshot options.

## Drill

[`scripts/workstation/vm-drill`](../scripts/workstation/vm-drill) runs steps 3, 4, 7 and 10 for the laptop in a KVM virtual machine with Secure Boot and a software trusted platform chip, and times each one ([workflow](../.github/workflows/workstation-drill.yml), on each change to the install files or disk script, every Saturday on main, or by hand). A virtual machine has no YubiKey, so the YubiKeys and `finish` are not drilled.

## Not built yet

- The YubiKey sign-in for sudo and the desktop (`pam_u2f`). Needs the key ids of Samuel's YubiKeys.
- Windows jobs other than RustDesk. Windows has the audit only.
- Claude Code and Codex installs: still in infrastructure `scripts/workstation/bootstrap-core-tools.sh`.
- The libvirt guests on workstation-01 (CI runners) as code. Owned here (platform#199 row "Runner virtual machines").
