# work-gateway

Single bare-metal owner for `prod-arc-haven-02` (#846). **Initial placement is
RoboForge alone**, deployed by Haven through prod-forge-gateway. The separate
Aegis host stays off. Haven, Arc and Cato stay in place. No Haven state copy,
ingress cutover or deletion belongs to this stage. The new RoboForge UI target is
**team.arcforge.space**, approved by Samuel on 8 November 2026. The existing
team.arcforge.au Gateway stays operational while the new server is built and
accepted. Only after the new service works will remaining old-Gateway functions
be distributed across other gateways; this is not a one-to-one migration.
The current scope/gate owner is [team-gateway](../../docs/plans/team-gateway.md).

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

1. Haven invokes bounded team operations through its own arc-operator identity
   on prod-forge-gateway before G1–G5. Keep the separate Aegis host off; no
   Aegis enrollment or new maintenance Linode is a prerequisite. Provider
   provisioning remains with the existing authorized gateway operator.
2. Verify bucket, encrypted state key, scoped R2/Vultr/Tailscale credentials and
   deploy key through existing owners. Encrypted state-key source already exists
   at `secrets/tofu-state/work-gateway.sops.yaml`; presence does not prove live
   installation or recoverability. New long-lived credentials need
   `docs/secrets/register.toml` rows. Never print values or copy Haven secrets.
3. State holds the join key: never hand state or provider write keys to PR
   code. Prove a real operator plan of reviewed main.
4. Reconcile AMD target and bounded G1 exposure in the Deploy record. Collect
   actual device layout below before selecting a storage route.
5. Implement the selected separate mirrored worktree volume in this owner.
   Cloud-init **does not yet create it**. Never partition a whole-device md
   member. Filesystem free space is not partition-table free space.
6. Parent adds the fixed RoboForge runtime entry point below; no fake customer.
7. Haven runs G2–G5 on merged source: serving official main commit, staff sign-in, ext4 state,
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

The next runtime slice now has source in the existing owners: fixed
team host/playbook, shared role admission and notes-only Knowledge/Lossless
policy, top-level stock worktreeRoot, a pre-mutation storage gate and a
root-owned user-service startup guard. The gate requires ext4 root and a
separate noatime Btrfs mount at /srv/openclaw-worktrees with at least 4 GiB free.
It does not create, mount or select a volume. G1 still must prove the selected
mirror layout and persistence. The service never substitutes a home directory.

First boot installs the exact collector bytes and digest root-only, plus the
maintained Parted/mdadm packages. The existing merged-source controller's fixed
team layout mode checks the remote bytes against the selected main revision,
uses strict pretrusted SSH host keys, executes only the root-owned fixed path,
and retains each stdout observation in a unique mode-0600 file under its root-private
target evidence/SHA directory, outside disposable source checkouts.
It sends no Python, host, path or shell fragment from the caller. Collector
changes do not bypass ignore_changes: an existing host with another digest is
refused until a separately reviewed bootstrap reconciliation or rebuild.

## Activation remains parent-owned

- The existing platform-team-gateway wrapper is registered for root-owned
  installation and ordinary operator sudo. The certificate route admits only
  check/layout/apply/sandbox-test/restore-test with a full main SHA for Haven's
  arc-operator and Aegis's distinct aegis-operator. Keys/model-login and
  provider/mint privileges are not added. Independent exact-head review, CI,
  protected merge, installed main, live certificate acceptance and coordinator
  queue/job/Deploy/slot admission precede use. Public identity is not private
  infrastructure authority. Aegis remains off under the revised placement.
- work-gateway is planned and applied by hand by an operator, never
  automatically. PR code gets no state or plan keys.
- The existing shared gateway-edge module is now assembled in this stack, with
  the maintenance owner's exact public application-issuer guard and individual
  staff-only admission. It supplies sensitive host_secrets.tunnel_token and exact
  gateway_config {hostname, widget_hostname, staff: {emails}, support_email}.
  No new bare-metal owner, resource address change or customer move is added.
  Existing deployments without those outputs still refuse before Ansible.
- Approved deployment selections: team.arcforge.space UI,
  team-widgets.arcforge.space separate widget renderer, samuel@arcforge.au as
  the sole initial staff member and gateway administrator (support_email).
  Guests stay disabled. Keep old team.arcforge.au until replacement acceptance;
  preserve Haven/Arc/Cato and state/keys. These selections do not change live
  access by themselves. Place the approved required inputs
  through the existing protected owner, never synthetic fixtures. The IdP must
  be the existing accounts.arcforge.au application realm, not private staff
  infrastructure; verify its actual ID before placement.
- Cloudflare provider 5.27.0 matches maintenance. Its scoped provider credential
  must be admitted through the existing main-only controller secret route; this
  source neither reads nor mints one. Team DNS/Zone Read grants must name the
  **arcforge.space zone ID**, not arcforge.au, and never all zones. Retain the
  existing account-scoped Access/Tunnel/R2 limits and separate plan/apply custody.
  Do not reuse or widen Aegis's arcforge.au zone grant. No new long-lived key is
  introduced. State bucket arcforge-platform-tfstate-work-gateway is unchanged.
- The planned team-deploy key has a register row but has not been minted. Its
  public half belongs only in this stack. The private key remains root-only on
  prod-forge-gateway; install the reviewed SSH host pin. Backup writer and recovery custody use the shared owner's fixed
  OpenBao paths, not team-backup.env; see [independent internal backup custody](../maintenance-gateway/README.md#independent-internal-backup-custody-848--846).
- Layout selection/creation, mount persistence, measured budget acceptance,
  sandbox/restore acceptance and stopped-Gateway recovery remain G1–G5 work. The startup guard is source proof, not reboot acceptance.
- Build the frozen official main commit with the stock git installer and retain
  the dev channel; see [source build and recovery](../../docs/operations/team-source-build.md).
  Record the exact serving revision at activation. The reviewed host pin/role
  refuses source drift; refresh it through source review, not a silent substitute.

This is local stacked implementation source, not activation. Identity source
and protected merges remain parent-owned. No Haven migration, deletion,
provider write, paid probe or live principal admission is performed here.

## Team service budgets (source, not load/restore acceptance)

The owning team plan requires budgets but gives no numeric memory/TMPDIR values;
its linked team-server-fit/handover documents are absent from this checkout.
Conservative initial values for the approved 32 GiB host are therefore explicit:

- Root-owned stock systemd user-service drop-in: MemoryHigh=20G,
  MemoryMax=24G and MemorySwapMax=1G. This leaves at least 8 GiB of physical
  RAM outside the Gateway cgroup for the OS and separately owned Docker work.
  It does not impose a host-wide Docker cap or prove concurrency performance.
- TMPDIR points to the service user's private /home/openclaw/tmp, on ext4 root.
  Preflight verifies /home's backing device is root's, not worktrees or tmpfs.
  The role installs/reloads the same drop-in before first onboarding.
- Preflight requires 32 GiB root free: initial allocation 8 GiB temporary data,
  16 GiB restore staging, 8 GiB OS/state headroom, alongside the independent
  4 GiB worktree reserve. This is an **admission budget, not an aggregate TMPDIR
  quota** or continuous space guarantee. No loop filesystem, project quota,
  custom watcher or root partition selection is introduced.
- G1 records actual root capacity and G3 measures peaks/space usage; reject a
  workload whose TMPDIR exceeds the 8 GiB allocation. G4 must size against the
  actual encrypted archive, unpacked store and simultaneous restore workspace;
  16 GiB is not a claim that every future archive fits or that a restore passed.
  Re-plan source budgets before increasing load or state beyond those bounds.

## Vultr plan credential custody

The root accepts sensitive, nullable `vultr_api_key` from
`TF_VAR_vultr_api_key`. This lets the existing read-only estate key
(`subscriptions_view`) use the maintained same-name placement operation,
without a rename or a write-key copy. After this source is reviewed and merged,
the deployment owner may run on prod-forge-gateway:

```bash
sudo -n place-key --copy plan/estate.env plan/work-gateway.env TF_VAR_vultr_api_key
sudo -n platform-tofu plan tofu/work-gateway
```

The destination must already be a protected env file; an existing value is
refused, not silently replaced. Do not copy apply credentials into plan custody.
Apply continues to use its existing `VULTR_API_KEY`: the variable defaults to
null, so the pinned provider's `EnvDefaultFunc("VULTR_API_KEY", nil)` supplies
it. See [Vultr 2.33.2 provider implementation](https://github.com/vultr/terraform-provider-vultr/blob/v2.33.2/vultr/provider.go).
An explicit variable takes precedence; do not put the read-only variable in the
apply file. This changes no key, ACL, placement helper or apply permission.

The credential regression configures the real pinned Vultr provider against a
new-resource, no-refresh targeted plan, with only a mocked Tailscale key. It
proves variable acceptance, null/environment fallback and missing-key refusal
using synthetic values, without contacting Vultr. It is not live key validity,
ACL, account capacity, full-stack planning or paid-build acceptance. The actual
main-only gateway plan and all G1–G5/runtime gates remain parent-owned.

## Offline proof

```bash
tofu -chdir=tofu/work-gateway init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/work-gateway validate
tofu -chdir=tofu/work-gateway test
tofu fmt -check -recursive tofu/work-gateway
python3 -I tofu/work-gateway/tests/test-collect-layout.py
python3 -I tofu/work-gateway/tests/test-vultr-credentials.py
```

Command responses use synthetic fixtures/mock providers and no credentials.
The collector test still observes the Linux runner’s firmware, mdstat and by-id
links (no disk opens); it is not a hermetic filesystem test. Initialization
downloads pinned providers. G0 proves source, not a paid build, cloud-init boot,
real operator plan, runtime deployment or restore.

## Console-driven access (account_access)

This stack's host is box `bvmb6e` of the Arc Forge account `c235hc`
(tofu/keycloak internal.tf). RoboForge is the agent on the box, not the box.
The Platform console lists the box under that account by its address
(tofu/console internal.tf holds no name: a box's name is the Owner's choice), and the account's Owner and Admins set its user
list there: Keycloak groups `/boxes/bvmb6e/operate` and `/administer`.

`account_access` (default `false`) moves this box from the explicit staff
list to that list:

| | `account_access = false` | `account_access = true` |
|---|---|---|
| Cloudflare Access admits | each address in `staff.emails` | members of account `c235hc`, by the `organization` claim |
| OpenClaw `allowUsers` | `staff.emails` | the box's Keycloak groups, read by `platform-customer-gateway` at each run |
| Administrator role | `support_email` | `support_email` and the `administer` group |
| `gateway_config` | `staff = { emails }` | `staff = { emails = [] }` and `box = { account, id }` |

The run fails closed: no Keycloak answer, an empty list, an address outside
arcforge.au, or `support_email` not on the list means no write. So set the
box's user list in the console first, with `support_email` on it, then turn
`account_access` on in a pull request and apply this stack, then run the
Gateway. `staff` stays a required input until that change is live and proven;
it is not used while `account_access` is on. A change of the list in the
console reaches the box with no operator step: the gateway's box user sync
(`platform-box-users-sync`, every 2 minutes) sees `account_access` on at the
last role-run commit and runs `platform-team-gateway apply` at that commit.
