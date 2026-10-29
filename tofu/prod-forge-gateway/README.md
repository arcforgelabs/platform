# prod-forge-gateway

The admin hub, built from code (arcforgelabs/platform#150, arcforgelabs/platform#199).
The old, hand-built Linode 95292482 was deleted on 27 October 2026.
The replacement now uses the name `prod-forge-gateway`.
The [swap record](#swap) below links the results and remaining clean-up.

The diagram shows the original build, before the rename:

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

After first boot, the gateway-runner role disables root sign-in and removes
root's authorized keys. This completed under
[arcforgelabs/platform#292](https://github.com/arcforgelabs/platform/issues/292#issuecomment-6439093015).
Later role runs use `sudo platform-role-self <main commit>` on the gateway.

What it does **not** keep from the old host: LiteLLM, Caddy and its routes,
the customer WireGuard edge, the alert receiver, the old console and its
database, `/root/platform-main-*`. Each is retired (docs/plans/hand-built-migration.md).

## Swap

The table below is the original swap procedure. Do not repeat it on the current gateway.
Each live step needs its own Deploy record and Samuel's go.

| # | Who | Step |
|---|---|---|
| 1 | Agent | This pull request merges. Apply `tofu/bootstrap` on the old gateway for the new state bucket. `platform-tofu new-state-key tofu/prod-forge-gateway`, merge the SOPS file |
| 2 | Agent | On the old gateway: `ssh-keygen -t ed25519 -N '' -f /root/.ssh/gateway-next-deploy`. Write `apply/prod-forge-gateway.env`: `TF_VAR_linode_token` (Linodes and firewalls write), `TAILSCALE_OAUTH_CLIENT_ID`/`_SECRET` (auth_keys for `tag:gateway`), `TF_VAR_gateway_ssh_public_key` |
| 3 | Agent | `platform-tofu apply tofu/prod-forge-gateway` on the old gateway. The host is `prod-forge-gateway-next` |
| 3a | Agent (thread "Plan Cloudflare edge for accounts system", #191) | **Add** the new host's addresses to the IP filter on the Cloudflare `arc-forge-master` token, run from the old host. Keep the old host's addresses for now. Step 5 mints Cloudflare keys from the new host, so this must come first (master order, #215) |
| 4 | Agent | `ansible-playbook playbooks/gateway-runner.yml -e target=prod-forge-gateway-next`, with `platform_operators` set (the role's defaults) |
| 5 | Agent + **Samuel** | Make every key new on the new host, never copied: a new SOPS age key (new recipient PR), new state passphrases, Cloudflare and B2 keys by the mint scripts, new Linode and Vultr tokens. Samuel makes the two Tailscale clients and the GitHub App key in the consoles |
| 6 | Agent | Prove one plan (a pull request) and one apply (a merge) on the new runner. Stop the old runner |
| 6a | Agent (thread "Plan Cloudflare edge for accounts system", #191) | Prove a token call from the new host. Then **remove** the old host's addresses from the `arc-forge-master` filter (and `arc-forge-admin`'s, if it has one), before step 7 |
| 7 | **Samuel's go** | Destroy the old host and its disk. Revoke every old key. Remove the old gateway's deploy key (`gateway-next-deploy`) from root's `authorized_keys` on the new host: from then on the role runs there with `sudo platform-role-self <main commit>`. This cannot be undone |
| 8 | Agent | Rename: `label = "prod-forge-gateway"` (Linode updates the label in place), `tailscale set --hostname=prod-forge-gateway`, inventory and register entries. Remove the temporary rules: the `tag:gateway` to `tag:gateway` tcp:2222 grant (#228) and the workstation's temporary gateway allow rules (#150) |

Recorded results, 27 October 2026:

| Swap step | Result | Evidence |
|---|---|---|
| 1–6 | The replacement was built. One plan and one apply passed on the new runner. The old runner stopped. | Deploy records arcforgelabs/platform#223, arcforgelabs/platform#225, arcforgelabs/platform#236 and [arcforgelabs/platform#247](https://github.com/arcforgelabs/platform/issues/247) |
| 7: old host | Linode 95292482 was deleted. Its id was removed from `apply/retire.env`. | [arcforgelabs/platform#292](https://github.com/arcforgelabs/platform/issues/292#issuecomment-6438829459) |
| 7: root access | The old deploy key was removed. Root sign-in was disabled. | [arcforgelabs/platform#292](https://github.com/arcforgelabs/platform/issues/292#issuecomment-6439093015) |
| 8: gateway rename | The instance, firewall, host, tailnet device and role target use `prod-forge-gateway`. The temporary gateway-to-gateway grant was removed. | [arcforgelabs/platform#364](https://github.com/arcforgelabs/platform/issues/364#issuecomment-6440836424), commit `17e99d078e05625dd295a93781afd883f4bd8e65` |
| 8: source clean-up | The transitional inventory entry and remaining current names were removed from code. | [arcforgelabs/platform#373](https://github.com/arcforgelabs/platform/pull/373), commit `a619c836c4e2c19c3397dc2845fca0668283c663` |

The rename record remains open. It still lists temporary workstation rules for clean-up.
Old-key revocation has separate tracking in
[arcforgelabs/platform#322](https://github.com/arcforgelabs/platform/issues/322).
Do not treat the host deletion as proof that every old key was revoked.
The master order remains
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).

## Operators

The gateway-runner role makes one account per entry in `platform_operators`,
with one SSH key and sudo for `platform-tofu plan`, `apply` and
`new-state-key`, and the key mint scripts, and nothing else
(`templates/sudoers-operators.j2`). A root plan runs the code in the caller's
checkout with that stack's keys, so an operator is trusted like root for those
keys. Samuel names the operators.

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
