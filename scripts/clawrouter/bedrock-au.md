# Claude Haiku 5.5 in Australia

The native provider uses the [AWS Anthropic Messages endpoint](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-messages-api.html) in Sydney. Its only permitted upstream model is the AU profile (Sydney and Melbourne). Route requests to `/v1/native/bedrock-au/v1/messages` with `model=bedrock-au/au.anthropic.claude-haiku-5-5`. Use an API key grant scoped to the tenant. Never expose the AWS key to the agent or browser.

## Local checks

From the platform root in the combined WSL lab run
`bash scripts/agent-lab/bedrock-once --fixture` as the lab operator.
This briefly replaces the loopback listener, uses the real Scout gateway,
checks the sorted response from a simulated provider and restores Ollama.
The fixture reads the sandbox balance but sends no usage.

For a paid run, first verify the approved amount, test identity, sandbox
writes and temporary credential lifetime. Use a separate test principal
with the [AU policy](../aws/bedrock-au-policy.json). Verify both regions and
the AU profile using a short AWS operator session on the lab host.

```bash
MODEL=au.anthropic.claude-haiku-5-5 bash scripts/aws/bedrock-au-check --preflight
# Only after preflight succeeds and the test principal is verified
USER_NAME=clawrouter-bedrock-au-test DAYS=1 bash scripts/aws/bedrock-au-key mint |
  bash scripts/agent-lab/bedrock-once --live
```

The named test user must already exist. For the console alternative, run
`aws bedrock get-account-data-retention --region REGION` in AWS CloudShell for
Sydney and Melbourne, and `aws bedrock get-inference-profile --region ap-southeast-2 --inference-profile-identifier au.anthropic.claude-haiku-5-5`.
Confirm the account and restricted IAM user before issuing a one-day
Bedrock service key. In the local lab only, CLOUDSHELL_CHECK can point to
the operator's private JSON readback with checkedAt (Unix seconds),
regionModes (region to mode), profile (ID), status and models (ARN array).
This is a manual attestation, not a signed AWS response. It expires after
ten minutes. Never include a key in this file. Use a private pipe for the
key and deactivate the credential immediately, even if inference fails.

The script accepts the key by pipe,
checks retention and destinations again, and loads it into a temporary
systemd credential. Only one fixed synthetic text prompt can leave the lab.
It strips the Scout session and system prompt. Check the token-priced AUD
receipt in the console and the separate AWS usage report. Remove only the
new test credential in IAM after the run and sign out of the AWS session.
Never use the production credential in the lab.

## Release and configuration

The staging build compiles the same provider manifest before the staff-only wrapper.
The wrapper still denies public inference and admin requests. For production,
set `bedrock_au=1` in the reviewed release manifest only in a release PR.
Use the normal hosted bundle build and review the resulting artifact before
promotion. Never copy the local candidate into the release. The source patch admits the AU model in the Messages price guard. The normal manifest compiler and native transport handle dispatch. CI checks the resulting catalog. Rebuild with the flag absent for rollback.

After deployment, use the authenticated admin API through the approved
gateway. Store a separate AU key as an enabled `api_key` grant for provider
`bedrock-au` at `PUT /v1/admin/upstream-grants/tenants/<tenant>/bedrock-au?mode=replace`.
Supply `credential` through the secret placement process. Use a dedicated
policy with the corresponding tenantId and these fields.

```json
{
  "providers": ["bedrock-au"],
  "models": ["bedrock-au/au.anthropic.claude-haiku-5-5"],
  "grantRouting": {"environmentFallback": false, "failover": false},
  "retainRequestContent": false,
  "budgetMode": "reserve"
}
```

Set an approved monthly limit. Leave requestCostMicros unset so ClawRouter
uses catalog pricing. The lab pairs each native receipt with the response
usage by request ID, converts USD nanos using daily_fx and submits the shared AI
meter in AUD 1e-8 units. Never treat a cumulative policy ledger as an
individual request in a shared deployment. Reconcile against final AWS charges
and verify pricing, IAM, retention and session isolation before production use.
The lab sends Anthropic Messages end to end. OpenClaw sets thinking and effort directly. The isolated lab buffers SSE until the usage receipt is verified and queued. Explicit caching stays disabled until cache pricing is supported. The 1,536 token output ceiling and up-front credit reservation must remain aligned.
