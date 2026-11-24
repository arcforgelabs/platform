# Arc Forge HubSpot app (OAuth)

Issue: #1723. Status: step 1 in code, nothing applied. Priority: low (Samuel, 24 November 2026).

## Goal

A customer connects HubSpot to their box with one "Connect HubSpot" click. They do not make a HubSpot app, copy a token, or set up webhooks. Eli's box uses a project app made by the HubSpot CLI (`/mnt/project-files/eli-hubspot/reef-project/`) until this is live.

## Parts

| Part | Where | Holds |
| --- | --- | --- |
| HubSpot developer account | HubSpot (free supplier account) | The app. Sign-in password in Bitwarden, YubiKey second step. |
| Arc Forge app | `extensions/hubspot/app/` (HubSpot CLI project, `distribution: marketplace`, `auth: oauth`) | Scopes, one redirect URL, one webhook target. |
| Console helper | `ui/worker/hubspot.ts` | The client secret and the box-key master (Worker secrets, from OpenBao). The portal-to-box list (D1 `hubspot_portals`). No HubSpot token. |
| Box | HubSpot plugin (`extensions/hubspot`) | Its own refresh token and its own box key, in the box protected store. |

## Flows

1. **Connect.** An Owner or Admin clicks Connect HubSpot for a box. The console signs a state (account, box, person, 10 minutes) and sends the person to HubSpot. HubSpot sends them back to `/api/hubspot/callback`. The console swaps the code for tokens, checks that the portal is on no other box, and sends the tokens to `https://<box>-hooks.<zone>/hubspot/oauth/install`, signed with the box key. When the box takes them, the console writes the portal-to-box row and forgets the tokens. When the box does not take them, nothing is linked.
2. **Refresh.** An access token lasts 30 minutes. The box sends its refresh token to `POST /hubspot/token`, signed with its box key. The console adds the client secret, asks HubSpot, checks that the answer is for the portal on this box, and returns the new access token. It keeps nothing. If HubSpot refuses (app removed), the box asks its people to connect again.
3. **Events.** HubSpot sends the events for every portal to `POST /webhooks/hubspot`. The console checks HubSpot's v3 signature (client secret), groups the events by `portalId`, and sends each group to its box's `/hubspot/webhook`, signed in the same v3 shape with that box's key. The plugin's webhook code (`extensions/hubspot/src/webhook.ts`) stays the same; only its secret changes from the app secret to the box key.

## Why this split (decision card in the thread)

HubSpot needs the client secret for every token swap and every refresh. If each box held it, one leaked box would give the secret that signs the events for every box. If the console held every token, one leak would give every customer's CRM. Here the console holds one secret and no tokens; each box holds only its own token and key.

## HubSpot rules

Confirmed in HubSpot's developer docs (24 November 2026):

- A marketplace app that is not listed installs in up to 25 accounts (developer test accounts do not count). Listed: no limit. A private OAuth app: 10 allowlisted accounts. A static-auth app: 1 account. ([manage apps](https://developers.hubspot.com/docs/apps/developer-platform/build-apps/manage-apps-in-hubspot))
- To list: at least 3 active installs in production accounts not affiliated with Arc Forge, with activity in the last 30 days; OAuth as the only sign-in; only the scopes the app uses; a live privacy policy and terms; a support contact; public setup docs for the HubSpot integration. First review in 10 business days, full review up to 60 days. One app in review at a time. ([listing requirements](https://developers.hubspot.com/docs/apps/developer-platform/list-apps/listing-your-app/app-marketplace-listing-requirements))
- New marketplace listings must use projects 2025.2 or later; 2026.03 is recommended.
- Token calls: `POST https://api.hubspot.com/oauth/2026-03/token` (code and refresh). The answer includes `hub_id`. Access tokens last 30 minutes. v1 OAuth ends 16 February 2027. ([manage OAuth tokens](https://developers.hubspot.com/docs/api-reference/2026-03/authentication/manage-oauth-tokens))
- Webhook requests carry `X-HubSpot-Signature-v3`, an HMAC-SHA256 made with the app's client secret; refuse requests older than 5 minutes.

Inferred, not confirmed:

- One webhook target serves every installed portal, and each event names its `portalId`. The app config has one `targetUrl`, and the sample events show `portalId`. We test this on the first install.
- Refresh tokens do not end unless the app is removed. A HubSpot blog says so; the reference pages do not. The helper takes a new refresh token if HubSpot ever sends one.
- No app-uninstall webhook was found. The box finds out when a refresh fails.
- The `support` block in `app-hsmeta.json` follows HubSpot's sample. The first `hs project upload` checks it.
- An app that needs a paid Arc Forge box can be listed. No rule says it cannot; HubSpot's review decides.

Until listed, 25 installs is more than the Team plan needs at launch. Eli's box can move to this app and count as an install.

## Steps

1. **Code (this PR).** Console helper, D1 table, app project files, this plan. Nothing applied. All routes answer 404 until the HubSpot bindings exist.
2. **Box side.** Plugin: take the install, keep the refresh token, refresh through the console, verify events with the box key. Box build: put the box key in the box protected store.
3. **Console page.** Connect HubSpot and Unlink on the box page; show the linked portal.
4. **Supplier account (Samuel).** Arc Forge HubSpot developer account; Arc makes the app with `hs project upload` from `extensions/hubspot/app/`. Client secret and box-key master go to OpenBao, then to the console Worker secrets.
5. **Deploy (Samuel's go, own Deploy record).** `tofu/console`: the new vars and secrets, and the two new public paths (`webhooks/hubspot`, `hubspot/token`) in the Access bypass list. D1 migration 0017.
6. **Listing (later, Samuel's go).** Privacy, terms and setup pages on the website; 3 outside installs; submit for review.

## Cost

HubSpot developer account and app: A$0. No new box or server: the helper runs in the console Worker.
