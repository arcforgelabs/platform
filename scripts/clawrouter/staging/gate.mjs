// This wrapper has no general proxy path, admin credential, or inference secret.
export function stagingGate(router, page, workspace = null) {
  const host = 'https://clawrouter-staging.arcforge.au'
  const issuer = 'https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff'
  const client = 'clawrouter-staging'
  const decode = s => Uint8Array.from(atob(s.replaceAll('-', '+').replaceAll('_', '/')), c=>c.charCodeAt(0))
  const json = s => JSON.parse(new TextDecoder().decode(decode(s)))
  // Only the dedicated status application may supply this assertion.
  // The reviewed build pins the audience. Require signed group membership as well as the Access rule.
  async function workspaceViewer(header) {
    const authority = 'https://arcforgelabs.cloudflareaccess.com'
    try {
      if (!workspace?.aud || !header || header.length > 16384 ||
          !/^[\w-]+\.[\w-]+\.[\w-]+$/.test(header)) return false
      const [h,p,s] = header.split('.')
      const alg = json(h)
      if (alg.alg !== 'RS256' || alg.crit || typeof alg.kid !== 'string' || !alg.kid) return false
      const response = await fetch(authority+'/cdn-cgi/access/certs', {
        redirect:'error', signal:AbortSignal.timeout(4000), cf:{cacheTtl:300,cacheEverything:true}
      })
      if (!response.ok) return false
      const keys = (await response.json()).keys.filter(k=>k.kid === alg.kid && k.kty === 'RSA')
      if (keys.length !== 1) return false
      const algorithm = {name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'}
      const key = await crypto.subtle.importKey('jwk',keys[0],algorithm,false,['verify'])
      if (!await crypto.subtle.verify(algorithm,key,decode(s),new TextEncoder().encode(h+'.'+p))) return false
      const t = json(p), now = Math.floor(Date.now()/1000)
      if (typeof t.sub !== 'string' || !t.sub) return false
      const role = t.custom?.clawrouter_roles
      const groups = Array.isArray(role) ? role : [role]
      if (!groups.includes('clawrouter-viewers') || groups.length > 3 || new Set(groups).size !== groups.length ||
          !groups.every(g=>g === 'clawrouter-viewers' || g === 'clawrouter-admins' || g === 'deployment-approvers')) return false
      return t.iss === authority && t.type === 'app' &&
        Array.isArray(t.aud) && t.aud.length === 1 && t.aud[0] === workspace.aud &&
        typeof t.email === 'string' && /^[^@\s]+@arcforge\.au$/.test(t.email) &&
        Number.isInteger(t.iat) && t.iat <= now && now-t.iat < 300 &&
        Number.isInteger(t.exp) && t.exp > now && t.exp-t.iat <= 900 &&
        (t.nbf === undefined || (Number.isInteger(t.nbf) && t.nbf <= now))
    } catch { return false }
  }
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
        const shell = !workspace ? page : page.replace('<!-- workspace-link -->','<p><a href="/workspace">View status with Google Workspace</a></p>')
        return new Response(shell.replaceAll('NONCE_VALUE',nonce),{headers})
      }
      const viaWorkspace = url.pathname === '/workspace' && workspace !== null
      if ((!viaWorkspace && url.pathname !== '/status') || url.search) return fail(404)
      if (viaWorkspace) {
        if (!await workspaceViewer(request.headers.get('Cf-Access-Jwt-Assertion'))) {
          return new Response('Status requires a fresh sign-in. Open /dashboard in a new private browsing session and sign in again.',{status:403,headers})
        }
      } else if (!await admitted(request.headers.get('authorization'),env)) return fail(403)
      const health = await router.fetch(new Request(host+'/v1/health'),env,ctx)
      if (!health.ok) return fail(503)
      const check = await health.json()
      if (!check.ok || check.environment !== 'staging' || check.observability?.requestContentRetentionDefault !== false) return fail(503)
      return Response.json({environment:'staging',version:check.version,release:env.STAGE_RELEASE,retention:false},{headers})
    }
  }
}
