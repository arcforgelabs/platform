# Haven user Gateway drop-ins

70-openbao-crabbox.conf adopts the installed user-unit drop-in, not the retired
system-unit lifecycle. Source: openclaw-host-operations aeefab332aada6302814ba6f1e96e479f22f3bbf,
systemd/openclaw-gateway-70-openbao-crabbox.conf (blob 55c407635c58f329c75028eed7ec32aafaf5cfdb).
Installed and source SHA-256: b005f066adbc54e61548a0b13d9ba72e7cc4467323a0f5db60894cd813b53fba.

The existing OpenBao Agent inventory owns /run/openbao-agent/openclaw.env.
Do not add another secret renderer. The required EnvironmentFile is fail-closed;
never make it optional to hide missing credentials. A Gateway restart does not
refresh its parent user manager's supplementary groups. Any group-refresh effect
needs its own admitted deployment decision; do not restart the user manager here.

No install, reload, restart, CLI update, configuration patch or Crabbox lease is
part of this source transfer. Preserve existing profiles and the held acceptance
work (#598, #676). Historical pinned CLI/setup evidence remains at
https://github.com/arcforgelabs/openclaw-host-operations/blob/aeefab332aada6302814ba6f1e96e479f22f3bbf/docs/haven-crabbox.md;
it is not a claim that its old version or blockers still describe the live host.
