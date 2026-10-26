# edge-logs

Cloudflare edge logs for Wazuh (platform#191, #185). Cloudflare Logpush
writes three datasets into one R2 bucket; `wazuh-1` reads it with rclone and
its own read-only token. Grafana Cloud does not read the bucket. Not applied
yet.

| Resource | What |
|---|---|
| `cloudflare_r2_bucket.logs` | `arcforge-edge-logs`, Oceania. No bucket lock. |
| `cloudflare_r2_bucket_lifecycle.logs` | Delete every object after 30 days (`retention_days`). Wazuh keeps its own 90 days; the evidence archive keeps a year. |
| `cloudflare_account_token.push` | Object write on this bucket only. Its S3 key pair goes into the jobs. |
| `cloudflare_logpush_job.edge["access_requests"]` | Account job. Sign-ins through Cloudflare Access. |
| `cloudflare_logpush_job.edge["firewall_events"]` | Account job, every zone (adds `ZoneName`). DDoS attack traffic left out. |
| `cloudflare_logpush_job.edge["http_requests"]` | Zone job for `arcforge.au`, 8 fields only. DDoS attack traffic left out. |
| `cloudflare_account_token.wazuh_read` | Only when `wazuh_reader_cidrs` is set: object read and list on this bucket, from those addresses only. |

Objects land at `<dataset>/<YYYYMMDD>/…log.gz`: gzip NDJSON, RFC 3339 times.
The field list per dataset is in `main.tf` (`local.datasets`). Add a field
there only when Wazuh reads it.

## Cost

Logpush is on every plan since 30 September 2026. R2 is an internal
destination: 25 GB a month included, then US$0.03 a GB. Storage for 30 days
of these fields is small. Set `enabled = false` to stop the push and keep
the jobs.

## Token rights

The stack token, from `scripts/cloudflare/mint-token`, needs on the account:
Logs Edit, Zero Trust: PII Read (Cloudflare needs both for the Access
dataset), Workers R2 Storage Edit (bucket and lifecycle), and Account API
Tokens Edit (the push and reader tokens); on zone `arcforge.au`: Logs Edit
and Zone Read. It is a strong token: apply only from the forge server, by
Deploy record. OpenBao takes it over when that plan is approved.

## After apply

The `wazuh_reader` output is sensitive. The deploy step moves it into
wazuh-1's SOPS file beside the archive key; nobody prints it. The Wazuh
thread writes the rclone puller and the rules.

## Before the first apply

1. Add `edge-logs` to the stack list in `tofu/bootstrap` and to
   `PLAN_STACKS_MAIN` in `.github/workflows/plan.yml`.
2. Get wazuh-1's public address for `wazuh_reader_cidrs`.
3. Samuel's yes.

## Test

    tofu init -backend=false && tofu test

Fake provider, no credential, no network.
