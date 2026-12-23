// Fixed private Fetcher binding only. The bridge authenticates this Worker and
// the gateway hop. No ambient fetch, caller headers, shared key or endpoint.
const fields = (row, keys) => row !== null && typeof row === 'object' &&
  !Array.isArray(row) && Object.keys(row).length === keys.length && keys.every(k => Object.hasOwn(row, k))
const ownerFields = ['account', 'policy', 'generation', 'credentialId']
const operationFields = [...ownerFields, 'resource', 'requestId', 'catalog', 'model', 'input', 'outputLimit']
const failure = () => { throw Error('Private wallet unavailable') }
const need = ok => { if (!ok) failure() }
const encoder = new TextEncoder()
const asHex = bytes => Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')

async function decode(response) {
  need(response instanceof Response && response.status === 200 && !response.redirected)
  need(/^application\/json(?:;\s*charset=utf-8)?$/i.test(response.headers.get('content-type')))
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
  let text = '', size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.length
      need(size <= 16384)
      text += decoder.decode(value, { stream: true })
    }
    text += decoder.decode()
  } catch {
    reader.cancel().catch(() => {})
    failure()
  }
  const data = JSON.parse(text)
  // The server returns compact ASCII JSON. Duplicate fields and lossy
  // numeric encodings cannot round trip exactly.
  need(/^[ -~]+$/.test(text) && JSON.stringify(data) === text)
  return data
}

async function post(binding, path, payload) {
  const abort = new AbortController()
  const nonce = asHex(crypto.getRandomValues(new Uint8Array(16)))
  const at = Date.now()
  let timer
  try {
    const bytes = encoder.encode(JSON.stringify({ nonce, at, payload }))
    need(bytes.length <= 1048576)
    const request = new Request('https://wallet.internal/v1/' + path, {
      method: 'POST', redirect: 'manual', body: bytes, signal: abort.signal,
      headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
    })
    const deadline = new Promise((_, reject) => {
      timer = setTimeout(() => { abort.abort(); reject(Error('timeout')) }, 5000)
    })
    const reply = await Promise.race([Promise.resolve(binding.fetch(request)).then(decode), deadline])
    const now = Date.now()
    need(now >= at && now - at < 5000 && reply.nonce === nonce)
    return reply
  } catch {
    failure()
  } finally {
    clearTimeout(timer)
  }
}

// One instance per incoming operation. Persistent uniqueness lives at both
// the gateway wallet and the tenant dispatch object across isolates and restarts.
export function walletClient(binding) {
  need(binding && typeof binding.fetch === 'function')
  let started = false, owner
  return {
    async classify(payload) {
      need(!started && fields(payload, ownerFields))
      started = true
      const pin = { ...payload }
      const reply = await post(binding, 'classify', pin)
      need(fields(reply, ['nonce', 'mode']) && ['dedicated', 'legacy'].includes(reply.mode))
      if (reply.mode === 'dedicated') owner = pin
      return reply.mode
    },
    async admit(payload) {
      const pin = owner
      owner = null
      need(pin && fields(payload, operationFields) && ownerFields.every(k => payload[k] === pin[k]))
      const operation = { ...payload }
      const reply = await post(binding, 'admit', operation)
      if (['duplicate', 'insufficient'].includes(reply.status)) {
        need(fields(reply, ['nonce', 'status']))
        return { status: reply.status }
      }
      need(reply.status === 'claimed' && fields(reply, ['nonce', 'status', 'ticket']))
      const { ticket } = reply
      need(fields(ticket, ['claim', 'priceId', 'maximumE8', 'sha256', 'signature']))
      need(typeof ticket.signature === 'string' && /^[0-9a-f]{128}$/.test(ticket.signature))
      // Only the original text and limit are eligible. The object verifies
      // the digest and signature against the actual provider request bytes.
      return { status: 'claimed', ticket: { ...ticket,
        signature: Uint8Array.from(ticket.signature.match(/../g), v => parseInt(v, 16)),
        input: operation.input, outputLimit: operation.outputLimit,
      } }
    },
  }
}

export async function publishUsage(binding, receipt) {
  need(fields(receipt, ['status', 'event', 'sha256', 'providerRequest']) && receipt.status === 'observed')
  const reply = await post(binding, 'observe', receipt)
  need(fields(reply, ['nonce', 'status']) && reply.status === 'recorded')
}
