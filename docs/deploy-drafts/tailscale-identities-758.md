# Draft deployment / queue contract — #758

NOT approved, NOT a runnable queue. Insert actual Deploy/queue issue numbers,
reviewed main heads and exact expected plans after independent review. No
live keys/resources/read/copy/plan/console action has occurred.

Order:
1. Reviewed #742/#743 HA and #756 runtime/systemd isolation gates; retain the
   snapshot public-cert and exact Raft capability contracts. Install reviewed
   role source with sudo -n platform-role-self main. No changed allow rule.
2. Approved bootstrap apply adds only arcforge-platform-tfstate-tailscale-identities.
   Generate/merge its SOPS passphrase with the existing new-state-key form.
   Mint only its state-bucket plan/apply R2 keys directly into #756 Bao paths.
   Then set `platform_stack_key_sources: {tailscale-identities: openbao}` and
   run the role, BEFORE step 3: with the default `{}` platform-tofu looks for
   apply/tailscale-identities.env and the first apply stops.
3. Samuel's ONE eventual root-client console action, exact management scopes
   oauth_keys/federated_keys, then #756 place-copied --openbao into apply/
   tailscale-identities. No pre-created envfile. Do not create now.
   Root delegation preflight, the first live step after placement: the root
   creates one throwaway `log_streaming:read` child, its granted scopes are
   checked, and it is deleted by a named delete. If Tailscale refuses (a client
   may only grant scopes it holds), stop: a wider root needs a new reviewed
   scope list and Samuel's go. Nothing widens automatically.
4. First apply: default box/federation flags false; expect three OAuth clients
   (log plan/apply and management plan reader), no deletes. Publication job:
   sudo -n tailscale-place-clients main. Its key_reads list contains exactly
   kv-admin/data/platform/stack-write, one staff-approve sign-in. Verify exact
   granted scopes and refreshed tags; then complete consumer proof and empty
   plans, record actual dates.
5. #759 owns TWO stream destinations and six planned register rows. Reuse
   those rows and prove both destinations ingest. The R2 writer's rotation
   is a separate delivery job: #771 reports consumer_delivery_required and
   never revokes that writer automatically from a KV update.
6. Later reviewed box activation/source generation. Known blocker: a client
   can set only tags that its own tag owns (tofu/tailscale/README.md, Deploy
   #267), and policy.hujson gives tag:customer, tag:gateway, tag:openbao and
   the other box tags only to autogroup:owner. An untagged root will get a 400
   for every box client. Box activation first needs a tagged root and a
   tagOwners change in its own reviewed tofu/tailscale PR (that stack applies
   on merge). Later federation only
   after the held OIDC integration contract is proved. No new scheduler:
   existing secret-expiry/queue owner drives retained-generation rotations.

Every job needs its own Deploy record, source file list, exact scopes/paths,
plan counts, sign-ins and Samuel's own typed go through the native queue
form/checker. No old file/client revoke is bundled. Each needs a later named
live delete AFTER proven replacement; prevent_destroy remains until that
separately reviewed deletion change. No root shell/password or force merge.

Rollback is a reviewed active_generation pointer to a retained, proven-valid
client and re-publication under fresh authority—not silent stale-file fallback
or a claim of multi-object rollback. Failed/uncertain publication retains both
clients and lists a reconciliation gate; no automatic secret/resource delete.

The new `.github/labels.json` entry makes tofu/github plan a label create. That
stack does not apply on merge and is Samuel's review area: apply it with its
own Deploy record soon after merge, before any later PR could make the label
another way.
