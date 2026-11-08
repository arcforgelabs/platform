# Team server on bare metal, the Haven move, and a maintenance gateway

Status: implementation, 6 November 2026. Arc owns delivery after the requested Astra review.
This version includes the material review fixes. No live build is complete. Issues: #846 (the box),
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

## Current scope (Samuel, 19:58 Adelaide, 6 November 2026)

This instruction replaces the initial combined migration for the first deployment.

- Linode spend is approved for the small maintenance host.
- Aegis is the agent on that Linode.
- RoboForge initially runs alone on the new bare-metal server.
- Install the latest published beta. Keep both new hosts on the beta channel.
- Samuel reports Daybreak approval. He manages that detail; it is not a build dependency.
- Haven, Arc and Cato stay where they are for this first deployment.
- Do not copy Haven's private state or switch its ingress for this stage.
- Later migration and Haven deletion remain separate stages.

The registry beta tag was 2026.11.5-beta.1 at the 6 November source check.
Resolve the beta tag again before installation. Record the exact installed version in the Deploy record.
Use the supported beta update channel after installation, not a fixed stable release or a custom updater.
Channel selection does not itself enable unattended installation or restart.

The existing tofu/work-gateway stack remains the single bare-metal owner.
No second bare-metal stack is needed for RoboForge's initial placement.

