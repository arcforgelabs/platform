const voices = require('./profile-voices.json')

const sampleText = 'Hi. I am ready to help. What should we work on first?'
const model = 'gpt-4o-mini-tts'

function profileSpeechPreview({ origin, apiKey, fetchSpeech = fetch, now = Date.now }) {
  const clips = new Map()
  const lastAttempt = new Map()
  return async (req, res, url) => {
    const voice = voices.find(({ id }) => id === url.searchParams.get('voice'))
    const site = req.headers['sec-fetch-site']
    if (req.method !== 'GET' || !voice || (site && site !== 'same-origin') || req.headers.host !== new URL(origin).host)
      return res.writeHead(404).end()
    if (!apiKey) return res.writeHead(503).end()
    const id = voice.id
    if (!clips.has(id)) {
      const time = now()
      if (time - (lastAttempt.get(id) ?? -Infinity) < 60_000)
        return res.writeHead(429, { 'retry-after': '60' }).end()
      lastAttempt.set(id, time)
      clips.set(id, (async () => {
        const response = await fetchSpeech('https://api.openai.com/v1/audio/speech', {
          method: 'POST',
          redirect: 'error',
          signal: AbortSignal.timeout(20_000),
          headers: { authorization: `Bearer ${apiKey}`, 'content-type': 'application/json' },
          body: JSON.stringify({ model, voice: voice.speakerVoice, input: sampleText, response_format: 'wav' }),
        })
        if (!response.ok) throw new Error('Speech provider unavailable')
        const bytes = Buffer.from(await response.arrayBuffer())
        if (bytes.length > 1_000_000 || bytes.toString('ascii', 0, 4) !== 'RIFF' || bytes.toString('ascii', 8, 12) !== 'WAVE')
          throw new Error('Invalid speech clip')
        return bytes
      })().catch((error) => {
        clips.delete(id)
        throw error
      }))
    }
    try {
      const clip = await clips.get(id)
      res.writeHead(200, { 'content-type': 'audio/wav', 'content-length': clip.length, 'cache-control': 'private, max-age=86400' })
      res.end(clip)
    } catch {
      res.writeHead(502).end()
    }
  }
}

module.exports = { profileSpeechPreview }
