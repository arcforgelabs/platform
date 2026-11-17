# Phone numbers for customer agents (V1)

Status: plan, 16 November 2026. Nothing is built. Clean-up of the old account: #1389.

Samuel, 16 November 2026: "prepare the entire environment for not v0 release but for v1 features
like fully ready to go phone number systems for users agents".

## Goal

A customer adds a phone number to their agent from the console. The number rings their own box.
Arc Forge never holds a call, a recording or a customer document after it is sent to Twilio.

## Box file

```yaml
phone:
  number: "+61871234567"   # optional until the bundle is approved
  bundle: BU...            # the approved regulatory bundle in the box's sub-account
  address: AD...           # that bundle's address
```

`phone: {}` makes only the sub-account (the console then makes the bundle in it). Removing the block,
then `twilio-box release`, releases the number and closes the sub-account.

## Shape

```text
caller ── PSTN ──> Twilio (parent account "Arc Forge platform")
                     └─ sub-account <box id>   one per box: number, regulatory bundle, box key
                          │ signed webhook + media stream (HTTPS / WSS)
                          v
                   <box id>-voice.arcforge.space   Cloudflare Tunnel only (customer boxes stay off the tailnet)
                          v
                   customer box: OpenClaw voice-call plugin (provider "twilio") -> the box's agent
```

| Part | Decision | Why |
|---|---|---|
| Account split | One Twilio sub-account per box, named by the box id only | A leaked box key reaches one box's numbers, not every customer. Twilio advises sub-accounts for resold numbers. Usage reads per sub-account give the bill per box. |
| Parent account | Holds no number. Primary business profile (Trust Hub) for Arc Forge: approved 16 November 2026. 2FA forced for every user. | The parent is the platform's control key, not a phone line. The approved profile does not give Australian numbers: each number still needs its own regulatory bundle (below). |
| Regulatory bundle | One bundle per customer, in their sub-account; end user = the customer's business | Australian local numbers need the business's Australian street address, Australian Business Number or Australian Company Number, a long-form company extract and the representative's identity ([Twilio, Australia](https://www.twilio.com/en-us/guidelines/au/regulatory)). Twilio reviews each bundle. |
| Customer documents | Console form posts them straight to Twilio's Supporting Documents API; we keep the bundle id and its state, never the file | No customer identity file in our store, repo, state or logs. |
| Webhook route | New host `<box id>-voice.arcforge.space` on the box's own tunnel, path `/voice/*` only, no Access login | Twilio cannot sign in to Access. The plugin checks every request's `X-Twilio-Signature` with the sub-account token and refuses a bad one. A Cloudflare rule allows only POST and WebSocket upgrade on that host. |
| Box key | The sub-account's own auth token, written by `twilio-box` to a root-only file on the gateway, then into the box's voice-call plugin config by `platform-customer-gateway` | Twilio signs each webhook with the account's auth token, and the plugin checks that signature, so the plugin needs the token itself. It reaches only one sub-account. Customer secrets are used, never read. |
| Code route | A gateway mint script `twilio-box <box id> <main SHA>` reads the box file's `phone:` block and makes the sub-account, the box key and the number. A Deploy record names each run. The bundle is made by the console at the customer's request | The OpenTofu `twilio/twilio` provider (0.18.46, checked 16 November 2026) has no sub-account resource, has no data sources, and its key resource does not return the key secret. So it cannot make what a box needs. A mint script is the admitted route for a key that a provider cannot make. The bundle holds customer data, so it stays out of state and repo. |
| Billing | Twilio bills the parent. `twilio-box meter` (a 15 minute timer) reads each sub-account's daily cost with that sub-account's own token and sends it to Metronome as `phone_usage` events for the box's account | One invoice to the customer, on the same Stripe route as the box. No parent key and no approval on a timer. The Metronome rate card sets the A$ price. |
| Spend guard | The same timer: when a box's cost this month passes `catalogue/phone.json` `cap_usd_month` (draft US$50), it suspends the sub-account with its own token and the unit fails, so the "Service failed" alert fires. Voice geographic permissions: Australia only | Stops toll fraud and runaway agents within about 15 minutes. A suspended sub-account keeps its number. Only a person resumes it, through a Deploy record. Twilio's own usage triggers need a public callback receiver, so they are not used. |
| Cancel | Box cancel releases the number and closes the sub-account after the cancel grace period | Rent stops. Same order runner stage as the box teardown. |

## Number life

```text
asked -> details sent -> bundle in review -> approved -> number bought -> live
                               |                                         |
                               └─ rejected (reason shown, resend) ─┘     └─ cancel -> released, sub-account closed
```

## Build order

1. This plan (pull request). Register rows for the Twilio keys.
2. Arc, in the seat browser: primary business profile, force 2FA, voice geographic permissions,
   make the parent Main API key `arcforge-platform` and put it with
   `scripts/openbao/put-parent.sh twilio/parent`. Hand step: Samuel signs in and touches the YubiKey.
3. `scripts/twilio/twilio-box plan|apply|release <box id> <main SHA>` (gateway mint script): the
   sub-account `arcforge-box-<box id>`, its auth token into `<box id>-twilio.env`, and the number
   with its voice webhook. Off unless the box file has `phone:` (number, approved bundle, address).
   The parent Main key is read from OpenBao `kv-admin/twilio/parent` after one staff approval.
   Tests with a fake Twilio API (`scripts/twilio/test-twilio-box`).
4. Built in #1391: `tofu/modules/gateway-edge` adds `<box id>-voice` (DNS on the box tunnel, only
   `^/voice/` paths to `localhost:3334`, everything else 404) when the box file has `phone:`.
   `platform-customer-gateway` reads `<box id>-twilio.env`; the `openclaw-gateway` role puts the token
   in `secrets.json` and turns on the stock voice-call plugin (Twilio, `publicUrl` on the voice host,
   inbound open, the token as a SecretRef). Passes `openclaw config validate` on 2026.10.9.
   Later: a Cloudflare rule that allows only POST and WebSocket upgrades on the voice host, and the
   speech settings the first proof call shows are needed.
5. Console: "Add a phone number" form, bundle submit, state shown to the customer.
6. `twilio-box meter` (timer `platform-twilio-meter`, off until its activation Deploy record, switch
   `platform_twilio_meter_enabled`): daily cost to Metronome, and the spend stop at `cap_usd_month`.
   Still to do: the `phone_usage` billable metric and rate card in `platform-console metronome-values`,
   a resume command for a suspended box, and the cancel path in the order runner.
7. Proof on `c0test`: one real Australian number, one call in, one call out, then release.

## Keys

| Register id | Kind | Where |
|---|---|---|
| `twilio-main-auth-token` | by-hand | Twilio console only. Rotate once the clean-up (#1389) is done. |
| `twilio-platform-key` | by-hand | Parent Main API key, OpenBao `kv-admin/twilio/parent`, read after one staff approval. |
| `twilio-box-keys` | code-mint | Each box sub-account's auth token, made by `twilio-box apply`. |

## Open points

- Twilio region: sub-accounts are made in the United States region (US1). Twilio also has an
  Australian region (AU1) with its own keys; move to it if customers ask for data in Australia.

## Not in V1

SMS (Australia needs extra sender registration), number porting in, toll-free and mobile numbers,
call recording storage.
