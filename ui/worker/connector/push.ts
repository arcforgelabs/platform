// A signal can be lost or repeated. It carries no state, identifiers or
// permissions. Subscribers always use their ordinary authenticated API to read.
export type ConnectorEvent = 'wanted' | 'reported' | 'setup'

export async function signalConnector(
  namespace: DurableObjectNamespace | undefined,
  account: string,
  event: ConnectorEvent,
  box?: string
): Promise<void> {
  if (!namespace) return
  try {
    const channel = namespace.get(namespace.idFromName(account))
    await channel.fetch('https://connector.internal/signal', {
      method: 'POST',
      body: JSON.stringify({ event, box }),
      signal: AbortSignal.timeout(1500),
    })
  } catch {
    // The state was already committed. Reconnect and polling read it back.
  }
}

export async function watchConnector(
  namespace: DurableObjectNamespace | undefined,
  request: Request,
  account: string,
  box?: string
): Promise<Response> {
  if (!namespace) return new Response(null, { status: 404 })
  if (request.method !== 'GET') return new Response(null, { status: 405 })
  if (request.headers.get('Upgrade')?.toLowerCase() !== 'websocket')
    return new Response(null, { status: 426 })
  const channel = namespace.get(namespace.idFromName(account))
  const path = box ? '/gateway/' + box : '/console'
  try {
    return await channel.fetch('https://connector.internal' + path, {
      headers: { Upgrade: 'websocket' },
    })
  } catch {
    return new Response(null, { status: 503 })
  }
}

const BROWSER_LEASE = 5 * 60_000
const GATEWAY_LEASE = 15 * 60_000
const BOX = /^[bc][0-9a-hjkmnp-tv-z]{5}$/

export class ConnectorUpdates {
  constructor(private readonly state: DurableObjectState) {
    state.setWebSocketAutoResponse(
      new WebSocketRequestResponsePair('ping', 'pong')
    )
  }

  async fetch(request: Request): Promise<Response> {
    const path = new URL(request.url).pathname
    if (path === '/signal' && request.method === 'POST') {
      const { event, box } = await request.json<{
        event: ConnectorEvent
        box?: string
      }>()
      if (event === 'reported' || event === 'setup') this.send('console', event)
      if ((event === 'wanted' || event === 'setup') && box && BOX.test(box))
        this.send('gateway:' + box, event)
      return new Response(null, { status: 204 })
    }

    const box = path.startsWith('/gateway/')
      ? path.slice('/gateway/'.length)
      : ''
    const browser = path === '/console'
    if (
      (!browser && !BOX.test(box)) ||
      request.headers.get('Upgrade') !== 'websocket'
    )
      return new Response(null, { status: 404 })
    const tag = browser ? 'console' : 'gateway:' + box
    if (this.state.getWebSockets(tag).length >= (browser ? 128 : 4))
      return new Response(null, { status: 429 })
    const until = Date.now() + (browser ? BROWSER_LEASE : GATEWAY_LEASE)
    const [client, server] = Object.values(new WebSocketPair())
    this.state.acceptWebSocket(server, [tag])
    server.serializeAttachment(until)
    const alarm = await this.state.storage.getAlarm()
    if (alarm === null || until < alarm)
      await this.state.storage.setAlarm(until)
    return new Response(null, { status: 101, webSocket: client })
  }

  // The only client message is the hibernating ping handled by the runtime.
  webSocketMessage(socket: WebSocket) {
    socket.close(1008, 'Unsupported message')
  }

  async alarm() {
    let next = Infinity
    for (const socket of this.state.getWebSockets()) {
      const until = this.expires(socket)
      if (until !== undefined) next = Math.min(next, until)
    }
    if (Number.isFinite(next)) await this.state.storage.setAlarm(next)
  }

  private expires(socket: WebSocket): number | undefined {
    const until: unknown = socket.deserializeAttachment()
    if (typeof until === 'number' && until > Date.now()) return until
    try {
      socket.close(1000, 'Refresh authorization')
    } catch {
      /* Already disconnected. */
    }
  }

  private send(tag: string, event: ConnectorEvent) {
    for (const socket of this.state.getWebSockets(tag)) {
      if (this.expires(socket) === undefined) continue
      try {
        socket.send(event)
      } catch {
        /* An interrupted connection will resync. */
      }
    }
  }
}
