export function guidance(config, ctx) {
  const provider = ctx.modelProviderId
  const model = ctx.modelId
  if (!config?.agentId || config.agentId !== ctx.agentId ||
      typeof provider !== 'string' || provider.toLowerCase() === 'openrouter' ||
      typeof model !== 'string' || !model || !Array.isArray(config.profiles)) return
  const rows = config.profiles.filter(p => p.provider === provider)
  const parts = []
  for (const scope of [undefined, model]) {
    const matches = rows.filter(p => p.model === scope)
    if (matches.length > 1) return
    const value = matches[0]?.instructions?.trim()
    if (value && value.length <= 2000) parts.push(value)
  }
  if (parts.length) return { appendSystemContext: parts.join('\n\n') }
}

export function endpoint(provider, data) {
  if (!/^[a-zA-Z0-9_-]+$/.test(provider) || provider.toLowerCase() === 'openrouter' ||
      data?.api !== 'ollama' || !Array.isArray(data.models)) return
  try {
    const url = new URL(data.baseUrl)
    if (url.protocol !== 'http:' || !['localhost','127.0.0.1','[::1]'].includes(url.hostname)
        || url.username || url.password || url.pathname !== '/' || url.search || url.hash) return
    if (url.hostname === 'localhost') url.hostname = '127.0.0.1'
    return url
  } catch { return }
}

export default {
  id: 'model-instructions',
  name: 'Model Instructions',
  register(api) {
    api.on('before_prompt_build', (_event, ctx) => {
      const current = api.runtime.config.current()
      const entry = current?.plugins?.entries?.['model-instructions']
      if (!entry?.enabled || !entry.config?.profiles?.length) return
      const data = current.models?.providers?.[ctx.modelProviderId]
      if (!endpoint(ctx.modelProviderId, data) || !data.models.some(m => m.id === ctx.modelId)
          || /(^|[:-])cloud($|[:-])/i.test(ctx.modelId)) return
      return guidance(entry.config, ctx)
    })
  }
}
