# prod-forge-gateway

For the new bounded WIN11-BARE build, use [replacement](replacement/README.md).
The root in this directory owns the OLD live VPS. Do not use it for that build.
The historical swap below is not the new procedure.

The admin hub, built from code. It replaces the
hand-built Linode 95292482 (made 8 Aug 2025, never rebuilt). Samuel chose a
fresh build on 26 Oct 2026: no old data comes across, every key is made new,
then the old host is destroyed.

```text
old prod-forge-gateway ──platform-tofu apply──> Linode + firewall + join key
          │                                         │ first boot (cloud-init)
          └──ssh (deploy key, tailnet)──> prod-forge-gateway-next ──joins──> tailnet (tag:gateway)
                  ansible gateway-runner role       │
                                                    └─ new keys, one plan, one apply ──> old host destroyed
```

| Resource | What it is |
|---|---|
| `linode_instance.gateway` | Linode 4GB, Sydney, Ubuntu 26.04, no Linode backups (they would copy every key out of our hands) |
| `linode_firewall.gateway` | Inbound: drop everything. Outbound: open. Attached at create time |
| `tailscale_tailnet_key.join` | Single use, pre-approved, `tag:gateway`, one hour |

## What first boot does

`cloud-init.yaml.tftpl`, nothing else:

1. nftables: accept only loopback, replies, Tailscale's UDP port, and on
   `tailscale0` only tcp 2222.
2. sshd: key only, port 2222 (as on the old host and the customer boxes). Root accepts only the old gateway's deploy key
   (`TF_VAR_gateway_ssh_public_key`), for the Ansible run.
