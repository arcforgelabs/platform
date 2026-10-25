# Tailscale stack

The hosted arcforge.au tailnet: its policy file, DNS and settings, with
Tailscale's official provider. Moved here from arcforgelabs/infrastructure
`terraform/tailscale` (GitOps 3, platform#18). Merge is the deploy: a merged
pull request is applied by the gateway runner, with no hand step.

| Resource | What it holds |
|---|---|
| `tailscale_acl.policy` | The whole policy file, [`policy.hujson`](policy.hujson) |
| `tailscale_dns_configuration.tailnet` | MagicDNS, nameservers, search domains, split DNS |
| `tailscale_tailnet_settings.tailnet` | Device and user approval, key expiry, auto-updates, HTTPS, external tailnets |

Devices, tags on devices, routes and auth keys are not managed here. Do not
edit the policy, DNS or these settings in the admin console: the next apply
overwrites a console edit.

## Change the tailnet

1. Edit `policy.hujson` or `main.tf` on a branch and open a pull request.
2. The `plan` check plans this stack on the gateway runner. Read the diff in
   the job output. The `static` check also runs `test-policy.py`: the
   operator agent's grant is either absent or exactly the rotation window
   (moved from infrastructure `scripts/test-operator-agent-rotation.py`).
3. Merge. The `apply` job applies it on the gateway, then plans again, which
   must show no changes. The `record` job writes the deploy record issue and
   closes it.

Tailscale checks the policy and runs its `tests` section when the apply sets
the policy, not during the plan: provider 0.29.2 checks only the HuJSON
syntax at plan time. A failing test fails the apply job, and the tailnet
keeps its old policy. The deploy record stays open. Fix the policy in a new
pull request.

The network rules in infrastructure `docs/network.md` still apply: customer
hosts join only under the NET-002 quarantine contract, and every grant is by
tag and exact port.

## Class: `pull_request`

A pull request's plan runs that pull request's own code, with internet
access, holding this stack's state passphrase, its state and its plan keys
(gateway-runner README, Which job may plan which stack). So that class needs
all three to be harmless if they leak:

- **State:** the policy file, the DNS settings and the tailnet settings. All
  of it is in this repo, and someone who can open a pull request can already
  read the repo. No key, no device list, no auth key.
- **Plan keys:** this stack's state bucket, read only, and an OAuth client
  with read scopes only. A leaked read client can read the policy, DNS and
  settings, which are in git. It cannot change the tailnet or mint keys.
  **It can list the devices:** Tailscale requires `devices:core:read` and
  `devices:posture_attributes:read` with `policy_file:read` (Tailscale
  docs, Trust credentials, scopes table). So a pull request's code could
  read the device list: names, tailnet addresses, tags, operating system,
  posture attributes. No key. Keeping the class `pull_request` accepts
  that, because only people who can push to this private repo can open a
  pull request. Otherwise the stack becomes `main` and loses its plan
  before review (Samuel's decision, platform#18).
- **Write keys** (the OAuth client that can change the tailnet) are only in
  `apply/tailscale.env`. Only `platform-tofu apply-merged` reads them, after
  the gate checks that the job is the apply job of a push to main's head.
  No pull request's code ever runs with them.

So the class is `pull_request`, and every policy change gets its plan on the
pull request, before review. If this stack ever manages auth keys, OAuth
clients or anything whose value is secret, it lands in state and the stack
becomes `main`.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Holds | Made by |
|---|---|---|
| `plan/tailscale.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `mint-token mint platform-tailscale-plan --perm 'Workers R2 Storage Bucket Item Read' --bucket arcforge-platform-tfstate-tailscale --fields s3 ...` |
| | `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | OAuth client `platform-tailscale-plan`, scopes `policy_file:read`, `dns:read`, `feature_settings:read`, and the two that Tailscale requires with `policy_file:read`: `devices:core:read`, `devices:posture_attributes:read`. No tag. `scripts/tailscale/place-oauth-client plan <client id>` |
| `apply/tailscale.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | `mint-token mint platform-tailscale-apply --perm 'Workers R2 Storage Bucket Item Write' --bucket arcforge-platform-tfstate-tailscale --fields s3 ...` |
| | `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | OAuth client `platform-tailscale-apply`, scopes `policy_file`, `dns`, `feature_settings` (write), and the two that Tailscale requires with `policy_file`: `devices:core:read`, `devices:posture_attributes`. No tag. `scripts/tailscale/place-oauth-client apply <client id>` |

Mint the R2 tokens first, on the gateway, with the Cloudflare master token
on stdin and both of the gateway's addresses (tofu/bootstrap/README.md,
Credentials). `mint-token` writes the file; `place-oauth-client` appends the
client to it. The plan token, in full:

```bash
<master token> | scripts/cloudflare/mint-token mint platform-tailscale-plan \
  --perm 'Workers R2 Storage Bucket Item Read' --bucket arcforge-platform-tfstate-tailscale \
  --allow-ip 172.105.161.15/32 --allow-ip 2400:8907::2000:ffff:fe6b:2d67/128 \
  --fields s3 --env-file /etc/arcforge/secrets/platform/plan/tailscale.env
```

The apply token is the same with `platform-tailscale-apply`, `Item Write`
and `apply/tailscale.env`. `tofu/xforge-b2` uses the same four commands with
its own names and bucket.

Tailscale makes an OAuth client with fixed scopes only in the admin console
(Settings, Trust credentials). That is the one hand step: Samuel signs in,
generates each client, and clicks **Copy** next to its secret.
`place-oauth-client`, run on the workstation, reads the secret from the
clipboard and sends it over SSH stdin to the gateway (after the operator
account's sudo password, from Bitwarden). The gateway trades it for a token
and refuses a client whose scopes are not the ones in the table above (a
plan client must hold read scopes only). Then it writes the file, and the
script clears the clipboard. `--copied` skips the Enter prompt when
the secret is on the clipboard already. `--stack prod-arc-node` places the
`tofu/prod-arc-node` clients the same way (that stack's README).
Nothing is pasted or printed. The old client `Tailscale | terraform-oauth`
(Bitwarden, used by infrastructure `tf.sh` from the workstation) is revoked
in the console after the gate below passes.

State: bucket `arcforge-platform-tfstate-tailscale` (from `state_stacks` in
`tofu/bootstrap`), encrypted with this stack's own passphrase,
`secrets/tofu-state/tailscale.sops.yaml` (`platform-tofu new-state-key
tofu/tailscale`).

## Move the state

The state is now a plain local file, `terraform/tailscale/terraform.tfstate`,
in the Linux clone of arcforgelabs/infrastructure on workstation-01. It moves
once, from that file to this stack's R2 bucket, encrypted on the way in. The
resource addresses are the same as in infrastructure, so no `moved` block is
needed, and the `import` blocks are no-ops once the state is in. Nobody reads
or prints the state: it goes from file to file over SSH stdin, and
`tofu state push` encrypts it with this stack's passphrase as it writes it.

Before: the bucket exists, the passphrase is merged and installed by the
role, and both key files above are on the gateway. From this point on, do not
run infrastructure `terraform/tailscale/tf.sh` or
`servers/operator-agent/prepare.sh`: a second state could roll back changes
made from the other.

1. On workstation-01, copy the file to the gateway (root only, 0600):

   ```bash
   { bitwarden-guard get password 'prod-forge-gateway samuel sudo'; echo; cat ~/repos/infrastructure/terraform/tailscale/terraform.tfstate; } |
     ssh prod-forge-gateway "sudo -k -S -p '' sh -c 'install -d -m 0700 -o root -g root /root/state-migration && install -m 0600 -o root -g root /dev/stdin /root/state-migration/tailscale.tfstate'"
   ```

2. On the gateway, in a root shell, in a copy of this pull request's head
   commit (or of merged main):

   ```bash
   platform-tofu tofu tofu/tailscale init -input=false -lockfile=readonly
   platform-tofu tofu tofu/tailscale state list            # must print nothing: the bucket is empty
   platform-tofu tofu tofu/tailscale state push /root/state-migration/tailscale.tfstate
   platform-tofu tofu tofu/tailscale state list            # the three addresses in the table above
   platform-tofu tofu tofu/tailscale plan -input=false -detailed-exitcode
   ```

   The plan must say `No changes.` and exit 0. `state push` reads the old
   file as unencrypted and writes it to R2 encrypted. It refuses if the
   bucket already holds a state with another lineage.

3. Delete the gateway's copy: `shred -u /root/state-migration/tailscale.tfstate`.
   Keep the workstation's file until the gate passes (Way back).

If the plan is not empty, the tailnet changed after the last apply from the
workstation, or the copied file is stale. Do not apply. Compare the diff with
the console, fix `policy.hujson` or `main.tf` in a pull request, and plan
again.

If the old file is lost, rebuild the state by import instead: skip steps 1
and 3, and run `platform-tofu apply tofu/tailscale`. The plan must show
`3 to import` and no change. Then plan again: `No changes.`

## Gate test (platform#18)

A policy change goes pull request, plan, merge, apply, with no hand step, and
the plan after the apply shows no changes. The change: the comment at the
top of `policy.hujson` still says the file is applied by
`terraform/tailscale` with `./tf.sh`. Rewrite it to say it is applied by this
stack on merge. A comment is part of the policy file that Tailscale stores,
so it is a real policy change, and it changes no rule.

1. Open a pull request that changes only that comment.
2. Its `plan` check, `tofu/tailscale`: `~ resource "tailscale_acl" "policy"`,
   updated in place, and `Plan: 0 to add, 1 to change, 0 to destroy.`
   Nothing else. `tofu/bootstrap` and `tofu/github` as before.
3. Merge it. On the push to main: the `plan` job plans `tofu/xforge-b2`
   (`No changes.`); the `apply` job applies `tofu/tailscale`
   (`Apply complete! Resources: 0 added, 1 changed, 0 destroyed.`), then
   prints `applied, and the plan after the apply shows no changes`. For
   `tofu/xforge-b2` it prints `no changes, nothing applied`.
4. The `record` job opens `Deploy: tofu/tailscale — <title>` and closes it.
5. Open any later pull request: `tofu/tailscale` plans `No changes.`

The gate passes when steps 2 to 5 hold, with no command run by hand. Record
the run and the deploy record issue in platform#18.

## Way back

Until the gate passes, the old stack and its local state stay in
arcforgelabs/infrastructure, unused. To go back: remove `tofu/tailscale` from
`APPLY_STACKS` and `PLAN_STACKS` and from the role's lists (pull request), run
the role, and use infrastructure `tf.sh` with its local state again. If an
apply ran here first, plan there before any apply: its state is older.

After the gate passes, the infrastructure pull request deletes the old stack
and its docs. The workstation's state file is then deleted by hand.

## Not proven yet

- That `feature_settings:read` is enough to refresh
  `tailscale_tailnet_settings`, `https_enabled` included (Tailscale's scopes
  table maps the settings endpoint to `feature_settings`). The first plan on
  the gateway shows it.

  **If the first plan fails on a scope, do not widen the plan client to
  `all:read`.** `all:read` can read every device, user and key in the
  tailnet. A pull request's plan runs its own code with this client, so that
  would leak them, and the stack would have to become `main`. Add only the
  one read scope the error names, and record it in the table above.
- That `tofu state push` into the encrypted R2 backend works first time, as
  the code says it should (OpenTofu 1.13.1 reads the pushed file without
  encryption and writes with it).
