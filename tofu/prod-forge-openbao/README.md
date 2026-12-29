# prod-forge-openbao

One OpenBao, alone on its own Linode (supplier approval
business#85). Linode 2GB (`g6-standard-1`) in Sydney (`ap-southeast`),
US$12 a month.

| Resource | What it is |
|---|---|
| `linode_instance.openbao` | Ubuntu 26.04, no swap (Linode adds a swap disk anyway; the openbao role turns it off, #543), no public SSH key, no Linode backups (Raft snapshots go to R2 every hour) |
| `linode_firewall.openbao` | Inbound: drop everything. Outbound: open (apt, Tailscale, the OpenBao release, R2). Attached through the instance's `firewall_id`, so it is in place at first boot |
| `tailscale_tailnet_key.join` | A single-use, pre-approved key tagged `tag:openbao` that expires after one hour. The host uses it at first boot |
| `linode_instance.raft_node`, `linode_firewall.raft_node`, `tailscale_tailnet_key.raft_node` | Nodes prod-forge-openbao-2 and -3 (#742), then -4 and -5 (five voters, as the OpenBao docs recommend; US$12 a month each): same 2GB Sydney shape, one single-use join key each, inbound DROP, gateway deploy key only. Default workspace and production label only; never in the drill |
| `linode_placement_group.voters`, `linode_placement_group_assignment.voter` | One strict anti-affinity placement group, `prod-forge-openbao-voters`, with the five voters in it: no physical host carries two of them. Free. Default workspace and production label only; never in the drill. See [Voter spread](#voter-spread) |
| `linode_instance.unseal`, `linode_firewall.unseal`, `tailscale_tailnet_key.unseal` | The transit unseal box `prod-forge-openbao-unseal` (#675): Nanode 1GB (`g6-nanode-1`), US$5 a month, the same shape as the main host, tag `tag:openbao-unseal`. Default workspace only (`unseal_box`, default `true`); the drill workspace never makes one |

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
the one-off tailnet join key, so only reviewed code is planned with its keys.
It is applied by an operator only.

## Running it

On the gateway (the new prod-forge-gateway), as root.
The plan runs a copy of merged main; the apply fetches `<main commit>` itself:

```bash
platform-tofu plan  tofu/prod-forge-openbao
platform-tofu apply tofu/prod-forge-openbao <main commit>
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
which checks the granted scopes before it sends anything. No secret goes in argv. Every live apply gets a journal
(docs/tracking.md).

## Install day

Agents run every step on prod-forge-gateway as an operator. The
operator has no root shell, so each root step runs through
`sudo platform-openbao <step> <commit on main>` (gateway-runner role). It fetches that commit and runs one fixed script. A step
that makes repo files leaves them SOPS-encrypted in
`/var/lib/platform-openbao/out/<commit>-<step>/`, and the agent puts them in a
pull request. Samuel touches a YubiKey and types his go. He never sees or
types a secret.

Before: the three YubiKey files in [`secrets/age-recipients/`](../../secrets/age-recipients/README.md)
exist (from `scripts/yubikey-setup.sh`; `paper.txt` is optional and comes later),
and `.sops.yaml` holds the same recipients in place of its placeholders. The
env files above hold the Linode token (minted by `linode-mint-token` from the
parent in OpenBao) and the Tailscale join client (`place-copied`).

| # | Who | What |
|---|---|---|
| 0 | Agent | `sudo platform-role-self <commit>`: the role makes `/root/.ssh/openbao-deploy` once, its SSH config block, and puts its public half in the plan and apply env files (`platform_deploy_keys`) |
| 1 | Agent | `sudo platform-openbao bootstrap <commit>` reuses the gateway's SOPS key (gateway-runner README). It makes the seal key (encrypted only) and the gateway's client certificate. It encrypts two R2 files: `secrets/openbao/r2-writer.sops.yaml` for snapshots and `secrets/openbao/audit-writer.sops.yaml` for audit logs. Mint the audit key on the gateway after Samuel types go (#219). The agent then opens a pull request with the SOPS files from the output folder. `sudo platform-openbao publish <commit>` makes an earlier step's output readable again without a re-run. The state passphrase is already on main (`secrets/tofu-state/prod-forge-openbao.sops.yaml`, re-keyed to the gateway in #237), so `new-state-key` is not run |
| 2 | Agent | Merge that pull request when CI is green |
| 3 | Agent | `sudo platform-tofu apply tofu/prod-forge-openbao <main commit>` (journal, Samuel's typed go) |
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
`secret/arc/crabbox`. Each path carries its register id. The old Claude transfer is retired.
Keep the Arc peer and Crabbox credentials in place. After updating the gateway
and Staff policies, confirm the old transfer path denies reads and writes.
If an earlier copy remains, the admitted gateway operator can remove only
that copy and its versions with `sudo platform-openbao handoff-clear <commit>`.
The cleanup command checks that its metadata is gone.

Vendor parent keys (#244) go in `kv-admin/`. The gateway reads one only after
a person in `staff-approve` approves (`bao write sys/control-group/authorize
accessor=…`), and the approval lasts 5 minutes. OpenBao 2.7.3 enforces a single
use of each approved wrapping token. The mint job still attempts to revoke the
wrapping token on exit.

The Cloudflare master (#221) lives at `kv-admin/cloudflare/master`, field
`token`. Samuel makes a new one in the dashboard, copies it and runs
`scripts/openbao/put-parent.sh cloudflare/master` on workstation-01 (YubiKey,
staff-write, from the clipboard, nothing shown). A mint run on the gateway is
`sudo mint-token --master openbao mint …`: it prints an accessor and waits;
`scripts/openbao/staff-approve.sh <accessor> [<accessor> ...]` shows each path
and approves after one typed yes: one sign-in for a batch of at most 8 reads
(#690; the steps are in `docs/gateway-access.md`).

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


### Restore the dedicated gateway approval rule

Use this when the Staff device sign-in succeeds but OpenBao cannot admit the dedicated gateway approval. Verify Staff Keycloak's client first. Use the fixed action in the approved journal and activate its exact reviewed main source on the gateway before starting the ceremony.

Use a shell with the enrolled `gateway-samuel` SSH profile. Verify the resolved host, user, port and hardware key before using it. On Windows use the enrolled native SSH client and recovery-kit tools. Default WSL does not inherit that SSH profile. From a verified Bash setup run:

```bash
scripts/openbao/staff-ceremony.sh --gateway-role-only FULL_REVIEWED_MAIN_SHA
```

The terminal shows the target and full commit before the two hardware prompts. The existing recovery-key ceremony opens the kit and signs in to the pinned gateway with the enrolled YubiKey. The gateway runs the installed dispatcher with the recovery key on stdin and uses the existing OpenBao lock. A successful run verifies revocation of the temporary root token. On failure the ceremony attempts to revoke its token or cancel its pending generation. Reconcile an unclear result before retrying.

The command reads the dedicated mount and refuses a different plugin type or a second role on that mount. It writes only the JWT config, the `gateway-role` rule, and the `gateway-role-auth` self-revoke policy. Check the rule readback and token revocation in the terminal. Verify the dedicated device sign-in before starting a separately approved gateway role run.

### Create Samuel's named administrator for #2059

Use the reviewed and installed main commit through the attended direct gateway
route. Save a new 32 to 128 character password in Bitwarden before starting.
In Samuel's attended gateway terminal, start the single-use Staff approval:

```bash
sudo -n /usr/local/sbin/platform-openbao admin-account-approval FULL_REVIEWED_MAIN_SHA
```

Check the named account and source, approve in Staff, and wait for
`window_ready` with one job. Keep that terminal open. If the approval
fails or expires, stop before opening the kit. In Git Bash on the enrolled
workstation, use the same installed commit:

```bash
scripts/openbao/staff-ceremony.sh --admin-account FULL_REVIEWED_MAIN_SHA
```

The ceremony reads the password twice without echo, opens the existing main
recovery kit with the YubiKey, and uses the Windows gateway launcher with
purpose `#2059 OpenBao admin` to send the recovery share and password on one
private input pipe. Its fixed gateway step creates the `samuel-admin` policy,
the dedicated `samuel-admin/` userpass mount, and the `samuel-admin` account.
It signs in with that password, checks its administrative capability, revokes
the test token, then revokes and checks the temporary root token. No password
or token belongs in a journal, issue, PR, chat or command argument.

Open the [private main UI](https://prod-forge-openbao.tail652898.ts.net:8200/ui/),
choose Username/Password, use mount path `samuel-admin`, username
`samuel-admin` and the saved password. Confirm the named session can perform
the required administration. Keep the account until the replacement identity
route has been verified and its retirement is separately reviewed. If the
ceremony reports uncertainty, inspect the original job and account state
before trying again. A source merge or gateway install does not create the
account.

## Gate

Before a production version change, verify the latest Raft backup can be
restored and review the exact rollout under its own deployment record. The
Raft playbook verifies the complete voter list and upgrades one voter at a
time. It takes the current standbys first, stops if one becomes the active
node before its turn, and checks each voter's running version and seal status
before continuing. Schedule the transit unseal box as its own job with the
key holder ready, since its service restart can leave the box sealed. See the
[OpenBao cluster upgrade guide](https://openbao.org/docs/guides/upgrade/ha/).

1. **The audit log records a test read.** `scripts/openbao/gate-audit.sh`
   writes and reads `secret/gate/audit-<UTC>`, finds the read in
   `/var/log/openbao/audit.log` and ships the log to the locked bucket.
2. **A snapshot restores on a throwaway host.** Use the `drill` workspace and
   follow the [isolated restore runbook](../../ansible/roles/openbao/README.md#restore-a-production-backup-on-the-isolated-drill-778).
   The gateway keeps the `openbao-r2-reader` key in its existing read-only
   backup configuration. The drill uses its own transit credential. The
   restore must verify one voter and read the existing check marker.

## Transit unseal box (#675, #193 point 3)

The main OpenBao's static key sits in SOPS for the gateway, so anyone with
the gateway's SOPS key and a Raft snapshot can open everything. The unseal
box removes that: it holds one transit key, `openbao-autounseal`, and the
main OpenBao (and later nodes 2 and 3) unseal by asking it to decrypt.
The unseal box itself has a Shamir seal whose one share only a YubiKey opens.

| # | Who | What |
|---|---|---|
| 1 | Agent | The tailnet grants: gateway to `tag:openbao-unseal` on 22 and 8200, `tag:openbao` to it on 8200 (`tofu/tailscale`, live on merge, Samuel's order) |
| 2 | Agent | `sudo platform-tofu apply tofu/prod-forge-openbao <main commit>` makes the box (journal, Samuel's typed go) |
| 3 | Agent | Mint the box's own R2 key `openbao-unseal-r2-writer` into `/etc/arcforge/secrets/openbao/unseal-r2-writer.env` (`mint-token`, Item Write on `arcforge-openbao-snapshots` and `arcforge-platform-deploy-log`, the box's public addresses only, 90 days, one staff-approve YubiKey approval). Then `sudo platform-openbao bootstrap <commit>` makes `secrets/openbao/unseal-r2-writer.sops.yaml`, and the agent opens and merges its pull request. The main host's keys stay as they are |
| 4 | Agent | `sudo platform-openbao unseal-playbook <commit>` |
| 5 | Agent | `sudo platform-openbao unseal-init <commit>`: init with one share, the kit file (YubiKeys only), unseal, snapshot role, the transit key, its policy, one orphan periodic token in `secrets/openbao/transit-token.sops.yaml`, checks, root token revoked, both files handed over, then the snapshot job's first upload. The agent opens a pull request with both files. If it stops before the revoke, `sudo platform-openbao unseal-reset <commit>` moves the box's Raft data aside (no delete; it refuses once anything uses the box), and step 5 runs again |
| 6 | **Samuel** | One PIN and touch: the agent opens a window on the YubiKey workstation that runs `sops --decrypt secrets/recovery/openbao-unseal-init-<UTC>.sops.json >/dev/null` with `sops` on PATH and `SOPS_AGE_KEY_CMD` set as in `scripts/openbao/unseal-ceremony.sh` (proves the kit opens; prints nothing). Without that setting sops never asks for the YubiKey (4 Nov 2026) |
| 7 | Agent | Seal move of the main host (below), then nodes 2 and 3 (a later pull request on #675) |

### Seal move of the main host (#675)

One queue job, with Samuel's order and one PIN and touch:

1. A pull request sets `openbao_seal: migrate` for `prod-forge-openbao` in `ansible/inventory/hosts.yml`; merge it at the job's slot, then run `queue-check job` again and use that commit below.
2. `sudo -n platform-openbao playbook <commit>`: a fresh snapshot, the token file, the two seal stanzas, a restart. OpenBao is now sealed in migration mode: mints and key reads wait until step 3.
3. The agent opens a window on Samuel's YubiKey workstation that runs `scripts/openbao/seal-migrate-ceremony.sh <commit>` (sops on PATH). PIN and touch open the main recovery kit; only the recovery key goes to `sudo -n platform-openbao seal-migrate <commit>`, which unseals with `migrate` and checks the seal type is `transit`.
4. A pull request sets `openbao_seal: transit`; after its merge, `queue-check job` again, then `platform-openbao playbook <new commit>` removes the static stanza and restarts: OpenBao unseals by itself through the unseal box.

The old seal key file stays on the host and in `secrets/openbao/seal-key.sops.yaml` until a named delete. Snapshots made after step 3 open only with the transit seal, so the restore drill needs the transit seal too before its next run.

After the unseal box restarts it stays sealed, and the main OpenBao does
not start again until it is open (OpenBao 2.7.1 exits with `Error
configuring seal "transit"`; systemd restarts it every 5 seconds). Samuel
runs `scripts/openbao/unseal-ceremony.sh <commit>` on a YubiKey
workstation. Step 1 opens the recovery kit; step 2 signs in to the gateway
and sends the share to `sudo platform-openbao unseal-open <commit>`. Use a
commit the gateway has installed: `sudo -n platform-role-self status <any
40-character commit>` there prints it as `installed_floor` (that sign-in
needs its own touch). A newer commit on main is refused. In Git Bash on
Windows, put Windows OpenSSH before Git's `ssh` on `PATH`.
A running main OpenBao stays unsealed while the unseal box is
down; only its restart waits.

`scripts/openbao/test-unseal-local.sh` proves the flow on two throwaway
loopback servers: the token can only encrypt and decrypt with the one key,
the main server unseals through the box, does not start while the box is
sealed, and unseals again once the share opens the box.
It also checks `unseal_snapshot_check` (lib.sh) against a fake journal in
journalctl's default and `-o cat` formats.

## Way back

Nothing reads OpenBao yet. `platform-tofu tofu tofu/prod-forge-openbao destroy` in the default workspace removes the
host, the firewall and the join key. The snapshots and audit logs stay in R2.

The unseal box alone, before the seal migration (nothing depends on it yet):
`sudo platform-tofu destroy-target tofu/prod-forge-openbao <address> <main commit>` for
`linode_instance.unseal["prod-forge-openbao-unseal"]`, then its firewall and
join key, with a journal and Samuel's order for each. After the migration, the way back is a migration to the static seal
(`seal "transit"` marked `disabled = "true"` and `bao operator unseal
-migrate`), never a delete.

## Additional Raft boxes (#742)

The raft_nodes output lists the two inventory hostnames, Linode/firewall IDs and
public addresses (R2 IP locks only). Sibling #743 owns inventory, transit-only
startup and TLS retry_join; never initialise these boxes separately or run a
static-seal play against them. This stack never distributes a seal key.

The restore drill joins as tag:openbao-drill, separate from production voters.
Only the gateway reaches its SSH/API. The drill can reach the unseal API on
8200 through the reviewed Tailnet policy. It has no route to the production
Raft cluster.
The original production/unseal resource addresses remain unchanged.

The drill uses its own access to the current transit seal. An older host stays on
its original tag, so verify a fresh device with only `tag:openbao-drill` before
using it. Follow the [restore drill runbook](../../ansible/roles/openbao/README.md#restore-a-production-backup-on-the-isolated-drill-778).

## Voter spread

The vault stays open while three of its five voters run. On 17 Nov 2026 one
Linode host fault stopped prod-forge-gateway for about 40 minutes. If one host
carried three voters, the same fault would close the vault.

`linode_placement_group.voters` is a strict `anti_affinity:local` group in
Sydney. Linode keeps each member in a different fault domain, and Linode also
limits how many members get planned maintenance at the same time. Sydney
allows five Linodes in a strict group, the exact voter count, so the unseal
box stays out. A sixth voter needs a second group or a new region.

Membership is `linode_placement_group_assignment.voter`, one per voter, and
each voter sets `placement_group_externally_managed = true`. Joining the group
is an API call on the existing Linode: it does not replace a host or its Raft
data, and the plan shows no change to `linode_instance`. The group costs
nothing. The token needs `linodes:read_write`, which the apply token has.

Strict means Linode refuses an assignment that breaks the rule. The host
check above stops the plan before that can happen. When it fails:

1. Record the labels it names on the journal.
2. Ask Linode support to move the refused voter to another host (a migration
   restarts it; its unseal is automatic through the transit unseal box).
3. Check `bao operator raft list-peers` shows five voters again.
4. Plan again. The host check passes, then apply.

The plan checks the hosts first. A precondition on the group compares the
`host_uuid` of the five voters, read in the refresh. When two voters share a
host, or a voter reports no host, the plan fails and names them, before
anything is written, so the apply cannot stop half done. A voter that is being
replaced has no host until it exists, so for that plan the check runs during
the apply, after the new Linode is built. The same check runs on every later plan of this stack:
a plan that fails on it means Linode has put two voters on one host again.

The way back is a pull request that removes the group and its assignments.
Keep `placement_group_externally_managed = true` on the voters while any
assignment exists. `platform-reviewed-apply` refuses deletes, so that pull
request also lists the six addresses in its `RETIRED` rows for this stack, or a
person runs `platform-tofu destroy-target` under its own journal. A Linode
that leaves a group keeps its host: nothing moves or restarts.