Read with: docs/plans/team-server-fit.md and docs/plans/team-server-handover.md (PR #836),
and testboxes/results-2026-11.md (PR #845).

The immediate delivery is:

    Aegis on small Linode -> deploys and repairs -> RoboForge alone on bare metal
    Haven: Arc and Cato stay in place until a later migration stage.

## Managed-domain target (Samuel, 8 November 2026)

The new RoboForge team server uses **team.arcforge.space**. Samuel chose .space
for managed-domain environments, account gateways and app work because .app was
unavailable. This choice changes only the new team service target, not a whole
zone, email identity or public identity provider.

The old team.arcforge.au Gateway stays operational while the new service is
built and accepted. Once the new service works, remaining functions will move
to other gateways. Do not assume a one-to-one move into RoboForge. No old-Gateway
retirement, Haven/Arc/Cato migration or DNS cutover is authorized by this choice.
The later migration outline below is historical, not a current execution plan.

The widget origin stays separate. team-widgets.arcforge.space is the source
recommendation, **not an approved selection**; widget_hostname remains required.
The existing accounts.arcforge.au issuer, staff email identities and Aegis/customer
origins stay unchanged. Team DNS/Zone Read permissions must name the arcforge.space
zone ID, not arcforge.au or all zones. Keep account-scoped permissions and
plan/apply custody bounded. The state bucket and approved spend stay unchanged.
See the [stack runbook](../../tofu/work-gateway/README.md).

## Order (Samuel, 04:44 UTC 6 November 2026)

"the instructions should have us set up the new maintenance server first. then we should get that new
maintenance server to deploy the new workstation" ... "why? proof it works".

1. **Bootstrap access, then maintenance gateway (#848).** Finish the bounded operator route first.
   The current #837 dispatcher does not admit OpenTofu or internal-host deployment.
   Add only the reviewed operations needed for this build.
   Use the existing authorized operator to bootstrap a new Linode beside Haven.
   Then enroll its separate machine identity and certificate principal.
   Do not require that host to create its own access. Do not change Haven.
2. **The maintenance gateway deploys the team box (#846).** It runs gates G1 to G5 itself, through
   prod-forge-gateway's operator commands. This proves the build route. The stopped-Gateway recovery drill separately proves repair.
3. **Initial acceptance.** RoboForge alone uses the team box. Aegis monitors the seven-day checks.
   Haven migration (#792) follows only as a later stage, not this first deployment.
4. **Later retirement.** Haven remains unchanged now. Its later deletion requires named authority.

The rule "provider writes only from prod-forge-gateway" stays: the maintenance gateway holds no
provider key. It signs in to prod-forge-gateway as its own operator account and runs only
reviewed dispatch operations for this scope. The interface is not a general shell.
Each request binds the target, source revision and allowed arguments.
An unconfirmed timeout is UNKNOWN, not a reason to resubmit a write.
#837 must land and pass live certificate checks before this path can serve the new host.

## Part 1: the box (#846)

| Item | Value |
|---|---|
| Owner | `tofu/work-gateway` (state bucket, Vultr service user `svc-work-gateway` and tag `tag:openclaw-gateway` already exist) |
| Name | `prod-arc-haven-02` (already in the stack, no clash with Haven) |
| Plan | `vbm-6c-32gb-amd`, AMD EPYC 4245P, 6 cores, 12 threads, 32 GB, 2 x 960 GB NVMe, US$295 a month (Samuel, 04:39 UTC 6 November 2026). Draft PR #797 already changes the stack default from the Intel `vbm-6c-32gb`. |
| Place, OS | Sydney, Ubuntu 26.04 LTS (`os_id` 2760, as #838 pins) |
| Billing | By the hour, bare metal too (Vultr ticket RGW-56LJV) |
| Sign-in | Existing Arc Forge application OIDC through Cloudflare Access, explicit staff emails, trusted-proxy; private infrastructure-admin realm stays tailnet-only. See [staff sign-in contract](staff-application-sign-in.md). |

### Disk layout (the guide's Optimal setup)

| Filesystem | Holds | Type | Mirror | Mount options |
|---|---|---|---|---|
| Root | OS, `~/.openclaw` (all state on one filesystem), service `TMPDIR` | ext4 | md RAID 1 | `noatime` |
| Worktrees | `/srv/openclaw-worktrees`, set as `worktreeRoot`, 4 GiB reserve | Btrfs on a separate mirrored block volume | RAID 1 below Btrfs, or native Btrfs raid1 | `noatime` |

Never state and worktrees on one Btrfs filesystem. Vultr does not document what `mdisk_mode = "raid1"`
does with the partitions. G1 records stable device identities, partition boundaries, free extents,
md members, boot layout and filesystem sizes before it selects a route.
Filesystem free space is not unallocated disk space.
Do not partition a whole-device md member. Prefer the simplest supported mirrored layout.
An NVMe label does not prove power-loss protection. G1 picks a route:

| Route | When | How |
|---|---|---|
| A | raid1 leaves free space on both drives | First boot (cloud-init) makes the separate worktree volume |
| B | raid1 uses the whole array for root | An Ubuntu autoinstall file in this repo, booted over Vultr iPXE (Legacy BIOS; Vultr may need a support ticket to turn iPXE on for bare metal) |
| C | Neither works | Write it up; Samuel chooses. `mdisk_mode = "none"` leaves the databases with no mirror |

### Code changes

- `tofu/work-gateway`: retains the sole bare-metal owner, plan variable and layout route from G1.
  The shared `tofu/modules/gateway-edge` owner now exists. Wire the later RoboForge edge
  through that module, with the same reviewed application OIDC/staff-only contract
  as Aegis; do not introduce another server owner. The widget renderer has a separate
  public empty shell, not a second UI Access app. RoboForge edge/runtime wiring remains
  a build gate; this identity repair does not claim it is implemented.
- `ansible/roles/openclaw-gateway`: an internal-host entry point (`hosts/`, not `customers/`) and a
  team-server profile: #834 `noatime`, #835 `worktreeRoot` with its check, `publicOrigin`,
  `mcp.apps.sandboxOrigin`, `gateway.controlUi.environment`, Docker sandbox with no network, service
  `TMPDIR` budget, `openclaw backup create --verify` to R2 every 6 hours with a restore test.
- Secrets through OpenBao only. Wazuh agent through `security-agent`.
- Alerts off the box (Grafana Cloud): md array degraded, Btrfs device errors, disk and metadata use,
  Gateway readiness, real turn failures. Vultr has no disk alert for bare metal.
- Pin the approved release in the host profile. Verify the serving process version.
  Resolve the latest published beta at deployment; the source check found 2026.11.5-beta.1.
  Keep the supported update channel set to beta. Do not inherit customer release 2026.10.9.
  Keep the lifecycle owner and installation separate from development checkouts.
  Apply service TMPDIR, memory and restore-space budgets to the actual service.
  Fail closed when the worktree mount is absent. Prove mount persistence after reboot.
  Never expose a Docker socket or host shell to ordinary coding sessions.

### Gates

| Gate | Proof | Spend | Needs Samuel |
|---|---|---|---|
| G0 | `tofu validate`, `tofu test` with fake providers, role checks | None | No |
| G1 | Record device identities, partition boundaries, free extents, md members and boot layout; select a safe layout | Confirm maximum probe exposure | Paid build and named delete approval + Deploy record |
| G2 | Run by the maintenance gateway: apply from prod-forge-gateway, then the role; `findmnt`, `mdadm --detail`, `btrfs device stats`, `openclaw config validate` | US$295 a month from here | Go + Deploy record |
| G3 | Representative internal concurrency, fsync p99, Gateway start, real managed worktree, reboot and missing-mount checks | None more | No |
| G4 | Fresh encrypted offsite restore on an isolated destination, with channels and schedules disabled | None more | No |
| G5 | Run by the maintenance gateway. Rebuild drill: delete the box, build again from main with no hand step, restore from R2, record the time | A few hours | Go for this named delete |
| G6 | #841 load test with the targets in `team-server-handover.md` section 3 | None more | No |

G5 runs before Haven's data moves in, so the drill loses nothing. It proves we can recreate the box.

## Part 2: later Haven migration (#792) — not the first deployment

The earlier migration direction remains historical context.
Samuel's 19:58 instruction places RoboForge alone on the new server initially.
Do not execute the following migration or retirement steps in the initial deployment.
Before any later cutover, verify its current authority and gates G0 to G5.

1. **Before:** G0 to G5 pass. Agree the interruption and data-loss limits.
   Build a migration manifest before the freeze.
   Include native state, agent roots, workspaces, protected auth, paired devices, custom skills,
   external plugin stores and dependencies, used repositories, unpublished commits and dirty worktrees.
   Include pending automation ownership and channel delivery state.
   Map recorded /home/deploy paths to the destination account deliberately.
   Reinstall pinned plugins through their supported owners.
   Prove destination R2 recovery with independently recoverable credentials and passphrase.
   A quiet time is picked (Arc and Cato stop for the cut-over). The new
   box's config, from code, has Samuel's decisions for the move: no `session.maintenance.maxDiskBytes`
   or `highWaterBytes` override (stock 10gb; "5 is stupidly small", 5 Nov), and
   `memory.search.sources = ["memory"]` (the restore loop fix, #791). A config copied from Haven must
   not bring back the 5gb budget or the `sessions` source.
2. **Freeze and copy:** stop new work on Haven, `openclaw backup create --verify`, copy to R2.
3. **Restore:** stage the backup on the new box, then activate it offline (the guide's restore rule).
   Cato's set-up (#556) and Arc's keys come from code and OpenBao, not from Haven's disk.
4. **Recall:** inspect the current Knowledge, Lossless and memory owners.
   Preserve their data and test recall. Do not start a second embedding migration without that check.
5. **Switch:** move the Cloudflare tunnel, Access door and DNS to the new box. Haven stays on, with
   its Gateway stopped, as the way back.
6. **Stabilise (7 days):** record successful probes, not only quiet alerts.
   Check authenticated UI access, two user profiles, role denial, a real agent continuation,
   recall, used nodes and channels, managed worktrees, memory/load and backups.
   Prove external alerts still arrive when the Gateway is unavailable.
   Re-prove affected checks after a fix.
7. **Way back before new writes:** start the unchanged Haven generation and return ingress.
   **After new writes:** stop both writers first. Capture the newest consistent state.
   Restore that generation onto compatible old-host storage before returning ingress.
   Reconcile scheduled jobs and delivery state before either host resumes.
   Never restart stale Haven merely because a newer backup exists.
   If this restore cannot complete, keep service stopped and recover forward.
   Preserve the pre-cutover archive separately.
8. **Done:** 7 days pass with every check green. Then Part 3 can delete Haven.

## Part 3: the maintenance gateway (#848)

| Item | Value |
|---|---|
| Job | "Monitor the main team gateway, watch for security events, breakage, and fix things that the box cannot fix itself when the user requests." One job. No heavy coding. |
| Box | A new Linode from code. Linode resizes a plan in place. Start with g6-standard-2 (4 GB, US$24 base plus US$5 enabled Backups per month). Spend approved by Samuel at 19:58 Adelaide. No comparative sweep blocks capacity |
| Code | The Linode host part of `tofu/modules/customer-gateway` (shared, not copied); tag `tag:maint-gateway` in `tofu/tailscale` |
| OpenClaw | Aegis only; latest published beta at installation; beta update channel. Record the serving version. Ubuntu security updates stay on |
| Model | Separate authorized model sign-in. Samuel manages Daybreak; its setup does not block this build. |
| Reach | Tailnet SSH to the team box as a limited user with a fixed command list: restart the Gateway, read logs, `openclaw doctor`, make a backup, stage a restore. Reads alerts from Grafana Cloud and events from Wazuh |
| Deploys | Tailnet SSH to prod-forge-gateway with its own machine identity, short-lived SSH certificate and restricted principal, through the reviewed fixed dispatcher. Builds and rebuilds of the team box go this way, each with a Deploy record |
| Not | No infrastructure-control key on the box. Scoped encrypted-backup storage access is separate. A hard reboot of the bare metal is a provider write: it goes through prod-forge-gateway or the Vultr console |

Order:

1. Build the maintenance gateway beside Haven after the operator prerequisite.
   Use one internal-host profile, not a fabricated customer identity.
   Use a narrow host-side adapter for fixed destinations and reviewed commands.
   Networkless sandbox shells cannot themselves supply SSH access.
   Deny arbitrary shell, general sudo, forwarding and infrastructure credentials.
   Scope restart to the actual service owner. Keep restore staging separate from activation.
2. It deploys the team box (Part 1, gates G1 to G5).
   Also stop the team Gateway and prove requested recovery through the maintenance host.
   A successful build alone does not prove repair.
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
- The maintenance Linode spend is approved. Do not ask for it again.
- Preserve existing Vultr spend limits and named deletion gates.
- Initial placement is Aegis on Linode and RoboForge alone on bare metal.
- Do not migrate Haven or retire it as part of the initial deployment.

## Current implementation boundary

The first source slice extracts tofu/modules/gateway-host and adds the encrypted
tofu/maintenance-gateway bootstrap stack. Explicit moved blocks preserve customer state addresses.
Customer names, resource settings and rendered first-boot behavior stay unchanged.
This stack is not in automatic apply.

The internal Aegis profile and entry point exist in source.
No tailnet grant, model sign-in, edge, runtime deployment, dispatcher extension or certificate enrollment
is active. Source checks create no provider resource.
The remaining work stays open on #848 and #846.

Before a paid build, complete stack registration, scoped credentials, tailnet policy, the internal-host
profile, edge access, bounded dispatch and independent source review.
G0 source proof is not production acceptance.

### Acceptance corrections

- G1 records partition free extents, not only filesystem free space. Confirm the paid exposure and named delete first.
- G2 proves the serving release, mount separation, reboot persistence and missing-mount refusal.
- G3 proves representative internal concurrency and one real managed worktree task.
- G4 restores a fresh encrypted offsite archive on an isolated destination, with channels and schedules disabled.
- The maintenance host must recover a deliberately stopped team Gateway on request.
- Seven green days require recorded probes. Re-prove affected checks after a repair.
- Confirm Vultr billing before promising a roughly US$1 probe. API hourly and monthly figures do not agree.
