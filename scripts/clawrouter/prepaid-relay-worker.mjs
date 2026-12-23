// Standalone private Worker entry, entirely outside ClawRouter bundle builds.
// Require a named service binding. There is no public forwarding endpoint.
import { WorkerEntrypoint } from 'cloudflare:workers'
import { relayFor } from './prepaid-relay.mjs'

// Replace only in the reviewed deployment source once the gateway origin is
// verified. Never read this pin from an incoming request or a dynamic header.
const reviewedOrigin = null
const relay = reviewedOrigin && relayFor(reviewedOrigin)

export class WalletRelay extends WorkerEntrypoint {
  async fetch(request) {
    if (!relay) return new Response(null, { status: 503 })
    return relay(request, this.env.ARC_WALLET_MTLS)
  }
}

export default { fetch: () => new Response(null, { status: 404 }) }
