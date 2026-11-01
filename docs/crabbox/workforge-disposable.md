# Disposable machines on Workforge

Issue: [platform#504](https://github.com/arcforgelabs/platform/issues/504).

Samuel approved disposable local machines on 1 November 2026.
This change owns only the local stock Incus setup.
The stock Incus provider is direct-only and needs no coordinator.
It serves callers on Workforge only (local socket).

Remote gateways use the stock coordinator instead (Samuel, 1 November 2026):
`tofu/crabbox-coordinator` runs it on Cloudflare, and Workforge offers capacity with `crabbox serve`.
The coordination layer never runs on Workforge.
Whether this Incus lane stays, for jobs that need a full VM, is a separate decision.

## Scope

```text
Workforge: Ubuntu 24.04
├─ Existing libvirt machines: unchanged
└─ Incus project: arcforge-crabbox
   └─ One disposable Linux VM
      ├─ 2 virtual CPUs
      ├─ 2 GiB memory
      └─ 24 GiB writable root disk
```

The directory pool shares free host space.
The base image cache remains after a guest is deleted.
The writable guest disk does not remain.
Incus API access stays on its Unix socket.
The dedicated NAT bridge uses 10.178.80.1/24.
Check route overlap before application.

The operator receives `incus-admin` membership.
This grants root-equivalent local virtualization control.
Do not give this group to a guest account.

## Apply

Use the existing Platform deployment account from prod-forge-gateway.
Create a Deploy record before a live change.
A manual application also needs a break-glass record.
Use the explicit crabbox job through platform-workstation after its commit reaches main.
Do not omit the job argument.
The wrapper rejects unmerged code and undeclared jobs.
Check mode reports package changes but skips Incus configuration.

The playbook creates a dedicated project, pool and bridge.
It does not replace existing host files, libvirt networks or guest definitions.
It refuses a pre-existing network listener for the Incus API.
The job refuses an existing pool, bridge, project or profile with different settings.
The project sets `restricted.virtual-machines.lowlevel=allow` and must stay unrestricted.
Incus 6.0.0 checks a misspelt `restrict` key and otherwise refuses the `volatile.uuid` that stock Crabbox sets on create (Deploy #509).
Inspect existing resources before a later change.

## Crabbox

Use a verified stock Crabbox release in a separate version directory.
Keep the existing operator binary and default configuration unchanged during proof.
Use an explicit task configuration for the `incus` provider.
Set `instanceType: vm`, `project: arcforge-crabbox`, and `deleteOnRelease: true`.
Do not use a container as proof of a disposable virtual machine.

The stock Incus provider is direct-only.
A coordinator does not broker Incus machine requests.
The stock lifecycle adapter can offer a separate authenticated control route.
The OpenClaw worker and desktop routes need their own complete flow checks.
Neither route is proven by package installation.

## Proof

1. Record the four existing running libvirt guests.
2. Create a new lease from the Ubuntu cloud image.
3. Record the guest identity and a test marker.
4. Release the lease.
5. Verify that its guest and writable disk are absent.
6. Create a second lease with a different identifier.
7. Verify that the marker is absent and the guest identity is different.
8. Release the second lease.
9. Verify cleanup and the existing libvirt guests.

Record creation times, command exit codes, identities and cleanup results.
A cached base image does not contain the previous guest's writable disk.
Do not claim a fresh package download when a cached image is used.

## Status

Prepared configuration only.
No Incus package, project, network or test guest exists from this change yet.
The Platform deployment account exists and its check reached Workforge.
The approved wrapper accepts only code on main.
This change must reach main before it can install Incus.
Use only trusted test code in the initial configuration.
Isolation from private networks is not yet proven.

## Prepared release

The stock release is in a separate directory on Workforge:

    ~/.local/share/arcforge/crabbox/0.80.0/crabbox

The official release archive passed its published SHA-256 checksum.
The binary SHA-256 is:

    31f0daddcf01edea7c0a2fae09e678c4f3df991ebbc9b1652a386f56dc3c3063

The existing default Crabbox 0.69.0 binary remains unchanged.
The stock 0.80.0 provider catalog reports Incus as direct-only, with fixed lease identifiers and cleanup.
It does not advertise desktop support.
The source configuration is workforge-direct.yaml in this directory.
The local image cache can reduce later creation time.
A writable guest disk must never become the base for a later proof lease.
