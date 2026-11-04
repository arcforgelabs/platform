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
runtime plan credentials or inputs to pull-request code. Although plan OAuth
is read-only, this provider configuration needs the **same R2 writer pair in
both plan and apply**. A holder of the plan credentials can therefore write
objects to the log bucket. Class `main` keeps those credentials off
pull-request plans; it does not remove the write capability. This is a known
current edge, **not Samuel-approved runtime-risk acceptance**. #756 owns any
later credential-delivery mitigation; apply-only loading must be proved
against the provider requirements, not assumed to work. The live gate on
#748 remains open.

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

## Credential migration and later Deploy sequence (not run)

**#756 and #758 supersede the two-manual-client/env-file target in #194 and
#748 comment 6630350331.** The failed 4 Nov placement proved the current
file-based helper requires a pre-existing env file. That client was deleted
by the operator thread; no credential from that attempt is assumed usable.
This PR does not repair helpers or implement an identity stack.

Target owner split:
- #756 owns the gateway machine-certificate/OpenBao Agent, runtime reads of
  `kv-platform/stacks/tailscale-logs/plan` and `.../apply` inside the throwaway
  unit, checked variable names, mint/rotation/placement and env-file fallback
  migration. Apply credentials must remain unavailable to pull-request plans.
- #758 owns automated Tailscale identities: plan `log_streaming:read` and
  apply `log_streaming` only, written directly to those OpenBao paths where
  stored clients remain necessary. Prefer a federated identity only after
  its token exchange is proved for this caller. No `all:read` or policy/join
  scope is needed by this stack.
- The **single human console step** is #758's root `oauth_keys` client (plus
  only any verified API-required scopes), stored in OpenBao by that owner.
  Do not ask Samuel to make two new per-stack clients. Never transfer that
  root credential to this stack. The existing `place-copied --scopes` route
  is historical fallback only, not the target; `place-oauth-client` is stale.

All live work requires a Deploy record, gateway queue slot and **Samuel's
own typed go for the reviewed commit**. Agent/thread text is not a go.
No keys are made, read, copied or printed by this PR. Later queue gates:

1. #742/#743 OpenBao nodes 2 and 3 must be **live and proved**, not merely
   merged; #756 explicitly requires HA before runtime-key live use. #756's
   Agent/policy/runtime path and #758's identity provisioning/token exchange
   must also be merged, deployed and proved by their owner. Code here can
   proceed while those dependencies are unfinished; activation cannot.
2. Apply the reviewed bootstrap entry via `platform-tofu`; verify the log
   bucket/365-day lock, then make this stack's state passphrase with
   `platform-tofu new-state-key tofu/tailscale-logs`. Only its encrypted SOPS
   output goes into a later approved change. #756 owns state plan/read and
   apply/write credentials for `arcforge-platform-tfstate-tailscale-logs`,
   gateway-address restricted, in the two runtime paths above.
3. #758 provisions/proves this stack's exact plan/apply identities. #756
   supplies `TAILSCALE_OAUTH_CLIENT_ID` / `TAILSCALE_OAUTH_CLIENT_SECRET`
   when stored OAuth is the selected route; a federated route needs its own
   proved runtime integration, not an invented env contract in this PR.
4. #756 supplies the separate stream writer as `TF_VAR_push_access_key_id` /
   `TF_VAR_push_secret_access_key` in both runtime paths. Bucket-item Write
   on `arcforge-tailnet-logs` only; no account R2 right. Tailscale's hosted
   publisher cannot use a gateway-only IP filter: bucket-item-only
   `--any-ip` is the existing mint option. Both paths need the **same** pair,
   not separately minted keys that a later plan would rotate back. Update
   planned register rows with actual dates; writer rotation must update
   OpenBao **and** both Tailscale destinations before the old key is revoked.
5. A separate gateway-owner change registers `tailscale-logs: main` in
   `platform_plan_stacks` and installs it. No pull-request credentialed
   planning or automatic activation. This PR changes neither gateway-runner
   nor `plan.yml`. If #756 temporarily uses legacy files for another stack,
   that is a recorded fallback, not permission to bootstrap these new manual
   clients. No old-key/file delete is authorised by this source change.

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
