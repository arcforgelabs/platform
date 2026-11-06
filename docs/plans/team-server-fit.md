# Team server fit: tests, costs and prices

Status: draft review, 6 November 2026. Research only. OpenClaw builds; the build items are GitHub issues.

This file compares our setup with the upstream guide
[Deploy a team server, Optimal setup](https://github.com/openclaw/openclaw/blob/v2026.11.5-beta.1/docs/gateway/team-server.md#optimal-setup)
(OpenClaw `v2026.11.5-beta.1`). It also holds, in one place, the Vultr and Linode test findings
(#804, #832), the pricing decisions (#815) and one recommendation.

Prices are list prices, read from the public Vultr and Linode application programming interfaces on
6 November 2026, at A$1.433 to US$1. "Estimate" marks a number that no test box has measured.

## 1. What the guide says is optimal

The guide says that a busy team server is limited by its storage layout first:

1. The OpenClaw state folder (`~/.openclaw`) is on ext4 or XFS.
2. Managed worktrees are on a **different** Btrfs filesystem (`worktreeRoot`). Btrfs snapshots make
   new checkouts almost instant. On Btrfs only (on Linux), a sandboxed checkout with a
   `pnpm-lock.yaml` also reuses installed dependencies. XFS reflinks give fast checkouts but no
   dependency reuse. ext4 gets neither.
3. State and worktrees are not on one Btrfs volume: Btrfs commits are filesystem-wide, and upstream
   measured SQLite commits that stalled for seconds behind worktree snapshots.
4. The whole state folder is on one filesystem (OpenClaw moves files with renames).
5. Every filesystem mounts with `noatime`. Under the default `relatime`, a database that is written
   all the time gets an access-time write on almost every read.
6. The state filesystem is mirrored (RAID 1) where possible, on drives with power-loss protection,
   so SQLite `fsync` is fast and one failed drive does not lose the databases.
7. Disk and temporary space are budgeted for dependencies, builds, SQLite snapshot checks and
   backups. Worktree allocation keeps a fixed 4 GiB reserve on each volume.
8. Alerts live outside the Gateway. A green web page is not proof that the Gateway can do work.

The guide's other steps (loopback bind, Cloudflare Tunnel and Access, trusted-proxy sign-in, roles,
a separate widget host, `publicOrigin`, native backups) are not new for us.

## 2. Our Linode setup against the guide

| # | Item | Guide | Our Linode gateways today | Effect | Fix on Linode? |
|---|---|---|---|---|---|
| 1 | CPU | Not set; busy host | Haven: `g6-standard-4`, shared AMD EPYC 7601 (2017), about 890 single-core Geekbench 6 (public result, estimate) | Gateway start and each turn run mostly on one core, so the Gateway feels slow to load | No. No Linode Sydney plan is 2x faster on one core. Dedicated is about 1.5x |
| 2 | Worktrees | Separate Btrfs filesystem | No `worktreeRoot`; everything on one ext4 root disk | A coding session makes a full Git checkout and installs dependencies again | Yes: a second disk (split the plan disk) or a Block Storage volume, formatted Btrfs |
| 3 | Access times | `noatime` | Ubuntu default `relatime` (not set in `ansible/roles/openclaw-gateway`) | Extra metadata writes on every busy SQLite database | Yes, with no restart: `mount -o remount,noatime /` and fstab |
| 4 | Disks | RAID 1, power-loss protection | One virtual disk (`QEMU sda`); Linode does not state NVMe; RAID and protection not visible to us | `fsync` time not known; no control of a drive failure | No. Measure `fsync` with the #804 suite |
| 5 | Memory | Headroom for many agents and sandboxes | Haven: 8 GB and 2 GB swap, with Cato, many agents, one Docker sandbox per session and Lossless Claw | Haven has been overloaded since Cato | Only a bigger plan: `g6-standard-6` (16 GB, US$96) or `g6-dedicated-8` (16 GB, US$144) |
| 6 | Temporary space | Budget it in the service environment | Not checked | A large build can fail with free root disk | Check, then set in the role |
| 7 | Alerts | Outside the Gateway | Not checked in this review | A quiet failure is not seen | Monitoring plan (`docs/plans/monitoring-plan.md`) |
| 8 | Version | Guide text is new in `2026.11.5-beta.1` | Pinned `2026.10.9` | The optimal-setup section is not in the `2026.10.9` guide | Take the next stable release, not the beta |

What we already do as the guide says: loopback bind, Cloudflare Tunnel and Access, trusted-proxy with
the Access token header, observer, member and administrator roles, non-administrator device
approval, the separate widget host (`mcp.apps.sandboxOrigin`), `publicOrigin`, one service account,
an inbound DROP firewall, `openclaw backup` every 6 hours to R2 with a restore test, and a sandbox for
every session (Docker, no network). We use Docker, not rootless Podman, so the guide's keyring
`sysctl` step does not apply.

Linode Backups (block snapshots) are on for customer gateways. That is a disaster copy only. The
guide says never to roll a live server back by writing an old snapshot over its databases. The
native R2 backup stays the restore owner.

Team features that we do not use yet: managed worktrees with **Publish PR** through a system GitHub
account, Session Share (a release Gateway shows sessions on the team Gateway), and Visitor Access.
The guide's GitHub sign-in through Access conflicts with our rule "no GitHub sign-in". Keycloak or
Cloudflare one-time PIN stays the sign-in. A verified GitHub account number through an OpenID
Connect claim is optional, for commit credit only.

## 3. Test findings so far (#804, #832)

Measured on test boxes (Deploy record #809):

- Linode boxes now build and delete through our Crabbox fork (gzip user data, #816). A two-plan
  Linode sweep cost about US$0.18.
- The machine tests (sysbench, fio, 7-Zip) run on Linode. Kova ran nothing in early sweeps because its
  files sat in a subfolder; #829 fixed that.
- Vultr runs needed two fork fixes for the service key (`/account` and `/organizations`); #829 pins
  the fix. Vultr sweep 3 and Linode sweep 4 were running on 6 November 2026 at 00:24 UTC.
- Linode `g6-dedicated-4` twice got an older AMD EPYC 7642, with about half the all-thread CPU score of
  `g6-standard-4` (#832). Dedicated on Linode does not promise a newer processor.
- Linode sells no 2-CPU, 8 GB plan in Australia. `g7-premium-4` is Melbourne only.
- Vultr support (ticket RGW-56LJV) says every Vultr server, bare metal too, bills by the hour.

Not measured yet (the next sweeps): Kova scores, `fsync` latency per plan, Gateway start time per
plan, 1 to 3 users at once with several sandboxed agents, and checkout time on Btrfs against ext4.
Bare metal is not in the sweep.

Single-core estimates from public Geekbench 6 and PassMark results, against Haven (EPYC 7601):

| Plan | Single core | All cores | US$ a month |
|---|---|---|---|
| Linode `g6-standard-4` (Haven) | 1.0x | 1.0x | 48 |
| Linode `g6-dedicated-8` | about 1.5x | about 5.0x | 144 |
| Vultr `vx1-g-4c-16g` (AMD Turin) | about 3.1x | about 3.2x | 87.60 + block storage |
| Vultr `voc-g-4c-16gb` | about 2.2x | about 3.8x | 120 |
| Vultr bare metal `vbm-6c-32gb` (Intel Xeon E-2286G, 2 x 960 GB SATA) | about 1.9-2.0x | about 4.2x | 185 |
| Vultr bare metal `vbm-6c-32gb-amd` (AMD EPYC 4245P, 2 x 960 GB NVMe) | about 3.1x | about 9.4x | 295 |

## 4. What each provider can do

| Need from the guide | Linode | Vultr cloud | Vultr bare metal |
|---|---|---|---|
| ext4 state + separate Btrfs worktrees | Yes: split the plan disk (power off to shrink), or a Block Storage volume (NVMe, network, US$0.10 per GB) | Yes: a Block Storage volume for worktrees (price not read in this review) | Yes, but partitions must be set at install; the layout of Vultr's `raid1` option is not checked |
| RAID 1 on local drives | No | No (provider storage) | Yes (`mdisk_mode = "raid1"`, `tofu/work-gateway`) |
| Local NVMe | Not stated | VHP and VOC local; VX1 is block storage only | AMD plan: yes |
| 2x faster single core than Haven | No plan in Sydney | VX1, VOC (estimate) | AMD plan (estimate); Intel plan at the bar |
| Snapshots of the box | Yes | Yes | No |

## 5. Raw internal cost of a dev box like the guide's team server

A box "like the guide" means: fast single core, 16 to 32 GB, local NVMe, a RAID 1 mirror, ext4 state,
a separate Btrfs worktree filesystem, `noatime`. Model use is not in these numbers.

| Option | Box | Disks | US$ a month | A$ a month | Fit |
|---|---|---|---|---|---|
| **A. Recommended** | Vultr bare metal `vbm-6c-32gb-amd`, 6 cores and 12 threads, 32 GB | 2 x 960 GB NVMe in RAID 1: ext4 state + Btrfs worktrees | 295 | **422.74** | All guide items |
| B | Vultr bare metal `vbm-6c-32gb` (Intel), 32 GB | 2 x 960 GB SATA in RAID 1 | 185 | 265.11 | All items except NVMe; single core at the 2x bar only |
| C | Vultr `vx1-g-4c-16g-240s`, 16 GB | 240 GB block + about 100 GB block for worktrees (estimate US$10) | about 121.69 | about 174.38 | No RAID control; network disks |
| D | Linode `g6-dedicated-8`, 16 GB | 320 GB split into two disks | 144 | 206.35 | No RAID control; slow single core |
| Today | Linode `g6-standard-4` (Haven), 8 GB | One 160 GB disk | 48 | 68.78 | Fails items 1 to 5 |

Add about A$1 to A$3 a month for R2 restore points (3 recent copies) for every option. Cloudflare
Access is free up to 50 people. Tailscale has no added cost.

**Recommendation:** option A, about **A$425 a month** with R2. It is the only option that meets every
item of the guide: local NVMe, a mirror, about 3x the single-core speed of Haven (estimate) and room
for many agents. Option B saves A$158 a month but uses SATA drives and only just meets the 2x bar.

The hold on the Haven move (#792) was lifted at 04:40 UTC 6 November 2026. Option A
(`vbm-6c-32gb-amd`) is the box chosen for the team box in #846, and #792 moves Haven to it after the
#846 gates. This file does not start that work.

## 6. Pricing: what is possible at what cost

**Update, 6 November 2026 (Samuel, 01:54 UTC):** price higher, not lower: aim for 90% margin on the
advertised price. The proposed 90% prices and the 20 heavy user team server model (one A$200 team model
budget, credits past it at about A$220 for each heavy user, base fee A$6,595 with 1 user + A$285 for each added user; #842) are in
[team-server-handover.md](team-server-handover.md) section 4. The text below is the first review at
the earlier prices.


Rules (Samuel, 5 November 2026): business and mid tiers target 90% gross margin, all costs in;
budget tiers keep at least 80%. Costs per box come from #815: card fees 1.7% + A$0.30 plus Stripe
Billing 0.7%, support and R2 share about A$9 to A$14 a month.

Cost ceiling = price x (1 - margin). The box must fit under the ceiling with the fees and support:

| Tier | Price | Ceiling at 90% | Ceiling at 80% | Box budget at 90% (after fees and support) |
|---|---|---|---|---|
| Plus | A$500 | A$50 | A$100 | about A$28 (US$20) |
| Power | A$750 | A$75 | A$150 | about A$42 (US$30) |
| Power | A$1,000 | A$100 | A$200 | about A$61 (US$43) |
| Budget (on our Kubernetes OpenClaw Enterprise) | A$25 | A$2.50 | A$5 | Only shared nodes that scale to zero |

My view:

- **Plus at A$500** on Vultr `vhp-2c-4gb-amd` (US$24) gives about 88.8% (#815). That meets the 80%
  floor and is close to 90%. Plus is not a coding tier, so it needs `noatime` but no worktree volume.
- **Power at A$1,000** on Vultr `vx1-g-2c-8g` (US$43.80, fast AMD Turin cores, no disk of its own)
  plus a 50 GB block system disk and a 50 GB Btrfs worktree volume (estimate US$10 for both) costs
  about A$116 a month all in. That is about **88.4%**, close to the 90% target. At A$750 the same box
  gives about 85.4%: over the floor, under the target.
  A box with 16 GB (Vultr `vx1-g-4c-16g`, US$87.60) needs about A$1,940 for 90%. The #832 sweep decides
  whether 2 cores are enough for 1 to 3 users with a few sandboxed agents.
- **One user, no coding** on Vultr `vhp-2c-4gb-amd` (US$24, local NVMe, no worktree volume): about
  A$46 a month all in, so about A$260 at 80% and about A$605 at 90%.
- **A company assistant box** (no coding) on Vultr `vx1-g-4c-16g-240s` (about A$160): about A$1,000 at
  80%. Samuel's all-inclusive company price of A$1,200 adds about A$200 of model use that holds its own
  80% margin.
- Power must use the customer's own coding plan. With about A$150 of included coding use, no box
  reaches 80%, even at A$1,000 (#815).
- **A team server for a customer team** on option A (A$423) plus fees and about A$20 of R2 and
  storage reaches 90% at about 17 seats of A$349, and about 88% at 14 seats. Support hours per seat
  are not in this number. A smaller team goes on a Power-class cloud box.
- **A$25** stays on the Kubernetes OpenClaw Enterprise server (#815 decision of 5 November 2026). No
  plain virtual machine fits a A$2.50 to A$5 cost ceiling.

## 7. Build work (OpenClaw)

- #834 Golden Config: mount the OpenClaw filesystems with `noatime` (all gateways, Linode and Vultr).
- #835 Golden Config: a separate Btrfs worktree filesystem and `worktreeRoot` for coding gateways (Power,
  internal), with the guide's 4 GiB reserve and temporary-space checks.
- Test suite (#804): add Gateway start time, `fsync` latency, and a checkout on Btrfs against ext4.
- #840 Research: per-box and per-user vendor costs at scale (Grafana Cloud, Wazuh, Cloudflare Access).
- #841 Load test: one team server box with 15 to 20 heavy users against the targets.

## Sources

- Upstream guide: `docs/gateway/team-server.md` and `docs/concepts/managed-worktrees.md` at
  `v2026.11.5-beta.1`.
- Our config: `ansible/roles/openclaw-gateway/templates/golden.json.j2`, `tasks/base.yml`,
  `defaults/main.yml`, `tofu/modules/customer-gateway/host.tf`, `tofu/work-gateway/`.
- Tests: #804, #808, #816, #829, #832; Deploy record #809.
- Pricing: #814, #815.
- Plan prices: `https://api.vultr.com/v2/plans`, `https://api.vultr.com/v2/plans-metal`,
  `https://api.linode.com/v4/linode/types`, `https://api.linode.com/v4/volumes/types` (6 November 2026).
