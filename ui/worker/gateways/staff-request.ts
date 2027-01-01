// Internal verifier for the Staff device client. Never accept keys, issuer,
// holder or authentication start from a request or a customer host.
import { createLocalJWKSet, jwtVerify, type JSONWebKeySet } from 'jose'

const client = 'staff-support-deep-request'

export type StaffRequest = {
  issuer: string
  keys: JSONWebKeySet
  holder: string
  // The private device exchange belongs to this exact pending job. No bearer
  // from a request header and no fallback to an existing browser session.
  exchange(
    job: string
  ): Promise<{ accessToken: string; startedAt: number } | null>
}

export async function eligibleUntil(
  source: StaffRequest,
  job: string,
  staff: string,
  createdAt = 0
) {
  try {
    const { issuer, holder } = source
    const url = new URL(issuer)
    if (
      !url.hostname ||
      issuer !== 'https://' + url.host + '/realms/staff' ||
      holder !== staff
    )
      return 0
    const keys = createLocalJWKSet(source.keys)
    const decision = await source.exchange(job)
    if (
      !decision ||
      !Number.isSafeInteger(decision.startedAt) ||
      decision.startedAt < createdAt
    )
      return 0
    const { payload } = await jwtVerify(decision.accessToken, keys, {
      algorithms: ['ES256'],
      issuer,
      subject: holder,
      audience: client,
      requiredClaims: ['exp', 'iat', 'auth_time', 'azp', 'support_roles'],
      maxTokenAge: 300,
    })
    const { auth_time: auth, iat, exp, support_roles: roles, aud } = payload
    if (
      payload.azp !== client ||
      !(
        aud === client ||
        (Array.isArray(aud) && aud.length === 1 && aud[0] === client)
      ) ||
      !Array.isArray(roles) ||
      roles.length !== 1 ||
      roles[0] !== 'support-deep' ||
      typeof auth !== 'number' ||
      !Number.isSafeInteger(auth) ||
      typeof iat !== 'number' ||
      !Number.isSafeInteger(iat) ||
      typeof exp !== 'number' ||
      !Number.isSafeInteger(exp) ||
      auth * 1000 <= decision.startedAt ||
      auth > iat ||
      iat * 1000 > Date.now() ||
      exp <= iat ||
      exp > iat + 300
    )
      return 0
    const until = 1000 * Math.min(exp, auth + 300)
    return Date.now() < until ? until : 0
  } catch {
    // Device transport and JWT errors must never reach the ledger.
    return 0
  }
}
