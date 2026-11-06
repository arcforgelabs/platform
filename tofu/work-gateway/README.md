# work-gateway

Single bare-metal owner for `prod-arc-haven-02` (#846). **Initial placement is
RoboForge alone**, deployed by Aegis on its separate small Linode through
prod-forge-gateway. Haven, Arc and Cato stay in place. No Haven state copy,
ingress cutover or deletion belongs to this stage. The current scope/gate owner
is [team-gateway](../../docs/plans/team-gateway.md).

## Approved plan and billing

Samuel's [AMD choice and bounded G1 approval](https://github.com/arcforgelabs/platform/issues/846#issuecomment-6677052219)
replace the old Intel choice. Public API recheck, 6 November 2026 at 15:04 UTC:

- [plans-metal](https://api.vultr.com/v2/plans-metal): `vbm-6c-32gb-amd`,
  AMD EPYC 4245P, 6 cores / 12 threads, 32 GB, 2 x 960 GB NVMe, 10 TB traffic.
  `syd` is listed; this is catalogue availability, not reserved/account capacity.
- [OS catalogue](https://api.vultr.com/v2/os): Ubuntu 26.04 LTS x64, `os_id` 2760.
  Successful installation on this hardware remains a live gate.
- API fields: `monthly_cost: 295`, `hourly_cost: 0.41`, `invoice_type: monthly`.
  Approved ceiling remains **US$295/month**; do not substitute or enlarge it.
- Tailnet: `prod-arc-haven-02`, `tag:openclaw-gateway` (existing grants).

The [current plan](../../docs/plans/team-gateway.md) records support ticket
RGW-56LJV confirming hourly billing. The [billing documentation](https://docs.vultr.com/support/platform/billing/how-am-i-billed-for-my-servers),
rechecked in the full HTML article, independently states hourly billing, a
one-hour minimum and a 672-hour monthly cap for bare metal. Stopped servers
continue billing until destroyed. Thus `invoice_type: monthly` does not prove
whole-month forfeiture. However, 672 × US$0.41 = US$275.52, not the API’s US$295
monthly field: do not assert a precise probe charge from those fields alone.
Attach applicable support terms and maximum paid exposure to the reviewed
Deploy record before spend. Ambiguity is a gate, not authority to raise the
approved budget.

[Deploy #794](https://github.com/arcforgelabs/platform/issues/794) still names
Intel `vbm-6c-32gb`, US$185/month and monthly forfeiture. It is **stale, not an
AMD build instruction**; the parent deployment owner must reconcile target,
source, exposure and named-delete authority before using it or its replacement.
This PR performs no provider operation.

## Owners and first boot

- This stack: Vultr server, single-use Tailscale join key, first boot.
- `ansible/roles/openclaw-gateway`: stock runtime, service user, Docker, Node,
  settings, tunnel, backups and post-boot checks; no replacement stack.
- `tofu/vultr-identities`: existing `svc-work-gateway` and environment placement.
- `tofu/modules/gateway-edge`: shared internal/customer edge, not a copied stack.

Historical stack/state names stay: `arcforge-platform-tfstate-work-gateway`.
Haven is not imported or changed. First boot makes `arcforge` with the gateway
public deploy key, disables root/password login, and permits OpenSSH tcp:2222
only on `tailscale0` via nftables policy drop. Tailscale SSH stays off.
Cloudflared is installed but no runtime secret or OpenClaw is in cloud-init.
The Vultr Terraform resource has no firewall-group attachment; first-boot host
firewall is the inbound guard. The stock pre-cloud-init SSH window remains an
accepted existing risk; no claim of a provider firewall is made.

`mdisk_mode = "raid1"` requests a mirror; it does not establish the delivered
partition layout or power-loss protection. `prevent_destroy` blocks replacement
and deletion. Bare-metal OS changes can wipe disks by an in-place update, so
`ignore_changes = [user_data, os_id]` also holds the OS and spent first-boot key.
New OS/rebuild needs reviewed source and authority, not a console reinstall.
The join key is single-use, preauthorized, four-hour, and removed at first boot.

Vultr bare metal has no provider snapshots/backups. The runtime role owns
encrypted offsite backups; restore remains a live gate. Plan/size changes need
a new server. Hardware/firmware/disk replacement belongs to Vultr support;
no customer IPMI is assumed. Disk health alerts remain required off the box.
Root and arcforge have no password, so noVNC is not a password recovery path.
Lost tailnet access requires the reviewed rebuild/restore route, not an ad hoc
root shell. No delete, rebuild or state manipulation is authorized by this doc.

## Gates before a build

Use existing approved scope, independent source review, protected merge and a
Deploy record for every live step. Ask only for missing authority. Privileged
provider writes run only through fixed operations on `prod-forge-gateway`.
This stack is not in automatic apply; merge does not itself build the server.

1. Preserve maintenance-first order. Aegis must invoke bounded team operations
   through prod-forge-gateway before G1–G5; it holds no provider credential.
2. Verify bucket, encrypted state key, scoped R2/Vultr/Tailscale credentials and
   deploy key through existing owners. Encrypted state-key source already exists
   at `secrets/tofu-state/work-gateway.sops.yaml`; presence does not prove live
   installation or recoverability. New long-lived credentials need
   `docs/secrets/register.toml` rows. Never print values or copy Haven secrets.
3. Register `work-gateway: main` in the runner: state holds the join key.
   Never hand state or provider write keys to PR code. Prove a real main plan.
4. Reconcile AMD target and bounded G1 exposure in the Deploy record. Collect
   actual device layout below before selecting a storage route.
5. Implement the selected separate mirrored worktree volume in this owner.
   Cloud-init **does not yet create it**. Never partition a whole-device md
   member. Filesystem free space is not partition-table free space.
6. Parent adds the fixed RoboForge runtime entry point below; no fake customer.
7. Aegis runs G2–G5 on merged source: serving beta, staff sign-in, ext4 state,
   separate mirrored Btrfs worktrees, missing-mount refusal, reboot persistence,
   offsite restore, stopped-Gateway recovery and authorized rebuild drill.

Later Haven migration and retirement stay separate; neither occurs here.

## G1 read-only layout evidence

`collect-layout.py` uses maintained system util-linux (`lsblk`, `findmnt`), GNU
Parted and mdadm; Python 3 is the only language dependency. It accepts **no
arguments**. It invokes only block/mount listings, `parted ... unit B print free`,
`mdadm --detail --export`, reads `/proc/mdstat`, firmware presence and by-id links.
No partition/format/mount, md assembly, sudo, SSH or provider operation is in it.
It does not install tools, choose a route, or turn evidence into a disk recipe.

Output retains WWN/serial, partition/filesystem UUIDs, logical/physical sector
sizes, partition boundaries and free extents (Parted byte units), md members,
boot mount/partition flags and filesystem sizes. `lsblk START` is a sector
number, **not bytes**. `FSAVAIL`/findmnt availability is filesystem free space
only. Firmware `bios_or_unavailable` is deliberately not proof of BIOS.
Keep raw serial/by-id/mount evidence in private Deploy artifacts; publish only
synthetic fixtures or a redacted gate summary, never customer data.

Exit 0 / `collection_complete: true` means requested commands succeeded,
**not that a layout is valid or G1 passed**. Exit 2 retains partial evidence,
labelling missing tools `unavailable`, command failures `failed`, timeouts and
malformed block JSON separately. Unpartitioned arrays or unsupported columns
can produce partial evidence; resolve the gap instead of inventing extents.

Execution is **not yet admitted by the installed operator route**. Parent must
add one fixed team layout operation in the existing gateway-runner owner: pin
host/source, root-owned reviewed collector, trusted system PATH, private output.
Test rejection of caller host/path/shell arguments. Do not run a checkout script
through arbitrary sudo or widen the dispatcher to a shell. No live run claimed.

## Next runtime slice — parent owner, not implemented here

Current main has Aegis's internal profile/entry point, not a RoboForge target.
The smallest next source slice is:

- Add `hosts/prod-arc-haven-02/gateway.yml` and a fixed playbook alongside
  `ansible/playbooks/maintenance-gateway.yml`. The existing
  `ansible/roles/openclaw-gateway` must admit RoboForge's internal profile;
  `openclaw-gateway.yml` remains the customer entry point.
- In `ansible/roles/gateway-runner/defaults/main.yml`, register main-only stack
  and separate team deploy key. Extend the existing
  `files/platform-maintenance-gateway` pattern/dispatcher with fixed team
  check/apply/layout operations, not caller-supplied Ansible or SSH.
- After G1, this stack owns selected layout and consumes the shared
  `tofu/modules/gateway-edge`. Runtime consumes its exact hostnames/staff
  grants and OpenBao secret handoff; identity remains the parent's PR #856.
- Resolve latest published beta at deployment, record serving version and keep
  beta updates. Preserve Knowledge + Lossless, networkless sandboxes, service
  TMPDIR/memory/restore budgets and fail-closed worktree mount checks.

These role/runner/identity owners are intentionally not edited by #797.
The approved plan remains the gate owner; no second deployment lane is created.

## Offline proof

```bash
tofu -chdir=tofu/work-gateway init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/work-gateway validate
tofu -chdir=tofu/work-gateway test
tofu fmt -check -recursive tofu/work-gateway
python3 -I tofu/work-gateway/tests/test-collect-layout.py
```

Command responses use synthetic fixtures/mock providers and no credentials.
The collector test still observes the Linux runner’s firmware, mdstat and by-id
links (no disk opens); it is not a hermetic filesystem test. Initialization
downloads pinned providers. G0 proves source, not a paid build, cloud-init boot,
real operator plan, runtime deployment or restore.
