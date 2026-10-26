# prod-forge-openbao

One OpenBao, alone on its own Linode (platform#25, supplier approval
business#85). Linode 2GB (`g6-standard-1`) in Sydney (`ap-southeast`),
US$12 a month.

| Resource | What it is |
|---|---|
| `linode_instance.openbao` | Ubuntu 26.04, no swap, no public SSH key, no Linode backups (Raft snapshots go to R2 every hour) |
| `linode_firewall.openbao` | Inbound: drop everything. Outbound: open (apt, Tailscale, the OpenBao release, R2). Attached through the instance's `firewall_id`, so it is in place at first boot |
| `tailscale_tailnet_key.join` | A single-use, pre-approved key tagged `tag:openbao` that expires after one hour. The host uses it at first boot |

The stack builds the host and nothing inside it. At first boot, cloud-init
installs Tailscale and joins the tailnet as `tag:openbao` without Tailscale SSH
(security#11). sshd accepts only the gateway's deploy key (`/root/.ssh/openbao-deploy.pub`),
and only over the tailnet.
It first checks that the apt key's fingerprint is Tailscale's
(`2596A99EAAB33821893C0A79458CA832957F5868`); on a mismatch it installs
nothing.
Ansible does the rest over the tailnet:
[`ansible/roles/openbao`](../../ansible/roles/openbao/README.md).

## State: local and encrypted, for now

GitOps 2 (platform#17) is not done: there is no R2 state bucket and no gateway
runner. So this stack runs on prod-forge-gateway with **local** state at
`/var/lib/arcforge/tofu-state/prod-forge-openbao/`, outside every checkout.
OpenTofu encrypts the state and every saved plan (`pbkdf2` and `aes_gcm`,
`enforced = true`). The passphrase is `/etc/arcforge/secrets/tofu/state-passphrase`
on the gateway, with a SOPS copy in `secrets/tofu/state-passphrase.sops.yaml`.
When the R2 state bucket exists, change the `backend` block and run
`init -migrate-state`.

## Running it

From a copy of a merged commit, on the gateway, as root:

```bash
scripts/tofu-openbao-gateway.sh init -input=false
scripts/tofu-openbao-gateway.sh plan -out=tfplan
scripts/tofu-openbao-gateway.sh apply tfplan
```

The wrapper mounts three root-only files read-only into a pinned OpenTofu
1.12.6 container: the state passphrase, the Linode provisioner token and the
Tailscale `gateway-authkeys` OAuth client. It also mounts the public deploy
key `/root/.ssh/openbao-deploy.pub`. No secret goes in argv or the
environment. Every live apply gets a deploy record (docs/tracking.md).

## Install day

Agents run every command on the gateway. Samuel merges two pull requests
and touches a YubiKey once. He never sees or types a secret.

Before: the three YubiKey files in [`secrets/age-recipients/`](../../secrets/age-recipients/README.md)
exist (from `scripts/yubikey-setup.sh`; `paper.txt` is optional and comes later),
and `.sops.yaml` holds the same recipients in place of its placeholders.

| # | Who | What |
|---|---|---|
| 0 | Agent | On the gateway: `ssh-keygen -t ed25519 -N '' -f /root/.ssh/openbao-deploy`, a `Host prod-forge-openbao prod-forge-openbao-drill` block in `/root/.ssh/config` with that `IdentityFile`, and the public half at `/root/.ssh/openbao-deploy.pub`, which the wrapper mounts read-only. The scripts and Ansible use it; Tailscale SSH is off |
| 1 | Agent | `scripts/openbao/gateway-bootstrap.sh`: reuses the gateway's SOPS key (made once by hand, gateway-runner README), makes the state passphrase, the seal key (encrypted only), the gateway's client certificate and the R2 SOPS file, then opens a pull request with the SOPS files |
| 2 | **Samuel** | Merge that pull request |
| 3 | Agent | This stack: `init`, `plan`, `apply` (above) |
| 4 | Agent | `cd ansible && ansible-playbook playbooks/openbao.yml` |
| 5 | Agent | `scripts/openbao/init.sh`: init, recovery kit file, policies, cert auth, checks, root token revoked, then a pull request with the kit file |
| 6 | **Samuel** | Touch a YubiKey for `sops --decrypt secrets/recovery/openbao-init-<UTC>.sops.json >/dev/null` (proves the kit opens; prints nothing), then merge the kit pull request |
| 7 | Agent | The gate: `scripts/openbao/gate-audit.sh`, then the restore drill |

If `init.sh` stops, it says which state OpenBao is in. After the kit file is
written and before the root token is revoked, the root token is only in the
kit file: a YubiKey (or paper-key) holder must finish, or OpenBao is wiped
(nothing is stored yet) and step 5 runs again. An agent cannot finish alone.

Before a change to the policies, run `scripts/openbao/test-local.sh` on any
machine with `bao`: it starts a throwaway OpenBao on loopback and checks what
the gateway may and may not do.

## Gate

1. **The audit log records a test read.** `scripts/openbao/gate-audit.sh`
   writes and reads `secret/gate/audit-<UTC>`, finds the read in
   `/var/log/openbao/audit.log` and ships the log to the locked bucket.
2. **A snapshot restores on a throwaway host.** In the `drill` workspace:
   ```bash
   scripts/tofu-openbao-gateway.sh workspace select -or-create drill
   scripts/tofu-openbao-gateway.sh apply -var label=prod-forge-openbao-drill
   (cd ansible && ansible-playbook -i inventory/drill.yml playbooks/openbao.yml)
   scripts/openbao/restore-drill.sh        # latest snapshot from R2
   scripts/tofu-openbao-gateway.sh destroy -var label=prod-forge-openbao-drill
   scripts/tofu-openbao-gateway.sh workspace select default
   ```
   The drill passes when the drill host unseals with the shared seal key and
   the gateway signs in and reads the gate secret back.

## Way back

Nothing reads OpenBao yet. `destroy` in the default workspace removes the
host, the firewall and the join key. The snapshots and audit logs stay in R2.
