# Reef (Arc Forge): HubSpot project app for box cw42km

Eli's HubSpot (Embark Earthworks, portal 443706372) has no legacy private apps,
and service keys cannot send webhooks. This is a private, static-auth
project app (HubSpot developer platform 2026.03) that sends call and note
events to `https://cw42km-hooks.arcforge.space/hubspot/webhook` (Deploy #1722).

Run `hs project validate --debug` first and report its error lines (they hold
no secret). Then upload from this folder with the HubSpot CLI (`hs project upload`), install
from the app's Distribution tab, then put the access token and the client
secret into the box's Settings > Secrets (`HUBSPOT_TOKEN`,
`HUBSPOT_WEBHOOK_SECRET`) with HubSpot's copy control. Never commit, log or
paste either value anywhere else. The long-term route is the Arc Forge OAuth
app (#1723).

The files follow HubSpot's own 2026.09 static private app and webhooks
templates (github.com/HubSpot/hubspot-project-components): the `oauth`
scope, `permittedUrls` and `support` are in those templates.
