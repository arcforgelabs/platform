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
