# Team server on bare metal, the Haven move, and a maintenance gateway

Status: plan, 6 November 2026. OpenClaw builds; Arc is the main agent. A Claude review is optional: ask for one on the pull request when unsure. Issues: #846 (the box),
#792 (the move), #848 (the maintenance gateway).

Samuel, 6 November 2026:

- 04:15 UTC: "the setup of the new team box / internally. production box. using proper infrastructure
  as code, lessons from the Vultr testing, so we can recreate it if we need in future. but deployed on
  bare metal as per the optimal openclaw documentation"
- 04:22 UTC: "2. migration of the current linode team box over to this new one and manage its
  stabalisation. 3. tear down of the old box that we currently work on linode and rebuild it a small
  dedicated support service to do maintence on our main box from the outside [...] its primary
  purpose is 'monitor the main team gateway, watch for security events, breakage, and fix things that
  the box cannot fix it self when the user requests'."

Reading: "the current Linode team box" is Haven (`prod-arc-haven`, the hand-built Linode that runs
Arc, Cato and the RoboForge lanes). So the new bare metal box is Haven's successor, and the existing
Haven-move code (`tofu/work-gateway`, #792) is its owner. No second bare metal stack.

Read with: `docs/plans/team-server-fit.md` and `docs/plans/team-server-handover.md` (PR #836), and
`testboxes/results-2026-11.md` (PR #845).

```text
                 today                         after
 Linode  prod-arc-haven (hand build) ──move──▶ Vultr bare metal team box (code, #846)
         Arc, Cato, lanes, 8 GB                 Arc, Cato, lanes, team sessions, 32 GB
                     │
                     └── deleted after the move is stable (named go)
 Linode  (new, from code, #848)  ── watches and repairs over the tailnet ──▶ team box
         maintenance gateway, 1 agent, smallest plan, resizes in place
```

## Order (Samuel, 04:44 UTC 6 November 2026)

"the instructions should have us set up the new maintenance server first. then we should get that new
maintenance server to deploy the new workstation" ... "why? proof it works".

1. **Maintenance gateway first (#848).** OpenClaw builds it on a new Linode, beside Haven. Haven is
   not touched.
2. **The maintenance gateway deploys the team box (#846).** It runs gates G1 to G5 itself, through
   prod-forge-gateway's operator commands. This is its acceptance test: if it can build, check, delete
   and rebuild the team box from code, it can repair it later.
3. **The move (#792).** Haven moves to the team box. The maintenance gateway watches the 7 days.
4. **Haven's delete (#848).** With Samuel's named go.

The rule "provider writes only from prod-forge-gateway" stays: the maintenance gateway holds no
provider key. It signs in to prod-forge-gateway as its own operator account and runs only the fixed
`sudo -n platform-tofu plan|apply|destroy-target` and role-job commands, the same as any operator.

## Part 1: the box (#846)

| Item | Value |
|---|---|
| Owner | `tofu/work-gateway` (state bucket, Vultr service user `svc-work-gateway` and tag `tag:openclaw-gateway` already exist) |
| Name | `prod-arc-haven-02` (already in the stack, no clash with Haven) |
| Plan | `vbm-6c-32gb-amd`, AMD EPYC 4245P, 6 cores, 12 threads, 32 GB, 2 x 960 GB NVMe, US$295 a month (Samuel, 04:39 UTC 6 November 2026). Draft PR #797 already changes the stack default from the Intel `vbm-6c-32gb`. |
| Place, OS | Sydney, Ubuntu 26.04 LTS (`os_id` 2760, as #838 pins) |
| Billing | By the hour, bare metal too (Vultr ticket RGW-56LJV) |
| Sign-in | Cloudflare Access with staff Keycloak, trusted-proxy, roles observer, member, administrator |

### Disk layout (the guide's Optimal setup)

| Filesystem | Holds | Type | Mirror | Mount options |
|---|---|---|---|---|
| Root | OS, `~/.openclaw` (all state on one filesystem), service `TMPDIR` | ext4 | md RAID 1 | `noatime` |
| Worktrees | `/srv/openclaw-worktrees`, set as `worktreeRoot`, 4 GiB reserve | Btrfs, raid1 for data and metadata | Btrfs raid1 | `noatime` |

Never state and worktrees on one Btrfs filesystem. Vultr does not document what `mdisk_mode = "raid1"`
does with the partitions, so gate G1 reads it from a short build and picks a route:

| Route | When | How |
|---|---|---|
| A | raid1 leaves free space on both drives | First boot (cloud-init) makes the two Btrfs partitions |
| B | raid1 uses the whole array for root | An Ubuntu autoinstall file in this repo, booted over Vultr iPXE (Legacy BIOS; Vultr may need a support ticket to turn iPXE on for bare metal) |
| C | Neither works | Write it up; Samuel chooses. `mdisk_mode = "none"` leaves the databases with no mirror |

### Code changes

- `tofu/work-gateway`: the plan variable, the layout route from G1, the edge (tunnel, DNS, an Access app
  for the Control UI and one for the widget host, R2 bucket) from the same code as
  `tofu/modules/customer-gateway` (extract a shared edge module, do not copy).
- `ansible/roles/openclaw-gateway`: an internal-host entry point (`hosts/`, not `customers/`) and a
  team-server profile: #834 `noatime`, #835 `worktreeRoot` with its check, `publicOrigin`,
  `mcp.apps.sandboxOrigin`, `gateway.controlUi.environment`, Docker sandbox with no network, service
  `TMPDIR` budget, `openclaw backup create --verify` to R2 every 6 hours with a restore test.
- Secrets through OpenBao only. Wazuh agent through `security-agent`.
- Alerts off the box (Grafana Cloud): md array degraded, Btrfs device errors, disk and metadata use,
  Gateway readiness, real turn failures. Vultr has no disk alert for bare metal.
- OpenClaw version: the first stable release with managed worktrees and `worktreeRoot`. If none is out
  at G2, pin the beta on this box only and record why.

### Gates

| Gate | Proof | Spend | Needs Samuel |
|---|---|---|---|
| G0 | `tofu validate`, `tofu test` with fake providers, role checks | None | No |
| G1 | Run by the maintenance gateway. Short build, read `lsblk -f`, `/proc/mdstat`, free space; delete; pick route A, B or C | About US$0.41 an hour, 2 to 3 hours | Go + Deploy record |
| G2 | Run by the maintenance gateway: apply from prod-forge-gateway, then the role; `findmnt`, `mdadm --detail`, `btrfs device stats`, `openclaw config validate` | US$295 a month from here | Go + Deploy record |
| G3 | #804 suite on the box (Crabbox `static`), `fsync` p99, Gateway start time, one worktree on Btrfs against ext4 | None more | No |
| G4 | Backup to R2 and restore to a fresh folder | None more | No |
| G5 | Run by the maintenance gateway. Rebuild drill: delete the box, build again from main with no hand step, restore from R2, record the time | A few hours | Go for this named delete |
| G6 | #841 load test with the targets in `team-server-handover.md` section 3 | None more | No |

G5 runs before Haven's data moves in, so the drill loses nothing. It proves we can recreate the box.

## Part 2: move Haven to the box and make it stable (#792)

The hold from 5 November is lifted: "memory work is done. proceed" (Samuel, 04:40 UTC 6 November
2026). The cut-over follows Part 1's gates G0 to G5.

1. **Before:** G0 to G5 pass. A quiet time is picked (Arc and Cato stop for the cut-over). The new
   box's config, from code, has Samuel's decisions for the move: no `session.maintenance.maxDiskBytes`
   or `highWaterBytes` override (stock 10gb; "5 is stupidly small", 5 Nov), and
   `memory.search.sources = ["memory"]` (the restore loop fix, #791). A config copied from Haven must
   not bring back the 5gb budget or the `sessions` source.
2. **Freeze and copy:** stop new work on Haven, `openclaw backup create --verify`, copy to R2.
3. **Restore:** stage the backup on the new box, then activate it offline (the guide's restore rule).
   Cato's set-up (#556) and Arc's keys come from code and OpenBao, not from Haven's disk.
4. **Embeddings:** switch memory search to OpenAI embeddings and rebuild the memory index once, on the
   new box (#792).
5. **Switch:** move the Cloudflare tunnel, Access door and DNS to the new box. Haven stays on, with
   its Gateway stopped, as the way back.
6. **Stabilise (7 days):** daily checks against targets: no swap use, 15-minute load under 10, no
   SQLite cold-restore warnings (#791), backups every 6 hours with one restore test, Arc and Cato
   lanes finish real work, alerts quiet. A failed check gets a fix or the way back.
7. **Way back:** start Haven's Gateway and point the tunnel back. Work done on the new box since the
   switch stays in its R2 backup.
8. **Done:** 7 days pass with every check green. Then Part 3 can delete Haven.

## Part 3: the maintenance gateway (#848)

| Item | Value |
|---|---|
| Job | "Monitor the main team gateway, watch for security events, breakage, and fix things that the box cannot fix itself when the user requests." One job. No heavy coding. |
| Box | A new Linode from code. Linode resizes a plan in place. Start on the smallest plan that passes the #804 suite with one agent and one sandbox: test `g6-standard-1` (2 GB, US$12) and `g6-standard-2` (4 GB, US$24) first, for cents |
| Code | The Linode host part of `tofu/modules/customer-gateway` (shared, not copied); tag `tag:maint-gateway` in `tofu/tailscale` |
| OpenClaw | One agent, stock plugins only, version pinned, automatic OpenClaw updates off. Ubuntu security updates stay on |
| Model | Samuel's OpenAI account sign-in with Daybreak turned on, for sensitive repairs. Daybreak is OpenAI's Trusted Access for Cyber programme: a workspace owner turns it on, and OpenAI may ask for a check first |
| Reach | Tailnet SSH to the team box as a limited user with a fixed command list: restart the Gateway, read logs, `openclaw doctor`, make a backup, stage a restore. Reads alerts from Grafana Cloud and events from Wazuh |
| Deploys | Tailnet SSH to prod-forge-gateway as its own operator account (`platform_operators` in the gateway-runner role, its own SSH key), with the same fixed `sudo -n` list as every operator. Builds and rebuilds of the team box go this way, each with a Deploy record |
| Not | No Vultr or Cloudflare key on the box. A hard reboot of the bare metal is a provider write: it goes through prod-forge-gateway or the Vultr console |

Order:

1. Build and test the maintenance gateway beside Haven (it is a new box; nothing is deleted). OpenClaw
   (Arc) builds it from code.
2. Its acceptance test: it deploys the team box (Part 1, gates G1 to G5).
3. When Part 2 is done, delete Haven with a Deploy record through `tofu/retire` and Samuel's named go.
   Haven's last R2 archive stays as a restore point. Haven is a hand build, so it is not rebuilt in
   place or imported.

## Rules

- OpenClaw builds, with Arc as the main agent. A Claude review is optional, asked for on the pull
  request when unsure. Start lines: `Take platform#848` first. Arc can write the offline
  code for #846 (G0, with #797) at the same time. G1 to G5 of #846 run from the maintenance gateway.
  Then `Take platform#792` for the cut-over.
- Provider writes only from prod-forge-gateway, with a Deploy record. No hand builds.
- A new long-lived key, including the OpenAI sign-in, adds its row to `docs/secrets/register.toml` in
  the same pull request.
- Samuel's go before a paid box (G1, G2, the maintenance Linode) and before each delete (G5, Haven).