3. Tailscale, after the apt key fingerprint check, as `tag:gateway`. **No
   `--ssh`**: one SSH door, OpenSSH on the tailnet (security#11, #194).
4. No Docker. The old host's Docker is root by another name.

What it does **not** keep from the old host: LiteLLM, Caddy and its routes,
the customer WireGuard edge, the alert receiver, the old console and its
database, `/root/platform-main-*`. Each is retired (docs/plans/hand-built-migration.md).

## Swap

Each live step has a journal. Agents run them; Samuel approves.

| # | Who | Step |
|---|---|---|
| 1 | Agent | This pull request merges. Apply `tofu/bootstrap` on the old gateway for the new state bucket. `platform-tofu new-state-key tofu/prod-forge-gateway`, merge the SOPS file |
| 2 | Agent | On the old gateway: `ssh-keygen -t ed25519 -N '' -f /root/.ssh/gateway-next-deploy`. Write `apply/prod-forge-gateway.env`: `TF_VAR_linode_token` (Linodes and firewalls write), `TAILSCALE_OAUTH_CLIENT_ID`/`_SECRET` (auth_keys for `tag:gateway`), `TF_VAR_gateway_ssh_public_key` |
| 3 | Agent | `platform-tofu apply tofu/prod-forge-gateway <main commit>` on the old gateway. The host is `prod-forge-gateway-next` |
| 3a | Agent (thread "Plan Cloudflare edge for accounts system", #191) | **Add** the new host's addresses to the IP filter on the Cloudflare `arc-forge-master` token, run from the old host. Keep the old host's addresses for now. Step 5 mints Cloudflare keys from the new host, so this must come first (master order, #215) |
| 4 | Agent | `ansible-playbook playbooks/gateway-runner.yml -e target=prod-forge-gateway-next`, with `platform_operators` set (the role's defaults) |
| 5 | Agent + **Samuel** | Make every key new on the new host, never copied: a new SOPS age key (new recipient PR), new state passphrases, Cloudflare keys by the mint script, new Linode and Vultr tokens. Samuel makes the two Tailscale clients and the GitHub App key in the consoles |
| 6 | Agent | Prove one plan (a pull request) and one apply (a merge) on the new runner. Stop the old runner |
| 6a | Agent (thread "Plan Cloudflare edge for accounts system", #191) | Prove a token call from the new host. Then **remove** the old host's addresses from the `arc-forge-master` filter (and `arc-forge-admin`'s, if it has one), before step 7 |
| 7 | **Samuel's order** | Destroy the old host and its disk. Revoke every old key. Remove the old gateway's deploy key (`gateway-next-deploy`) from root's `authorized_keys` on the new host: from then on the role runs there with `sudo platform-role-self <main commit>`. This cannot be undone |
| 8 | Agent | Rename: `label = "prod-forge-gateway"` (Linode updates the label in place), `tailscale set --hostname=prod-forge-gateway`, inventory and register entries. Remove the temporary rules: the `tag:gateway` to `tag:gateway` tcp:2222 grant (#228) and the workstation's temporary gateway allow rules (#150) |

Done (27 Oct 2026, #215): all eight steps. journals #223, #225, #236,
#247 and #292. The old host (Linode 95292482) was deleted on 27 Oct 2026 under
#292, and this host now has the plain name `prod-forge-gateway`
(`tofu/estate/register.yaml`). The table above is the record of the swap, not
open work.

## Operators

The gateway-runner role makes one account per entry in `platform_operators`,
with one SSH key and sudo for `platform-tofu plan`, `apply`,
`destroy-target`, `new-state-key` and `list-outputs`, and the key mint
scripts, and nothing else
(`templates/sudoers-operators.j2`). A root plan runs the code in the caller's
checkout with that stack's keys, so an operator is trusted like root for those
keys. Samuel names the operators. Today (#1106): `samuel`, with a key held on
his YubiKey (PIN and touch for each sign-in), and `forge-agent`, for the
workstation-01 agents.

## State change receipts

The normal approved `platform-tofu apply tofu/prod-forge-gateway` and the
existing targeted destroy route can capture a new state generation while
holding the existing stack lock.
The capture ID appears in the deployment output before the apply. On success,
the helper checks the R2 ETag, decrypts the snapshot locally to verify its
lineage and serial, and archives the encrypted bytes. It writes a JSON receipt
only after reading back the exact archived bytes. The receipt ties the SHA-256,
lineage, serial and archive key to the reviewed commit and capture ID.
An unchanged state produces no archive objects.

The archive is a dedicated private R2 bucket,
`arcforge-platform-gateway-state-recovery`. Enabling capture requires a
separately reviewed Deploy to provision the bucket with retention covering
both `states/` and `receipts/`, place a bucket-scoped object writer at
`/etc/arcforge/secrets/platform/gateway-state-receipt.json` (root-owned
0600 JSON with `access_key_id` and `secret_access_key`), and arrange
independent read-only access for the designated recovery holder. The writer
and read-only access are separate from the state decryption custody. Verify
retention, scope and recovery access before placing the writer file. Without
that file, capture stays off. Use the next independently approved state
change for live proof.

The receipt and ciphertext use create-only writes and exact readback.
The receipt records the generation observed immediately after the successful
command under the gateway stack lock. This lock serializes this gateway's
approved writes. Attribution to the command relies on keeping other writers
out of this backend.
From an independent workstation, retrieve the receipt and its archive key
using the read-only grant. Match the ciphertext SHA-256 and the decrypted
lineage and serial against the receipt. This proves access to a retained
generation. The separate writer-fencing proof remains on #2059.

If an apply or capture stops partway, the pending directory
`/var/lib/platform-tofu-applied/gateway-state-receipt` holds further
approved writes to this stack. The gateway owner should correlate its capture ID and reviewed
commit with the original deploy journal. If a `captured/` bundle exists,
the installed root-only helper accepts `publish-pending`. It takes the
same stack lock and republishes only that bundle, including after a lost
write reply. There is no operator command for this action. The activation
Deploy must identify an approved owner route for reconciliation. If only
the intent exists, preserve it and establish the
original apply outcome and exact state identity through #2059 before
clearing the hold. An uncertain apply cannot produce a successful receipt.

## Tests

Offline, with fake providers:

```bash
cd tofu/prod-forge-gateway
tofu init -backend=false -input=false
tofu test
```

They check the label, the image, no backups, the firewall, the join key, one
SSH door and no Docker at first boot, and that other labels and non-ed25519
keys are refused.

Run the receipt tests from the repository root with
`python3 -BI ansible/roles/gateway-runner/tests/test-gateway-state-receipt.py`.
For the S3 integration case, start [Wrangler in local-only mode](https://developers.cloudflare.com/r2/local-development/#serve-buckets-over-the-s3-api)
on `127.0.0.1:53174` with disposable buckets `fixture-gateway-state` and
`fixture-gateway-recovery`. For both bindings, use a local S3 access key
of 32 ones and secret key of 64 twos. Set `RECEIPT_FIXTURE_TOFU` to the
absolute path of OpenTofu 1.13.1 and rerun the tests. The fixture uses
`state push` only on the temporary local backend to produce encrypted test
bytes, then exercises conditional operations against the local R2 service.
