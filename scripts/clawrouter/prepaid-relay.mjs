// Private relay only. Construct once with a reviewed deployment constant.
// The binding is dedicated to this gateway, not an ambient fetch capability.
const routes = new Map(['classify', 'admit', 'observe'].map(action =>
  ['https://wallet.internal/v1/' + action, '/v1/' + action]))
const headers = { 'content-type': 'application/json', 'cache-control': 'no-store' }
const deny = () => new Response('{}', { status: 503, headers })

async function bounded(message, maximum) {
  const reader = message.body.getReader()
  const buffer = new Uint8Array(maximum)
  let offset = 0
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      if (offset + value.byteLength > maximum) throw Error('oversize')
      buffer.set(value, offset)
      offset += value.byteLength
    }
    if (!offset) throw Error('empty')
    return buffer.subarray(0, offset)
  } catch {
    reader.cancel().catch(() => {})
    throw Error('unavailable')
  }
}

export function relayFor(origin) {
  if (typeof origin !== 'string' || origin.length > 261 ||
      !/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(origin) ||
      new URL(origin).origin !== origin) throw Error('Wallet origin unavailable')

  return async (request, mtls) => {
    let timer
    const controller = new AbortController()
    const cancel = () => controller.abort()
    try {
      const path = routes.get(request.url)
      if (!path || request.method !== 'POST' || request.signal.aborted ||
          request.headers.get('content-type') !== 'application/json' ||
          request.headers.has('content-encoding') || typeof mtls?.fetch !== 'function') return deny()
      request.signal.addEventListener('abort', cancel, { once: true })
      const deadline = new Promise(resolve => {
        timer = setTimeout(() => { cancel(); resolve(deny()) }, 4500)
      })
      const exchange = async () => {
        const body = await bounded(request, 1048576)
        if (controller.signal.aborted) return deny()
        const response = await mtls.fetch(new Request(origin + path, {
          method: 'POST', redirect: 'manual', headers, body, signal: controller.signal,
        }))
        if (response.status !== 200 || response.redirected ||
            !/^application\/json(?:;\s*charset=utf-8)?$/i.test(response.headers.get('content-type'))) return deny()
        return new Response(await bounded(response, 16384), { status: 200, headers })
      }
      return await Promise.race([exchange(), deadline])
    } catch {
      return deny()
    } finally {
      clearTimeout(timer)
      request.signal.removeEventListener('abort', cancel)
    }
  }
}
