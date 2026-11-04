# work-gateway

Code for Haven's successor, `prod-arc-haven-02`: Arc Forge's own OpenClaw
Gateway (Arc, Cato and the RoboForge lanes) on one Vultr bare metal server in
Sydney (platform#792). Samuel chose the plan on 4 November 2026, after Haven's
4 shared vCPUs and 8 GB could not carry Cato's load (#791).

| Field | Value (Vultr public API, 4 November 2026) |
|---|---|
| Plan | `vbm-6c-32gb-amd`: AMD EPYC 4245P, 6 cores, 12 threads, 32 GB, 2 x 960 GB NVMe, 10 TB traffic |
| Price | US$295 a month, billed monthly (`invoice_type: monthly`) |
| Region, OS | `syd`, Ubuntu 26.04 LTS (`os_id` 2760) |
| Tailnet | `prod-arc-haven-02`, `tag:openclaw-gateway` (Haven's tag and grants) |

The old Linode Haven (`prod-arc-haven`, hand build) is not imported or changed.
It runs until the new server is proved, then it is deleted with its own named go.
The stack keeps its old name, because its state bucket
(`arcforge-platform-tfstate-work-gateway`, tofu/bootstrap) and its Vultr
service user (`svc-work-gateway`, tofu/vultr-identities) already exist.

## Owners

| Owner | Responsibility |
|---|---|
| This stack | Vultr bare metal server, one-time Tailscale join key, first boot |
| [openclaw-gateway role](../../ansible/roles/openclaw-gateway/README.md) | Stock OpenClaw, service user, Docker, Node, settings, tunnel service, backups, checks after first boot |
| [Host record](https://github.com/arcforgelabs/infrastructure/pull/439) | Current host facts, access, services, recovery |
| [vultr-identities](../vultr-identities/README.md) | Existing `svc-work-gateway` identity and `apply/work-gateway.env` placement |

First boot makes `arcforge` with the gateway's public deploy key.
It disables root and password login.
OpenSSH listens on port 2222. The host firewall accepts it only on `tailscale0`.
Vultr firewall groups do not attach to bare metal, so the host firewall
(nftables, policy drop) is the only inbound guard. It loads in first boot.
Tailscale and cloudflared connect out. Tailscale SSH stays off.
Cloudflared is installed but does not start with a tunnel token.
No runtime secret or OpenClaw installation is in this template.
Provider disk backups stay off. The role owns encrypted OpenClaw backups.

The server joins with `tag:openclaw-gateway`, so Haven's grants (OpenBao
tcp:8200, Crabbox lease SSH, the gateway's OpenSSH tcp:2222) cover it with
no tailnet policy change. The join client needs scope `auth_keys` with that tag.

## Gates before a build

Every live step needs Samuel's typed go and a Deploy record.
Run privileged writes only from `prod-forge-gateway`.
Merge is the deploy. This scaffold does not enter the automatic apply list.
Do not import, resize, rebuild, or delete the live host from this branch.

1. Review the plan and the live host record with Samuel.
2. Apply the bootstrap bucket change from the gateway after approval.
   The bucket is `arcforge-platform-tfstate-work-gateway`.
3. Make the stack passphrase once on the gateway with
   `platform-tofu new-state-key tofu/work-gateway`.
   Merge the encrypted `secrets/tofu-state/work-gateway.sops.yaml` file.
   Set its dates in the [secret register](../../docs/secrets/register.toml).
   Sibling stacks hold real encrypted files, so this scaffold has no fake SOPS file.
4. Place bucket-only R2 credentials in the gateway's stack environment file.
   Use the existing `svc-work-gateway` Vultr key as `VULTR_API_KEY`.
   Use a Tailscale join client with scope `auth_keys` and tag `tag:openclaw-gateway`.
   Set `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`, and
   `TF_VAR_gateway_ssh_public_key` there. Never print their values.
   Any new long-lived client needs its own secret register row before use.
5. Add an internal-host entry point for the existing configuration role.
   Its current customer playbook accepts customer names and does not accept this host.
   Keep the role as the configuration owner. Do not put an internal host in `customers/`.
   Configure runtime secrets through OpenBao. Do not copy the hand build's secrets.
6. Prove the approved plan on the gateway before a rebuild.
   Class this stack as `main`: its encrypted state holds the join key.
   Never give its state or write keys to pull request code.
7. The name `prod-arc-haven-02` is new, so it does not clash with Haven.
   First boot stops if Tailscale gives it a different name.
8. Build from this stack with `svc-work-gateway`, then configure through the role.
   Prove sign-in, backups, and a restore before the cutover.
9. Move Arc's state (sessions, memory, workspace, Cato) from Haven, then move
   the Cloudflare tunnel and the Access door. Delete the old Linode Haven only
   with Samuel's separate go for that named host.

`prevent_destroy` blocks replacement and deletion of a managed instance.
A future approved rebuild needs a reviewed change to that guard.
`ignore_changes` keeps a spent join key or a template edit from changing user data.
The join key is single-use, pre-approved, and valid for four hours.
The template removes its temporary key file on success or failure.

## Run and maintain the server

Facts from the Vultr docs, read 4 November 2026. Bare metal is a whole
physical server, so some VPS habits do not apply.

| Topic | What to do |
|---|---|
| Disks | `mdisk_mode = "raid1"` mirrors the two 960 GB NVMe disks. The OS is on the mirror; check with `lsblk` at first boot (Linux software RAID). The provider default is `none`, and the field forces a new server, so it must be right at the first build. Check the mirror with `cat /proc/mdstat` and `mdadm --detail /dev/md*`; a degraded array goes to Vultr support for a disk swap. **Gap:** Vultr monitoring is [usage graphs and bandwidth only](https://docs.vultr.com/products/compute/instances/bare-metal/management/monitor-instance), so nothing alerts on a failed disk yet. An alert on a degraded md array (Alloy or Wazuh) is follow-up work on #792. |
| Backups | Vultr has [no snapshots or provider backups for bare metal](https://docs.vultr.com/support/products/orchestration/does-vultr-support-snapshots-for-bare-metal-instances). The only copy off the server is the OpenClaw backup to R2 that the role sets up. Prove a restore before the cut-over. |
| Firewall | The Vultr console [can attach a firewall group](https://docs.vultr.com/products/compute/instances/bare-metal/provisioning), but the Terraform resource has no `firewall_group_id` (2.33.2 and master). The first-boot nftables policy (drop) is the guard. Do not attach a group by hand. |
| OS change | An `os_id` change is an in-place update that [wipes the disks](https://docs.vultr.com/products/compute/instances/bare-metal/management/change-os); `prevent_destroy` does not stop it. `ignore_changes` holds `os_id`, so a new Ubuntu LTS is a new server and a state move. The console's **Server Reinstall** and **Change OS** buttons [also wipe the disks](https://docs.vultr.com/products/compute/instances/bare-metal/management/reinstall-instance); only the owner sign-in (YubiKey) guards them. |
| First boot | [Cloud-init user data](https://docs.vultr.com/products/compute/instances/bare-metal/features/cloud-init) is set only at create time in Terraform, so a first-boot change needs a rebuild. `ignore_changes` keeps a template edit from replacing the server. |
| Root password | The resource exports `default_password`. It stays in the encrypted state only; first boot locks root. |
| Updates | Ubuntu security updates come from unattended upgrades (the role). A new kernel needs a reboot: plan it, because Arc and Cato stop while the server restarts (slower than a VPS, it runs the hardware checks). |
| Plan and size | Vultr cannot change a bare metal plan in place. A new size is a new server and a state move. |
| Billing | Vultr [bills every server hourly, with bare metal capped at 672 hours a month](https://docs.vultr.com/support/platform/billing/how-am-i-billed-for-my-servers): US$0.41 an hour in the plan list, and US$295 a month (672 hours at US$0.41 is only US$275.52, so the two prices do not agree: ask Vultr support which one the invoice uses). The plan list also says `invoice_type: monthly`; whether a delete inside the month costs the whole month is **not confirmed** (ask Vultr support before timing a rebuild). |
| Break glass | Vultr documents only the noVNC [web console](https://docs.vultr.com/products/compute/instances/bare-metal/connection/vultr-console) for bare metal. Customer IPMI, BIOS and firmware updates are **not documented by Vultr**: firmware is Vultr's job, and we cannot see or schedule it. Root and `arcforge` have no password, so the web console cannot sign in. If the tailnet path is lost, rebuild from this stack and restore from R2. |
| Join key | The key lasts 4 hours, because a bare metal build is slow. If first boot still misses it, the server stays off the tailnet: delete the spent key from state with a reviewed change and rebuild. |

## Offline proof

```bash
tofu -chdir=tofu/work-gateway init -backend=false -input=false
tofu -chdir=tofu/work-gateway validate
tofu -chdir=tofu/work-gateway test
tofu fmt -check -recursive tofu/work-gateway
```

Tests use fake providers and synthetic values. They do not need credentials.
Initialization downloads the pinned providers. Tests make no provider calls.
They prove the requested plan and rendered first boot, not a live build.
A live gateway plan, cloud-init boot, role run, and restore remain unproved.

Related: [arcforgelabs/platform#176](https://github.com/arcforgelabs/platform/issues/176),
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215),
[arcforgelabs/infrastructure#435](https://github.com/arcforgelabs/infrastructure/pull/435).
