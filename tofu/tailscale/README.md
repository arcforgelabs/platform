# Tailscale stack

The hosted arcforge.au tailnet: its policy file, DNS and settings, with
Tailscale's official provider. Moved here from arcforgelabs/infrastructure
`terraform/tailscale` (GitOps 3, platform#18). Merge is the deploy: a merged
pull request is applied by the gateway runner, with no hand step.

| Resource | What it holds |
|---|---|
| `tailscale_acl.policy` | The whole policy file, [`policy.hujson`](policy.hujson) |
| `tailscale_dns_configuration.tailnet` | MagicDNS, nameservers, search domains, split DNS |
| `tailscale_tailnet_settings.tailnet` | Device and user approval, key expiry, auto-updates, external tailnets, console lock on the policy file. Network flow logs and HTTPS are set by an Owner in the admin console (the API refuses both) |
| `tailscale_device_tags.workstation` | Tags on the operator workstations in [`devices.yaml`](devices.yaml) ([docs/workstations.md](../../docs/workstations.md)). Needs `devices:core` (write) on the apply client. The policy applies first, so a new tag owner is live before the retag. The apply client may add or remove only tags that `tag:tailscale-apply` owns, so a device's old tags must list it too. A tag leaves `tagOwners` only in a later pull request, after no device holds it |

Other devices' tags, routes and auth keys are not managed here. Do not
edit the policy, DNS or these settings in the admin console: the next apply
overwrites a console edit.

## Change the tailnet

1. Edit `policy.hujson` or `main.tf` on a branch and open a pull request.
2. The `plan` check plans this stack on the gateway runner. Read the diff in
   the job output. The `static` check also runs `test-policy.py`: one SSH
   door per box (`docs/ssh-exceptions.md`), one role tag per box
   (`docs/tag-exceptions.md`), and no agent tag on the tailnet.
3. Merge. The `apply` job applies it on the gateway, then plans again, which
   must show no changes. The `record` job writes the deploy record issue and
   closes it.

The plan runs `validate-policy.py` through an external data source. It calls
`POST /api/v2/tailnet/-/acl/validate` with the proposed policy. Tailscale checks
the policy and its `tests` section without applying it. A failed test, denied
request or API failure stops the plan. HTTP 200 alone does not mean success:
Tailscale also returns failed tests in an HTTP 200 response. Only an empty
body or `{}` passes. Warnings also stop the plan for review. The script uses
the existing OAuth client without requesting scopes. Tokens stay in memory, not OpenTofu state
or output. The result contains only the validated policy SHA-256.

The existing read-only plan client can call this endpoint (platform#560).
No workflow, runner installation or credential change is required. The apply
also validates the policy, then Tailscale checks it again when it sets the
policy. No validation call changes the live policy.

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
| | `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | OAuth client `platform-tailscale-apply`, scopes `policy_file`, `dns`, `feature_settings`, `devices:core` and `devices:posture_attributes` (all write), tag `tag:tailscale-apply`. A client can set only the tags that its own tag owns, so `tag:workstation` and `tag:remote-desktop` list `tag:tailscale-apply` as an owner; with no tag the device-tag apply fails with 400 (Deploy #267). Place with `scripts/gateway/place-copied` (#257) |

Mint the R2 tokens first, on the gateway, with the Cloudflare master token
on stdin and the gateway's public addresses (tofu/bootstrap/README.md,
Credentials). `mint-token` writes the file; `place-oauth-client` appends the
client to it. The plan token, in full (IPv4 from code; add a `/128` for the
host's public IPv6 when Cloudflare is reached over IPv6 — see that README):

```bash
<master token> | scripts/cloudflare/mint-token mint platform-tailscale-plan \
  --perm 'Workers R2 Storage Bucket Item Read' --bucket arcforge-platform-tfstate-tailscale \
  --allow-ip 194.195.127.214/32 \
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
Nothing is pasted or printed. On prod-forge-gateway the apply client
since 27 October 2026 is `ky2airEYGz11CNTRL` (tag `tag:tailscale-apply`; it
replaced the untagged step 2.1 client `knDFzur7Dw11CNTRL`, deleted that day).
Tailscale also grants `devices:core:read` with `devices:core`, so the
granted list that `place-copied --scopes` compares has six scopes. The
25 October 2026 clients `koxMeJ1bFc11CNTRL` (plan) and `khWs2NoQUq11CNTRL`
(apply) serve the old gateway and go at the clean-up sitting (#215). The
clients before them were revoked on 25 October: `Tailscale | terraform-oauth`
(used by infrastructure `tf.sh`), and two other clients that are not replaced.

State: bucket `arcforge-platform-tfstate-tailscale` (from `state_stacks` in
`tofu/bootstrap`), encrypted with this stack's own passphrase,
`secrets/tofu-state/tailscale.sops.yaml` (`platform-tofu new-state-key
tofu/tailscale`).

## Cutover record (25 October 2026)

Done. The state moved once, from the local file in the workstation's clone
of arcforgelabs/infrastructure to this stack's R2 bucket, with `tofu state
push`. The plan after the push said `No changes.` The gateway's copy of the
file was shredded.

| Step | Result | Record |
|---|---|---|
| Merge | pull request #100, commit `6cfb5c4` | platform#18 |
| Role run (installs the stack lists and `platform-tofu`) | `ok=102 changed=3 failed=0` | Deploy #141 |
| First apply on merge | applied, the plan after it shows no changes | Deploy #142 |
| Gate test: a comment-only policy change | plan `1 to change`, applied on merge, record closed | #143, Deploy #144 |
| Gate step 5: a later pull request plans `No changes.` | passed after the R2 state keys were minted again | #145 |

If the state is ever lost, rebuild it by import: run `platform-tofu apply
tofu/tailscale`. The plan must show `3 to import` and no change. Then plan
again: `No changes.`

## Gate test (platform#18): passed 25 October 2026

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

The gate passed, so this stack is the only home of the tailnet policy. The
old `terraform/tailscale` stack in arcforgelabs/infrastructure is removed by
infrastructure pull request #411, and the workstation's state file is
shredded. Do not run infrastructure `tf.sh` for the tailnet again: its
client is revoked.

To undo one change, revert its pull request. The revert is applied on merge
like any other change.

## Proven at the cutover

- `feature_settings:read` is enough to refresh `tailscale_tailnet_settings`,
  `https_enabled` included. The plan client holds read scopes only.
- `tofu state push` into the encrypted R2 backend worked first time.
- `https_enabled` was `false` at the cutover. Since platform#182 HTTPS is on,
  set by an Owner in the admin console, because the API refused the write
  from the apply client. This stack no longer manages it (main.tf says why).

Never widen the plan client to `all:read`. It can read every device, user
and key in the tailnet, and a pull request's plan runs its own code with
this client. If a later plan fails on a scope, add only the one read scope
the error names, and record it in the Credentials table.
