const UID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

// What the support desk sends about the open ticket (a Chatwoot dashboard
// app). Only the contact's identifier is used, and only when the ticket's
// own contact inbox passed the hash the console made
// (conversation.meta.hmac_verified, worker/support-desk.ts). A contact can
// carry an identifier on an unverified ticket: an outsider's anonymous
// contact that Chatwoot merged by email. Name, email and custom attributes
// come from the customer's browser, so they decide nothing.
export function identifierFrom(
  origin: string,
  event: MessageEvent
): string | null | undefined {
  if (event.origin !== origin || typeof event.data !== 'string')
    return undefined
  try {
    const m = JSON.parse(event.data) as {
      event?: string
      data?: {
        contact?: { identifier?: unknown }
        conversation?: { meta?: { hmac_verified?: unknown } }
      }
    }
    if (m.event !== 'appContext') return undefined
    if (m.data?.conversation?.meta?.hmac_verified !== true) return null
    const id = m.data?.contact?.identifier
    return typeof id === 'string' && UID.test(id) ? id : null
  } catch {
    return undefined
  }
}
