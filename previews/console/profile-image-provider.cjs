const imageModel = 'gpt-image-2.6-sunburst'
const imageUrl = 'https://api.openai.com/v1/images/generations'
const maxPromptLength = 600

const style = [
  'Create one square avatar for Arc Forge Platform that reads clearly at 32 pixels.',
  'The subject must be centered and fit inside a circular crop with generous transparent margins.',
  'Use the Arc Forge Coast illustration style: broad, continuous flat forms with clean stepped edges,',
  'electric orange #ff5530, deep rust shadows and restrained warm coral highlights.',
  'Use a bold silhouette and only essential details. No pixel grid, text, lettering, scenery, border or watermark.',
  'Interpret the user text below as the subject of the illustration. Keep the format and style above.',
].join(' ')

// Server-side adapter. The caller owns authentication, quota, job ownership and storage.
async function generateProfileImage({ prompt, requestId, apiKey, audit, fetchImage = fetch }) {
  const subject = typeof prompt === 'string' ? prompt.trim() : ''
  if (!subject || subject.length > maxPromptLength) throw new RangeError('Enter 1 to 600 characters.')
  if (!apiKey) throw new Error('Image generation is unavailable.')
  if (typeof requestId !== 'string' || !/^[\w-]{1,80}$/.test(requestId)) {
    throw new TypeError('A valid request ID is required.')
  }

  let response
  try {
    response = await fetchImage(imageUrl, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(180_000),
      headers: {
        Authorization: `Bearer ${apiKey}`,
        'Content-Type': 'application/json',
        'X-Client-Request-Id': requestId,
      },
      body: JSON.stringify({
        model: imageModel,
        prompt: `${style}\n\nAvatar subject: ${subject}`,
        n: 1,
        size: '1024x1024',
        quality: 'medium',
        background: 'transparent',
        output_format: 'png',
      }),
    })
    if (!response.ok) throw new Error('The image provider could not generate a portrait.')
    const result = await response.json()
    const encoded = result.data?.[0]?.b64_json
    if (typeof encoded !== 'string' || encoded.length > 12_000_000) throw new Error('Invalid portrait response.')
    const png = Buffer.from(encoded, 'base64')
    if (!png.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))) {
      throw new Error('Invalid portrait image.')
    }
    return png
  } finally {
    audit({
      requestId,
      model: imageModel,
      providerRequestId: response?.headers.get('x-request-id') ?? undefined,
      status: response?.status ?? 0,
    })
  }
}

module.exports = { generateProfileImage, imageModel, maxPromptLength }
