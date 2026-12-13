# Arc Forge connector

`@arcforgelabs/openclaw-connector`, plugin ID `arcforgelabs-connector`.

The box's line to the Arc Forge console. The box dials out to the console;
the console never calls into the box. It has two parts: the settings line,
and the support ticket tool `arcforge_support_ticket`.

All talk between the console and a box goes through this one plugin.
Integrations (HubSpot, Xero and others) stay separate plugins.

## Settings line

The connector reads the console's wanted settings for this box
(`GET /api/connector/wanted`), applies them through stock OpenClaw config,
and reports what the box really has (`POST /api/connector/report`). It runs
only when the box has its console token.

With push enabled, the connector opens an authenticated WebSocket to
`GET /api/connector/events`. A change in the console wakes the connector.
The connector checks the active OpenClaw config in memory once a second
and reports local changes through the same HTTP API. A new report or
setup change wakes open console tabs to refresh their state.

The connector checks the HTTP API every two minutes while connected. It
checks immediately on disconnect and reconnect, and polls every minute
while disconnected. Cloudflare answers keepalive messages while the
channel is idle. Enable `connector_push` in `tofu/console` after the Worker
bundle and the version 0.4 connector are available.

The settings contract covers these fields.

| Field | OpenClaw config | Owner |
| --- | --- | --- |
| `agent.picture` | `agents.entries.<agent>.identity.avatar` | user |
| `agent.name` | `agents.entries.<agent>.identity.name` | user |
| `agent.voice` | `agents.entries.<agent>.tts.providers.openai.speakerVoice` | user |
| `update.channel` | `update.channel` | Arc Forge (the box's plan) |
| `update.auto` | `update.auto.enabled` | user |
| `telemetry.metrics` | `diagnostics.otel.metrics` | Arc Forge |

- **Users own their config.** If a user changes a user field in the box after
  the connector set it, the connector keeps the user's value and reports it
  as `kept`. The console then takes it as its own wish and never sets it back.
- **Arc Forge fields** always return to the console's value.
- **The agent** is the box's default agent. The connector needs a resolved
  default agent before it can change a profile setting.
- **Voice.** Contract 2 accepts `marin`, `cedar`, `coral` and `alloy`.
  The setting selects OpenAI for that agent and points to the gateway's
  `OPENAI_SPEECH_API_KEY` secret. The settings API carries only the voice ID.
  The connector waits for that secret before changing the live speech
  configuration. It can still apply the other settings while speech is unavailable.
- **Compatibility.** A connector asks for contract 2 on its normal settings
  poll. Contract 1 continues to serve the original fields. On the first
  contract 2 poll the Worker can send the current version again so the
  gateway can pick up a choice made before it upgraded.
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

## Order setup

Checkout saves the initial profile and exact ClawHub release in the console's
setup state. The connector can read the setup after the runner links a built box
to the paid order. The runner uses the same inventory and build workflow.

For a ClawHub release, the connector asks its local OpenClaw Gateway for its
native Add review. The buyer approves it on the order page. If the native plan
changes, the buyer gets a fresh review. The connector claims Add once, keeps its
receipt locally, and sends the result to the console. If the Gateway response
is lost, the order stops for inspection so Add cannot create a second agent.
After Add, the connector uses the new agent ID for the normal settings sync.
The console waits for the Gateway to report the saved profile at the current
wanted version before it marks setup ready.

Use the normal console and customers cuts to turn on enrollment. Apply console
database migration `0042` and enable `managed_connector_api` in `tofu/console`.
Then enable `managed_connector_enrollment` in `tofu/customers` and promote the
runner and Gateway role from the same reviewed source. The box's own state
mints its token. The runner registers the client ID against the paid box before
the role installs the connector, passes its secret through the protected
provider file, and checks the box can authenticate to the sync API.

Verify a newly built staging box through the normal order flow. Set
`order_agent_setup` in `tofu/console` after that succeeds. A selected voice also
needs the separate speech key on the box.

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

## Config

| Key | What it is |
| --- | --- |
| `consoleUrl` | The console, default `https://platform.arcforge.au`. |
| `accessClientId` | This box's connector Access service token ID. Arc Forge sets it. Without it, nothing runs. |
| `accessClientSecret` | Its secret, as a SecretRef. Arc Forge sets it. |
| `tickets.enabled` | Turns the ticket tool on. |
| `tickets.limit` | Optional. Gives the agent less ticket access than the console allows. |

## Check

```bash
npm ci
npm test
npm run build
```
