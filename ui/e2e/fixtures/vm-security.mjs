// Loopback only. No authentication material, provider calls or real sessions.
export function localSecurity(started) {
  const methods = []
  const linked = [
    { alias: 'github', name: 'GitHub', connected: false, username: '' },
  ]
  const sessions = [
    {
      id: 'local',
      current: true,
      started,
      lastAccess: started,
      device: 'Local console',
      ip: '127.0.0.1',
    },
    {
      id: 'preview',
      current: false,
      started,
      lastAccess: started,
      device: 'Simulated Windows device',
      ip: '',
    },
  ]
  const additions = new Map([
    ['password', ['password', 'Password']],
    ['code-app', ['otp', 'Authenticator app']],
    ['passkey', ['webauthn-passwordless', 'Passkey']],
    ['security-key', ['webauthn', 'Security key']],
    ['recovery-codes', ['recovery-authn-codes', 'Recovery codes']],
  ])
  return function security(url, init, profile) {
    const path = url.pathname
    const error = () =>
      Response.json({ error: 'Unavailable in this preview' }, { status: 400 })
    if (path === '/api/me/account' && !init)
      return Response.json({
        profile,
        localStaging: true,
        methods,
        linked,
        sessions,
      })
    if (path === '/api/me/account/action') {
      const [[kind, value] = []] = url.searchParams
      const add = kind === 'add' && additions.get(value)
      const remove = kind === 'remove' && methods.find((m) => m.id === value)
      const link =
        kind === 'link' && linked.find((l) => l.alias === value && !l.connected)
      if (!add && !remove && !link) return error()
      if (!init) {
        const title = add
          ? 'Set up ' + add[1]
          : remove
            ? 'Remove ' + remove.label
            : 'Link ' + link.name
        return new Response(
          `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Security preview</title><style>body{background:#090909;color:white;font:16px/1.5 system-ui;max-width:24rem;margin:16vh auto;padding:2rem}form{background:#181818;padding:1.5rem;border-radius:20px}p{color:#bbb}button{border:none;background:#ff5936;border-radius:100px;padding:12px 18px;font-weight:600}a{margin-left:16px;color:white}</style><form method="post"><small>LOCAL SIMULATION</small><h2>${title}</h2><p>Only the preview changes. Your real sign-in stays the same.</p><button>Simulate change</button><a href="/settings/security?done=cancelled">Cancel</a></form>`,
          { headers: { 'content-type': 'text/html; charset=utf-8' } }
        )
      }
      if (add) {
        const [type, label] = add
        if (!type.startsWith('webauthn')) {
          const old = methods.findIndex((m) => m.type === type)
          if (old >= 0) methods.splice(old, 1)
        }
        methods.push({
          id: crypto.randomUUID(),
          type,
          label,
          created: Date.now(),
        })
      } else if (remove) {
        if (
          !methods.some(
            (m) =>
              m !== remove &&
              ['password', 'webauthn-passwordless'].includes(m.type)
          )
        )
          return error()
        methods.splice(methods.indexOf(remove), 1)
      } else link.connected = true
      return new Response(null, {
        status: 303,
        headers: { location: '/settings/security?done=success' },
      })
    }
    const body = JSON.parse(init.body)
    if (path.endsWith('/sign-out')) {
      const index = sessions.findIndex((s) => s.id === body.id && !s.current)
      if (index < 0) return error()
      sessions.splice(index, 1)
    } else {
      const item = linked.find((l) => l.connected && l.alias === body.alias)
      if (
        !item ||
        !methods.some((m) =>
          ['password', 'webauthn-passwordless'].includes(m.type)
        )
      )
        return error()
      item.connected = false
    }
    return Response.json({ ok: true })
  }
}
