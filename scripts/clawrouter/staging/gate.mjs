// This wrapper has no general proxy path, admin credential, or inference secret.
export function stagingGate(router, page) {
  const host = 'https://clawrouter-staging.arcforge.au'
  const issuer = 'https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff'
  const client = 'clawrouter-staging'
  const decode = s => Uint8Array.from(atob(s.replaceAll('-', '+').replaceAll('_', '/')), c=>c.charCodeAt(0))
  const json = s => JSON.parse(new TextDecoder().decode(decode(s)))
  async function admitted(header, env) {
    try {
      if (!header || header.length > 8192 || !/^Bearer [\w-]+\.[\w-]+\.[\w-]+$/.test(header)) return false
      const [h,p,s] = header.slice(7).split('.')
      const pin = JSON.parse(env.STAFF_KEY)
      const alg = json(h)
      if (!pin.kid || alg.kid !== pin.kid || alg.alg !== 'ES256' || alg.crit) return false
      const key = await crypto.subtle.importKey('jwk', {kty:'EC',crv:'P-256',x:pin.x,y:pin.y}, {name:'ECDSA',namedCurve:'P-256'},false,['verify'])
      if (!await crypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},key,decode(s),new TextEncoder().encode(h+'.'+p))) return false
      const t = json(p), now = Math.floor(Date.now()/1000)
      return t.iss === issuer && t.azp === client && t.typ === 'Bearer' &&
        (t.aud === client || (Array.isArray(t.aud) && t.aud.includes(client))) &&
        typeof t.sub === 'string' && !!t.sub && t.sub === t.stage_holder &&
        Number.isInteger(t.iat) && Number.isInteger(t.exp) && t.iat <= now && t.exp > now &&
        t.exp-t.iat <= 300 && (t.nbf === undefined || (Number.isInteger(t.nbf) && t.nbf <= now))
    } catch { return false }
  }
  return {
    queue: router.queue,
    async fetch(request,env,ctx) {
      const url = new URL(request.url)
      const headers = {'cache-control':'no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff','x-frame-options':'DENY'}
      const fail = status => new Response(null,{status,headers})
      if (url.origin !== host || request.method !== 'GET' || env.CLAWROUTER_DEPLOY_ENV !== 'staging' || env.CLAWROUTER_CONTENT_RETENTION_DEFAULT !== 'false') return fail(404)
      if (url.pathname === '/' || url.pathname === '/dashboard') {
        const nonce = crypto.randomUUID()
        headers['content-type']='text/html; charset=utf-8'
        headers['content-security-policy']="default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; style-src 'nonce-"+nonce+"'; script-src 'nonce-"+nonce+"'; connect-src 'self' "+new URL(issuer).origin
        return new Response(page.replaceAll('NONCE_VALUE',nonce),{headers})
      }
      if (url.pathname !== '/status' || url.search) return fail(404)
      if (!await admitted(request.headers.get('authorization'),env)) return fail(403)
      const health = await router.fetch(new Request(host+'/v1/health'),env,ctx)
      if (!health.ok) return fail(503)
      const check = await health.json()
      if (!check.ok || check.environment !== 'staging' || check.observability?.requestContentRetentionDefault !== false) return fail(503)
      return Response.json({environment:'staging',version:check.version,release:env.STAGE_RELEASE,retention:false},{headers})
    }
  }
}
