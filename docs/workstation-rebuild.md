# Golden workstation: wipe and rebuild

Asked by Samuel, 26 Oct 2026 (platform#201): if a workstation crashes, its hardware dies or it is compromised, we wipe it and build it again from code. Every workstation follows one standard. The hardware sets only the differences.

Status: **plan and code, not run on a real machine.** Every live step below needs Samuel's go.

**X Forge update, 6 November 2026:** Preserve the current installed setup during the proposed upgrade and encryption.
Disaster recovery is a separate capability, not approval for a clean install.
Use the [hardware recovery profiles](workstation-recovery.md) for Linux-only recovery beside protected Windows.
Start [offsite backups](workstation-backups.md) with selected configurations; Windows snapshots are not a priority.
The full Windows-and-Linux rebuild profile remains unsupported.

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

There is **no recovery key, paper code or stored passphrase** (Samuel's rule, 26 Oct 2026: nothing may bypass the YubiKeys). `enrol-disk-keys finish` removes the typed install passphrase and any recovery code; the `disk-no-recovery-code` control fails if one comes back. Only a separately approved private Linux data disk gets a key file on encrypted root and the same two YubiKeys. Existing Windows and shared disks are not formatting targets.

**The key trade-off, accepted by Samuel:** If the chip and both YubiKeys are lost, the disk cannot be opened. One key stays offsite. Recovery then needs approved rebuild code, independent backup keys and tested file backups. The initial configuration scope does not cover the full home folder, guest disks or every data disk. Do not claim those files can be restored until their own backup and restore checks pass.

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
| workstation-01-x-forge | Plain Linux root, Secure Boot off, Ubuntu 24.04.5 | Preserve the setup during a reviewed upgrade/encryption; prepare separate disaster recovery. Exceptions until 18 Dec 2026. | Bind Linux root to its serial. Preserve Windows, shared disks and all remaining guests. Prove drivers, physical keys and restores before live changes. |
| xforge-windows | D, G, H not encrypted on purpose (shared) | BitLocker on its own C: (chip + PIN). D, G, H: see X Forge below. | Same machine as workstation-01. |
| win11-gpu | Retired on 4 November 2026 | No new installation. | Its original disk is gone. Retained emergency exports do not prove a complete restore. |

## X Forge: the shared Windows drives

D, G and H previously served both the Windows GPU guest and bare-metal Windows.
The GPU guest is retired.
The physical Windows install and shared data remain protected.
Linux recovery does not approve BitLocker, key or formatting changes on those volumes.
The older two-install smart-card proposal is not the active recovery path.
Keep the dated Windows exception until a separate reviewed data-encryption plan passes.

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
