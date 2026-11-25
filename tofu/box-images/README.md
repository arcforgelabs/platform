# tofu/box-images

Baked Vultr images for team cloud boxes (catalogue build `team-cloud`). The
plan, its open questions and its steps are in
[docs/plans/box-images.md](../../docs/plans/box-images.md). Not applied yet.

```text
stage test (one apply)
  vultr_firewall_group.image   no inbound rule
  vultr_instance.builder       small plan, stock Ubuntu 26.04, no SSH key,
                               user data = install, clean, power off
  time_sleep.builder           wait_builder (25 min)
  data builder_done            stops the apply unless the builder is off
  vultr_snapshot.image         the image
  vultr_instance.probe         VX1 from the snapshot; its own user data
                               checks the box, then powers it off
  time_sleep.probe             wait_probe (5 min)
  data probe_done              stops the apply unless the probe is off

stage keep (next commit)
  vultr_snapshot.image         only this stays
```

## What the image holds

The software that is the same on every box, at the pins of the
openclaw-gateway role (`ansible/roles/openclaw-gateway/defaults/main.yml`,
read by `main.tf`, so the two can never differ):

- The base packages of `tasks/base.yml` and the Homebrew requirements.
- Node from NodeSource and the GitHub command line tool, each only with its
  known signing key (`tasks/openclaw.yml`).
- OpenClaw at `openclaw_gateway_version`, installed by upstream's installer
  as the service user, with no onboarding.
- Homebrew at its pinned installer commit and checksum (`tasks/brew.yml`).
- The service user `openclaw` with uid 1001, as on a stock box, so the box's
  own admin user `arcforge` still gets uid 1000 at first boot.
- `/etc/arcforge/box-image`: the image name, the OpenClaw version and the
  build time.

It never holds a secret. The builder gets no SSH key, no tunnel, no tailnet
key and no user but root, and it has no inbound path. Before it powers off,
it removes the cloud-init state and logs, the machine ID, the SSH host keys,
shell history, apt lists and the journal. Each box from the image makes its
own host keys and machine ID and runs its own user data (the tunnel token).

The role still runs every task on a box from the image. An old image makes
a box slower, never wrong. The pinned OpenClaw plugins are not in the image
yet; add them when the task times show they are slow.

## The builder plan

A snapshot starts on any plan whose disk is the same size or larger. The
builder is `vc2-2c-4gb` (80 GB, about US$0.03 an hour) and the team cloud box
is VX1 (120 GB). A precondition stops a builder plan whose disk is larger
than `target_disk_gb`.

## Stages

Each stage change is its own reviewed pull request and Deploy record, with
Samuel's go.

1. `off` (default): plans nothing.
2. `test`: one apply makes the builder, waits, takes the snapshot, starts the
   probe and waits. Read the creation times that OpenTofu prints for
   `vultr_instance.builder` (stock start) and `vultr_instance.probe` (start
   from the image), and the `image` output (snapshot size). A builder or probe
   that does not power off stops the apply with its reason.
3. `keep`: removes the builder, the probe and the firewall group. The
   snapshot stays.

Cost of one test: under US$1 (the builder and the probe for under an hour
each, and the snapshot at US$0.05 per GB a month).

## Before the first apply

The stack is code only. The test sitting needs these, in one pull request
made just before it, so the long admission lists do not go stale:

- the state bucket (`tofu/bootstrap` `state_stacks`, `platform-order-setup`
  `STATE_BUCKETS`);
- the state key (`platform-stack-setup state-key box-images`); no Cloudflare
  key, because the stack uses only Vultr;
- the Vultr service users `svc-box-images` and `svc-box-images-read` in
  `tofu/vultr-identities`, with the snapshot rights the test needs;
- admission in `platform-tofu`, `platform-reviewed-plan`,
  `platform-reviewed-apply`, `platform-operator-command`, the operator
  sudoers and `scripts/gateway/lanes.toml`, and a tools release;
- the builder and probe labels in `tofu/estate/register.yaml`, so the estate
  plan knows them while they run.

## Test

```sh
tofu -chdir=tofu/box-images init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/box-images test
```

The plan tests use fake providers. They prove that stage off plans nothing,
that the builder gets no key and no secret and powers off as its last step,
that the snapshot waits for the builder to be off, that stage keep keeps the
snapshot only, and that a large builder disk is refused.
