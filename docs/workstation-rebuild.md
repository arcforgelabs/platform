# Recommended workstation: wipe and rebuild

For the Windows/WSL2 Local agent pilot, see [Cato's Inkling recovery kit](cato-inkling-recovery.md).

Asked by Samuel, 26 Oct 2026: if a workstation crashes, its hardware dies or it is compromised, we wipe it and build it again from code. Every workstation follows one standard. The hardware sets only the differences.

Status: **plan and code, not run on a real machine.** Every live step below needs Samuel's go.

## Parts

| Part | File |
|---|---|
| The standard: 21 controls, each with the fact to read and the value it must have | [`workstations/recommended-setup.yaml`](../workstations/recommended-setup.yaml) |
| Each device: login account, hardware, install disk, allowed listeners, dated exceptions, and push or local apply | [`workstations/devices.yaml`](../workstations/devices.yaml); tailnet tags and pushed jobs in [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml) |
| Read-only audit, no sudo needed | [`scripts/workstation/audit-linux`](../scripts/workstation/audit-linux), [`audit-windows.ps1`](../scripts/workstation/audit-windows.ps1) |
| Compare audit with standard; exit 1 on a failed "must" | [`scripts/workstation/setup-check.py`](../scripts/workstation/setup-check.py) |
| Nightly drift check from the forge server | [`ansible/playbooks/workstation-audit.yml`](../ansible/playbooks/workstation-audit.yml) |
| Install file: Ubuntu 26.04, LUKS2 on LVM, OpenSSH keys only | [`workstations/autoinstall/user-data.template.yaml`](../workstations/autoinstall/user-data.template.yaml), filled by [`scripts/workstation/make-autoinstall`](../scripts/workstation/make-autoinstall) |
| Disk keys: chip + PIN and two YubiKeys, no recovery key | [`scripts/workstation/enrol-disk-keys`](../scripts/workstation/enrol-disk-keys) |
| Host settings: jobs `baseline`, `toolchain`, `dotfiles`, `backup`, `remote-desktop` | [`ansible/roles/workstation`](../ansible/roles/workstation) |
| Wazuh agent + Alloy | `security-agent` role, added as a job when it merges |

## Disk unlock

| Way in | When | Notes |
|---|---|---|
| Trusted platform chip + PIN | Every boot | Bound to the Secure Boot state (PCR 7). Boot order changes for the Windows dual boot do not break it. |
| YubiKey (FIDO2, PIN + touch), two keys | After a firmware or Secure Boot change, or a lost PIN | Each key is enrolled. One lost key does not lose the disk. |

There is **no recovery key, paper code or stored passphrase** (Samuel's rule, 26 Oct 2026: nothing may bypass the YubiKeys). `enrol-disk-keys finish` removes the typed install passphrase and any recovery code; the `disk-no-recovery-code` control fails if one comes back. A data disk (workstation-01 has four) gets a random key file on the encrypted root and the same two YubiKeys.

**The trade-off, accepted by Samuel:** if the chip and both YubiKeys are lost (one key goes offsite), the disk cannot be opened. The machine is then wiped and rebuilt from code (below), and the home folder comes back from the R2 backup. What is lost: files changed since the last nightly backup, and the content of data disks, which is not backed up (media, samples, virtual machine images). Put anything on a data disk that must survive into git or the backup.

## Rebuild (wipe to the recommended setup)

Time it. The laptop is the pilot.

1. **Before (agent).** Run the audit playbook. Check that the last backup to R2 is under 26 hours old. List the local files that are not in git or the backup, and show the list to Samuel.
2. **Revoke (agent, with Samuel's go).** For a compromise: remove the device from the tailnet, revoke its Remote Control pairings and SSH keys from another machine. Do not trust anything on the old disk.
3. **Install (Samuel's hands).** On a clean machine: `python3 -I scripts/workstation/make-autoinstall <device> <dir outside the repo>`. Copy `user-data` and `meta-data` to a USB drive labelled `CIDATA`. In firmware: TPM on, Secure Boot on. Boot the Ubuntu 26.04 Desktop USB with the `CIDATA` drive in. The install wipes the disk in `devices.yaml` `install.disk`.
4. **Disk keys (Samuel's hands).** Reboot once (the first boot after the install changes PCR 7; the script refuses the chip until the second boot). `sudo scripts/workstation/enrol-disk-keys enrol /dev/<root LUKS partition>`, then `boot`. Reboot and unlock with the PIN. Reboot and unlock with a YubiKey. Then `finish`.
5. **Tailscale (Samuel's hands).** `sudo tailscale up --hostname=<device>`. A pushed device gets its tags from `tofu/tailscale/devices.yaml` on the next apply. The laptop has no tag: it acts as Samuel.
6. **Bootstrap (Samuel's hands, once).** `sudo scripts/workstation/bootstrap-linux` makes the `platform-deploy` login for the forge server (docs/workstations.md).
7. **Apply.** A pushed device (agent, forge server): `ansible-playbook playbooks/workstation.yml --check --diff --limit <device>`, then without `--check`. The laptop (`apply: local`, Samuel's hands, as nothing deploys to it): `sudo ansible-playbook playbooks/workstation-local.yml -e device=samuel-laptop`. Step 6 is for pushed devices only.
8. **Restore (agent).** Place the backup key, then `restic restore latest --target /` for the home folder only. Never restore system folders or sign-in state.
9. **Sign in (Samuel's hands).** Claude, Codex, GitHub, browser. Pair Remote Control again. Never copy tokens from the old disk.
10. **Prove (agent).** Run the audit playbook. Every "must" control is PASS. Record the time per step in the rebuild issue.

## Sign-in state

Samuel's rule (17 Nov 2026): a wipe of a workstation costs only one step, connect Bitwarden again. Access lives in robust systems, not on the disk.

| Kind | Allowed on the disk | Target home |
|---|---|---|
| SSH keys | Public halves and YubiKey handles only | Bitwarden SSH agent, YubiKey |
| Command-line and app sign-ins (GitHub, Docker, Claude, Codex, browsers) | Yes, in a keyring or the app's own cache | Sign in again after a wipe, with the Bitwarden passkey or a YubiKey |
| Short admin sessions (`aws login`) | Only during the sitting; end it with `aws logout` | A gateway job with a short OpenBao role; the console through staff Keycloak |
| Standing tokens and keys in plain files | No | OpenBao (platform keys), Bitwarden Secrets Manager (personal tools) |
| Old exports and server backups with secrets | No | An archive encrypted to the three YubiKeys (`secrets/age-recipients`) |

- A temporary route that works today may stay until its target works. It is never the target.
- A new script or handoff that signs in on a workstation names its cache folder, how long the session lives, and its target route.
- The nightly backup leaves out sign-in state (`workstation_backup_excludes`). Never restore or copy a token from a backup (step 9).

## Per-machine targets

| Device | Disk today | Target | Machine-only limits |
|---|---|---|---|
| samuel-laptop (Framework) | Not read yet (offline) | Full recommended setup. Pilot. | Leaves the desk: never an unlock without PIN or YubiKey. i915 display fix in its dotfiles. |
| workstation-01-x-forge | 0 of 5 drives encrypted, Secure Boot off, Ubuntu 24.04.5 | Full recommended setup after a planned reinstall. Exceptions until 18 Dec 2026. | RTX 4090 by vfio: check the NVIDIA and vfio modules load with Secure Boot on. 4 data disks get key files. A reboot needs a PIN at the desk. |
| xforge-windows | D, G, H not encrypted on purpose (shared) | BitLocker on its own C: (chip + PIN). D, G, H: see X Forge below. | Same machine as workstation-01. |
| win11-gpu | Image on the host disk | Covered by the host's LUKS2 when workstation-01 is rebuilt. | A libvirt guest; OVMF Secure Boot and swtpm already. |

## X Forge: the shared Windows drives

D, G and H are read by two Windows installs: the win11-gpu guest and bare-metal Windows. A chip protector in one locks the other out (infrastructure `docs/install/x-forge-gpu-modes.md`). Proposal, to test on a spare drive first: BitLocker with a **smart card protector** on each shared drive, using a certificate on each YubiKey (PIV), so a YubiKey opens it in either install, and auto-unlock turned on in each install (its key is kept on that install's encrypted C:). No password protector and no recovery password, by the same rule. The test also checks that Windows lets the drive be encrypted without a recovery password. Until the test passes, the exception in `devices.yaml` stays.

## Backups

The role's `backup` job runs restic to Cloudflare R2 each night: the home folder only, without caches, build output and virtual machine images. It stays off until `/etc/arc-forge/backup.env` and `/etc/arc-forge/backup.pass` exist. Still to build: a `tofu/` stack for the bucket `arcforge-workstation-backups` with one prefix per device, and a key placed from the forge server (OpenBao, when it is live).

## Drill

[`scripts/workstation/vm-drill`](../scripts/workstation/vm-drill) runs steps 3, 4, 7 and 10 for the laptop in a KVM virtual machine with Secure Boot and a software trusted platform chip, and times each one ([workflow](../.github/workflows/workstation-drill.yml), on each change to the install files or disk script, every Saturday on main, or by hand). A virtual machine has no YubiKey, so the YubiKeys and `finish` are not drilled.

## Not built yet

- The YubiKey sign-in for sudo and the desktop (`pam_u2f`). Needs the key ids of Samuel's YubiKeys.
- Windows jobs other than RustDesk. Windows has the audit only.
- Claude Code and Codex vendor installs: `scripts/workstation/install-coding-clis --install` (explicit user step; sign-in stays manual).
- The libvirt guests on workstation-01 (CI runners) as code. Owned here (estate row "Runner virtual machines").
