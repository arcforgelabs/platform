# Incident 2026-10-24: Cloudflare account token exposed by PWNED_BY_ARK demo

| Field | Value |
|---|---|
| Date | 24 Oct 2026 (all times ACDT, UTC+10:30) |
| Type | Credential exposure (planned internal penetration demo, real live credential) |
| Credential | Cloudflare **account** API token `yak-test-gateway` (box secret `CF_LOGIN_TEST_TOKEN`) |
| Token ID | `d332073c3795ddead76b2b3a6a1b5cc9` |
| Account | `fdc03af65091401927c0557d895df743` |
| Status | **Closed — token deleted 16:21, verified dead.** Follow-ups open (see Gaps). |
| Owner | Ark (security). Trace and revoke executed by Yak with Samuel's approval. |
| Runbook | [`runbooks/cloudflare-leaked-token-trace.md`](../runbooks/cloudflare-leaked-token-trace.md) |

## Leaked value — fingerprint only

The raw secret is never recorded anywhere (chat, issue, repo, image). Matching is done by fingerprint:

```
fp_sha256_16 = 7b7ac582a4c7a1f3   # first 16 hex chars of SHA-256 of the value
last4        = 5ce1
len          = 53
```

The value is dead (returns 401). Token name, ID and account ID above are identifiers, not secrets.

## What happened

A demo proved that API keys saved through Grok Bot "secret cards" sit in plaintext on the shared box and are readable by any bot with one shell command. To make it visible, Ark wrote a proof file, `PWNED_BY_ARK.txt`, to the box and to Samuel's workstation desktop. The demo key turned out to be a **real, active** Cloudflare account token, not a throwaway.

## Timeline (ACDT)

| Time | Event |
|---|---|
| 00:16 | Samuel creates the token in the dashboard. |
| 00:17–08:55 | Legitimate use by Yak (login-test tunnel, Access apps/policies, service token, Zitadel IdP). |
| **12:53** | **Exposure.** PWNED_BY_ARK.txt written to the box and Samuel's workstation desktop. |
| afternoon | Trace: dashboard search matched names only, so the ID couldn't be found in the UI. Yak traced value → ID via `tokens/verify` (leaked bearer), then ID → details through the Cloudflare connector. |
| **16:07** | The **only** post-exposure token call: read-only "List Accounts", from Yak's box egress range `2a04:4e41:88::/48`. |
| 16:09 | Samuel views token details (dashboard). |
| 16:19 | Yak views token details (OAuth as Samuel). |
| **16:21** | **Deleted** by Yak via the connector, on Samuel's go. |
| after | Verified: `GET` on the ID returns **404**; the leaked value returns **401** on verify. |

## Real scope (wider than our notes)

Our notes described a narrow login-test token. Its real policies were:

- Account-wide **write** on Cloudflare Access: apps, policies, identity providers, organisations, **service tokens**
- **Cloudflare Tunnel** write
- **Workers Scripts** write

In an attacker's hands this could have rewritten who gets through Access, added an identity provider, minted service tokens, or redirected tunnels and Workers.

## Damage trace

- Source: Cloudflare v2 audit log, `GET /accounts/{acct}/logs/audit`, window 23 Oct 13:00Z – 24 Oct 06:30Z. Every API-token action records token ID, token name and source IP.
- Every call made with this token came from `2a04:4e41:88::/48` (Yak's box egress).
- **Conclusion: no changes were made with the token after exposure.** The single post-exposure use was a read ("List Accounts") at 16:07 from Yak's box.
- **Caveat: the audit log does not record every read.** The `tokens/verify` calls made during the trace did not appear. "No logged reads" does not prove "no reads"; it does prove no writes.

## Gaps and lessons

1. **Register lacked name and real scope.** We knew the env-var name, not the Cloudflare token name or its real policies. A credential register (name, ID, scope, location, consumer, expiry, revoke link, fingerprint) would have mapped the value in seconds.
2. **Connector couldn't ID the account token by value.** The dashboard only searches by name; the connector lacked the API Tokens scope until it was elevated with full access plus Account API Tokens Write. Least-privilege tracing is not yet rehearsed.
3. **Elevated Cloudflare connector grant left standing.** Revoke it now the trace is done: https://dash.cloudflare.com/?to=/profile/access-management/authorization
4. **PWNED_BY_ARK.txt still on Samuel's workstation desktop.** The token is dead, but the file should be shredded (and the box copy removed) to keep evidence discipline.
5. **Secret cards are plaintext on a shared box.** Any bot can read any card. Long-lived, wide-scope keys should not live there.
6. **Reads are not fully audited.** Damage trace must combine provider audit logs with network and machine-level sources.

## Cleanup, 25 Oct 2026 (about 15:00 UTC)

Samuel deleted every **user** API token in his Cloudflare profile except two:

| Token | Kind | Scope seen | Last used | Next step |
|---|---|---|---|---|
| `Cloudflare Agent Token - 2026-10-23` | User token | 1 account + user, 25 permissions | Oct 2x | Too broad. Replace with scoped account tokens, one per job. Record where it is stored. |
| `Cloudflare Tunnel API Token for arcforge.au` | User token | Cloudflare One network, 1 account, 1 zone (3 permissions) | Oct 12 | Keep. Narrow. |

- The leaked token was an **account** token, so it was never on this page. It was deleted on 24 Oct and verified dead (404 on the ID, 401 on the value).
- The **Global API Key** is still active. It has full rights on every account and zone, never expires and cannot be scoped. No file in `arcforgelabs/infrastructure` uses it (`X-Auth-Key` search: no match).
- The gateway's DNS token (`arc-forge-dns-automation`) is an **account** token, so the user-token cleanup did not touch it. It is still active.

Account API tokens, same night: Samuel deleted all 21 account tokens except `arc-forge-master` (about 400 permissions) to rebuild from scratch with OpenTofu. Accepted breaks: the gateway DNS automation (`arc-forge-dns-automation`) and, most likely, the stock OpenClaw R2 backups on Arc, Gandalf and Wit (the `litestream-*-openclaw-state` keys). `arc-forge-master` is now the only account token and the widest one; replace it first in the rebuild.

Open:

- [ ] Roll the Global API Key ("Change") once no consumer is found.
- [ ] Replace the agent token with scoped account tokens; add each to the credential register.
- [ ] Replace `arc-forge-master` with scoped tokens.
- [ ] New scoped tokens for gateway DNS and for each Gateway's R2 backup.
- [ ] Revoke the elevated Cloudflare connector OAuth grant (gap 3), which is not on this page.

## Follow-ups

- Process issue: incident-to-fix flow unproven end-to-end (Cloudflare first).
- Process issue: no process to trace damage and exposed systems after a key compromise.
- Key-compromise trace design and credential register: drafted, pending Samuel's approval.
