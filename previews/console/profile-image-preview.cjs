const { maxPromptLength } = require('./profile-image-provider.cjs')

const generationLimit = 3
const accountLimit = 12
const hour = 60 * 60 * 1000
const draftLifetime = 24 * hour
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i
const assets = ['harbor-crab', 'beacon-robot', 'orange-octopus']

// This ledger belongs to the loopback preview. A deployed service must reserve the
// account, draft and request together in durable storage before invoking the provider.
function profileImagePreview({ origin, accountId, now = Date.now }) {
  const drafts = new Map()
  let recentAttempts = []

  function response(draft, extra) {
    return {
      images: Array.from(draft?.attempts.values() ?? []),
      selected: draft?.selected ?? null,
      remaining: generationLimit - (draft?.attempts.size ?? 0),
      limit: generationLimit,
      ...extra,
    }
  }

  function send(res, status, data) {
    res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' })
    res.end(JSON.stringify(data))
  }

  return async function handleProfileImage(req, res, url) {
    const id = url.searchParams.get('draft')
    if (!id || !uuid.test(id)) return send(res, 400, { error: 'Invalid profile draft.' })
    const time = now()
    for (const [key, draft] of drafts) if (draft.expiresAt <= time) drafts.delete(key)
    const key = `${accountId}:${id}`
    let draft = drafts.get(key)
    if (req.method === 'GET') return send(res, 200, response(draft))
    if (req.method !== 'POST' && req.method !== 'PATCH') return send(res, 405, { error: 'Method unavailable.' })
    if (req.headers.origin !== origin || req.headers.host !== new URL(origin).host) {
      return send(res, 403, { error: 'Open the Platform preview to change profile images.' })
    }
    if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
      return send(res, 415, { error: 'Expected JSON.' })
    }

    let input
    try {
      let body = ''
      for await (const part of req.iterator({ destroyOnReturn: false })) {
        body += part
        if (body.length > 4096) {
          req.resume()
          return send(res, 413, { error: 'The prompt is too long.' })
        }
      }
      input = JSON.parse(body)
    } catch {
      return send(res, 400, { error: 'Could not read the request.' })
    }
    draft = drafts.get(key)

    if (req.method === 'PATCH') {
      if (typeof input?.imageId !== 'string' || !draft?.attempts.has(input.imageId)) {
        return send(res, 404, { error: 'This portrait is unavailable.' })
      }
      draft.selected = input.imageId
      return send(res, 200, response(draft))
    }

    const prompt = typeof input?.prompt === 'string' ? input.prompt.trim() : ''
    const requestId = input?.requestId
    if (!prompt || prompt.length > maxPromptLength || typeof requestId !== 'string' || !uuid.test(requestId)) {
      return send(res, 400, { error: 'Enter a prompt of up to 600 characters.' })
    }
    if (draft?.attempts.has(requestId)) return send(res, 200, response(draft))
    if ((draft?.attempts.size ?? 0) >= generationLimit) {
      return send(res, 429, response(draft, { error: 'You’ve used all three image attempts for this setup.' }))
    }
    recentAttempts = recentAttempts.filter((attempt) => attempt > time - hour)
    if (recentAttempts.length >= accountLimit) {
      res.setHeader('Retry-After', String(Math.ceil((recentAttempts[0] + hour - time) / 1000)))
      return send(res, 429, response(draft, { error: 'Your account has reached its hourly image limit. Try again later.' }))
    }

    if (!draft) {
      draft = { attempts: new Map(), selected: null, expiresAt: time + draftLifetime }
      drafts.set(key, draft)
    }
    recentAttempts.push(time)
    const asset = `/profile-images/${assets[draft.attempts.size]}`
    draft.attempts.set(requestId, {
      id: requestId,
      card: `${asset}-card.webp`,
      thumbnail: `${asset}-small.webp`,
      openClaw: `${asset}-openclaw.png`,
    })
    return send(res, 201, response(draft))
  }
}

module.exports = { profileImagePreview }
