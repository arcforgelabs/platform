# Installed workstation utilities

Platform now retains source for the installed X Forge utilities audited on
7 November 2026. This is source custody, not a reinstall or service activation.
The [manifest](workstation-utilities-manifest.json) names every source blob and
result SHA-256 from infrastructure `f482c7a76c2096ced9c491773a547d4e217314d0`.
Use the existing [workstation owner](workstations.md), not a second golden build.

## Verified consumers

- `scripts/workstation/x-forge-memwatch` and `configs/systemd/x-forge-memwatch.*`:
  installed helper and user timer match source; timer active. Only the unit's
  Documentation URL changes to Platform.
- `scripts/workstation/perforce/sweep-stale-locks.sh` and its two systemd units:
  installed `~/.local/bin/p4-sweep-stale-locks` matches; timer active. Old Perforce
  Windows provisioning, secret writers and B2-to-R2 migration are not imported.
- `scripts/workstation/xforge-usb-switch/`: CLI/tray match and tray running.
  Watcher unit installed but inactive. Keep it inactive unless separately requested.
- `scripts/workstation/xforge-audio/`: all three WirePlumber/udev rules match.
  Its existing installer restarts WirePlumber and retires an old helper: do not
  run it merely because the repository moved.
- `scripts/workstation/win11-ntfs-maps` and its unit match; system service active.
  Source custody is not permission to touch disks, mount state or boot settings.
- `configs/libvirt/hooks/qemu.d/50-x-forge-oom-protect` matches the installed hook.
- Claude Remote Control template, projects target and start-delay helper match.
  Installed workspace service additionally uses
  `--remote-control-session-name-prefix %H`; Platform preserves that observed
  difference. Codex unit is retained only as the remote-control installer's
  required source dependency; Codex service activity was not established here.
  `install-agent-remote-control.sh` enables units but does not start/restart them;
  it is an explicit operator step, not a golden-role auto-run.
- Bitwarden apt hook matches. The corresponding executable was not verified;
  retain its small installer dependency without claiming activation or equality.

All other imported files are unchanged except the two utility README repository
paths, memwatch Documentation URL and the observed Claude workspace-unit argument.

## Vendor coding CLI bootstrap

`scripts/workstation/install-coding-clis` extracts only the two still-needed
vendor user installers from legacy `bootstrap-core-tools.sh` (source blob
`1218cd4af9cf2160ebd5790cddf3c397ee6dcddd`). Default/--check is read-only and
fails when a vendor build is missing. --install runs the same official Claude
native and Codex standalone installers. No sign-in, Remote Control, unrelated
apps, agent marketplace or old desktop build is imported. Account approval stays
with the person; this script is not invoked by Ansible or the VM drill.

## Running VM owner / remaining archive blocker

Read-only audit found three running system-libvirt guests: `ubuntu-production-deploy`,
`ubuntu-docker-build` and `ubuntu-actions-runner`. `threat-response-vm` exists,
stopped. Guest-installed helper revisions and the current runner/rebuild route
were not verified. Platform workstation/recovery work owns reconciliation in
#872 before calling this a complete rebuild cutover. Preserve the immutable old
[local-vm-lab tree](https://github.com/arcforgelabs/infrastructure/tree/f482c7a76c2096ced9c491773a547d4e217314d0/scripts/workstation/local-vm-lab)
(`eafd9b17c46ecba1e86d9435a9a1447c46b23de3`) as read-only reference; do not
copy its Qwen/OCE/Windows experiments wholesale or stop/snapshot a busy runner.
No VM, filesystem, service or installed utility changed in this transfer.
