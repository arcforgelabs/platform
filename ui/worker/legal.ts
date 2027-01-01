import release from '../legal-release.json'
import history from '../legal-versions.json'
import type { ConsoleDb } from './db'
import { versionOf } from './legal-versions'
import { json } from './routes/context'

const { terms, 'legal/use': use, privacy } = release.documents
export const agreement = {
  terms,
  use,
  privacy,
  termsVersion: versionOf('terms', terms, history),
  useVersion: versionOf('legal/use', use, history),
  statement: 'I agree to the Terms of Service and the Acceptable Use Policy.',
}

// Match the website body checked by Platform Deploy. Never forward a session.
async function published(path: string, expected: string, read: typeof fetch) {
  const res = await read('https://arcforge.au/' + path, {
    redirect: 'error',
    signal: AbortSignal.timeout(8000),
  })
  if (res.status !== 200) return false
  const bodies = [
    ...(await res.text()).matchAll(/<main id="main">\n([\s\S]*?)<\/main>/g),
  ]
  if (bodies.length !== 1) return false
  const bytes = new TextEncoder().encode(bodies[0][1].trimEnd() + '\n')
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  return (
    Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('') ===
    expected
  )
}

export async function accepted(db: ConsoleDb, issuer: string, uid: string) {
  return !!(await db
    .prepare(
      'SELECT accepted_at FROM legal_acceptances WHERE issuer=? AND user_uid=? AND terms_hash=? AND use_hash=?'
    )
    .bind(issuer, uid, terms, use)
    .first())
}

export async function recordAgreement(
  request: Request,
  db: ConsoleDb,
  issuer: string,
  uid: string,
  read: typeof fetch = (input, init) => fetch(input, init)
) {
  if (request.method !== 'POST')
    return json({ error: 'method not allowed' }, 405)
  const input = await request.json<Record<string, unknown>>().catch(() => null)
  if (
    input?.agree !== true ||
    input.uid !== uid ||
    input.issuer !== issuer ||
    Object.entries(agreement).some(([key, value]) => input[key] !== value)
  )
    return json(
      { error: 'Your sign-in or terms changed. Reload and review them again.' },
      409
    )
  const checks = await Promise.all([
    published('terms', terms, read),
    published('legal/use', use, read),
    published('privacy', privacy, read),
  ]).catch(() => [])
  if (checks.length !== 3 || !checks.every(Boolean))
    return json(
      {
        error:
          'We could not verify the published terms. Please try again later.',
      },
      503
    )
  await db
    .prepare(
      'INSERT INTO legal_acceptances (issuer,user_uid,terms_hash,use_hash,privacy_hash,statement,accepted_at) VALUES (?,?,?,?,?,?,?) ON CONFLICT (issuer,user_uid,terms_hash,use_hash) DO NOTHING'
    )
    .bind(issuer, uid, terms, use, privacy, agreement.statement, Date.now())
    .run()
  return json({ accepted: true })
}
