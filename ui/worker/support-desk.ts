// The support desk (Citadel step 6): Chatwoot on chatwoot-1
// (tofu/chatwoot-host).
//
// Customers: the console page loads Chatwoot's chat widget, and tells it
// who the person is. Chatwoot takes that only with a hash of the person's
// ID, made here with the website inbox's identity key, so a ticket's contact
// is always a real console person ("Enforce user identity validation" is on
// in the inbox). Chatwoot keeps the ID as the contact's identifier. The page
// sends nothing else: anything else the widget sets, the person could set
// too.
//
// Staff: Chatwoot shows the console page /desk-panel beside each
// ticket (a Chatwoot dashboard app). The page reads the contact's
// identifier and shows that person's accounts from the staff account search.
// Only this page may be framed, and only by the support desk.
//
// Bindings (tofu/console support-desk.tf), all or none:
//   CHATWOOT_URL            plain, the desk's origin, https://support.arcforge.au
//   CHATWOOT_WEBSITE_TOKEN  plain, the website inbox's token (public: the
//                           page shows it)
//   CHATWOOT_IDENTITY_KEY   secret, the inbox's identity validation key

export interface SupportDeskEnv {
  CHATWOOT_URL?: string
  CHATWOOT_WEBSITE_TOKEN?: string
  CHATWOOT_IDENTITY_KEY?: string
}

export const SUPPORT_DESK_PAGE = '/desk-panel'

// The desk's origin, or null when it is not set or is not an https origin.
export function deskOrigin(env: SupportDeskEnv): string | null {
  // A host name only: no port, path, wildcard or other CSP word.
  const value = env.CHATWOOT_URL ?? ''
  return /^https:\/\/[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(value) ? value : null
}

export type SupportChat = {
  url: string
  websiteToken: string
  identifier: string
  identifierHash: string
}

// What the page gives the widget, or null when the desk is off.
export async function supportChat(
  env: SupportDeskEnv,
  uid: string
): Promise<SupportChat | null> {
  const url = deskOrigin(env)
  const token = env.CHATWOOT_WEBSITE_TOKEN ?? ''
  const key = env.CHATWOOT_IDENTITY_KEY ?? ''
  if (!url || !/^[A-Za-z0-9]{8,64}$/.test(token) || !key || !uid) return null
  return {
    url,
    websiteToken: token,
    identifier: uid,
    identifierHash: await hmac(key, uid),
  }
}

// HMAC-SHA256, in hex: what Chatwoot checks as identifier_hash.
export async function hmac(key: string, text: string): Promise<string> {
  const enc = new TextEncoder()
  const k = await crypto.subtle.importKey(
    'raw',
    enc.encode(key),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  )
  const sig = await crypto.subtle.sign('HMAC', k, enc.encode(text))
  return [...new Uint8Array(sig)]
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

// The page's policy with the desk's widget allowed: its script and its
// frame. The page itself sends the widget nothing over the network.
export function withDesk(csp: string, origin: string | null): string {
  if (!origin) return csp
  return csp
    .replace("script-src 'self'", `script-src 'self' ${origin}`)
    .replace('frame-src ', `frame-src ${origin} `)
}

// The staff page beside a ticket: only the desk may frame it.
export function framedByDesk(csp: string, origin: string): string {
  return csp.replace("frame-ancestors 'none'", `frame-ancestors ${origin}`)
}
