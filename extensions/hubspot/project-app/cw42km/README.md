# Reef (Arc Forge): HubSpot project app for box cw42km

Eli's HubSpot (Embark Earthworks, portal 443706372) has no legacy private apps,
and service keys cannot send webhooks. This is a private, static-auth
project app (HubSpot developer platform 2026.09) that sends call and note
events to `https://cw42km-hooks.arcforge.space/hubspot/webhook` (Deploy #1722).

Run `hs project validate --debug` first and report its error lines (they hold
no secret). Then upload from this folder with the HubSpot CLI (`hs project upload`), install
from the app's Distribution tab, then put the access token and the client
secret into the box through Reef's masked `secrets` request card
(`HUBSPOT_TOKEN`, `HUBSPOT_WEBHOOK_SECRET`) with HubSpot's copy control, not
the Settings > Secrets > Add form, which is unmasked (#1775). Never commit, log or
paste either value anywhere else. The long-term route is the Arc Forge OAuth
app (#1723).

The files follow HubSpot's own 2026.09 static private app and webhooks
templates (github.com/HubSpot/hubspot-project-components): the `oauth`
scope, `permittedUrls` and `support` are in those templates.

Scopes: the owner asked for the widest app, so `requiredScopes` holds every
scope HubSpot lists as available on all account tiers, except legacy and
deprecated scopes, `settings.billing.write`, the partner scopes and the
sensitive-data scopes. Static auth honours required scopes only, so a scope
that needs a higher tier (Pro or Enterprise: sequences, leads, custom objects,
campaigns, sensitive data) would block the install; add those only when the
account has that tier.
