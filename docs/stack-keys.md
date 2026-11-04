# Stack credentials in OpenBao (#756)

Source-only. Nothing is cut over in this PR. #742/#743 HA proof, review, a
Deploy record and Samuel's own typed go precede any install/read/write.

## Contract and plan/apply boundary

KV v2 mount kv-platform; JSON object of environment names to string values
at stacks/<stack>/plan and stacks/<stack>/apply. API paths add /data/ after
the mount. State passphrases remain SOPS-owned.

The gateway's stock Agent uses prod-forge-gateway-stacks, not the privileged
bootstrap certificate identity. Its stack-key-reader policy has no KV write
or token-creation ability. No token reader users or env templates are
configured. The Agent token and certificate never enter a unit.

After the existing gate accepts a stack and mode, installed root code asks
Bao to response-wrap that exact KV read, for 60 seconds. Root receives only
a wrapping capability; it never receives plaintext stack values. The
transient unit unwraps once, validates the complete object against the
existing allowed-name expression, then execs the installed sandbox with an
ephemeral environment. No provider envfile is written in this mode. The
systemd credential contains only the wrapping capability.

A plan receives a capability for its exact plan response, not the Agent
token, a machine certificate, or a general read token. Changing the CLI path
cannot turn it into apply authority. A used/expired capability cannot be
reused. The existing main class still protects state containing secrets;
wrapping does not make secret-holding state PR-safe. The unit gets network
access to configured Bao host addresses, in addition to its existing egress
policy. Real systemd proof remains a live gate, not a synthetic-test claim.

## Placement, minting and migration

place-key --openbao plan/<stack>.env NAME reads stdin, requests one existing
staff-approve control-group approval on
kv-admin/data/platform/stack-write, then CAS-merges the field into Bao.
The sentinel is a nonsecret authorization marker, not a provider credential.
No envfile need exist. --replace explicitly replaces an existing field.
A TAILSCALE_OAUTH_CLIENT_SECRET places ID and secret atomically under one
approval. place-copied --openbao --scopes '<exact scopes>' uses this route,
still validating vendor acceptance first. No saved sudo allow rule widens.
Never put a value in argv, a queue or an issue.

mint-token mint ... --openbao-path kv-platform/stacks/<stack>/<plan|apply>
CAS-merges new fields after its existing parent approval. Legacy
--openbao-path <path> remains create-only under secret/ for customer keys.
Existing rotation plans may list openbao_stacks = ["stack"]; these paths
become the owner and preserved envfiles for those stacks are not scanned or
updated. Update that list in the same reviewed cutover as
platform_stack_key_sources. No scheduler is added.

Write acknowledgment is not effect proof: a failure before any KV write can
clean up an unused new token. Once a write was attempted, every failed result
(including CAS/permission errors after an internal client retry) requires
exact-field readback. Only a higher version containing the intended fields
confirms commit. An old version, missing path or failed readback is unresolved,
not proof of noncommit: keep the new token, fail closed and reconcile using
reported destination/token ID. Never roll KV back blindly or use stale files.

Rotation matches only the explicit AWS state and TF_VAR_push_* log-writer
pairs; other custom names remain refused until separately modelled. A log writer is an external consumer:
regular rotate reports consumer_delivery_required and exit 3, without minting,
swapping or revoking that writer. Other approved state-key jobs may complete;
read the complete report. The dedicated follow-up must apply both Tailscale
stream destinations (or the owning Logpush consumer), prove replacement
consumption/delivery, then request a separately named old-writer revoke.
Mapping the pair is not end-to-end rotation acceptance. Do not mark the log
writer rotation cutover ready from KV readback alone.

sudo -n place-key --migrate-openbao plan/<stack>.env copies one existing
regular root-owned 0600 file, under the existing folder lock, into a new
Bao path with CAS=0. The --preflight option checks only names and source
permissions, with no value read or API call. Repeat separately for apply. It never sources a file,
prints a value, overwrites a path or removes the original file. Malformed,
duplicate, disallowed and empty inputs stop it. GITHUB_APP_PERMISSIONS is a
mint descriptor, not an environment variable: keep that stack on file
fallback until a reviewed in-unit App-token contract exists. Migration
refuses it rather than storing a nonworking descriptor.

## Recorded per-stack cutover

1. Install source via sudo -n platform-role-self main, initially with
   platform_stack_keys_agent_enabled: false and empty
   platform_stack_key_sources. No source PR claims values moved.
2. With the approved staff ceremony, configure the KV mount, reader policy,
   certificate role and approval sentinel. Enable the Agent in a separate
   reviewed main change. Record cert expiry/rotation in the register.
3. Migrate both modes or place all required fields (including state bucket
   access) directly. Keep the files. Empty plans using each new mode and
   actual apply-key negative controls precede accepting cutover.
4. A per-stack PR sets platform_stack_key_sources: {<stack>: openbao} and
   lists that stack in the owned rotation plan's openbao_stacks; update its
   existing register rows with the actual OpenBao location and evidence.
   After selection, absence, sealing, TLS, malformed data or a denied Bao
   response fails closed; it never falls back to a stale file.
5. Operator apply/destroy use an isolated pty: the same unit shows the plan,
   asks for confirmation, then applies that saved plan. Destroy still
   checks exactly the named single deletion before asking. Its nonsecret
   source archive is a root-created temporary /run file, bound read-only
   into only that unit; credentials never enter that archive. Output and
   list-outputs use piped units; list-outputs masks sensitive values and
   root-only output pipes JSON only to its installed consumer.
6. Removal/shredding of each named old file is a later live delete with a
   separate queue entry and Samuel's own named-delete approval. No source
   cleanup or migration grants deletion. Revoke old provider clients
   separately, only after consumer proof.

Live proof omitted: Agent on the real gateway, HA availability, exact
systemd filesystem/egress denial, no-change plans, provider permissions,
rotation delivery and consumers. No live credentials were touched.
