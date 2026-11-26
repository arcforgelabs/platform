import { ACCOUNT_ID } from '../access'
import { authorize } from '../authz'
import { json, type Route } from './context'

const route =
  /^\/api\/accounts\/([a-zA-Z0-9_-]+)\/local-gateways(?:\/([0-9a-f-]{36}))?$/

function decode(value: string, size: number) {
  if (!/^[A-Za-z0-9_-]+$/.test(value)) throw new Error('invalid encoding')
  const bytes = Uint8Array.from(
    atob(value.replaceAll('-', '+').replaceAll('_', '/')),
    (char) => char.charCodeAt(0)
  )
  if (
    bytes.length !== size ||
    btoa(String.fromCharCode(...bytes))
      .replaceAll('+', '-')
      .replaceAll('/', '_')
      .replace(/=+$/, '') !== value
  )
    throw new Error('invalid encoding')
  return bytes
}

export const handleLocalGateways: Route = async (request, ctx) => {
  const match = route.exec(ctx.url.pathname)
  if (!match) return null
  const [, account, id] = match
  const { data, dir, identity } = ctx
  if (!data || !dir || !identity.uid || !ACCOUNT_ID.test(account))
    return json({ error: 'not found' }, 404)

  if (request.method === 'GET' && !id) {
    await authorize(dir, identity, account, 'boxes.read')
    const db = await data.forAccount(account)
    const { results } = await db
      .prepare(
        'SELECT id, name, paired_at FROM local_gateways WHERE account_id = ? AND revoked_at IS NULL ORDER BY paired_at DESC'
      )
      .bind(account)
      .all()
    return json(results)
  }
  if (request.method === 'POST' && !id) {
    await authorize(dir, identity, account, 'local-gateways.manage')
    const db = await data.forAccount(account)
    const now = Date.now()
    const pairing = crypto.randomUUID()
    await db
      .prepare(
        'DELETE FROM local_gateway_pairings WHERE expires_at <= ? AND id NOT IN (SELECT id FROM local_gateways)'
      )
      .bind(now)
      .run()
    await db
      .prepare(
        'INSERT INTO local_gateway_pairings (id, account_id, owner_id, expires_at) VALUES (?, ?, ?, ?)'
      )
      .bind(pairing, account, identity.uid, now + 5 * 60_000)
      .run()
    return json({ pairing, account }, 201)
  }
  if (request.method === 'PUT' && id) {
    await authorize(dir, identity, account, 'local-gateways.manage')
    const db = await data.forAccount(account)
    let key: string
    let name: string
    try {
      const proof = (await request.json()) as Record<string, unknown>
      if (
        proof.version !== 1 ||
        typeof proof.key !== 'string' ||
        typeof proof.signature !== 'string' ||
        typeof proof.name !== 'string' ||
        !/^[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,63}$/.test(proof.name)
      )
        return json({ error: 'Invalid pairing response.' }, 400)
      key = proof.key
      name = proof.name
      const publicKey = await crypto.subtle.importKey(
        'raw',
        decode(key, 32),
        'Ed25519',
        false,
        ['verify']
      )
      const challenge = new TextEncoder().encode(
        JSON.stringify(['arcforge-local-v1', account, id, name])
      )
      if (
        !(await crypto.subtle.verify(
          'Ed25519',
          publicKey,
          decode(proof.signature, 64),
          challenge
        ))
      )
        return json({ error: 'Invalid pairing response.' }, 400)
    } catch {
      return json({ error: 'Invalid pairing response.' }, 400)
    }
    const now = Date.now()
    const result = await db
      .prepare(
        `INSERT INTO local_gateways
        (id, account_id, name, connector_key, paired_at)
       SELECT id, account_id, ?, ?, ? FROM local_gateway_pairings
       WHERE id = ? AND account_id = ? AND owner_id = ? AND expires_at > ?
       ON CONFLICT DO NOTHING`
      )
      .bind(name, key, now, id, account, identity.uid, now)
      .run()
    if (!result.meta.changes)
      return json(
        {
          error:
            'Pairing expired or already used, or this connector is already paired.',
        },
        409
      )
    return json({ id, name, paired_at: now }, 201)
  }
  if (request.method === 'DELETE' && id) {
    await authorize(dir, identity, account, 'local-gateways.manage')
    const db = await data.forAccount(account)
    const result = await db
      .prepare(
        'UPDATE local_gateways SET revoked_at = ? WHERE id = ? AND account_id = ? AND revoked_at IS NULL'
      )
      .bind(Date.now(), id, account)
      .run()
    if (!result.meta.changes) return json({ error: 'not found' }, 404)
    return json({ disconnected: true })
  }
  return json({ error: 'method not allowed' }, 405)
}
