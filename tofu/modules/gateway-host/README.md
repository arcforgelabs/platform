# Gateway host bootstrap

This module owns the Linode host, inbound firewall, the optional one-use tailnet key and first-boot template.
Customer and maintenance stacks use this owner. Runtime setup belongs to Ansible.

The caller supplies its host name, Linode tags, infrastructure deploy public key, and either an authorized tailnet tag (internal hosts) or a tunnel token (customer Gateways, platform#986: no Tailscale; cloudflared starts at first boot with the token, root only). With no tag and no token the plan stops: the host would have no way in.
The module enables Linode Backups and drops all public inbound traffic before first boot.
The infrastructure account alone holds the bootstrap key.
The OpenClaw service account must not receive it.

The customer module contains moved blocks for all three existing resources.
Do not remove those blocks or migrate addresses by hand.
Review the authenticated customer plan before applying this refactor.
It must show no customer replacement or change, apart from address moves.

The maintenance host does not receive a customer identity or customer Access policy.
This module does not grant repair access or install a running Gateway.

## Offline proof

Run OpenTofu 1.13.1 with the committed lockfile:

- tofu init -backend=false -input=false -lockfile=readonly
- tofu validate
- tofu test

The mock-provider tests prove resource settings and rendered bootstrap configuration.
They do not prove a real Linode boot, tailnet enrollment or recovery.
