# Role: openbao

Configures the five production Raft voters (three until voters 4 and 5 are built), led initially by `prod-forge-openbao` and the transit unseal box
`prod-forge-openbao-unseal`. Both hosts come from
[`tofu/prod-forge-openbao`](../../../tofu/prod-forge-openbao/README.md).
`openbao_seal` picks the seal: `static` (the default, the main host),
`migrate` and then `transit` (the main host's seal move to the unseal box), or `shamir` (the unseal box only; set in the inventory group
`openbao_unseal`, run by `playbooks/openbao-unseal.yml`). New voters -2 and -3 require transit from first start; the first task rejects static/migrate/shamir there.

| Part | How |
|---|---|
| OpenBao | 2.7.4 from the GitHub release `.deb`, checked by sha256, held at that version. Own systemd unit: user `openbao`, no core dumps, read-only system |
| Storage | Integrated Raft at `/var/lib/openbao/raft`, three production voters; standalone unseal/drill |
| Seal | `shamir` (unseal box): OpenBao's default seal, no seal stanza. Its one share is in `secrets/recovery/openbao-unseal-init-<UTC>.sops.json`, for the YubiKeys only, so after a restart it waits for `scripts/openbao/unseal-ceremony.sh`. `static` (main host, `tasks/static-seal.yml`): the 32-byte key comes from `secrets/openbao/seal-key.sops.yaml`, decrypted on the gateway and passed on stdin to `/etc/openbao/seal/<id>.key` (`root:openbao 0440`). It is never in argv, a log or a diff. The play stops if the host holds a key with another id, or a file whose sha256 differs from the SOPS key. `migrate` (main host): a fresh snapshot first, then the static stanza marked `disabled = "true"` plus `seal "transit"` (the unseal box, key `openbao-autounseal`); OpenBao restarts sealed in migration mode, and `platform-openbao seal-migrate` finishes it with the recovery key. `transit` (main host, after the move): the transit stanza only. Its token comes from `secrets/openbao/transit-token.sops.yaml` to `/etc/openbao/seal/transit.env` (`root 0600`, `BAO_TOKEN`, `tasks/transit-seal.yml`) |
| TLS | Tailscale HTTPS certificate for the tailnet name, renewed weekly. The private key is made on the host |
| Network | Listens on 8200. The Linode Cloud Firewall (attached at create time) drops all inbound traffic; the `openbao_guard` nftables table drops 8200 and 8201 on every interface except `lo` and `tailscale0`, and `openbao.service` requires it. The same table drops SSH (22) off the tailnet. sshd is key-only with the gateway's deploy key; Tailscale SSH stays off (security#11), and the role fails if it is on |
| Snapshots | `openbao-snapshot.timer`, hourly: signs in with the host's own client certificate (cert role `openbao-snapshot`, policy `raft-snapshot`), saves a Raft snapshot and uploads it to R2 `arcforge-openbao-snapshots/<host>/YYYY/MM/DD/` |
| Audit | File audit device declared in the config. `openbao-audit-ship.timer`, hourly: rotates the file (SIGHUP), gzips it and uploads it to the locked bucket `arcforge-platform-deploy-log/openbao-audit/<host>/` |
| Updates | Unattended security updates. OpenBao and Tailscale are held. needrestart does not restart `openbao.service` ([setting](files/needrestart-arcforge.conf)), so a library fix reaches OpenBao only at its next restart or reboot. There is no restart-only command yet. Plan that restart; the unseal box then needs `scripts/openbao/unseal-ceremony.sh` |

## SOPS inputs

`secrets/` holds SOPS files only. `scripts/openbao/gateway-bootstrap.sh`
writes them on the gateway; no person handles a value.

| File | Keys |
|---|---|
| `secrets/openbao/seal-key.sops.yaml` | `seal_key_id_unencrypted`, `seal_key_b64` |
| `secrets/openbao/r2-writer.sops.yaml` | `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key` |
| `secrets/openbao/audit-writer.sops.yaml` | `r2_account_id`, `r2_access_key_id`, `r2_secret_access_key` |
| `secrets/recovery/openbao-init-<UTC>.sops.json` | the init output; the YubiKeys, plus the paper key once made |
| `secrets/recovery/openbao-unseal-init-<UTC>.sops.json` | the unseal box's init output (one Shamir share, the revoked root token); the YubiKeys only |
| `secrets/openbao/unseal-r2-writer.sops.yaml` | the unseal box's own R2 key (`r2_account_id`, `r2_access_key_id`, `r2_secret_access_key`): its snapshots and its audit logs |
| `secrets/openbao/transit-token.sops.yaml` | `token`: the main OpenBao's transit seal token on the unseal box; the gateway and the YubiKeys |

The recipients are in [`.sops.yaml`](../../../.sops.yaml).

