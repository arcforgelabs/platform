# edge-logs

Cloudflare edge logs for Wazuh (platform#191, #185, #203). Cloudflare
Logpush writes three datasets into the R2 bucket `arcforge-edge-logs`;
`wazuh-1` reads it with rclone and its own read-only key. Grafana Cloud does
not read the bucket. Applied 27 Oct 2026 (#383).

| Job | Scope | What Wazuh gets |
|---|---|---|
| `audit_logs_v2` | Account | Every change in the account: DNS records, zone settings, tokens, members, with who, from where and which token. Wazuh alerts on DNS and zone changes (#203). |
| `firewall_events` | Account, every zone (adds `ZoneName`) | What the edge rules and Cloudflare blocked. DDoS attack traffic left out. |
| `http_requests` | Zone `arcforge.au`, 8 fields only | The requests, for context. DDoS attack traffic left out. |

`access_requests` (Access sign-ins) is left out: on 27 Oct 2026 Cloudflare
refused that account job with error 1004 ("exceeded max jobs allowed") while
the other account jobs were made. Keycloak, the sign-in service behind
Access, logs the sign-ins.

Objects land at `<dataset>/<YYYYMMDD>/…log.gz`: gzip NDJSON, RFC 3339 times.
The field list per dataset is in `main.tf` (`local.datasets`). Add a field
there only when Wazuh reads it.

`tofu/bootstrap` makes the bucket and its 30-day delete rule, because a
bucket needs an account-wide R2 right that no key on the gateway may hold.
No bucket lock: Wazuh keeps its own 90 days and the evidence archive a year.

## Keys

Made with `scripts/cloudflare/mint-token` on the forge server, never by this
stack (a token made by a token cannot make tokens):

- `arcforge-edge-logs-push`: `--perm 'Workers R2 Storage Bucket Item Write'
  --bucket arcforge-edge-logs --any-ip --fields s3 --s3-names
  TF_VAR_push_access_key_id,TF_VAR_push_secret_access_key` into this stack's
  plan and apply env files. Cloudflare's Logpush servers have no fixed
  address, so this one has no IP condition; it can only write log objects to
  this bucket.
- `arcforge-edge-logs-wazuh-read`: `--perm 'Workers R2 Storage Bucket Item
  Read' --bucket arcforge-edge-logs --allow-ip <wazuh-1 address>/32 --fields
  s3` into wazuh-1's SOPS file beside the archive key.
- The stack token: Logs Write and Zero Trust: PII Read on the account
  (Cloudflare needs both for the Access dataset), Logs Write and Zone Read on
  `arcforge.au`, `--allow-ip` the forge server.

OpenBao takes these over when that plan is approved.

## Cost

Logpush is on every plan since 30 September 2026. R2 is an internal
destination: 25 GB a month included, then US$0.03 a GB. On a Free zone,
zone jobs (`http_requests`) need the self-service Logpush subscription
first (zone › Observability › Logpush › Subscribe). Without it the API
says "exceeded max jobs allowed" (error 1004) with no jobs listed. A zone
holds at most 4 jobs. Set
`enabled = false` to stop every push and keep the jobs.

## Before the first apply

1. Apply `tofu/bootstrap` (state bucket and `arcforge-edge-logs`).
2. Mint the keys above. Add `tofu/edge-logs` to `PLAN_STACKS_MAIN` in
   `.github/workflows/plan.yml`.
3. Samuel's yes, by Deploy record.

## Test

    tofu init -backend=false && tofu test

Fake provider, no credential, no network.
