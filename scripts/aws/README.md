# Amazon Web Services: Claude in Australia

Amazon Bedrock runs Claude and open models in Sydney (`ap-southeast-2`) and
Melbourne (`ap-southeast-4`). These scripts set up our account so a call is
processed only in Australia and Bedrock keeps no copy.

```text
ClawRouter --Bedrock API key--> Bedrock, Sydney --au.* profile--> Sydney or Melbourne
                                retention mode: none (zero data retention)
```

| Script | Who runs it | What it does |
|---|---|---|
| `bedrock-au-account` | An agent on workstation-01, in Samuel's short `aws login` session (YubiKey) | Once, and safe again: data retention `none` in both regions (read back), IAM user `clawrouter-bedrock-au` with the Australia-only policy (`bedrock-au-policy.json`), a monthly budget alarm. |
| `bedrock-au-key mint` | Same session | A 90-day Bedrock API key for that user, to a pipe only, straight into ClawRouter's place step. `list` and `revoke-older` rotate it. |
| `bedrock-au-check` | Same session | Fails unless retention is `none` in both regions, the profile routes only to Sydney and Melbourne, and one short call answers. |
| `test-bedrock-au` | CI | Offline tests with fake `aws` and `curl`. |

## Rules

- Data retention mode `none` is an account setting per region, set through
  the Bedrock control plane (`PUT /data-retention`). It has no console screen.
  Source: https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html
- The caller policy allows only `au.*` inference profiles and models in the
  two Australian regions. It denies every other region, `global.*` and
  `apac.*` profiles, and any data retention change.
- Do not trust the `au.` prefix alone (AWS's own warning): `bedrock-au-check`
  reads the profile's real destinations.
- Grok, Kimi K3, GPT-6 and Claude Fable or Mythos are Global only from Sydney.
  The policy refuses them. Claude Fable needs retention (30 days) in any case.
- Session values reach `curl` on stdin, never in argv. No script prints a
  secret. The key goes only into a pipe.
- No long-lived AWS access key exists. The root user has the YubiKey and is
  not used after the account is open.
- End each sitting with `aws logout`. `aws login` keeps a refresh token in
  the login cache on workstation-01 until the session ends (up to 12 hours).
  This route is temporary. The target is a gateway job with a short OpenBao
  AWS role, and the console through staff Keycloak
  ([workstation rebuild, Sign-in state](../../docs/workstation-rebuild.md#sign-in-state)).

## Amazon SES: Keycloak sign-in mail

Samuel chose Amazon SES in Sydney on 16 November 2026. Keycloak sends by
SMTP to `email-smtp.ap-southeast-2.amazonaws.com:2587` (STARTTLS). Host mail
blocks (Linode closes 25, 465 and 587) do not cover port 2587, so no port
request is needed. As with Bedrock, `ses-mail` builds the AWS side once in
Samuel's sign-in session; `tofu/keycloak-host` (`mail-dns.tf`) adds the DNS
records and `tofu/keycloak` (`mail-ses.tf`, no AWS provider) has the switch. So no Keycloak run,
sign-up or mail needs an AWS sign-in.

```text
Keycloak (prod-keycloak and prod-keycloak-2) --SMTP 2587, IAM user keycloak-ses-smtp--> SES Sydney --> inbox
                                         bounces and complaints --> SNS topic --> email
```

| Script | Who runs it | What it does |
|---|---|---|
| `ses-mail account` | An agent on workstation-01, in Samuel's short `aws login` session (YubiKey) | Once: AWS Organizations on (this account becomes the management account), member account `arcforge-mail` for SES only, central root access management on (the member has no root password). Prints its id. |
| `ses-mail setup` | Same session | Once, safe again: SNS alerts, configuration set `keycloak-signin` (TLS required, bounces and complaints suppressed), identity `accounts.arcforge.au` with Easy DKIM, bounce subdomain, send-only IAM user `keycloak-ses-smtp`, US$10 budget alarm. Prints the three DKIM tokens (public). |
| `ses-mail guards` | Same session, once, safe again | Alerts stay free: SMS spend limit 0, service control policy `ses-mail-guard` on the mail account (`ses-mail-guard-scp.json`: no text or voice messages, alert subscriptions by email only, only the services sign-in mail uses, SES and SNS in Sydney only), and a budget that emails at the first cent of SNS spend. |
| `ses-mail smtp-key` | Same session; every 90 days | A new access key, turned into its SMTP password on the workstation, straight into `prod-forge-gateway` `plan/` and `apply/keycloak.env` through `sudo -n place-key`, on stdin only. Refuses when two keys exist. |
| `ses-mail revoke-older` | Same session, after the apply that uses the new key | Deletes every key but the newest. |
| `ses-mail verify-recipient <address>` | Same session | In the SES test area (sandbox) only: lets one address receive test mail. |
| `ses-mail production` | Same session, after SES reads the seal (DKIM) and bounce records back | Asks Amazon for normal sending (production access). Refused before the records read back. |
| `ses-mail check` | Same session | Names and states only. |
| `test-ses-mail` | CI | Offline tests with fake `aws` and `ssh`. |

Rules:

- `MAIL_ACCOUNT=self` keeps SES in the Bedrock account instead (no
  organisation). The separate account is the choice (16 Nov 2026).
- Alerts are email only, for bounces, complaints, rejects and rendering
  failures (no delivery delays, which repeat). SNS sends 1,000 alert emails a
  month free; `guards` closes every paid path around them.
- Before setup, check the public addresses of both customer Keycloak hosts.
  Set `SOURCE_IPS` to four comma-separated entries, one IPv4 /32 and one IPv6
  /128 per host. The `public_ips` output covers only the first host.
  Setup checks the count and format. The operator verifies host ownership.
  After setup, compare all four entries in `send-signin-mail` with the live hosts.
- The mail user can only `ses:SendRawEmail` as the sign-in sender, through
  this identity and set, from the two servers' addresses. It has no console
  password. It is the only long-lived AWS key (register row
  `keycloak-ses-smtp-key`); no AWS admin key exists outside Samuel's sign-in.