The snapshot key writes to `arcforge-openbao-snapshots` only.
The role writes its endpoint to `/etc/openbao/backup/r2.env` and its credentials to `/etc/openbao/backup/r2.curlrc`.
The audit job uses a separate key, `openbao-audit-writer`.
It writes only under `arcforge-platform-deploy-log/openbao-audit/`, from the public addresses of `prod-forge-openbao` only.
The unseal box has its own key, `openbao-unseal-r2-writer` (#675): object write on both buckets, from the unseal box's addresses only. The inventory points both of its R2 files at `unseal-r2-writer.sops.yaml`. Each host's key works only from that host, so one stolen key cannot write from another place.
The role writes its endpoint to `/etc/openbao/backup/r2-audit.env` and its credentials to `/etc/openbao/backup/r2-audit.curlrc`.
Only root can read these files.

After Samuel types go on the gateway, mint the audit key there.
Place it in `/etc/arcforge/secrets/openbao/audit-writer.env`.
Use `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`, as in `r2-writer.env`.
Then run `scripts/openbao/gateway-bootstrap.sh` through `platform-openbao bootstrap` and open a pull request with the encrypted file.
The bootstrap creates `audit-writer.sops.yaml` only when the env file exists.
Merge that pull request before the role run. Do not add an empty secret file.

## Private web interface

Only the transit-sealed main host serves the built-in UI at
`https://prod-forge-openbao.tail652898.ts.net:8200/ui/`. It uses the existing
HTTPS listener and the same access rules as the API. Anyone who can reach
that listener can load the sign-in page. Enabling it grants no login rights.

For #2059 require the main restart check below, a fresh verified backup and
the Raft playbook preview. Stop on unrelated changes, any other restart or
main becoming leader before the planned standby restart. Follow the existing
Raft checks. Confirm all five voters are healthy, the main URL serves the
sign-in screen and the other four still return 404 for `/ui/`. Keep the
unlock and drill hosts outside the run. To undo, revert the UI setting and
repeat the guarded rollout. Verify 404 on main and check cluster health again.
Account setup and revocation require a separate attended operation.

### One attended change for #2059

Use the installed full gateway source and Samuel's direct session only.
Reserve the gateway window and check that the dedicated journal is empty.
Run `sudo -n /usr/local/sbin/platform-role-direct openbao-ui SHA openbao-2059-ui-once`
with the full installed main commit. The read-only preview requires a recent
snapshot upload receipt, transit renewal evidence, the existing five voters,
a clean applied-input receipt and exactly the main UI change and its restart
handler. This checks the upload journal only. It does not prove restorability.
Keep the separate Staff approval in the attended terminal. A durable start
spends the attempt. Only the main host receives a configuration write.
A failed pre-restart guard restores owned bytes if unchanged. After a lost
reply or restart failure, stop. Check the process invocation, config, marker,
leadership and all five health results before planning any further change.
Never rerun the attempt. A missing marker requires reconciliation before a
normal rollout. To undo a completed change use the separately reviewed inverse
above with the same standby and health checks. Save the dedicated status before
retiring the command, native admission and sudo rule. Verify denial under the
new full role and retain the original journal. No account changes are included.

## Transit token renewal evidence

Before a planned main restart, use the reviewed fixed diagnostic on the gateway:

```sh
sudo -n platform-openbao transit-check <40-character commit on main>
```

The installed gateway wrapper must include this step.
Use the admitted gateway window and record its result in the owned Deploy.
The diagnostic reads the actual deployed token on the main host.
It performs token lookup on the transit server without a renewal or another write.
Only timestamps, TTL and period reach the result.
The check requires an orphan24-hour token with only the `openbao-autounseal` policy.
A renewal must follow creation, and TTL must remain positive.
A failure means that restart readiness remains unproved.
Keep the main host running and resolve the reported failure before a planned restart.
A passing result proves past renewal, not future availability or recovery.
This check does not grant secret access, install the wrapper or authorize a restart.

## Identities in OpenBao

`scripts/openbao/init.sh` sets these up, then revokes the root token.

| Cert role | Key lives | Policy |
|---|---|---|
| `prod-forge-gateway` | `/etc/arcforge/secrets/openbao/` on the gateway | `platform-gateway`: `secret/*`, its own `svc-*` engines and `svc-*` policies, snapshot read. It cannot tune any other mount (so it cannot turn off audit HMAC), change auth, or change its own or the default policy. `scripts/openbao/test-local.sh` checks this |
| `openbao-snapshot` | `/etc/openbao/client/` on the OpenBao host | `raft-snapshot`: snapshot read only |

People sign in through Google with the key in a later step: it needs a
Google OAuth client. Until then, a change to sign-in needs a root token
from the recovery key (`bao operator generate-root`), revoked after use.

## Isolated drill token (#778)

The fixed `platform-openbao drill-token-mint SHA` operation uses the unseal host, not the main host.
The workstation runs `scripts/openbao/drill-token-ceremony.sh mint SHA`.
Samuel supplies the YubiKey PIN and touch.
The share travels through stdin to the existing root-generation owner.
The operation revokes its temporary root token before success.
It creates no standing administrative policy or token.

The drill token has only `openbao-autounseal`, orphan status, and a 24-hour renewal period.
It uses the same transit key as the source snapshot.
It cannot read, rotate, export or delete that key.
The fixed input is `secrets/openbao/drill-transit-token.sops.yaml`.
It contains the token and its accessor under SOPS.
The wrapper retains encrypted output for a separate credential PR.
It refuses pending output or an existing server-side drill token before another mint.
Do not retry an uncertain mint.
First reconcile the encrypted output and the server-side token inventory.

The workstation runs `scripts/openbao/drill-token-ceremony.sh revoke SHA` after the owned restore stops.
The fixed revoke checks the encrypted accessor against the drill display name and policy.
It refuses a main-token accessor.
It revokes only that accessor and checks that lookup fails while the server remains available.
A failed mint attempts both drill-token and temporary-root cleanup.
A cleanup warning is not proof of revocation.
Keep the drill stopped until the named owner resolves that gap.
Keep the encrypted accessor until exact revocation has a receipt.
Remove the encrypted input only through the later named cleanup PR.

Source support grants no live mint, secret read, role run, restore or host spend.
Use the existing Deploy record, admitted job and exclusive coordinator slot.
Review the encrypted credential PR before placement.
Actual SSH custody, YubiKey use, network denial and restored gateway identity remain live acceptance gates.

The owner proof is `python3 -I scripts/openbao/test-drill-token.py`.
It uses the pinned OpenBao and SOPS binaries with synthetic loopback data.
SSH identity and routing remain fixtures.
The proof covers root generation, encrypted handover, exact revocation, failure cleanup and refusal of duplicate tokens.
It also refuses a main accessor and preserves another open recovery flow.
Its native cryptographic lifecycle takes about 13 seconds.
A cheaper mock cannot prove actual token rejection or SOPS custody.
This is a new operation, not a reproduced stock defect.

## Restore a production backup on the isolated drill (#778)

Use a named Deploy record and an exclusive gateway slot. Review the current
Tailnet plan and the `drill` workspace plan. Verify the applied Tailnet
policy and its route tests before allowing the backup read. The gateway can
reach the drill's SSH and OpenBao API. The drill's OpenBao process can reply
to clients and start a connection only to loopback or the named unseal API.
Confirm the device has only `tag:openbao-drill`. A legacy tag, unexpected
node, or mismatched host key stops the run.

1. Use the fixed `drill-host-up` operation for the disposable host. Use the
   provider console for that exact instance to read its public Ed25519 host
   key and fingerprint. Record its `.Self.ID` from `tailscale status --json`.
   Match the instance ID to the Deploy record. Review
   one `prod-forge-openbao-drill ssh-ed25519 <public-key> <Tailnet-device-ID>` entry in
   `ansible/inventory/openbao-drill.known_hosts` and merge that public pin
   before the first SSH connection. The role and restore use the same reviewed
   pin in their job checkout. The restore also checks that the recorded device
   ID still exists in the gateway's Tailnet view before it opens a connection.
2. Reconcile the separate drill transit credential. Use the fixed mint ceremony
   above only when an authorized owner confirms the prior credential is absent
   or revoked. The mint needs the YubiKey for the unseal recovery kit. The
   credential is never the production transit token.
3. Use `drill-playbook` from reviewed main to configure only the drill. It has
   no Raft join peers, snapshot certificates, R2 writer keys, or upload timers.
   Ensure the gateway has its existing read-only R2 backup credential.
4. Run the fixed `drill` operation. It checks the SSH pin, device identity,
   applied egress rule, and fresh transit state before fetching a backup. It
   uses the latest stored snapshot within two hours, the normal OpenBao restore
   with seal verification, and a local one-voter membership check. The final
   read verifies an existing `gate/audit-*` check marker from the restored copy.
   The receipt contains the object ID and digest, plus pass or fail.
5. An attempted restore marks the drill as used and blocks future service
   starts. The fixed `drill` operation verifies the service stopped. Delete
   the named drill with `drill-host-down` and revoke its own transit credential
   with the fixed revoke ceremony. The Tailnet owner
   removes the exact drill device and confirms that its recorded device ID is
   absent from Machines. Record each cleanup step.
   [Tailscale device removal](https://tailscale.com/docs/features/access-control/device-management/how-to/remove)
   The revoke needs the YubiKey. Keep the encrypted accessor until revocation
   is confirmed. Once the old instance is gone, remove its public SSH pin
   in the cleanup PR. This works after an aborted restore or failed SSH
   connection because only the reviewed source holds the pin. Complete
   cleanup before provisioning another device with the same name.

Successful source tests qualify the command and role boundaries. A live record
must show the isolation checks, the stored-backup readback and cleanup.

## Three-voter production rollout (#743)

The openbao inventory group owns exactly the main voter and nodes -2/-3;
openbao_raft_new contains only the new nodes. The dedicated raft-playbook command
checks the existing main seal is unsealed transit BEFORE any role change, then
configures all three serially with transit. The ordinary playbook excludes openbao_raft_new, preserving #734 migration on
main and the standalone drill. The role also rejects static on new nodes. No init on followers.

TLS uses the role's existing Tailscale HTTPS certificates (public Let's Encrypt
chain), system ca-certificates bundle and explicit peer DNS servername in each
retry_join. It deliberately does not introduce the 4.2 machine identity CA as a
second server-TLS owner. API joins are HTTPS on 8200; cluster_addr advertises each
host's tailnet FQDN on 8201 (OpenBao negotiates cluster mTLS itself). The listener
binds 8201 on all interfaces so tailnet startup order does not prevent startup;
the create-time cloud firewall and host nft guard keep it tailnet-only.

OpenBao stores a voter's Raft address only at first init and at join, so a
later `cluster_addr` change and restart do not move it. Main was first
initialised alone at `127.0.0.1:8201` (#1168). `raft-check` fails until each
voter is at its own tailnet name.

Never move leadership off a voter while any voter is listed at a loopback
address. The listener binds 8201 on all interfaces, so a new leader sends
that voter's heartbeat to its own port, receives it and drops to follower:
no node can stay active. The old rejoin step did that with a step-down and
stopped OpenBao on 14 Nov 2026 (#1216); it is retired. The repair is
`platform-openbao raft-recover` (peers.json, no key): it stops the voters,
copies each Raft folder aside, writes each voter at its tailnet name and
starts them again. `scripts/openbao/test-raft-recover.py` proves it on a
real local cluster.
A voter restart can also move leadership, so `openbao-raft.yml` uses
`raft-check.sh --members` to check the registered voter addresses first.
If the cluster is still adding voters, only the new voters run, on the
release the existing voters are serving. For a version change, all voters
must be registered and serving. The play checks the active voter's existing
Raft heartbeat and applied-index metrics before moving on, and updates the
active voter last. If a registered voter is stopped but already has the
target package, the play can start just the stopped voter. Run the preflight
again before resuming the rolling upgrade.

Clients use any healthy voter, as the OpenBao docs allow: a standby sends a
write on to the leader (request forwarding, on by default). `bao_any_addr` in
`scripts/openbao/lib.sh` and `openbao_addr()` in `scripts/cloudflare/mint-token`
take the active voter, else an unsealed standby; the OpenBao Agent does the same
(`ansible/roles/openbao-agent`). Steps that act on one node (init, seal, Raft
repair, audit reads) keep `bao_addr <node>`.

Raft timing: `openbao_raft_performance_multiplier` is 5 (OpenBao's default),
which renders no line. The OpenBao docs recommend 1 for production. The
inventory sets 1 only after the #1168 repair passes, through
`platform-openbao raft-playbook`, which restarts one voter at a time.

Every voter keeps its own snapshot key. raft-staff registers the new nodes’ public
certificates through existing ephemeral-root staff setup; no new standing auth
write capability is granted. The gateway policy gains read+sudo on the exact
Raft configuration endpoint for raft-check, no peer mutation. Snapshot jobs first
query local /sys/leader, fail on unknown state, skip standbys before sign-in/upload,
and use a stable prod-forge-openbao R2 prefix. A leadership change during a running
snapshot may visibly duplicate a snapshot once; no distributed scheduler is added.
Audit uploads remain per-node with separate credentials. New-node R2 SOPS inputs
are host-specific and MUST exist before the role; main's IP-locked keys are never
shared. The snapshot freshness alert in tofu/grafana/security.tf aggregates the three
production voters into one backup domain, independently from unseal/drill.

Deploy/queue source and explicit unrun/bootstrap/restore gates:
[docs/deploy-drafts/openbao-raft](../../../docs/deploy-drafts/openbao-raft/record.md).
The [isolated restore drill](#restore-a-production-backup-on-the-isolated-drill-778)
is a separate live gate. It uses its own transit credential and the reviewed
unseal API route. The system CA
bundle remains deliberate: Tailscale renews public HTTPS certificate chains; pinning
one issuing intermediate would introduce another rotation owner and could strand
joins. DNS servername verification and tailnet peer restrictions remain mandatory.
Before raft-staff, raft-playbook must have pinned both new hosts using the existing
Ansible accept-new policy; strict verification in staff setup must never be relaxed.
