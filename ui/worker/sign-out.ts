// Sign out (Samuel, 24 Nov 2026): end every sign-in in this browser, and stay
// on Arc Forge pages from start to end. A person has two sign-ins here:
//
//   1. Keycloak (accounts.arcforge.au): the Arc Forge sign-in itself.
//   2. Cloudflare Access: the team session, and the console's own cookie.
//
// Access logout alone left the Keycloak session alive, so the next sign-in
// went through Keycloak silently as the same person, or as whoever last
// signed in on that browser. And it ended on Cloudflare's own page.
//
// Order: Keycloak first, then the Access app cookie, then the Access team
// session, then the console address. With no session left, that address
// opens the Arc Forge sign-in page. The Keycloak step is a silent trip
// (routes/me-account.ts, /api/me/account/end) that ends the session from
// the Worker, so no "sign out?" page shows. Without the Worker's Keycloak
// secret, Keycloak's own logout page asks instead. Either way the browser
// comes back to SIGNED_OUT while Access still lets it in.

const SIGN_OUT = '/auth/sign-out'
const SIGNED_OUT = '/auth/signed-out'
// The public client that may come back to SIGNED_OUT (tofu/keycloak
// me-account.tf).
const CLIENT_ID = 'console-account'
// The console's own cookies: the person's Keycloak token, its trip, and the
// idle clock (session.ts).
const COOKIES = [
  '__Host-af-account',
  '__Host-af-account-flow',
  '__Host-af-session',
]
const END_TRIP = '/api/me/account/end'

interface SignOutEnv {
  ACCESS_TEAM_DOMAIN: string
  KEYCLOAK_ISSUER?: string
  KEYCLOAK_CLIENT_SECRET?: string
  CONSOLE_ORIGIN?: string
}

// Access accepts returnTo only for an address in the same Access account:
// the console, and the team domain.
function accessLogout(origin: string, teamDomain: string): string {
  const team = `${teamDomain.replace(/\/+$/, '')}/cdn-cgi/access/logout?returnTo=${encodeURIComponent(`${origin}/`)}`
  return `/cdn-cgi/access/logout?returnTo=${encodeURIComponent(team)}`
}

function to(location: string, clear: boolean): Response {
  const headers = new Headers({ location, 'cache-control': 'no-store' })
  if (clear)
    for (const name of COOKIES)
      headers.append(
        'set-cookie',
        `${name}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax`
      )
  return new Response(null, { status: 302, headers })
}

export function handleSignOut(
  request: Request,
  env: SignOutEnv
): Response | null {
  const url = new URL(request.url)
  if (url.pathname !== SIGN_OUT && url.pathname !== SIGNED_OUT) return null
  if (request.method !== 'GET')
    return new Response(null, { status: 405, headers: { allow: 'GET' } })
  const origin = env.CONSOLE_ORIGIN || url.origin
  const access = accessLogout(origin, env.ACCESS_TEAM_DOMAIN)
  if (url.pathname === SIGNED_OUT || !env.KEYCLOAK_ISSUER)
    return to(access, true)
  if (env.KEYCLOAK_CLIENT_SECRET) return to(END_TRIP, true)
  const q = new URLSearchParams({
    client_id: CLIENT_ID,
    post_logout_redirect_uri: `${origin}${SIGNED_OUT}`,
  })
  const issuer = env.KEYCLOAK_ISSUER.replace(/\/+$/, '')
  return to(`${issuer}/protocol/openid-connect/logout?${q}`, true)
}
