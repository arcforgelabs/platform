# Platform 7 connector bindings

Source only. Keep the pinned release unchanged. The default entry leaves inventory methods off. No shared route or deployment is changed.

## Read-only inventory

The default export from [index.ts](../index.ts) accepts the optional private ARC_FORGE_INVENTORY binding described in [the deployment notes](../../../tofu/console/agent-services.md). Without this binding the default export has no inventory provider. To opt in from a trusted release entry point, pass [InventoryServices](inventory-access.ts) to `consoleWorker`. The owner must provide current Access decisions, a private registry reader, enrollment keys and an authenticated, caller-bound channel resolver. The services must be safe across concurrent callers. Never put a current actor or open channel in shared state. Keep both `enabled` and `customizeEnabled` off until these sources and the gateway methods are proven on the target generation.

For a single customer membership with both switches on, `/api/me` advertises `inventoryAccount` without switching on the wider pilot. The only new reads use the authenticated account routes `GET /agents?view=customize` and `GET /customize`. The picker distinguishes permission to inspect an agent from having a verified gateway link. Only `agents.list`, `plugins.list` and exact-agent `skills.status` can reach the connector. The two-stage roster and Access checks still apply. A missing report leaves that section unavailable. Profile, version, desktop, node, settings, management and publication capabilities stay outside this path.

## Worker request

Build [connectorBindings](connector-bindings.ts) once per authenticated request with its identity, account ID, AbortSignal and trusted services. Its result supplies the gateways and customize fields of ConsolePilot. Keep the pilot and Customize switches separate. Omit customizeEnabled to disable Customize. Leave versions, template references, desktops and unknown origins disabled until their owners verify them.

Use current Access decisions and gatewayRegistry with the approved private reader. Supply keys from an independent enrollment lookup scoped to the full grant. A single matching, unexpired raw Ed25519 public key encoded as unpadded base64url is required. Return no records for unknown or revoked hosts. Never take a key or origin from the request or a gateway report.

The read service receives the current grant, a challenged signed-inventory query and the request signal. Route only through the authenticated channel already bound to that actor, grant and gateway generation. Forward the query to the connector read function. Do not send the private key or use the query as authority. Return null on unsupported calls or timeouts. No public gateway listener or background operator identity is needed. The Worker checks the proof and reconciles registered claims. Return an empty verifiedRoutes list until exact-agent links are verified separately.

## Gateway request

Inside an authenticated OpenClaw request, construct [connectorRuntime](../../../extensions/connector/src/connector-runtime.ts) with api.runtime and the enrolled session. Bind the account, actor, computer, gateway, generation and grant revision from trusted request context. Abort the signal on disconnect. The current callback must reflect revocation immediately, including the stable agent mapping, online state, permissions, method allowlist and enrolled key. Use an empty verified list until each native method is proven. The connector manifest already declares `contracts.gatewayMethodDispatch: ["authenticated-request"]`. Preserve that opt-in. The installed SDK restricts gateway dispatch to authenticated plugin requests. Do not invoke this from the settings timer.

Stock profile reads use the exact configured entry after agents.list reconciliation. Their readonly revisions support previews only. Never allow a default-agent fallback. For writes, supply the optional atomic pair only if the host can read the same revision domain it commits and enforce the [publication contract](../customize/README.md). Supply execute only with a committed dispatch. No browser operation can invoke it through these bindings. Keep agent.name unverified without transactional approval consumption, a final deadline and revocation check under lock, and independent signed readback. A lost acknowledgement requires reconciliation.

## Acceptance boundary

The extension tests substitute the native dispatcher and transaction. The Worker tests use ephemeral keys and an in-process transport. These tests cover permission changes, stale or ambiguous evidence, exact siblings, unsupported writes and uncertain outcomes. They cannot certify a live enrollment, channel or atomic storage provider. Platform 7 owns shared registration and release acceptance.

## Registration and storage

The trusted host can select withInventory(host) from the connector entry. Only verifiedRequests enables arcforge.inventory.read. The host must derive the session from the authenticated client, bind a generation-specific signing key and clear current authority on disconnect. Keep the default entry until the release owner verifies this channel. No new inbound network endpoint is required.

