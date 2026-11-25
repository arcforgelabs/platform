# Arc Forge connector

`@arcforgelabs/openclaw-connector`, plugin ID `arcforgelabs-connector`.

The box's line to the Arc Forge console. The box dials out to the console;
the console never calls into the box. This first part gives the agent one
tool, `arcforge_support_ticket`. The box connector design adds the
wanted/reported settings loop to this package later.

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

## Config

| Key | What it is |
| --- | --- |
| `consoleUrl` | The console, default `https://platform.arcforge.au`. |
| `accessClientId` | This box's connector Access service token ID. Arc Forge sets it. |
| `accessClientSecret` | Its secret, as a SecretRef. Arc Forge sets it. |
| `tickets.enabled` | Turns the ticket tool on. |
| `tickets.limit` | Optional. Gives the agent less ticket access than the console allows. |

## Check

```bash
npm ci
npm test
npm run build
```
