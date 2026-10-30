# Wazuh host

Related: [arcforgelabs/platform#185](https://github.com/arcforgelabs/platform/issues/185),
[arcforgelabs/platform#399](https://github.com/arcforgelabs/platform/issues/399),
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).

Build `2026-10-28a` includes the Wazuh interface host list fix from
[arcforgelabs/platform#433](https://github.com/arcforgelabs/platform/pull/433).
The task handover says the rebuild waits for Samuel's typed yes.
This change does not change the build or apply the stack.

## Address for outbound allowlists

The `main_ip` output reads the public IPv4 address from `vultr_instance.wazuh`.
Owners of outbound allowlists must use the address from the approved stack state.
The `fqdn` output remains the tailnet address for agents and the dashboard.
The Vultr firewall still drops all inbound traffic.

After an approved apply records the output, an authorised operator can read it on `prod-forge-gateway`:

```bash
sudo platform-tofu tofu tofu/wazuh-host <reviewed-40-character-commit> output -raw main_ip
```

Do not use a workstation or copy the state to obtain this output.
An output addition does not require a new cloud-init build.
Any apply needs review of the whole plan, including the pending replacement.

## Stale Tailscale device: manual gate

The join credential has `auth_keys` scope for `tag:wazuh`.
It does not grant device deletion.
This stack does not automate deletion or add credentials.

The task handover says Samuel removed the old `wazuh-1` device.
Before the approved rebuild, confirm that no device still owns that name.
If a stale device exists, record its identifier and tag in arcforgelabs/platform#399.
Get Samuel's go for that named deletion.
Use the existing approved access path to remove it before replacement.
Do not delete a device by hostname alone.

After replacement, confirm one device named `wazuh-1` with `tag:wazuh`.
If the name is `wazuh-1-1`, stop and review the device records.
Follow the [Wazuh manager procedure](../../ansible/roles/wazuh-manager/README.md)
for first boot checks, password sealing, and configuration.

Future automation needs an approved device deletion capability, exact device selection,
and tests for missing, duplicate, and incorrectly tagged devices.
Keep that work separate from the pending rebuild.
