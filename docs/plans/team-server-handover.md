# Handover to OpenClaw: team server specs, research and prices

Status: handover, 6 November 2026. From Claude (research and review) to the OpenClaw agent team (build
and research). Samuel's decisions are marked with his name and the time.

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

Start each with `Take platform#<issue>`. Claude reviews every pull request on GitHub. The Haven move
(#792) is on hold (Samuel, 5 November 2026): do not build on Haven or start the move.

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
| Plus, one user, no coding | Vultr `vhp-2c-4gb-amd`, local NVMe | A$43.71 |
| Power, one coder | Vultr `vx1-g-2c-8g` + 50 GB system block disk + 50 GB Btrfs block disk | A$91.39 |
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
| Plus | A$43.71 | A$579 | A$590 | 90.1% | A$500 |
| Power | A$91.39 | A$1,206 | A$1,250 | 90.3% | A$1,000 |
| Company assistant, all in | A$216.34 | A$2,851 | A$2,900 | 90.1% | A$1,200 |
| Team server, 20 users, team budget | A$1,071.03 | A$14,096 | A$17,000 (A$850 a seat) | 91.3% | A$5,933 (17 x A$349) |

The proposed prices are Claude's rounding up from the 90% price. Samuel sets the final prices. The
Company assistant plan still counts one heavy plan at our A$40 cost for the whole company.

### Team server: team budget and pay as you go

Samuel (03:01 to 03:05 UTC 6 November 2026): put one model budget for the team in the plan, A$200 to
start, then pay as you go, with a budget the team sets, like ad spend. Use is billed at 90% margin;
a team that wants cheaper use brings its own API keys. This replaces the earlier plan with A$200 of
model use for each user (A$3,300 a seat). Build: #842.

| Cost | A month | Source |
|---|---|---|
| Box, R2 and support base | A$439.03 for the box | Section 2 |
| Team model budget | A$200 for the team | Counted in full as our cost |
| Cloudflare Access seat | A$10.03 for each user | US$7 a person past the free 50 (check in #840) |
| Support time | A$10.00 for each user | Estimate: 10 minutes a month at A$60 an hour |
| Embeddings | A$0.57 for each user | Estimate: 20 million tokens on `text-embedding-3-small` |
| Backup storage growth | A$1.00 for each user | Estimate: 2 GB state in the R2 restore copies |

Seat price at 90%: A$845 at 15 users and A$705 at 20 users. The proposed seat price is **A$850**:
90.0% at 15 users and 91.3% at 20 users.

Pay as you go past the budget: **A$13.16 for each A$1 of model cost to us** (90% after card fees).
The team sets a monthly cap. We alert at 80% of the cap; at 100% model calls stop until an
administrator raises the cap. A team with its own API keys pays no use charge.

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

- OpenClaw builds; Claude reviews on GitHub.
- No hand builds: every change comes from code, with a Deploy record for each live change.
- Ask Samuel before a new supplier, a paid plan or add-on, or added spend. Research does not buy.
- A bare metal test box bills by the hour: build, test and delete it the same day.
- Never print or commit a secret.
