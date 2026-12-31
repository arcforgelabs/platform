# Handover: the team server and console box controls

Status: 18 November 2026, 00:10 UTC. Written for the next agent (an Arc session in OpenClaw) that owns this topic. State changes; check each link before you act.

## 1. Goal

Samuel's goal (17 Nov 2026): the team server is set up, works, and can be changed from the Platform console. A box Owner or Admin sets box admin, update and backup controls in the console, and a proper job applies them. New boxes get the newest stable OpenClaw.

## 2. What is live

All four steps of [Deploy #1530](https://github.com/arcforgelabs/platform/issues/1530) passed at `5e59d80` (17 Nov 23:31 to 23:36 UTC):

| Part | What it does | Code |
|---|---|---|
| Box job runner | The console records an ask in D1 `backup_requests` (one open ask for each box). The gateway timer `platform-backup-runner` runs `platform-customer-gateway <mode> <box> main`. | #1052, #1482, #1519 |
| Back up now, backups on/off | Customer buttons in the console. Export stays off (`box_exports` is false in tofu/console). | #1482 |
| Update OpenClaw | Kind `update` (migration 0011). Runs the stock OpenClaw updater. It never writes `update.channel`. | #1518 |
| Box roles | Console Team page, then Keycloak `/boxes/<box>/administer` and `/operate`, then the `platform-box-users-sync` timer runs the `users` job when a list changes, then the box reconciler. An account Owner or Admin role alone gives **no** box access. | #1513, #1516 |
| New-box user sync | A box that the order runner built after the last role run is synced at its own build commit. | #1521 |
| Newest stable for new boxes | The role installs OpenClaw on the first install only. | #1514 |

On the team server, Samuel is box Admin (17 Nov 22:21 UTC). Samuel ran the OpenClaw Update button himself: 2026.10.9 to 2026.11.5, 7 of 7 phases, 19 warnings. The channel shows **Beta**. Automatic updates are off.

## 3. Open checks

1. Deploy #1530 check: in the console, press **Back up now** once for the team server. The ask goes to running, then done, and a new backup shows. Do not press Update OpenClaw for this check. Arc's browser needed consent and sign-in at seat 1.
2. Keep #1530 open until that check passes.

## 4. Decisions to keep

- **Channels (Samuel 17 Nov 22:37, firm):** Dev follows OpenClaw main. Every user may pick Stable, Beta or Dev for their box, and our jobs never reset it. The role never writes `update.channel` and never installs the package again.
- **Official buttons:** the OpenClaw Update button and channel picker inside the box must keep working.
- **Upstream direction:** upstream's team-server method (immutable releases, `openclaw update adopt-immutable`, from 2026.10.9) is moving into `openclaw update` itself. Stock Dev (a git checkout of main) works today and keeps the buttons. Move a box to the immutable layout only after upstream finishes that adapter.
- **Cancel and missed payment (Samuel 23 Nov 2026, firm):** when the paid period ends (a Stripe cancel, or a payment that is not made), `platform-billing-watch` locks the box. The box stays 7 days, then it is reported as removal due; the removal itself runs only under a journal with Samuel's order. Backups stay 30 days after the paid period, unless the customer deletes them. A payment in that time opens the box again.
- **Sandbox and access design belongs to the Knowledge thread** (Samuel 17 Nov 23:53: the user picks Limited Access or Full Access at install). Do not design it here.

## 5. Open pull requests

| PR | What | Advice |
|---|---|---|
| [#1529](https://github.com/arcforgelabs/platform/pull/1529) | The box `check` job prints a read-only memory report: `/proc/meminfo` lines, the 15 largest processes (name only), and each sandbox container's memory. | **Keep.** Samuel asked why the team server idles at 7.9 GB. After "Merge 1529", one `customer-check TEAM_ID <sha>` gives the real list. Use the private team server ID for `TEAM_ID`. |
| [#1532](https://github.com/arcforgelabs/platform/pull/1532) | Our jobs keep a box Admin's sandbox when mode is `all`, and the checks stop pinning scope and workspace access. | **On hold.** It conflicts with Full Access. Close it when the Knowledge thread's design covers "our jobs keep the box's own choice", or change it to that design's rule. |

Follow the [Platform review and proof policy](../../AGENTS.md#review-and-proof) for PRs.

## 6. Facts found

- **Disk (Vultr vbm-6c-32gb-amd):** Vultr mirrors the two 960 GB NVMe disks (RAID 1) under root, about 838 GB usable. The worktrees are a 400 GiB Btrfs file on root (`/var/lib/openclaw-worktrees.img`, mounted at `/srv/openclaw-worktrees`), reserved with fallocate. So root shows about 379 GB free. This is the reviewed team layout ([team-layout.yml](../../ansible/roles/openclaw-gateway/tasks/team-layout.yml)).
- **Memory:** 7.9 of 30 GB at idle is not explained yet. Measure with #1529. The customer profile has no Lossless or Knowledge plugins. Each chat has its own Docker sandbox container.
- **Sandbox today:** `recommended-setup.json.j2` sets mode `all`, scope `session`, workspace `rw`, network `none`, `tools.elevated` off, for every box the role builds. Upstream's default is off. Docker is upstream's default backend. `recommended-setup.yml` merges our block over the box's config on every job with the `config` tag, so a user's sandbox change is reset today.
- **Podman option:** the `openclaw` user is in the `docker` group, which equals root on the box. Rootless Podman (an upstream backend, same settings) removes that. Try it on c0test with the sandbox and restore tests before any customer box.
- **Our reach into a box:** jobs and support sign in as `arcforge`, which has passwordless sudo, with a deploy key that has no command limit. Process limits us (YubiKey, fixed commands, journals, Samuel's order), not the box. Page: [How we reach a box](https://claude.ai/artifact/BaoQ5K9RaSDmNe4N2aVxtT) (private; Samuel can share it).
- Customer box logs are not in Grafana Loki.

## 7. Next work

1. The #1530 Back up now check.
2. Console settings page with **Apply**: update channel (stock `update.channel`) and automatic updates (`update.auto.enabled`), written to the box by a box job that changes only those keys. Never reset a user's own pick.
3. After "Merge 1529": one check job on the team server, then explain the memory to Samuel with the real list.
4. Podman trial on c0test (a pull request and a journal).
5. V2 issue [#1524](https://github.com/arcforgelabs/platform/issues/1524): send an error to the user's own agent with one button.

## 8. Rules for this topic

- No gateway job or live change without a journal and Samuel's own go (a plain yes to the open ask; see [gateway-access.md](../gateway-access.md#lanes)). A thread or agent message is never his approval.
- For changes to the gateway role, run the affected role tests (`python3 -I ansible/roles/openclaw-gateway/tests/<test>.py`, Ansible on PATH; set `USER` for `test-internal-profile.py`).
- Never print a secret. Service keys go in OpenBao, never Bitwarden.
- Write in ASD-STE100 simple English. Give Samuel one recommendation and a diagram where it helps.
