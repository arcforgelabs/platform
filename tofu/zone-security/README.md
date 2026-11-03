# zone-security

Security settings for the zone `arcforge.au` (platform#191 lane F, #203).
Not applied yet. DNS records are not here: GitOps step 5 imports them
(#20, #199). Edge rules are in `tofu/edge-rules`; DNS and zone change alerts
come from the audit logs in `tofu/edge-logs`.

## Why

Google can recover a locked-out `arcforge.au` Super admin by DNS proof
(Google Admin Help 33561, 6335621). So whoever controls or forges the
`arcforge.au` records can try a recovery of identity@ that goes around its
YubiKeys (#203). This stack and the steps below close the Cloudflare side.
The registrar side (VentraIP lock, owner second factor) is on Samuel's
checklist in #203.

| Resource | What |
|---|---|
| `cloudflare_zone_dnssec.site` | DNSSEC on. Output `ds_record` is the DS record for VentraIP. |
| `cloudflare_zone_setting.site["min_tls_version"]` | `1.2` |
| `cloudflare_zone_setting.site["tls_1_3"]` | `on` |
| `cloudflare_zone_setting.site["always_use_https"]` | `on` |
| `cloudflare_zone_setting.site["automatic_https_rewrites"]` | `on` |
| `cloudflare_zone_setting.site["ssl"]` | `full` (`ssl_mode`), the zone's live value on 27 Oct 2026: the origin must answer HTTPS. `strict` also checks its certificate; move to it once every proxied origin has a valid certificate. |

Bot Fight Mode stays off: it challenges apps and agents that call the
sign-in token address, and no rule can skip it.

## DNSSEC hand-over

1. Apply. `tofu output ds_record` shows key tag, algorithm (13), digest type
   (2) and digest. They are public.
2. Samuel adds the DS record at VentraIP (domain, DNSSEC). No other step
   needs his hands.
3. `dnssec_status` turns `active` within a day. Check with
   `dig +dnssec arcforge.au SOA` (the `ad` flag) and DNSViz.

Way back: remove the DS record at VentraIP first, wait 2 days (the parent
zone's DS time to live), then set `status = "disabled"`. Never in the
other order: a zone that is unsigned while its DS record stands stops
resolving.

## Alerts on DNS and zone changes

Cloudflare has no notification for a DNS record change. The account audit
log has every change (record, zone setting, DNSSEC, token), with who, from
where and which token. `tofu/edge-logs` pushes it (`audit_logs_v2/`) to the
bucket that Wazuh reads; Wazuh alerts on `ResourceProduct` DNS and zone
events (#185). A name-server or DS change at VentraIP is not in Cloudflare's
log: a Grafana Cloud synthetic DNS check on the `NS` and `DS` answers for
`arcforge.au` covers it (monitoring thread, #155).

## Cut the tokens that can edit DNS

On prod-forge-gateway (`sudo`, with a staff-approve approval):

    mint-token list --perm 'DNS' --perm 'Zone'

It prints each account token that can change DNS or zone settings, with its
policies, never a value. Keep only:

| Token | Why |
|---|---|
| The master agent token | Tier 0. It can mint any token. Forge server only. |
| `zone-security` plan and apply | This stack (DNSSEC needs DNS Write). |
| `edge-rules` plan and apply | Zone WAF only, no DNS Write. |
| `docs-site` apply | Its Worker custom domain makes one record. |
| `keycloak-host` apply (#171) | The `accounts` record, when that stack is applied. |
| `customers` apply (#117) | Each claw's records, when that stack is applied. |

One more token stays for now but is not in that list, because it has no DNS
or zone right: the Wazuh cloud audit poller, "Account Audit Logs Read",
read-only (#189). Remove it after Wazuh reads `audit_logs_v2/` from R2
(`tofu/edge-logs`).

Revoke every other one with `mint-token revoke <name>`. Tokens on a
person's profile are not in that list: Samuel checks them in the dashboard
(My Profile, API Tokens). Record the result on #203.

## Before the first apply

1. Read the zone's current `ssl` setting. The default `full` matches the
   live value read on 27 Oct 2026, so the first apply does not change it.
   Before `ssl_mode = "strict"`, check that each proxied origin has a valid
   certificate.
2. Apply `tofu/bootstrap` for the state bucket. Add `tofu/zone-security` to
   `PLAN_STACKS_MAIN` in `.github/workflows/plan.yml`.
3. Mint the stack token: Zone Settings Write, DNS Write and Zone Read on
   `arcforge.au` only, `--allow-ip` the forge server.
4. Samuel's yes, by Deploy record.

## Test

    tofu init -backend=false && tofu test

Fake provider, no credential, no network.
