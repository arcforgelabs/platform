# Platform 7 connector bindings

Source only. Keep the pinned release unchanged. No method, route, service or deployment is registered here.

## Worker request

Build [connectorBindings](connector-bindings.ts) once per authenticated request with its identity, account ID, AbortSignal and trusted services. Its result supplies the gateways and customize fields of ConsolePilot. Keep the pilot and Customize switches separate. Omit customizeEnabled to disable Customize. Leave versions, template references, desktops and unknown origins disabled until their owners verify them.

Use current Access decisions and gatewayRegistry with the approved private reader. Supply keys from an independent enrollment lookup scoped to the full grant. A single matching, unexpired raw Ed25519 public key encoded as unpadded base64url is required. Return no records for unknown or revoked hosts. Never take a key or origin from the request or a gateway report.

The read service receives the current grant, a challenged signed-inventory query and the request signal. Route only through the authenticated channel already bound to that actor, grant and gateway generation. Forward the query to the connector read function. Do not send the private key or use the query as authority. Return null on unsupported calls or timeouts. No public gateway listener or background operator identity is needed. The Worker checks the proof and reconciles registered claims. Return an empty verifiedRoutes list until exact-agent links are verified separately.

## Gateway request

Inside an authenticated OpenClaw request, construct [connectorRuntime](../../../extensions/connector/src/connector-runtime.ts) with api.runtime and the enrolled session. Bind the account, actor, computer, gateway, generation and grant revision from trusted request context. Abort the signal on disconnect. The current callback must reflect revocation immediately, including the stable agent mapping, online state, permissions, method allowlist and enrolled key. Use an empty verified list until each native method is proven. The connector manifest already declares `contracts.gatewayMethodDispatch: ["authenticated-request"]`. Preserve that opt-in. The installed SDK restricts gateway dispatch to authenticated plugin requests. Do not invoke this from the settings timer.

Stock profile reads use the exact configured entry after agents.list reconciliation. Their readonly revisions support previews only. Never allow a default-agent fallback. For writes, supply the optional atomic pair only if the host can read the same revision domain it commits and enforce the [publication contract](../customize/README.md). Supply execute only with a committed dispatch. No browser operation can invoke it through these bindings. Keep agent.name unverified without transactional approval consumption, a final deadline and revocation check under lock, and independent signed readback. A lost acknowledgement requires reconciliation.

## Acceptance boundary

The extension tests substitute the native dispatcher and transaction. The Worker tests use ephemeral keys and an in-process transport. These tests cover permission changes, stale or ambiguous evidence, exact siblings, unsupported writes and uncertain outcomes. They cannot certify a live enrollment, channel or atomic storage provider. Platform 7 owns shared registration and release acceptance.
