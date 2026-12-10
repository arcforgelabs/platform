# Draft Deploy: OpenBao three-voter foundation (#742, #743)

Not an active record or approval. Run it in the order's journal on the gateway
(docs/gateway-access.md, "The order and the journal") at reviewed merged main.
Replace every record=0 in queue.toml with the journal name, and all
uppercase runtime placeholders with observed values BEFORE preflight.

### Target
prod-forge-gateway; tofu/prod-forge-openbao; the three production OpenBao voters.
No customer hosts; unseal host is unchanged.

### Change
Add two boxes; configure transit-sealed TLS Raft, host-local snapshot identities,
leader-only uploads and read-only three-voter gate. Depends on #734's completed
live migration (#739/#740), not merely its merge; #757 supplies box source.

### Source
NOT RUN. Reviewed merged commits for #734, #742 and #743 required. Coordinator
owns queue slot and merge order. Never run branch code privileged.

### How it was applied
NOT RUN. Source only. Jobs and fixed commands are in queue.toml. Before any live
job: Deploy issues, actual provider plan, queue-check preflight with real issue
numbers, own job preflights and one go for the queue (docs/gateway-access.md). A
successful source queue preflight proves neither authority nor provider state.

Order:
1. Confirm #739/#740 complete, main unsealed transit, verified backup and recovery
   kit; review policy merge's apply-on-merge implications with queue owner.
2. Install reviewed gateway source via platform-role-self. Box provider plan MUST
   be exactly 6 additions, 0 change, 0 destroy, no replacements. Stop otherwise.
   Apply default workspace only after separate go; never drill workspace.
3. Read raft_nodes outputs using platform-tofu list-outputs, verify tailnet DNS,
   host fingerprints and public /32 + /128 addresses. Four R2 tokens below have
   unique per-node names, per-node IP locks, separate snapshot/audit buckets.
4. Mint all FOUR in one staff-approve --count 4 batch (one sign-in), exact repeated
   kv-admin/cloudflare/master reads. Mint commands must each pass --preflight
   first; never --any-ip. Minting/key delivery is NOT authorised by this source PR.
5. Seal each env to its matching inventory SOPS filename with
   `sudo -n platform-openbao bootstrap main` (step 7 of gateway-bootstrap.sh,
   #743); it opens one pull request with the four SOPS files. Set the
   four planned register rows in docs/secrets/register.toml to live, with observed
   made/expires dates in that mint/secret PR.
   No token exists yet; no empty encrypted placeholders in this change.
6. Merge the encrypted inputs, then raft-playbook (preflight refuses non-transit
   main); serial role rollout includes main to replace its loopback cluster
   address. No operator init on followers. role generates keys on hosts only.
7. scripts/openbao/staff-ceremony.sh --raft main on YubiKey workstation:
   ephemeral root applies peer-read policy and registers snapshot public certs.
   This is a SECOND, distinct recovery-kit PIN/touch, not a hidden mint sign-in.
8. platform-openbao raft-check main: exactly the named 3 voters, one leader.
   Inspect each timer, leader upload and standby skip, audit uploads per host.
   Controlled one-node failover/restart proof needs its own reviewed command and
   Deploy/go; no arbitrary stop/restart wrapper is introduced here.

### Result
NOT RUN: provider plan/apply; gateway install; mints; SOPS sealing; role/TLS join;
three live voters; leader election; reboot; real R2 upload; isolation/restore.
Source tests use synthetic data and no production credentials.

### How to undo
Stop and retain all Raft data if any gate fails. Never apply a source revert that
would destroy nodes, never restore a snapshot over production automatically.
Removing a peer/box requires a separately reviewed procedure, Deploy record and
Samuel's named-item delete go. Existing main and unseal resources are preserved.

### Step
#675, #193, #742, #743; customer step 5.2 stays blocked on live proof.

## Isolated backup restore
Snapshots represent the whole cluster, uploaded only by the leader under the
stable prod-forge-openbao prefix. The standalone drill inventory has no peers
and never joins production. Follow the [isolated restore runbook](../../../ansible/roles/openbao/README.md#restore-a-production-backup-on-the-isolated-drill-778)
under #778. Recoverability requires a live proof on a dedicated drill host with
the separate credential and verified route. Do not change production membership
to rehearse. Authorize the named drill cleanup in its own Deploy record.

Known-host order is intentional: raft-playbook runs first through ansible.cfg's
StrictHostKeyChecking=accept-new as root on the gateway, pinning the new tailnet
hostnames in /root/.ssh/known_hosts. Only after its verified completion may
raft-staff read the public snapshot certs with StrictHostKeyChecking=yes. A host
key mismatch stops both; do not keyscan, disable verification or run raft-staff
first. Verify the role-established fingerprints against the reviewed box record.

Give each job the checked commit (40 characters), not the word main:
queue-check stops a job whose --head is main (#1176). At each queue slot compare
the dispatcher's printed commit with the queue-check job approved --head;
abort on a mismatch.


Before the operator applies the Tailnet policy, verify no existing drill device
still carries legacy `tag:openbao`. An already-created host ignores first-boot
metadata changes. Use a reviewed fresh drill with `tag:openbao-drill` only.

The cluster snapshot alert now groups only the three production voter hostnames
into one cluster backup domain; unseal/drill retain independent domains. Run the
native offline PromQL regression with promtool on PATH:
python3 scripts/openbao/test-snapshot-alert.py. Grafana source validation is not
an alert deployment; the query rollout still needs its own reviewed Deploy/go.
