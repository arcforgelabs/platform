# Box exceptions

Every server in code is built safe, or it is an exception in the table below.
`scripts/policy/box-policy.py` reads the OpenTofu code on
every pull request (the `checks-box-policy` lane in `.github/workflows/ci.yml`)
and fails when a server:

- has no cloud firewall from its own stack, or a firewall that lets inbound
  traffic in (`BOX-FW-1` to `BOX-FW-5`),
- is not on the latest Ubuntu LTS, 26.04 (`BOX-OS-1`),
- has a first-boot template that leaves SSH passwords on or lets root in with
  a password (`BOX-SSH-1`),
- has a first-boot host firewall that does not drop by default, or accepts a
  TCP port from outside the tailnet (`BOX-SSH-2`),
- is of a type the gate has no rules for (`BOX-NEW-1`), or
- when a file under `secrets/` is not SOPS-encrypted, or an age private key is
  in the repo (`BOX-SEC-1`).

Tailscale SSH and the one-tag rule stay in `tofu/tailscale/test-policy.py`
(`docs/ssh-exceptions.md`, `docs/tag-exceptions.md`).

[Vultr requires a rule to start filtering](https://docs.vultr.com/products/network/firewall-groups/provisioning).
For Reef and the #2755 first host, BOX-FW-5 checks each complete activation rule. It opens
no port and allows only ICMP from a single TEST-NET-1 documentation address.
Any other rule still fails. Remove this match with the temporary build group.

An exception needs a rule, a stack, a reason, a fix, an end date and a record.
A row whose end date has passed fails the gate, and so does a row that no
problem needs any more. Remove the row in the pull request that ends it.

## Completed retirement review — 2 December 2026

[The completed state check](https://github.com/arcforgelabs/platform/issues/199#issuecomment-7328059888)
returned no entries in the three inspected Linode families at state serial 22.
The five deleted-server targets and their three exceptions are removed from source.
Worker retirement code and former B2 protections remain unchanged.
This cleanup changes no credential, saved state or live infrastructure.

## Exceptions

| Rule | Where | Why it is an exception | Fix | Ends | Record |
|---|---|---|---|---|---|
| `BOX-OS-1` | `tofu/ci-runner` | Sysbox 0.7.1, the runtime that gives each CI job its own root container, supports Ubuntu up to 24.04 (its distro list, read 15 Nov 2026). | Move ci-runner-1 to 26.04 when Sysbox lists it: change `os_id` and `local.build`, then rebuild. | 2027-05-15 | #1316 |
| `BOX-OS-1` | `tofu/modules/team-server` | Vultr refuses Ubuntu 26.04 (id 2760) on the team server plan `vbm-6c-32gb-amd`: "This OS currently cannot be used with the selected plan" (order 2a294471, 17 Nov 2026). The box runs 24.04; the role accepts 24.04 for `build: team-server` only. | When Vultr offers 26.04 on the plan: `os_id` back to 2760 for new boxes, and a reviewed release upgrade for built ones. | 2027-05-17 | #1459 |
| `BOX-OS-1` | `tofu/wazuh-host` | Wazuh 4.14 supports Ubuntu up to 24.04 (vendor need, Samuel's Ubuntu rule). | Move wazuh-1 to 26.04 when Wazuh supports it. | 2027-04-30 | #185 |
| `BOX-OS-1` | `tofu/box-images` | The probe starts from this stack's own snapshot of the builder, which is Ubuntu 26.04 (`os_id` 2760), so the probe has `snapshot_id`, not `os_id`. | Teach `box-policy.py` to follow a Vultr snapshot made in the same stack from a 26.04 instance. | 2027-05-24 | #1776 |
| `BOX-OS-1` | `tofu/staff-keycloak-host` | The restore drill machine boots a disk made from a snapshot of the live 26.04 host, so its image is not in code. | Teach `box-policy.py` to follow a disk made from this stack's own instance snapshot. | 2027-05-01 | #599 |