Use enrollmentStore(accountId, gatewayTransaction(pool, accountId)) in the private provisioning service. Pass enroll a separately approved key pin with an expiry, the prior revision (null only for first enrollment), an authenticated channel and a synchronous admission check. Keep the returned revision for rotation or revocation. A fresh signed roster proves possession. Revocation leaves a revision tombstone. Never grant enrollment based on a key provided by the roster itself.

Supply connectorTransport with the store's keys lookup and a resolver for the existing authenticated reverse RPC channel. Its current function must check the active caller, grant revision, host and connection lifetime. Pass only keys and read to connectorBindings. Keep dispatch private to the committed publication worker and require confirmRename for the result. Do not retry a missing receipt.

## Guarded writes

Leave writesEnabled and verifiedAtomicRoot off unless the installed host provides exclusive, guarded single-root publication with a live synchronous authority fence and a non-replayable approved operation. The optional profileCursor is a provisioned random 32-byte lowercase hex value. Its presence alone grants nothing. Never restore or reuse a consumed cursor. Invalidate approvals before restoring a configuration. The cursor advances in the same config mutation as the selected name. Included configurations and ambiguous keys are unsupported. No approval, signing key or credential belongs in configuration.

Only an independently verified host may supply dispatch(operationId). It must return the immutable, still unconsumed operation scoped to this actor, grant, generation, health and target. Its assertCurrent must throw if any of these decisions changes through publication. The write method accepts an operation ID and enrollment revision. Bind the approval to that same revision. The synchronous currentEnrollment lookup must fence revocation and rotation through the final config publication. A cached enrollment or a polling loop cannot provide that guarantee. Keep writes disabled without it. A failed check or missing receipt requires reconciliation before new work. The local tests exercise registration, enrollment and guards with substituted SDK storage and transport. Hardware and live acceptance remain outstanding.

## Systems handoff

The source target is OpenClaw v2026.12.17 (db01929db9). The installed version is unverified. No public stream route, collector, retention store or production registration is enabled.

- Supply the optional stock client only on the same authenticated, generation-pinned reverse channel. Its current check must include connection identity and enrollment revision. Clear it on replacement. Never accept a browser origin, token, path or credentials to select a client.
- Only for an approved Systems read, pass transport.systemRead(request.signal) as the systems option to connectorBindings. Omit it on agent resolution, Customize and background reads. Use the existing authenticated Access provider and registry. Use systemPolicy.discoverNode for independent paired-node visibility, including when measurements are unavailable. The systemPolicy.telemetry callback must verify current discovery, measurement permission and privacy approval for that exact host or paired node. Return null on uncertainty. Abort the lease synchronously on invalidation. A missing policy leaves telemetry off.
- The private reader uses system.info for the host and node.describe for already reconciled nodes. Keep the stock client at read scope. A result represents one observation per machine, with no backfill or persisted history. Report load as load average. Disk usage is total minus available for the reported filesystem. Paths, other volumes and raw reports stay private.
- For an approved view, use one authoritative desktopBroker per exact machine. Set source to host for a null node ID or node for a current verified pairing. The broker revision must match the Access grant revision. The systemPolicy.desktop lease must bind the signed-in session, approved source, current privacy decision and live revocation events. Supply the broker-issued one-use ticket to transport.observeDesktop from the trusted bridge only.
- The bridge must implement stock.view on the same authenticated connection and synchronously stop delivery, close the socket and discard buffers on abort. It may emit decoded video frames only. The private path is single-use. No raw RFB, clipboard, audio, input, launch, environment selection or credential forwarding is supported. The view ends within 15 seconds and requires fresh authorization to reconnect. Keep the UI desktop field null until the release owner verifies the broker, same-client transport, revocation, expiry and privacy on the admitted target.

Local fixtures exercise the adapter contracts only. Disable both policy issuers and abort outstanding leases before replacing an enrollment or removing these bindings.
