# Tailnet log streaming (#748)

Source only. No streaming, delivery or Wazuh ingestion is proved by this PR.
Two instances of `tailscale_logstream_configuration.logs` send configuration
and network flow logs to `arcforge-tailnet-logs`, under `configuration/` and
`network/`. Upload period: one minute, uncompressed JSON (no reader-side
compression dependency). Flow logging is already console-enabled per #194;
this stack does not manage tailnet policy, settings or tailnet lock. Flow
streaming does not depend on customer rebuild step 5.2.

## Provider and R2 contract

Pinned Tailscale provider 0.29.2 supports `log_type = configuration|network`,
`destination_type = s3`, a custom HTTPS `url`, `s3_region`,
`s3_authentication_type = accesskey` and the two S3 credential fields. Do not
use the generic SIEM `token` for R2 or AWS role authentication.

- [Versioned resource schema](https://github.com/tailscale/terraform-provider-tailscale/blob/v0.29.2/docs/resources/logstream_configuration.md)
- [Versioned implementation](https://github.com/tailscale/terraform-provider-tailscale/blob/v0.29.2/tailscale/resource_logstream_configuration.go): Create/Update SET the destination; the resource id is the log type. There is no disabled flag. A first apply activates streaming and may replace an existing destination of that type: inspect both current destinations before approval; stop on an unexpected one.
- [Tailscale S3-compatible streaming](https://tailscale.com/kb/1255/log-streaming): custom endpoint and access keys are supported. Empty uploaded files are normal, not delivery proof.
- [R2 S3 API](https://developers.cloudflare.com/r2/api/s3/api/): account endpoint `https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com`, region `auto`, PutObject/GetObject/ListObjectsV2 supported.

These documents and offline schema checks establish a compatible configuration,
not that Tailscale's hosted publisher actually writes to R2. That remains a live gate.

## State and security: class `main`

The stream writer credential is in state even though marked sensitive. State
and plan encryption is enforced, with a separate passphrase and R2 state bucket
`arcforge-platform-tfstate-tailscale-logs`. Never expose this stack's state,
plan env file or inputs to pull-request code. The plan OAuth client is read-only,
but its env also needs the stream writer input to evaluate the configuration;
that does **not** make it safe for a pull-request plan.

Bootstrap already owns the log bucket, its all-prefix 365-day lock and
`prevent_destroy` on bucket and lock. This change only adds the stack's state
bucket entry and documents both log types; it does not create a second log
bucket or change retention. No lifecycle deletion is configured: 365 days is a
minimum, not an automatic purge date. Retention/storage cost needs review in
the Deploy record; this source change authorises no spend.

Writer: `Workers R2 Storage Bucket Item Write` on **only**
`arcforge-tailnet-logs`, no account R2 permission or bucket administration.
[Cloudflare's permission](https://developers.cloudflare.com/r2/api/tokens/)
also permits object read/list (not a true write-only credential); do not claim
confidentiality from it. The lock stops deleting/overwriting young objects,
not reading them or adding junk. An account R2 admin can remove the lock:
keep bootstrap's admin token short-lived/revoked after apply, and preserve
the existing Wazuh Cloudflare lock-change alert. Neither stream nor reader
may receive that admin permission. No public bucket/custom domain is added.

## Later console/key batch (not run)

All live work requires its Deploy record, gateway queue slot and **Samuel's
own typed go for the reviewed commit**. Agent/thread text is not a go. No
keys are made, read, copied or printed by this PR.

1. Apply the reviewed bootstrap state entry through `platform-tofu`; verify
   the existing log bucket/365-day lock. Make the separate encrypted state
   passphrase through `platform-tofu new-state-key tofu/tailscale-logs` and
   commit only its SOPS output in a later approved change.
2. Mint separate state plan/read and apply/write S3 keys, each only for
   `arcforge-platform-tfstate-tailscale-logs`, gateway-address restricted,
   into `plan/tailscale-logs.env` and `apply/tailscale-logs.env`.
3. Samuel makes **both** console clients in one Trust credentials visit:
   `platform-tailscale-logs-plan` with `log_streaming:read` only, and
   `platform-tailscale-logs-apply` with `log_streaming` only. No join tags,
   `auth_keys`, policy scopes or `all:read`. After each console Copy click,
   the operator uses the existing workstation helper (no chat paste):

   ```sh
   scripts/gateway/place-copied --scopes 'log_streaming:read' plan/tailscale-logs.env TAILSCALE_OAUTH_CLIENT_SECRET
   scripts/gateway/place-copied --scopes 'log_streaming' apply/tailscale-logs.env TAILSCALE_OAUTH_CLIENT_SECRET
   ```

   The helper validates the exact returned scopes, places both ID and secret,
   and clears the clipboard on success. Stop on a mismatch; do not widen the
   allow-list speculatively. Do **not** use `place-oauth-client` (#194 handover
   [6485514324](https://github.com/arcforgelabs/platform/issues/194#issuecomment-6485514324)); it relies on the retired gateway password route.
4. Mint the separate stream writer on prod-forge-gateway with `mint-token`,
   `--perm 'Workers R2 Storage Bucket Item Write' --bucket arcforge-tailnet-logs`,
   `--fields s3 --s3-names TF_VAR_push_access_key_id,TF_VAR_push_secret_access_key`.
   It must work from Tailscale's publisher, not the gateway's IP: use
   `--any-ip` (allowed only for bucket-item access), not a gateway-only filter.
   Plan and apply need the **same** writer pair; never mint separate pairs
   into those files or a later plan would rotate the destination back.
   Reuse the approved gateway rotation/placement owner for multi-file placement;
   this PR adds no copy helper and does not authorise ad-hoc secret reads.
   Update the planned register rows with real creation/expiry/rotation dates.
5. A separate gateway-owner change must register this stack as `main` in
   `platform_plan_stacks` (`tailscale-logs: main`) and install the role.
   Do not add it to pull-request plan lists or auto-apply lists. This PR
   intentionally changes neither gateway-runner nor `plan.yml`. Read-only
   plan and write apply run only from reviewed main via `platform-tofu`.

## Reader handover: existing #185 owns it

No Wazuh host/role, credential placement or alert path is changed here.
The #185 Wazuh owner takes the reader on wazuh-1, independently of this
source stack. Use a **different**, bucket-only `Workers R2 Storage Bucket Item
Read` key; gateway-minted, placed through the existing approved Wazuh route,
never the stream writer or state key. Restrict to wazuh-1's verified egress
where practical. Register entry `tailscale-logs-r2-reader` is planned, not live.

[Wazuh aws-s3 options](https://documentation.wazuh.com/current/user-manual/reference/ossec-conf/wodle-s3.html)
provide `bucket type="custom"`, `service_endpoint` and `path`. Proposed reader:
the R2 account endpoint above, bucket `arcforge-tailnet-logs`, one input per
`configuration/` and `network/`, region `auto`, `remove_from_bucket=no`.
The deployed Wazuh 4.14.9 endpoint/region/JSON parsing and restart/deduplication
behaviour must be proved by that owner, not inferred from current docs.
Keep the existing Tailscale configuration API poller until the R2 reader
proves ingestion; then #185 owns any cutover so audit events do not double-page.
Rules/alerts (new node/client/key, policy change outside merge, lock change)
remain #185 work, not a competing reader implementation in this PR.

## Proof and live gate

Offline (synthetic values only; no provider calls/state backend). If schema
inspection needs the encryption variable, use a public synthetic passphrase,
never a real stack passphrase:

```sh
tofu -chdir=tofu/tailscale-logs init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/tailscale-logs validate
tofu -chdir=tofu/tailscale-logs test
tofu fmt -check -recursive tofu/
python3 -I scripts/secrets/expiry-watch --check
```

After a separate approved activation, record command, reviewed head and result:
- Read current destinations and stop on unexpected ownership. Review plans
  for only the new state bucket and the two intended destinations, no deletes.
- Prove one **non-empty** configuration event and one flow event as real R2
  objects in their separate prefixes (object names/counts/timestamps only in
  GitHub, no raw private logs/credentials). API success alone does not pass.
- #185 proves each kind reaches Wazuh and its intended rules, catches up after
  restart without losing or replaying alerts, and records evidence on #185/#194.
- Verify read-only reader permissions and lock presence without deleting,
  overwriting or weakening retained evidence. No destructive probe is approved.
- Plan after apply must be empty. Record runtime compatibility failures rather
  than assuming S3 compatibility suffices. Keep step 5.3 open until the live gate.

Way back is a separately approved reviewed destination change; the retained
bucket/lock stay intact. Resource deletion would stop streaming, not erase
objects, but **no deletion or safe-to-delete decision is authorised here**.
