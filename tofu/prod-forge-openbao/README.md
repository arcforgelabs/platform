# prod-forge-openbao

One OpenBao, alone on its own Linode (platform#25, supplier approval
business#85). Linode 2GB (`g6-standard-1`) in Sydney (`ap-southeast`),
US$12 a month.

| Resource | What it is |
|---|---|
| `linode_instance.openbao` | Ubuntu 26.04, no swap (Linode adds a swap disk anyway; the openbao role turns it off, #543), no public SSH key, no Linode backups (Raft snapshots go to R2 every hour) |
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

## State: R2, encrypted

The state is in its own R2 bucket, `arcforge-platform-tfstate-prod-forge-openbao`
(made by `tofu/bootstrap`, #216). OpenTofu encrypts the state and every saved
plan (`pbkdf2` and `aes_gcm`, `enforced = true`) with this stack's own
passphrase, `secrets/tofu-state/prod-forge-openbao.sops.yaml`. The state holds
the one-off tailnet join key, so the stack is class `main` in
`platform_plan_stacks`: no pull request's code is ever planned with its keys.
It is not in `platform_apply_stacks`: it is applied from a root shell only.

## Running it

On the gateway (the new prod-forge-gateway, platform#215 step 4.1), as root,
from a copy of merged main:

```bash
platform-tofu plan  tofu/prod-forge-openbao
platform-tofu apply tofu/prod-forge-openbao
```

`platform-tofu` reads the write keys from
`/etc/arcforge/secrets/platform/apply/prod-forge-openbao.env`, root:root 0600:

| Name | What |
|---|---|
| `TF_VAR_linode_token` | A Linode token that may write Linodes and firewalls |
| `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET` | An OAuth client with scope `auth_keys` for `tag:openbao` |
| `TF_VAR_gateway_ssh_public_key` | The public half of `/root/.ssh/openbao-deploy` |

`plan/prod-forge-openbao.env` holds a read-only Linode token, the same
public key, and its own Tailscale OAuth client with scope `auth_keys:read`
only. The Tailscale provider needs a client even to plan; a plan never gets
the apply client. Place it from the console with
`scripts/gateway/place-copied --scopes 'auth_keys:read' plan/prod-forge-openbao.env TAILSCALE_OAUTH_CLIENT_SECRET`,
which checks the granted scopes before it sends anything. No secret goes in argv. Every live apply gets a deploy record
(docs/tracking.md).

## Install day

Agents run every step on prod-forge-gateway as an operator. The
operator has no root shell, so each root step runs through
`sudo platform-openbao <step> <commit on main>` (gateway-runner role,
platform#219). It fetches that commit and runs one fixed script. A step
that makes repo files leaves them SOPS-encrypted in
`/var/lib/platform-openbao/out/<commit>-<step>/`, and the agent puts them in a
pull request. Samuel touches a YubiKey and types his go. He never sees or
types a secret.

Before: the three YubiKey files in [`secrets/age-recipients/`](../../secrets/age-recipients/README.md)
exist (from `scripts/yubikey-setup.sh`; `paper.txt` is optional and comes later),
and `.sops.yaml` holds the same recipients in place of its placeholders. The
env files above hold the Linode token (minted from the YubiKey-held parent,
`scripts/linode/with-parent`) and the Tailscale join client (`place-copied`).

| # | Who | What |
|---|---|---|
| 0 | Agent | `sudo platform-role-self <commit>`: the role makes `/root/.ssh/openbao-deploy` once, its SSH config block, and puts its public half in the plan and apply env files (`platform_deploy_keys`) |
| 1 | Agent | `sudo platform-openbao bootstrap <commit>` reuses the gateway's SOPS key (gateway-runner README). It makes the seal key (encrypted only) and the gateway's client certificate. It encrypts two R2 files: `secrets/openbao/r2-writer.sops.yaml` for snapshots and `secrets/openbao/audit-writer.sops.yaml` for audit logs. Mint the audit key on the gateway after Samuel types go (#219). The agent then opens a pull request with the SOPS files from the output folder. `sudo platform-openbao publish <commit>` makes an earlier step's output readable again without a re-run. The state passphrase is already on main (`secrets/tofu-state/prod-forge-openbao.sops.yaml`, re-keyed to the gateway in #237), so `new-state-key` is not run |
| 2 | Agent | Merge that pull request when CI is green |
| 3 | Agent | `sudo platform-tofu apply tofu/prod-forge-openbao` (Deploy record, Samuel's typed go) |
| 4 | Agent | `sudo platform-openbao playbook <commit>` |
| 5 | Agent | `sudo platform-openbao init <commit>`: init, recovery kit file, policies, cert auth, checks, root token revoked. The agent opens a pull request with the kit file |
| 6 | **Samuel** | One PIN and touch for `sops --decrypt secrets/recovery/openbao-init-<UTC>.sops.json >/dev/null` on the workstation (proves the kit opens; prints nothing). The agent then merges the kit pull request |
| 7 | Agent | The gate: `sudo platform-openbao gate <commit>`, then `sudo platform-openbao drill <commit>` |

If `init.sh` stops, it says which state OpenBao is in. After the kit file is
written and before the root token is revoked, the root token is only in the
kit file: a YubiKey (or paper-key) holder must finish, or OpenBao is wiped
(nothing is stored yet) and step 5 runs again. An agent cannot finish alone.

Before a change to the policies, run `scripts/openbao/test-local.sh` on any
machine with `bao`: it starts a throwaway OpenBao on loopback and checks what
the gateway may and may not do.

## Staff and machine sign-in (4.2, #220)

People sign in with the staff Keycloak; machines sign in with certificates
(Samuel, 2 Nov 2026). No machine uses Keycloak.

`scripts/openbao/configure-staff.sh` owns both:

- `auth/jwt-staff`: the pinned staff Keycloak public keys
  (`scripts/openbao/staff-jwt.json`) and role `staff` (client `openbao-cli`;
  groups `staff-write`: put keys, never read them, and `staff-approve`:
  approve a parent-key read). Tokens live 15 minutes. OpenBao never calls
  Keycloak.
- `pki-machines/`: a CA whose key never leaves OpenBao, and for each machine
  in its `machines=` list a pki role that issues only that name and a cert
  role that maps it to one policy. Today: `prod-arc-haven`, policy `arc-read`
  (read `secret/arc/*`, renew its own certificate).

A machine runs the stock OpenBao Agent (`ansible/roles/openbao-agent`,
`sudo platform-openbao agent <commit>`). The gateway issues its first
certificate (`scripts/openbao/issue-machine-cert.sh`). After that the Agent
signs in, keeps the token in `/run/openbao-agent/token` for the app (OpenClaw's
stock vault plugin reads it with `token_file`) and renews the 30-day
certificate itself. A new Arc Forge machine is one more `machines=` entry, one
more staff-setup run and one Agent run.

Customer boxes never sign in to OpenBao. OpenBao holds our own machine
identities and the secrets of boxes outside the cluster (#215 scope rule, 27
October 2026). An open-source customer Gateway's provider keys are written
write-only to `secret/customers/<name>/provider`, and the gateway places them
on the box at deploy (#193 fit check, step 5.2). OpenClaw Enterprise uses its
built-in Kubernetes secret driver. The customer Keycloak box never calls
OpenBao (#193 item 8).

Arc's keys (#508 lane A, #221): `sudo platform-openbao arc-keys <commit>`
(`scripts/openbao/put-arc-keys.sh`) reads the stacks that make them and
writes `secret/arc/a2a` and, once #558 gives Haven its own Crabbox caller,
`secret/arc/crabbox`. Each path carries its register id. The same run writes
the Claude side of the A2A link to `secret/handoff/claude-link`, which only
`staff-approve` reads and which is unreadable after 1 hour. Samuel pastes it
into Claude's settings with `scripts/openbao/handoff-paste.sh` (YubiKey sign-in,
each value on the clipboard for one paste, nothing printed). Then
`sudo platform-openbao handoff-clear <commit>` removes it.

Vendor parent keys (#244) go in `kv-admin/`. The gateway reads one only after
a person in `staff-approve` approves (`bao write sys/control-group/authorize
accessor=…`), and the approval lasts 5 minutes. OpenBao 2.7.1 does not spend
the wrapping token of an approved request, so the mint job revokes it right
after its one read.

The Cloudflare master (#221) lives at `kv-admin/cloudflare/master`, field
`token`. Samuel makes a new one in the dashboard, copies it and runs
`scripts/openbao/put-parent.sh cloudflare/master` on workstation-01 (YubiKey,
staff-write, from the clipboard, nothing shown). A mint run on the gateway is
`sudo mint-token --master openbao mint …`: it prints an accessor and waits;
`scripts/openbao/staff-approve.sh <accessor>` shows the path and approves after
a typed yes.

Only a root token can change sign-in, and none is kept. To set up, after a
key rotation, or for a new machine, run on a workstation with a YubiKey:

    scripts/openbao/staff-ceremony.sh <commit on main>

It opens the recovery kit (PIN and touch) and pipes the recovery key to
`sudo platform-openbao staff <commit>` on the gateway. `staff-setup.sh` makes
a root token with it, runs `configure-staff.sh`, revokes the token and checks
it is dead. OpenBao 2.5.3 and later turn the unauthenticated generate-root API
off by default, and no token has the policy for the authenticated one, so the
openbao role keeps it on one loopback listener (`openbao_recovery_port`,
plain HTTP) that the gateway reaches over its root SSH to the host.

Staff sign in with `scripts/openbao/staff-login.py` (device sign-in and the
YubiKey).

## Gate

1. **The audit log records a test read.** `scripts/openbao/gate-audit.sh`
   writes and reads `secret/gate/audit-<UTC>`, finds the read in
   `/var/log/openbao/audit.log` and ships the log to the locked bucket.
2. **A snapshot restores on a throwaway host.** In the `drill` workspace:
   ```bash
   sudo platform-openbao drill-host-up <commit>    # workspace "drill" only
   sudo platform-openbao drill-playbook <commit>   # inventory/drill.yml
   sudo platform-openbao drill <commit>            # latest snapshot from R2
   sudo platform-openbao drill-host-down <commit>  # deletes the drill host
   ```
   The drill reads the snapshot with the read-only key `openbao-r2-reader`
   (`/etc/arcforge/secrets/openbao/r2-reader.env`, from `mint-token`). The
   drill passes when the drill host unseals with the shared seal key and
   the gateway signs in and reads the gate secret back.

## Way back

Nothing reads OpenBao yet. `platform-tofu tofu tofu/prod-forge-openbao destroy` in the default workspace removes the
host, the firewall and the join key. The snapshots and audit logs stay in R2.
