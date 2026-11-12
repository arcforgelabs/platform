# Handover to OpenClaw: team server specs, research and prices

Status: handover, 6 November 2026. From Claude (research and review) to the OpenClaw agents, led by Arc
(build and research). Samuel's decisions are marked with his name and the time.

Read first: [team-server-fit.md](team-server-fit.md) (the full review, test findings and sources).
Charts: [price points page](https://claude.ai/artifact/T38wiuJf2dhdZsPHrC14mk) and
[team server fit page](https://claude.ai/artifact/RuFxHBskwmKBxnKkRTJe9Q).

## 1. Your work, in order

| Order | Issue | What | Type |
|---|---|---|---|
| 1 | #834 | Golden Config mounts OpenClaw filesystems with `noatime` (all gateways) | Build |
| 2 | #835 | Coding gateways put managed worktrees on a separate Btrfs filesystem (`worktreeRoot`) | Build |
| 3 | #840 | Per-box and per-user vendor costs at scale: Grafana Cloud, Wazuh, Cloudflare Access and others | Research |
| 4 | #841 | Load test one team server box with 15 to 20 heavy users against the targets | Test |
| 5 | #842 | Team model budget, pay as you go use and a spend cap set by the team | Build |
| 6 | #804, #832 | Finish the Vultr and Linode sweeps; add Gateway start time, `fsync` and Btrfs checkout time | Test |

Start each with `Take platform#<issue>`; Arc is the main agent (Samuel, 04:51 UTC 6 November 2026).
A Claude review is optional: ask for one when you are unsure, and Claude fixes what it finds (Samuel,
05:00 to 05:02 UTC 6 November 2026). The Haven move (#792) is no longer on hold (Samuel, 04:40 UTC 6
November 2026); it follows the team box build in #846 and #848, not this list.

## 2. The box spec

### Team server (one company, 15 to 20 users, coding)

| Part | Spec |
|---|---|
| Box | Vultr bare metal `vbm-6c-32gb-amd`: AMD EPYC 4245P, 6 cores and 12 threads, 32 GB, Sydney |
| Disks | 2 x 960 GB NVMe in RAID 1 |
| State | `~/.openclaw` on ext4, all on one filesystem, `noatime` |
| Worktrees | A separate Btrfs filesystem, `noatime`, set as `worktreeRoot`, 4 GiB reserve |
| Never | State and worktrees on one Btrfs volume |
| Sign-in | Cloudflare Access with trusted-proxy, roles observer, member, administrator |
| Backups | `openclaw backup` to R2 every 6 hours with a restore test |
| Sandbox | Docker for every session, no network |
| Alerts | Outside the Gateway (Grafana Cloud) |
| Cost | US$295 = A$422.74 a month, A$439.03 with R2 and support base |

### Other plans (one person or a small company)

| Plan | Box | Cost to us a month |
|---|---|---|
| Personal, light | A pod on our Kubernetes OpenClaw Enterprise server, 1 claw in 3 awake | A$5.30 (waits for OpenClaw Enterprise) |
| Plus, one user, no coding | Vultr `voc-c-2c-4gb`: 2 dedicated CPUs, local NVMe (#832 best Plus box) | A$66.64 |
| Power, one coder | Vultr `voc-g-2c-8gb`: 2 dedicated CPUs, local NVMe, + 50 GB Btrfs block disk (estimate US$5) | A$107.44 |
| Company assistant, no coding | Vultr `vx1-g-4c-16g-240s`, one heavy model plan | A$216.34 |

## 3. Performance we promise on the team server

The claim is 15 to 20 heavy users on one box (Samuel, 6 November 2026). It is not tested. #841 tests
these targets (proposed; change them with evidence):

| Measure | Target at peak (20 users, 10 active, 20 sandboxes) |
|---|---|
| Control UI first load through Access, p95 | under 2 s |
| Gateway delay added to a chat turn, p95 | under 500 ms |
| Turn queue wait, p95 | under 1 s |
| New managed worktree with pnpm reuse, p95 | under 15 s |
| SQLite `fsync` on the state disk, p99 | under 5 ms |
| Memory | no swap use, at least 4 GB free |
| Processor | 15-minute load average under 10 |
| Restore from R2 | under 30 minutes |

More than 20 users means a second box: one company, one box, one trust boundary.

## 4. Prices: 90% on the advertised price

Samuel (01:54 UTC 6 November 2026): price higher, not lower. Aim for 90% margin on the advertised
price. The 80% floor stays the minimum.

Formula: price = (cost + A$0.30) / (1 - margin - 0.024). Card and billing fees are 2.4% + A$0.30.
A$1.433 to US$1. Prices are before GST.

| Plan | Cost to us | Price at 90% | Proposed price | Margin | Earlier price |
|---|---|---|---|---|---|
| Personal, light | A$5.30 | A$74 | A$79 | 90.5% | A$39 |
| Plus | A$66.64 | A$881 | A$890 | 90.1% | A$500 |
| Power | A$107.44 | A$1,418 | A$1,450 | 90.2% | A$1,000 |
| Company assistant, all in | A$216.34 | A$2,851 | A$2,900 | 90.1% | A$1,200 |
| Team server, one server for up to 20 users, with A$200 of credits | A$911.03 | A$11,991 | A$11,995 for each server | 90.0% | A$5,933 (17 x A$349) |

Plus and Power boxes come from the #832 sweep (PR #845, one run for each plan, single user, 6 November
2026). The shared `vhp-2c-4gb-amd` was the weakest Plus box, and `vx1-g-2c-8g` made no box in the
sweep. Two dedicated CPUs for Plus is a reading, not a result: no test ran several agents at once.

The proposed prices are Claude's rounding up from the 90% price. Samuel sets the final prices. The
Company assistant plan still counts one heavy plan at our A$40 cost for the whole company.

### Team server: one flat price for each server, and credits

Samuel (11:16 to 11:19 UTC 12 November 2026): plans are priced for each server, not for each user.
Users count only in two ways: as a baseline for when the team needs a new server (one server fits about
20 users reliably), and for AI use for each user. This replaces the 6 November base fee (A$6,595 with 1
user plus A$285 for each added user).

The server fee includes A$200 of model credits, then pay as you go, with a cap the team sets, like ad
spend. The team buys credits from us; we pay the supplier for every token. A heavy user buys about A$220
of credits a month (DeepSeek, 80% gross margin); our supplier cost is A$44. A team with no AI or its own
keys buys no credits and gets no included credits. Build: #842.

| Part | Our cost | Price at 90% | Proposed price |
|---|---|---|---|
| Server fee: box, R2 and support base (A$439.03), seats for 20 users (20 x A$21.60) and A$200 of credits (A$40 cost) | A$911.03 | A$11,991 | **A$11,995 a month for each server** |
| Server fee with no AI (no included credits) | A$871.03 | A$11,465 | **A$11,465 a month for each server** |
| Credits past the A$200 | A$44 for each heavy user | | **about A$220 for each heavy user (80%)** |

Each user costs us A$21.60 a month (Access seat A$10.03, support A$10 estimate, embeddings A$0.57,
backup A$1); the server fee counts a full server of 20 users, so the price does not change with users.

| A month, every user heavy, one server | 15 users | 20 users |
|---|---|---|
| Server fee | A$11,995 | A$11,995 |
| Credits past the A$200 | A$3,100 | A$4,200 |
| **Team pays** | **A$15,095** | **A$16,195** |
| Our cost | A$1,531 | A$1,751 |
| Margin with credits, after card fees | 87.5% | 86.8% |

Not in the cost yet: monitoring for each box (Grafana Cloud, Wazuh). #840 finds it.

## 5. What we do wrong on Linode today

1. An old shared AMD EPYC 7601: Gateway start and each turn are slow on one core. No Linode Sydney plan
   is 2x faster.
2. One ext4 disk and no `worktreeRoot`: every coding session makes a full checkout and installs
   dependencies again (#835).
3. `relatime`, not `noatime`: extra writes on busy SQLite databases (#834; fix works on Linode now).
4. RAID and power-loss protection are not visible to us.
5. Haven has 8 GB with Cato and many agents: overloaded.

## 6. Research to keep in your memory

Samuel wants OpenClaw to do the vendor research, keep it in its own memory, and hand Claude the data
for the charts (#840). Put the data in the platform repo as a JSON file next to the table, so Claude
can draw the charts from it.

Questions from Samuel (6 November 2026):

- What does it cost to monitor one box with Grafana Cloud? Does it grow with users on the box?
- What does it cost to monitor one box with Wazuh (self-hosted)? Does it stay flat?
- Which other vendor costs grow with each user or each box at scale?

## 7. Rules that apply

- OpenClaw builds. A Claude review is optional; when Claude reviews, it fixes what it finds.
- No hand builds: every change comes from code, with a Deploy record for each live change.
- Ask Samuel before a new supplier, a paid plan or add-on, or added spend. Research does not buy.
- A bare metal test box bills by the hour: build, test and delete it the same day.
- Never print or commit a secret.
