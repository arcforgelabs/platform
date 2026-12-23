# Arc Forge connector

`@arcforgelabs/openclaw-connector`, plugin ID `arcforgelabs-connector`.

The box's line to the Arc Forge console. The box dials out to the console;
the console never calls into the box. It provides the settings line,
the support ticket tool `arcforge_support_ticket` and optional staff drafting.

All talk between the console and a box goes through this one plugin.
Integrations (HubSpot, Xero and others) stay separate plugins.

## Settings line

Once a minute the connector reads the console's wanted settings for this box
(`GET /api/connector/wanted`), applies them through stock OpenClaw config,
and reports what the box really has (`POST /api/connector/report`). It runs
only when the box has its console token.

Only these fields exist (contract version 1). A console change can reach
nothing else on the box:

| Field | OpenClaw config | Owner |
| --- | --- | --- |
| `agent.picture` | `agents.entries.<agent>.identity.avatar` | user |
| `agent.name` | `agents.entries.<agent>.identity.name` | user |
| `update.channel` | `update.channel` | Arc Forge (the box's plan) |
| `update.auto` | `update.auto.enabled` | user |
| `telemetry.metrics` | `diagnostics.otel.metrics` | Arc Forge |

- **Users own their config.** If a user changes a user field in the box after
  the connector set it, the connector keeps the user's value and reports it
  as `kept`. The console then takes it as its own wish and never sets it back.
- **Arc Forge fields** always return to the console's value.
- **The agent** is the box's default agent. With several agents and none
  marked default, the connector leaves the picture and name alone.
- **The picture.** A mascot is written as a PNG data URI: the console's pixel
  mascot, small with space at the edges, a gap between pixels, and the accent
  at 10% on a clear background, so it follows light and dark mode. A custom
  picture from the console needs the picture upload, a later step; until then
  it reports `failed` and changes nothing.
- **State.** The connector keeps the last wanted state and the values it set
  in `connector-sync.json` in its state folder.
- **Name reports.** The connector includes the time it observed the name.
  Deploy the console Worker that accepts `status.observed_at` before installing
  this connector build. The updated Worker still accepts older connectors.

## Support ticket tool

`arcforge_support_ticket` opens, lists, reads, answers, closes and reopens
Arc Forge support tickets from the agent's chat. Each call goes to the
console's `/api/connector/tickets*` routes with this box's Access service
token. The console finds the box from the token, never from the request.

- **Off by default.** A box user turns it on with `tickets.enabled: true`.
- **The console sets the limit.** An Owner or Admin sets the agent's ticket
  access on the agent's menu in the console (Ticket access). Each level is
  none, read or write (write also replies, closes and reopens):
  1. tickets this box's agent opened (default: write)
  2. tickets for this box
  3. named other boxes: tickets they opened, or tickets for them
  4. tickets for any box of the account
  5. every ticket of the account, also tickets for no box
- **The box can only narrow it.** `tickets.limit` takes the same levels. The
  tool uses the lower of the console's level and the local one. A wider local
  limit adds nothing: the console checks every call again.

### Original session links

The connector attaches the active session's transcript ID and lifecycle
revision to each request or reply when OpenClaw can verify them. Platform
attributes the message to the authenticated box. The badge opens the original
transcript on that box for users with both Platform box access and OpenClaw
session access. Requests from older boxes or unavailable sessions still work.
The transcript page displays an unavailable state after a reset or deletion.

Apply console migrations through `0029` and release the compatible console
Worker before installing the updated connector. For a private pilot, build and
validate the reviewed source with `npm run plugin:validate`, then use `npm pack`.
Verify the archive includes the generated `dist/control-ui/` entry named in
`openclaw.plugin.json`. Record the source commit and the archive's SHA-256 for
the approved installation on the pilot box. The Gateway accepts a reviewed
local archive and asks the operator to accept its declared capabilities.

On the pilot box, open a request and reply from another allowed agent session.
Check each badge opens its own transcript. Check that signing out requires
OpenClaw sign-in and that resetting the test session makes the old link
unavailable.

## Private Chatwoot drafts for staff

Leave this off on customer boxes. A staff administrator must bind a dedicated
staff box and local agent in Platform. Check that the agent's configured model
provider is approved for customer text. Set the matching values under
`plugins.entries.arcforgelabs-connector.config` on that box. For example,

```json
{
  "supportDrafts": {
    "enabled": true,
    "agent": "babc12",
    "agentId": "helper"
  }
}
```

`agent` is the Platform box ID. `agentId` must exist in `agents.entries`.
No default agent is substituted. The existing connector Access token identifies
the box to Platform. The ticket tool can stay off. This service has no Chatwoot
credential, public reply operation or inbound listener.

The service starts after five seconds and waits 15 seconds between polls.
It posts `{agent, agentId}` to `/api/connector/support/claim`. A 204 means idle.
A 200 carries `{job, agent, revision, question, guide}`. Only the question and
published guide go to OpenClaw's `api.runtime.subagent.complete` on the pinned
agent. This SDK operation runs fresh, tool-free inference without conversation
history, retained sessions or delivery. It requires a compatible provider and
Gateway (SDK checked with OpenClaw 2026.12.4). Hosts missing this API skip the
claim. No session-based fallback runs.

The connector posts `{job, agent, revision, draft}` once to
`/api/connector/support/complete` and expects 204. Platform owns lease expiry,
binding and message revalidation, and private note delivery for staff review.
Allow for a 90 second model timeout and two 20 second HTTP timeouts.
Failures leave recovery to Platform. To stop drafting, revoke the Platform
binding and disable `supportDrafts.enabled`. Stopping the service cancels
in-flight work. A changed pin or credential discards late output.

## Config

| Key | What it is |
| --- | --- |
| `consoleUrl` | The console, default `https://platform.arcforge.au`. |
| `accessClientId` | This box's connector Access service token ID. Arc Forge sets it. Without it, nothing runs. |
| `accessClientSecret` | Its secret, as a SecretRef. Arc Forge sets it. |
| `tickets.enabled` | Turns the ticket tool on. |
| `tickets.limit` | Optional. Gives the agent less ticket access than the console allows. |
| `supportDrafts` | Optional staff box and local agent binding for private drafts. Off by default. |

## Check

```bash
npm ci
npm test
npm run build
```
