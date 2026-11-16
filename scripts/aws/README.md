# Amazon Web Services: Claude in Australia

Amazon Bedrock runs Claude and open models in Sydney (`ap-southeast-2`) and
Melbourne (`ap-southeast-4`). These scripts set up our account so a call is
processed only in Australia and Bedrock keeps no copy (platform#1137).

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

## Amazon SES: Keycloak sign-in mail

Samuel chose Amazon SES in Sydney on 16 November 2026. Keycloak sends by
SMTP to `email-smtp.ap-southeast-2.amazonaws.com:2587` (STARTTLS). Host mail
blocks (Linode closes 25, 465 and 587) do not cover port 2587, so no port
request is needed. `tofu/keycloak` (`mail-ses.tf`) builds the SES side; this
script sets up the account around it.

```text
Keycloak (prod-keycloak) --SMTP 2587, IAM user keycloak-ses-smtp--> SES Sydney --> inbox
                                         bounces and complaints --> SNS topic --> email
```

| Script | Who runs it | What it does |
|---|---|---|
| `ses-mail account` | An agent on workstation-01, in Samuel's short `aws login` session (YubiKey) | Once: AWS Organizations on (this account becomes the management account), member account `arcforge-mail` for SES only, central root access management on (the member has no root password). |
| `ses-mail roles` | Same session | Once, safe again: roles `keycloak-mail-plan` (read only, `ses-mail-plan-policy.json`) and `keycloak-mail-apply` (`ses-mail-apply-policy.json`) in the mail account. Both trust only the admin and last one hour. A US$10 monthly budget alarm. |
| `ses-mail place <plan\|apply>` | Same session, just before the gateway plan or apply | A one-hour role session to `prod-forge-gateway` `plan/` or `apply/keycloak.env` as `TF_VAR_aws_mail_session`, through `sudo -n place-key`, on stdin only. |
| `ses-mail verify-recipient <address>` | Same session | In the SES test area (sandbox) only: lets one address receive test mail. |
| `ses-mail production` | Same session, after SES reads the seal (DKIM) and bounce records back | Asks Amazon for normal sending (production access). Refused before the records read back. |
| `ses-mail check` | Same session | Names and states only. |
| `test-ses-mail` | CI | Offline tests with fake `aws` and `ssh`. |

Rules:

- `MAIL_ACCOUNT=self` keeps SES in the Bedrock account instead (no
  organisation). The separate account is the recommendation.
- The apply role cannot send mail, change account settings or give the mail
  user a console password or wider policy. It manages IAM users only under
  `/keycloak-mail/`.
- The gateway session has its base64 padding removed, because
  `platform-tofu` reads env lines with `IFS='='`. `tofu/keycloak` adds it back.
- The only long-lived AWS key is the SMTP access key of `keycloak-ses-smtp`
  (register row `keycloak-ses-smtp-key`). It can only send from the sign-in
  sender, from prod-keycloak's addresses.
- Once `ses_enabled` is true, every `tofu/keycloak` plan or apply needs a
  fresh session in its env file, because OpenTofu reads the AWS side on each
  run.
