# Baked images for customer boxes

Status: plan, 24 November 2026. Nothing is applied. The free build-speed
fixes are in #1772 (merged). The stack is in code: [tofu/box-images](../../tofu/box-images/README.md). Samuel chose "Fixes 1 to 3 plus a baked image" on
24 November 2026 (a separate design and test of a Vultr snapshot image job).

Explainer page (timings, ranked wins, security): https://claude.ai/artifact/WhxTpVDkdg7LbSH2Djw9XV

## Goal

A new team cloud box (catalogue build `team-cloud`) starts from a Vultr snapshot
that already holds the software that is the same on every box. Stage 8 of the
order runner then finds less to do. The role still runs every task, so a box from
an old image is slower, never wrong.

The goal is about 2 minutes less per build (estimate). The first build after
#1772 prints the slowest role tasks on its Deploy record. Use those numbers to
confirm the saving before step 4 below.

## What goes in the image, and what never does

| In the image (shared, no secret) | Never in the image (own to each box) |
|---|---|
| Ubuntu 26.04 base packages of `tasks/base.yml` (Docker, bubblewrap, Git, build tools) | The Cloudflare tunnel token (cloud-init user data) |
| Node and the GitHub command line tool, from their signed repositories (`tasks/openclaw.yml`) | The box's backup key, model router key and every OpenClaw secret |
| Homebrew at its pinned commit (`tasks/brew.yml`) | The gateway admin user's `authorized_keys` |
| The pinned OpenClaw release (`openclaw_gateway_version`, role defaults); plugins later | SSH host keys and `/etc/machine-id` (each box makes its own) |
| | `/var/lib/cloud` (cloud-init state and the user data copy) |
| | OpenClaw state, config, agents and logs |

The builder box gets **no secret at all**: no tunnel, no SSH key, no inbound
path. Its user data installs the shared software, cleans the disk and powers
the box off. So the snapshot cannot hold a secret, because the box never had one.

The clean-up before power-off, in this order:

1. `cloud-init clean --logs --seed --machine-id` (removes `/var/lib/cloud`, the
   logs and the machine ID).
2. Remove `/etc/ssh/ssh_host_*` (each box makes new host keys at first boot).
3. Remove `/root/.bash_history`, `/home/*/.bash_history`, the apt lists and
   `/tmp/*`; `journalctl --rotate --vacuum-time=1s`.
4. Write `/etc/arcforge/box-image` with the commit, the OpenClaw version and
   the build date (no secret), so the role can log which image a box came from.
5. `poweroff`.

## Shape

```text
reviewed main + openclaw-gateway role pins (defaults/main.yml)
   │
   ▼
tofu/box-images  (new stack, prod-forge-gateway only)
   ├─ vultr_instance.builder    stock Ubuntu 26.04, small plan vc2-2c-4gb (80 GB
   │                            disk, not larger than VX1's 120 GB), no SSH key,
   │                            firewall group with no inbound rule,
   │                            user data = install shared software, clean, power off
   ├─ time_sleep + check        the apply stops unless the builder is off
   ├─ vultr_snapshot.image      from the builder, after it is powered off
   └─ vultr_instance.probe      (test only) VX1 from the snapshot: times the start;
                                its own user data checks the box and powers it off
   │
   ▼
versions.yaml  box_images.team-cloud = <snapshot id>   (reviewed pull request)
   │
   ▼
tofu/modules/team-cloud  snapshot_id = image, else os_id   (ignore_changes keeps live boxes)
```

## Open questions (must be answered by the test)

- **Start time from a snapshot.** Vultr does not publish it. A slow start can
  cancel the gain. The probe in step 3 measures it next to a stock start.
- **cloud-init on a snapshot box.** The box's own user data (tunnel token) must
  still run at first boot. `cloud-init clean` before the snapshot should make it
  run as a new instance. The probe's own user data checks the box and powers
  it off; the apply stops unless the probe is off.
- **Service user rights.** Snapshot create and delete may need an ACL that
  `svc-customers` does not have. Check before step 2; any change goes through
  `tofu/vultr-identities`.
- **Image size.** The snapshot is billed on its compressed size, US$0.05 per GB
  a month. Expect about 5 to 10 GB: about US$0.25 to US$0.50 a month for one
  image. Keep two per build type (the newest and the one before it).

## Steps

Each step is a reviewed pull request. Each live step has its own Deploy record
and Samuel's go.

1. **Free fixes and task timing** (#1772). After its tools release and role run,
   read the slowest tasks on the next order's Deploy record.
2. **Stack set-up** (one sitting if batched): `tofu/box-images` in code with
   its plan tests (done); in one pull request just before the sitting: its state bucket in `tofu/bootstrap`; its state key and key
   files through `platform-stack-setup`; its Vultr service user in
   `tofu/vultr-identities` (the same ACLs as `svc-customers`, plus any snapshot
   right that step 2 finds).
3. **Test in Sydney** (one apply): builder, snapshot, probe. Read the creation
   times that OpenTofu prints for each resource, the probe's first-boot checks,
   and the snapshot size. Then remove the probe. Cost: under US$1 in total
   (two VX1 boxes for under an hour each, US$0.096 an hour, and the snapshot).
4. **Use the image** only when steps 1 and 3 show a real gain: `box_images` in
   `versions.yaml`, `snapshot_id` in `tofu/modules/team-cloud`, and the order
   runner's plan check accepts it. A new OpenClaw pin or a weekly patch run
   makes a new image through the same stack.

## Not in this plan

- A bare-metal team server (`tofu/modules/team-server`) cannot start from a
  snapshot. It keeps the stock image.
- A spare box that waits for an order. It costs about US$70.08 a month for each
  spare (VX1 Sydney) and still needs about 1.5 minutes for the box's own steps
  and the restore gate. Not now.
