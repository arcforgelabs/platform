# Runbook: trace and revoke a leaked Cloudflare API token

Status: proven once (incident 24 Oct 2026, yak-test-gateway). Scope-only connection NOT yet rehearsed.

## What you start with
Only the leaked token value (from a file, log, paste, etc.).

## Steps
1. **Value -> ID (no extra permissions; uses the leaked token itself).**
   - Account token (`cfat_...`): `GET /accounts/{account_id}/tokens/verify` with the leaked value as Bearer.
   - User token: `GET /user/tokens/verify`.
   - Returns token ID + status + expiry. Do not print the value anywhere.
2. **ID -> name, scope, last used.**
   - `GET /accounts/{account_id}/tokens/{id}`.
   - Needs **Account API Tokens Write** (`account-api-tokens.write`). Read-only connector scopes are refused (403, code 9109).
   - Dashboard search matches names only, so the ID alone can't be found in the UI.
3. **Revoke (with Samuel's go).** `DELETE /accounts/{account_id}/tokens/{id}`, then confirm `GET` returns 404 and the leaked value gets 401 on verify.
4. **Replace.** Mint a narrower token, deliver via masked form, update the credential register (name, ID, expiry, dashboard link).

## Access the tracing bot needs
- Proven: the Cloudflare MCP connector (via Grok Bot) connected with the displayed "full access" option plus the sensitive Account API Tokens Write scope selected.
- To rehearse: a custom connection with ONLY Account API Tokens Write (no full access). If it works, request just that scope during an incident, then revoke the grant at https://dash.cloudflare.com/?to=/profile/access-management/authorization afterwards.
- Limitation: **user-level tokens** (`/user/tokens/{id}`) can't be read or revoked through any OAuth connection. They need an API token with API Tokens Read/Write, or the dashboard at https://dash.cloudflare.com/profile/api-tokens.

## Incident 24 Oct 2026 (record)
- Leaked: CF_LOGIN_TEST_TOKEN = `yak-test-gateway`, ID d332073c3795ddead76b2b3a6a1b5cc9, account fdc03af65091401927c0557d895df743.
- Exposed 12:53 ACDT by Ark's demo file PWNED_BY_ARK.txt (box + Samuel's workstation desktop).
- Real scope (wider than our notes said): account-wide write for Access apps, policies, IdPs, orgs, service tokens; Cloudflare Tunnel; Workers Scripts.
- Last token call 16:07 ACDT (read-only "List Accounts" from Yak's box range; see damage trace below). Deleted 16:21 ACDT at Samuel's go; verified 404 + 401.
- Fingerprint of the leaked (now-dead) value — the raw value is never recorded: `fp_sha256_16=7b7ac582a4c7a1f3`, `last4=5ce1`, `len=53`.
- Full incident record: [`incidents/2026-10-24-pwned-by-ark-cf-token.md`](../incidents/2026-10-24-pwned-by-ark-cf-token.md).
- Gaps found: register lacked name and real scope; connector lacked the tokens scope; elevated grant left standing afterwards.

## Damage trace for incident 24 Oct 2026 (Cloudflare audit log, account fdc03af6...)
Source: GET /accounts/{acct}/logs/audit (v2), 23 Oct 13:00Z to 24 Oct 06:30Z. Each API-token action records token id + name + source IP.
Dashboard: https://dash.cloudflare.com/fdc03af65091401927c0557d895df743/audit-log
All token calls came from 2a04:4e41:88::/48, which is Yak's box egress (box public IP checked: 2a04:4e41:88:c12c::...).
- 24 Oct 00:16 ACDT: Samuel creates token (dash).
- 00:17-00:23: Yak creates login-test tunnel a90b6808..., Access app 193526f3... + policy, tunnel config, Access IdP.
- 07:45-07:50: Yak updates tunnel config, creates a service token + Access app, polls tunnel.
- 08:55: Yak adds Access IdP 104e60b6... (Zitadel login-test).
- 12:53: EXPOSED (PWNED_BY_ARK.txt).
- 16:07: one token call after exposure, "List Accounts" (read only), from Yak's box range.
- 16:09: Samuel views token details (dash).  16:19: Yak views details (OAuth as Samuel).  16:21: Yak deletes token (OAuth as Samuel).
Conclusion: no changes made with the token after exposure; the only post-exposure use was a read from Yak's box.
Caveat: the audit log records changes and many reads, but not necessarily every read request (e.g. tokens/verify did not appear).
