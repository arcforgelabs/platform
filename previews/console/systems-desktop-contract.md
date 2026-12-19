# Systems desktop integration scope

The console preview in `work/systems-page.tsx` uses a static screen and local state. The following is a wiring plan. The gateway methods exist in the inspected OpenClaw checkout. The console still needs an authorised bridge to them.

## Inventory and permission checks

- Treat a shared gateway as a single computer permission boundary. Apply database policies on account and computer membership to the computer, its agents, paired devices and backup rows. Organisation membership alone grants no desktop rights. Never infer full computer access from a legacy grant to one agent. Require owner review when prior grants differ.
- Populate cards from the authorised gateway inventory and agents.list. Identify each persistent agent by account, gateway and stable agent ID. Keep the display name separate. Resolve the authorised gateway base on the server and open new chats with /new?agent=<encoded ID>. Reject unknown or inaccessible agents. Resume only a session belonging to that same agent.
- Keep skills and agent configuration scoped to the agent. Share plugin installs, desktop, support and backup operations across the computer. Back up the box once and disclose the full restore scope before submitting a support request. Count each server and backup charge once. Any split shown in analytics is for attribution only.
- Derive the allowed desktop operations from the effective gateway role and gateway capabilities. Confirm the mapping before rollout, especially for upstream methods requiring operator.admin. Never elevate an Operator implicitly. Recheck permissions and terminate affected sessions on role changes, agent removal or device reassignment.
- Read `GET /api/accounts/:id/boxes` and `GET /api/accounts/:id/boxes/:box/devices`. The latter reports paired devices and connection status. Its current mapper in `platform/ui/worker/routes/devices.ts` supplies no desktop capability. Keep device IDs scoped to their box. An online device can still lack a desktop.
- Resolve each permitted box through its gateway using `environments.list({includeDesktopSetup:true})`. Map the host and paired nodes to exact environment identities and desktop sources. Return availability, view and control permissions, audio support and an unavailable reason. Keep unsupported devices visible. Never pick another machine if a requested desktop cannot be resolved.
- Check account, box, device and action on the server for each session. The inspected gateway marks desktop methods `operator.admin`. Keep privileged credentials on the server. The picker only filters the inventory. Revoke sessions on access loss.
- Refresh the paired report with `POST /api/accounts/:id/boxes/:box/devices/check` where permitted. Keep search, sort, agent filtering, details and chart visibility local. Supply timestamped CPU, memory and per-volume measurements separately. Missing samples should show as unavailable.

## Control mapping

| UI | Required behaviour |
| --- | --- |
| Connect / Reconnect | Request `desktop.observe({source, control:false})`. Bind the returned observation to an authenticated screen stream. Handle setup, credentials, offline, denial and retry states. Start view-only. |
| Take control | Request a new observation with `control:true`. Wait for the returned `control` grant and a ready stream before forwarding pointer, wheel, keyboard or touch. Keep the previous frame and size during handoff. Surface denial or takeover and stop input immediately on lost control. |
| Release control | Stop input and clear held keys/buttons. Switch to a view-only observation and retire the old one. If switching fails, close the controlling session and offer reconnect. |
| Fit to window / Actual size | Scale locally or show native framebuffer pixels with scroll. Translate input through the displayed scale and offsets. Neither option resizes the host. |
| Fullscreen / Exit | Use the browser Fullscreen API and sync on fullscreenchange, including Escape. Keep the options menu in the fullscreen panel. |
| Picture in picture / Close | Reuse the existing stream in a floating view. Close it on disconnect. Do not acquire another control grant. |
| Open in new tab | Open the selected system in standalone mode. Resolve and authorise a new view-only observation independently. Pass only routing identifiers, never credentials, control grants or stream paths. Leave the original session intact. |
| Audio | Disable when unavailable. When supported, offer mute/unmute and audio retry using the negotiated audio stream. Handle browser playback restrictions. |
| Disconnect | Stop input and media, close the transport, then release the observation with `desktop.release({wsPath})`. Repeat cleanup on device switch, navigation, abandoned requests and session expiry. The server must reclaim disconnected sessions even if the browser exits abruptly. |

The preview dock is decorative. If it becomes interactive, scope app launch separately through `desktop.launch({source,app})` with explicit permission.

## Integration checks

Test two tabs competing for control, a revoked grant, offline reconnect, a late response after device switch, a stale deep link, and unsupported audio. Confirm no input before grant or after release, no change in canvas dimensions, and no leaked observations.

OpenClaw references under `ui/src` include `pages/systems/systems-data.ts`, `components/desktop/desktop-panel-owner.ts` and `components/desktop/desktop-panel-connection.ts`. Gateway permissions and handlers live in `src/gateway/methods/core-descriptors.ts` and `src/gateway/server-methods/environments.ts`.
