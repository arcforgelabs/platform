# Maintenance gateway bootstrap

Related: platform#848. This stack owns only prod-arc-maint-01.
It does not import, resize, delete or otherwise change Haven.

The shared gateway-host module creates a 4 GB Linode, its inbound firewall and a one-use join key.
The base price is US$24 per month. Enabled Linode Backups add US$5 per month.
Samuel approved this Linode spend at 19:58 Adelaide on 6 November 2026.
The host runs Aegis. Install the latest beta and keep the beta update channel.

## State and credentials

State and plans use enforced encryption in a separate R2 bucket.
No provider key belongs on this host.
Only prod-forge-gateway may run provider writes through the reviewed platform route.
Never run a local apply or supply real credentials to these tests.

This source slice does not register a bucket, state passphrase, provider keys or automatic apply.
The stack cannot deploy through the installed runner yet.
Before activation, complete these prerequisites:

1. Add the stack to the bootstrap state owner and gateway runner through reviewed code.
2. Create its scoped keys through the existing approved mint route.
3. Define tag:maint-gateway and only its required grants in the tailnet policy.
4. Install the internal-host profile, edge access and bounded command adapter.
5. Enroll its separate machine identity and short-lived certificate principal.
6. Prove rejection of wrong targets, commands, source revisions and expired certificates.
7. Create a Deploy record under the existing Linode spend approval.

Bootstrap must use the existing authorized operator. The new host cannot bootstrap its own access.
Samuel manages Daybreak. It must not block ordinary approved model access or capacity.

## Offline proof

Run OpenTofu 1.13.1:

- tofu init -backend=false -input=false -lockfile=readonly
- tofu validate
- tofu test

These tests use fake providers. They create no paid resource.
Production acceptance remains open on #848 and #846.

## Runtime source

The internal entry point is ansible/playbooks/maintenance-gateway.yml.
The host settings are hosts/prod-arc-maint-01/gateway.yml.
The profile creates Aegis rather than a customer identity.
It records the beta release and configures the supported beta channel.
Resolve the latest published beta before activation and update the recorded version if it differs.
An existing incompatible release makes the role stop; it does not silently upgrade a running service.

The controller must supply reviewed edge hostnames, the staff allowlist and the secrets file.
Missing inputs fail before host mutation.
This source does not grant Aegis host execution or repair privileges.
The bounded adapter, certificate identity and real acceptance remain separate prerequisites.


## Required memory setup

The internal golden setup selects Lossless for context and Knowledge for memory.
The role installs the reviewed Lossless package through OpenClaw before the golden write.
Knowledge ships with the pinned OpenClaw release.
The template enables both plugins and grants the Lossless conversation hook.
It disables memory-core for these internal hosts.
Customer defaults do not change in this slice.

Acceptance needs more than a package inventory.
Verify active plugin registrations, the two slots and the Lossless recall hook.
Use a synthetic conversation to test Lossless recall.
Save and retrieve a synthetic Knowledge claim through the deployed agent.
Back up the Lossless database and the complete Knowledge store with consistent state.
Restore both to an isolated target before acceptance.
Do not copy Haven history, credentials or private vaults into the fresh hosts.
Model sign-in and these live checks remain open until deployment.
