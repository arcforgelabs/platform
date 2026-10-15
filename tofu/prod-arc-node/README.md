# prod-arc-node

The worker host for Arc (Security 5, platform#6). It takes over Arc's browser
and unattended shell work from the "X Forge" node on workstation-01-x-forge.
It runs a stock OpenClaw node host, a hidden X display and Chromium, and pairs
with Arc's Gateway on prod-arc-haven over the tailnet. It holds no secret
except its own node pairing identity. It does not take Ollama, the
workstation's files or its signed-in browser profile.

Linode 4GB (`g6-standard-2`: 2 shared vCPU, 4 GB memory, 80 GB disk) in
Sydney (`ap-southeast`), **US$24 a month** (Linode's public price list,
`api.linode.com/v4/linode/types`, read on 2026-10-15; Sydney has no regional
surcharge). The 2 GB plan (US$12) is too small: Chromium with a few tabs plus
the Node.js node host needs more than 2 GB. Linode is an approved supplier
already; this adds no supplier.

| Resource | What it is |
|---|---|
| `linode_instance.node` | Debian 13, Linode Disk Encryption on, no private IP, no public SSH key, no Linode backups (nothing on it is worth restoring) |
| `linode_firewall.node` | Inbound: drop everything. Outbound: open (apt, Tailscale, the Node.js and npm downloads, the web pages Arc opens). Attached through the instance's `firewall_id`, so it is in place at first boot |
| `tailscale_tailnet_key.join` | A single-use, pre-approved key tagged `tag:agent-node` that expires after one hour. The host uses it at first boot |

Debian, not Ubuntu: Debian ships Chromium as a real package from its signed
archive; Ubuntu 24.04 ships it only as a snap.

The stack builds the host and nothing inside it. At first boot, cloud-init
installs Tailscale and joins the tailnet as `tag:agent-node` with Tailscale
SSH. It first checks that the apt key's fingerprint is Tailscale's
(`2596A99EAAB33821893C0A79458CA832957F5868`); on a mismatch it installs
nothing. Ansible does the rest over the tailnet:
[`ansible/roles/agent-node`](../../ansible/roles/agent-node/README.md), which
also holds the pairing steps and the gate test.

## Network

| Direction | Allowed |
|---|---|
| Internet to the host | Nothing (Cloud Firewall) |
| Host to the internet | Everything (Arc's browser browses the web) |
| Host to the tailnet | `tag:openclaw-gateway` (prod-arc-haven) on tcp 443 only: the node dials the Gateway's Tailscale Serve endpoint |
| Tailnet to the host | Tailscale SSH: `tag:gateway` as root (Ansible), Samuel in check mode. Nothing else |

The tailnet policy change is in arcforgelabs/infrastructure,
`configs/tailscale/policy.hujson` (pull request linked from platform#6).
Haven needs no grant to the node: the node opens the connection, and the
Gateway sends browser and shell commands back over it.

## State and credentials

State: bucket `arcforge-platform-tfstate-prod-arc-node` (from `state_stacks`
in `tofu/bootstrap`), encrypted with this stack's own passphrase,
`secrets/tofu-state/prod-arc-node.sops.yaml`
(`platform-tofu new-state-key tofu/prod-arc-node`).

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. Mint every token at the gateway egress and
write it straight into its file.

| File | Names | Holds |
|---|---|---|
| `plan/prod-arc-node.env` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | R2 Bucket Item Read for this stack's bucket only |
| | `TF_VAR_linode_token` | Linode personal access token, `linodes:read_only firewall:read_only`, minted from `/etc/arcforge/secrets/linode-provisioner-token` |
| | `TF_VAR_tailscale_oauth_client` | Tailscale OAuth client, scope `auth_keys` read |
| `apply/prod-arc-node.env` | the same names | R2 Bucket Item Write for the bucket; Linode `linodes:read_write firewall:read_write` with a one-day expiry, revoked after the apply; Tailscale OAuth client, scope `auth_keys` write, tag `tag:agent-node` |

### Secrets in this state: class `main`

The state holds the join key, in `tailscale_tailnet_key.join` and in the
instance's user data. The key is single use and lives for one hour. The host
spends it at first boot, a few minutes after the apply. After that the state
holds no live secret. The plan keys can also list every Linode in the
account. So the stack is class `main` (gateway-runner README, Which job may
plan which stack; platform#56, #96): it is in `PLAN_STACKS_MAIN` and planned
only on a push to main, never with a pull request's code. It is not in
`APPLY_STACKS`: the apply runs from a root shell, because the Linode apply
token is minted for one day and revoked after it.

## Apply

Order matters. Every live step gets a deploy record issue (docs/tracking.md).

1. The tailnet policy change (`tag:agent-node`, its grant and its SSH rules)
   is applied first. It was written for infrastructure
   `configs/tailscale/policy.hujson` (arcforgelabs/infrastructure#410). Once
   the policy moves to `tofu/tailscale` here (platform#100), it is a
   pull request against `tofu/tailscale/policy.hujson`, applied on merge.
   The apply OAuth client below cannot be made before `tag:agent-node` is in
   the live policy: the console offers only tags that the policy defines.
2. Merge the `tofu/bootstrap` change that adds `prod-arc-node` to
   `state_stacks` (#93). Apply it on the gateway with a fresh bootstrap apply
   token, then revoke the token (tofu/bootstrap/README.md).
3. On the gateway: `platform-tofu new-state-key tofu/prod-arc-node`. Open a
   pull request with the encrypted file, merge it, and run the
   gateway-runner role again to install it.
4. On the gateway: mint the two R2 tokens (`scripts/cloudflare/mint-token`,
   as in tofu/tailscale/README.md, Credentials) into `plan/` and
   `apply/prod-arc-node.env`, and the read-only Linode plan token into
   `plan/prod-arc-node.env`.
5. **Samuel**, in the Tailscale admin console: create the two OAuth clients
   above, `platform-arc-node-plan` and `platform-arc-node-apply`. After each
   Copy, `scripts/tailscale/place-oauth-client --stack prod-arc-node
   plan|apply <client id>` moves the secret from the clipboard to the
   gateway as `TF_VAR_tailscale_oauth_client`. This is the one hand step:
   Tailscale makes OAuth clients only in the console.
6. Merge this pull request. The push to main plans the stack on the gateway
   (class `main`): `Plan: 3 to add`. Until steps 2 to 5 are done that plan
   fails, so do not merge before them.
7. From a root shell on the gateway, in a copy of merged main: mint the
   Linode apply token (one-day expiry) into `apply/prod-arc-node.env`, then
   `platform-tofu apply tofu/prod-arc-node`. Read the plan: the key, the
   firewall and the instance, nothing else. Then revoke the Linode apply
   token.
8. Run the role: `ansible/roles/agent-node/README.md`.

## Way back

The workstation's node stays installed and stopped for two weeks after the
gate passes. To go back: start `openclaw-agent-display` and `openclaw-node`
on the workstation, and set `gateway.nodes.browser.node` on Haven back to
`X Forge`. Then `platform-tofu tofu tofu/prod-arc-node destroy` removes the
host, the firewall and the join key, and Claw manager removes the node's
pairing on Haven (`openclaw nodes remove --node prod-arc-node`).
