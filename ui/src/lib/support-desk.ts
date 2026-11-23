const UID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

// What the support desk sends about the open ticket (a Chatwoot dashboard
// app). Only the contact's identifier is used: Chatwoot sets it only with
// the hash the console made (worker/support-desk.ts). Name, email and any
// custom attribute come from the customer's browser, so they decide nothing.
export function identifierFrom(
  origin: string,
  event: MessageEvent
): string | null | undefined {
  if (event.origin !== origin || typeof event.data !== 'string')
    return undefined
  try {
    const m = JSON.parse(event.data) as {
      event?: string
      data?: { contact?: { identifier?: unknown } }
    }
    if (m.event !== 'appContext') return undefined
    const id = m.data?.contact?.identifier
    return typeof id === 'string' && UID.test(id) ? id : null
  } catch {
    return undefined
  }
}
