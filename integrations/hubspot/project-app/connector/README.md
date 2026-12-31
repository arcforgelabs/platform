# Reef HubSpot project app

Use the approved private Reef box ID in place of `PILOT_ID` below.

This portal has no legacy private apps,
and service keys cannot send webhooks. This is a private, static-auth
project app (HubSpot developer platform 2026.09) that sends call and note
events to `https://PILOT_ID-hooks.arcforge.space/hubspot/webhook` (Deploy #1722).

Set `HUBSPOT_SUPPORT_EMAIL` to the approved support address for the installer.
For manual validation or upload, use a temporary copy and fill in
`config.support.supportEmail` there. Keep the contact out of Git.

Run `hs project validate` on the temporary copy first. Keep the output private.
Then upload from the temporary copy with the HubSpot CLI (`hs project upload`), install
from the app's Distribution tab, then put the access token and the client
secret into the box through Reef's masked `secrets` request card
(`HUBSPOT_TOKEN`, `HUBSPOT_WEBHOOK_SECRET`) with HubSpot's copy control, not
the Settings > Secrets > Add form, which is unmasked (#1775). Never commit, log or
paste either value anywhere else. The long-term route is the Arc Forge OAuth
app (#1723).

The files follow HubSpot's own 2026.09 static private app and webhooks
templates (github.com/HubSpot/hubspot-project-components): the `oauth`
scope, `permittedUrls` and `support` are in those templates.

Scopes: the owner asked for the widest app. Static auth takes required scopes
only, and one scope the portal will not grant fails the whole browser install
with a generic error (seen on build #1 with 91 scopes, 24 Nov 2026). So install
with `node ../install-widest.mjs .` from this app folder: it tries
the tiers wide (60, the file's default), mid (38), core (14) and min (10),
installs through `hs project install-app` (which prints HubSpot's real error),
and stops at the first tier that installs.

Left out of every tier: the object-library objects (appointments, courses,
listings, services; Pro or Enterprise and switched on per portal), hidden
system files (`files.ui_hidden.*`), `account-info.security.read` (Enterprise
security log), `cms.domains.*` (Content Hub), `media_bridge.*` and
`external_integrations.forms.access` (partner integrations), `marketing-email`
(Marketing Hub), schema writes beyond contacts, companies and deals, the
duplicate `communication_preferences.read_write`, `settings.billing.write`,
partner, sensitive-data and paid-tier scopes. Add one back only when the
portal's plan includes it.
