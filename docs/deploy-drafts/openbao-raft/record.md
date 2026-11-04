# Draft Deploy: OpenBao three-voter foundation (#742, #743)

Not an active Deploy record or approval. Copy each job into its own issue using
.github/ISSUE_TEMPLATE/deploy_record.yml; fill Source with reviewed merged main.
Replace every record=0 / queue=0 in queue.toml with those issue numbers, and all
uppercase runtime placeholders with observed values BEFORE preflight/go.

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
numbers, own job preflights, Samuel's own typed go, and coordinator slot. A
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
5. Seal each env to its matching inventory SOPS filename using the established
   approved bootstrap path; its source extension is a FOLLOW-UP gate, not an
   arbitrary sudo shell. Parent coordinates with #748 bootstrap owner. Register
   four long-lived tokens in docs/secrets/register.toml in that mint/secret PR.
   No token exists yet; no empty encrypted placeholders in this change.
6. Merge the encrypted inputs, then raft-playbook (preflight refuses non-transit
   main); serial role rollout includes main to replace its loopback cluster
   address. No operator init on followers. role generates keys on hosts only.
7. scripts/openbao/staff-ceremony.sh --raft MAIN_SHA on YubiKey workstation:
   ephemeral root applies peer-read policy and registers snapshot public certs.
   This is a SECOND, distinct recovery-kit PIN/touch, not a hidden mint sign-in.
8. platform-openbao raft-check MAIN_SHA: exactly the named 3 voters, one leader.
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

## Restore drill after three voters
Snapshots represent the whole cluster, uploaded only by the leader under the
stable prod-forge-openbao prefix. The standalone drill inventory has no peers
and MUST never join production. The old static-seal restore-drill.sh is NOT
valid for new transit snapshots: refuse operational use until #734's transit
restore follow-up sets the drill to transit, provisions its token securely,
permits only drill-to-unseal 8200 and verifies single-node restored membership
before reads (restore-force alone is not a claimed proof). Do not change the
production Raft membership to rehearse. No drill delete is authorised here.
