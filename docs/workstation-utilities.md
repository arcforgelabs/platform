# Installed workstation utilities

Platform now retains source for the installed X Forge utilities audited on
7 November 2026. This is source custody, not a reinstall or service activation.
The [manifest](workstation-utilities-manifest.json) names every source blob and
result SHA-256 from infrastructure `f482c7a76c2096ced9c491773a547d4e217314d0`.
Use the existing [workstation owner](workstations.md), not a second recommended setup.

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
  it is an explicit operator step, not a workstation-role auto-run.
- Bitwarden apt hook matches. The corresponding executable was not verified;
  retain its small installer dependency without claiming activation or equality.

All other imported files are unchanged except the projects target (its
retired Tools session line was removed on 10 November 2026), the two utility README repository
paths, memwatch Documentation URL, the observed Claude workspace-unit argument,
and a reviewed Remote Control preflight repair: both check/install now require
the service’s fixed executable at ~/.local/bin/codex to resolve to the vendor
standalone release before installation can write or enable a unit. A temporary
HOME regression proves PATH-only and other builds fail, valid standalone passes,
and a missing executable never reaches systemctl. The template source uses the
safe filename `configs/systemd/claude-remote-control-template.service` to satisfy
Platform source admission; the installer maps it to the unchanged installed
`claude-remote-control@.service` name. The regression checks the full profile too.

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
stopped. Follow-up through the existing per-VM ops keys verified all six installed
`/usr/local/bin/gh-actions-runner-*` helpers match the legacy source on all three
guests. The [reference manifest](runner-helpers-manifest.json) records their
immutable source blobs and installed hashes; these executables are NOT adopted
as active Platform tools. Independent review found the network gate can stop
busy runners and later restart deliberately disabled runners, while cleanup
unregisters before uninstalling the systemd service (the wrong order). Keep the
existing source as reference and resolve these with the runner/bot owner before
any replacement or activation; this task never executes or installs them.
Network-gate, memory-reclaim and diagnostic-cleanup timers are active. Runner
units were activating/auto-restarting, not proven healthy. The organization runner
API returned 403 (runner-admin access required); do not request broader grants
merely for consolidation. No unit, timer, registration or service changed.

The VM lifecycle wrapper includes old ClawSweeper credential-broker provisioning
and obsolete production labels; it is not imported as a new deploy lane. Preserve
its immutable rebuild reference and coordinate with the bot owner before replacing
that responsibility. Platform workstation/recovery work owns this remaining rebuild
route question in #872; installed helper provenance is covered, not a safe active
runner-management or guest-recovery cutover. Preserve the immutable old
[local-vm-lab tree](https://github.com/arcforgelabs/infrastructure/tree/f482c7a76c2096ced9c491773a547d4e217314d0/scripts/workstation/local-vm-lab)
(`eafd9b17c46ecba1e86d9435a9a1447c46b23de3`) as read-only reference; do not
copy its Qwen/OCE/Windows experiments wholesale or stop/snapshot a busy runner.
No VM, filesystem, service or installed utility changed in this transfer.
