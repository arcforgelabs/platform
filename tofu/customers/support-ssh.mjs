const boxPattern = /^\/[bc][0-9a-hjkmnp-tv-z]{5}$/
const emailPattern = /^[a-z0-9][a-z0-9._+-]{0,63}@arcforge\.au$/
const tokenPattern = /^Bearer ([a-f0-9]{64})$/

function reply(status) {
  return new Response(null, { status, headers: { 'cache-control': 'no-store' } })
}

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname
    const token = tokenPattern.exec(request.headers.get('authorization') ?? '')
    if (request.method !== 'POST' || !boxPattern.test(path) || !token) return reply(404)

    const expected = JSON.parse(env.LOOKUP_HASHES)[path.slice(1)]
    if (!expected) return reply(404)
    const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token[1]))
    const expectedBytes = Uint8Array.from(expected.match(/../g), (hex) => Number.parseInt(hex, 16))
    if (!crypto.subtle.timingSafeEqual(hash, expectedBytes)) return reply(404)

    const email = request.headers.get('x-support-identity') ?? ''
    if (!emailPattern.test(email) || !JSON.parse(env.MEMBERS).includes(email)) return reply(404)
    return reply(204)
  },
}
