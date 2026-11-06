# Internal team server on bare metal

Status: plan, 6 November 2026. Build issue: #846. OpenClaw builds; Claude reviews on GitHub.

Samuel (04:15 UTC 6 November 2026): "the setup of the new team box / internally. production box. using
proper infrastructure as code, lessons from the Vultr testing, so we can recreate it if we need in
future. but deployed on bare metal as per the optimal openclaw documentation".

Read with: `docs/plans/team-server-fit.md` and `docs/plans/team-server-handover.md` (PR #836), and
`testboxes/results-2026-11.md` (PR #845).

## 1. The box

| Item | Value |
|---|---|
| Name | `prod-team-01`, group Internal, type production |
| Job | Arc Forge's own team OpenClaw Gateway: shared coding sessions with managed worktrees. One job only. |
| Not | The Haven move (#792, on hold), Arc or Cato. Customer data never goes on it. |
| Plan | Vultr bare metal `vbm-6c-32gb-amd`: AMD EPYC 4245P, 6 cores and 12 threads, 32 GB, 2 x 960 GB NVMe |
| Place, OS | Sydney (`syd`), Ubuntu 26.04 LTS (`os_id` 2760, as #838 pins) |
| Cost | US$295 a month (about A$423), billed by the hour (Vultr ticket RGW-56LJV), plus about A$1 to A$3 R2 |
| Tailnet | `prod-team-01`, new tag `tag:team-gateway` (its own grants; not Haven's tag) |
| Sign-in | Cloudflare Access with staff Keycloak, trusted-proxy, roles observer, member and administrator |

## 2. Code owners

```text
tofu/modules/metal-gateway (new) ── Vultr bare metal + join key + first boot
   ├── tofu/work-gateway   (Haven move, on hold: calls the module, plan shows no change)
   └── tofu/team-gateway   (new: prod-team-01)
          ├── shared edge module (extracted from tofu/modules/customer-gateway):
          │     tunnel, DNS, Access app for the Control UI, Access app for the widget host, R2 bucket
          ├── tofu/bootstrap      new state bucket
          ├── tofu/vultr-identities  svc-team-gateway
          └── tofu/tailscale      tag:team-gateway and its grants
ansible/roles/openclaw-gateway ── internal-host entry (hosts/prod-team-01), team-server profile
ansible/roles/openbao-agent    ── runtime secrets (model keys); nothing secret in git
ansible/roles/security-agent   ── Wazuh agent
```

One owner for each fact: the module owns the server, the edge module owns the Cloudflare parts, the
role owns everything on the box. Nothing is copied between stacks.

## 3. Disk layout (the guide's Optimal setup)

| Filesystem | Holds | Type | Mirror | Mount options |
|---|---|---|---|---|
| Root | OS, `~/.openclaw` (all state on one filesystem), service `TMPDIR` | ext4 | md RAID 1 | `noatime` |
| Worktrees | `/srv/openclaw-worktrees`, set as `worktreeRoot`, 4 GiB reserve | Btrfs, raid1 for data and metadata | Btrfs raid1 | `noatime` |

Never state and worktrees on one Btrfs filesystem (the guide: Btrfs commits are filesystem-wide, and
SQLite stalled for seconds behind snapshot work).

Vultr does not document what `mdisk_mode = "raid1"` does with the partitions. Gate G1 reads it from a
short build, then picks one route:

| Route | When | How |
|---|---|---|
| A | raid1 leaves free space on both drives | First boot (cloud-init in the module) makes the two Btrfs partitions |
| B | raid1 uses the whole array for root | An Ubuntu autoinstall file in this repo, booted over Vultr iPXE (Legacy BIOS; Vultr may need a support ticket to turn iPXE on for bare metal) |
| C | Neither works | Write it up; Samuel chooses. `mdisk_mode = "none"` leaves the databases with no mirror |

## 4. On the box (role, team-server profile)

- #834 `noatime` on every OpenClaw filesystem; #835 `worktreeRoot` on the Btrfs filesystem, with the
  check that it is not the state filesystem.
- `publicOrigin`, `mcp.apps.sandboxOrigin` (own hostname), `gateway.controlUi.environment` set to a
  production label, loopback bind, Cloudflare Tunnel.
- Docker sandbox for every session, no network.
- `openclaw backup create --verify` to R2 every 6 hours and a restore test. Bare metal has no
  snapshots and no provider backups, so R2 is the only copy off the box.
- Service `TMPDIR` on the ext4 root with a fixed budget, checked in the service environment.
- Alerts off the box (Grafana Cloud): md array degraded, Btrfs device errors, disk and metadata use,
  Gateway readiness, real turn failures. Vultr has no disk alert for bare metal.
- OpenClaw version: the first stable release with managed worktrees and `worktreeRoot`. If none is out
  at G2, pin the beta on this box only and record why.

## 5. Lessons from the Vultr tests

| Lesson | Source | Use here |
|---|---|---|
| Pin Ubuntu 26.04 (`os_id` 2760); the default image was 24.04 | #838 | Module default, test checks it |
| The OpenClaw layer takes 24 to 30 minutes on 4 CPUs | #838, results | 60-minute limit when the suite runs on the box |
| Vultr service keys cannot read `/account`; fork reads `CRABBOX_VULTR_ACCOUNT_ID` | #829 | Fork `arcforge-22f70b8` when the suite runs |
| Crabbox makes Vultr instances only, not bare metal | testboxes README | OpenTofu makes the box; Crabbox `static` runs the suite |
| Bare metal bills by the hour | RGW-56LJV | Probe and drill cost hours, not months |
| No firewall group on bare metal through Terraform; `os_id` change wipes the disks | `tofu/work-gateway/README.md` | nftables drop in first boot; `ignore_changes` on `os_id`; `prevent_destroy` |
| Kova gives pass or fail, no times | results | Gateway start time is measured on its own in G3 |

## 6. Gates

| Gate | Proof | Spend | Needs Samuel |
|---|---|---|---|
| G0 | `tofu validate`, `tofu test` with fake providers, role checks, `work-gateway` plan unchanged | None | No |
| G1 | Short build, read `lsblk -f`, `/proc/mdstat`, free space; delete; pick route A, B or C | About US$0.41 an hour, 2 to 3 hours | Go + Deploy record |
| G2 | Apply from prod-forge-gateway, then the role; `findmnt`, `mdadm --detail`, `btrfs device stats`, `openclaw config validate` | US$295 a month from here | Go + Deploy record |
| G3 | #804 suite on the box, `fsync` p99, Gateway start time, one worktree on Btrfs against ext4 | None more | No |
| G4 | Backup to R2 and restore to a fresh folder | None more | No |
| G5 | Rebuild drill: delete `prod-team-01`, build again from main with no hand step, restore from R2, record the time | A few hours | Go for this named delete |
| G6 | #841 load test with the targets in `team-server-handover.md` section 3 (PR #836) | None more | No |

G5 runs before real team data is on the box, so the drill loses nothing. It is the proof that we can
recreate the box.

## 7. Rules

- OpenClaw builds; Claude reviews. Start line: `Take platform#846`.
- Provider writes only from prod-forge-gateway, with a Deploy record. No hand builds.
- A new long-lived key adds its row to `docs/secrets/register.toml` in the same pull request.
- The Haven move (#792) stays on hold. Do not change Haven or `prod-arc-haven-02`.
