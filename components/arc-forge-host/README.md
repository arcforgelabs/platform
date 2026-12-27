# Arc Forge Host for Windows

This is a driver and a Console integration under development. There is no signed consumer installer or live Host binding. Keep existing Gateways on their current provider.

## Create an agent

An owner signs in and selects Local in Create an agent. Cloud and Host share the name card, starting point and progress indicator. The approved computer list comes from a private service. For an enrolled machine the owner picks a size and reviews the price and the effect on their computer. No pairing command is needed for a second Gateway. An unavailable computer must never cause a Cloud purchase.

The first build supports the default OpenClaw agent in a new Hyper-V generation 2 Linux VM. Docker workloads belong inside a guest. A container on the Windows host is not an isolation option. Template imports and shared desktops are separate features.

| Size | vCPUs | Fixed RAM | System | Work disk |
| --- | ---: | ---: | ---: | ---: |
| Team | 2 | 8 GiB | 120 GB | 40 GB |
| Team Plus | 4 | 16 GiB | 240 GB | 40 GB |
| Team Max | 4 | 32 GiB | 240 GB | 40 GB |

Minimum available resources per guest are in the table. Allow additional space for Windows, the image, VM files, updates and backups. For two Team guests we recommend at least 32 GiB installed RAM, 8 logical processors and 400 GB free before setup. Check actual capacity at order and allocation time. Hyper-V schedules vCPUs on shared cores. Stopped auto-start guests count against available memory.

## Source and packaging

Run `Test-Contract.ps1` with PowerShell 7.4 or later to compare [sizes](../../ui/gateway-plans.json) against the Vultr catalogue. Run `tofu test` in [the module](../../tofu/modules/arc-forge-host) using the full repository. The module renders the Team cloud-init template and a typed machine record. It creates no cloud resources. Keep state and seed media private.

The internal packaging step `Install-HostDriver.ps1` copies the module and size file once per content version under Program Files. Use an isolated staging destination for package tests. It changes no Windows features, services, firewall rules or guests. File comparison detects copy errors. Release signing and publisher verification still belong to the installer. A trusted service must select a verified version by full path. Retain the previous version for rollback.

## Release requirements

1. Ship a signed installer with an outbound device client. Explain Hyper-V, any reboot, disk location, startup, permissions and uninstall before making changes. Enroll once via Console. Bind the computer, owner, account and enrollment generation. Revocation must stop new work and revoke access independently for each Gateway.
2. Provide the private HostOrders binding with a durable serializable store, scoped directory, entitlement checks and verified Billing. The [adapter](../../ui/worker/gateways/host-orders.ts) and provisioning jobs currently run against test services. Reconcile pending acceptance by order ID. Reserve a fresh box ID per job. Supply hostBuildOrder as the module order. Run approved operations only on their enrolled device.
3. The service must protect the fixed local root, enrollment, image, per-operation approval and seed from other users and guests. Provision a unique internal switch per VM with enforced outbound routing and blocked access to Windows, private networks, metadata and peers. A switch alone does not enforce this. Verify policy before approving and through boot. Only the trusted service can issue or withdraw approval. Never expose the driver as a command endpoint.
4. The driver checks the image, seed, order and capacity, claims a receipt, creates fixed disks, checks the allocation and boots. A receipt or partial VM requires inspection by operation and VM identity. Never retry by deleting disks. Remove seed media securely after verified first boot. Configure the blank work disk using the existing Gateway role. Publish to Agents only after SSO, management, storage and chat pass.
5. Before release, prove two live VMs cannot reach each other or host files. Check offline, reconnect, revoked access, power cycle and independent updates. Back up each guest to separate protected storage and restore to an isolated replacement before retiring the source. Check rollback of the driver and guest separately.

Arc/Haven b2ka0z has an existing identity and a larger work disk. This new-machine path must never be used to recreate it. Keep Vultr and its rollback route until migration is separately approved and verified.
