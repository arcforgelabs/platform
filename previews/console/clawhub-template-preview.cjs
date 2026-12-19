const registry = 'https://clawhub.ai'
const api = `${registry}/api/v1`
const cacheTime = 300_000
const iconPath = /^\/api\/v1\/skill-icons\/([a-f0-9]{64})$/
const previewIcon = /^\/api\/preview\/clawhub-(template|tool)-icons\/([a-f0-9]{64})$/
const packageRef = /^@([a-z0-9][a-z0-9-]{0,63})\/([a-z0-9][a-z0-9-]{0,100})$/
const releaseVersion = /^\d[\w.+-]{0,63}$/
const png = Buffer.from('89504e470d0a1a0a', 'hex')
const discoveryOptions = { baseUrl: registry, skipAuth: true, timeoutMs: 6500 }

function catalogImage(value) {
  if (typeof value !== 'string') return
  const url = URL.parse(value, registry)
  const hash = url?.origin === registry ? iconPath.exec(url.pathname)?.[1] : undefined
  if (hash) return `/api/preview/clawhub-tool-icons/${hash}`
}

function toolEntry(kind, row) {
  const skill = kind === 'skill'
  const ref = skill ? row.installRef : row.packageName
  if (!packageRef.test(ref)) return []
  const version = skill ? row.version : row.latestVersion
  return [{
    kind, ref, version: releaseVersion.test(version) ? version : undefined,
    label: String(row.displayName || ref).slice(0, 120),
    summary: typeof row.summary === 'string' ? row.summary.slice(0, 240) : undefined,
    icon: catalogImage(skill ? row.icon : row.iconUrl),
    categories: row.categories ?? [],
    official: skill ? row.official === true : row.isOfficial === true,
    ...(!skill && {
      featured: row.featured, trending: row.trending,
      featuredRank: row.featuredRank, trendingRank: row.trendingRank,
    }),
  }]
}

async function resolveToolVersion(kind, ref) {
  const [, publisher, slug] = packageRef.exec(ref)
  if (kind === 'skill') {
    const detail = await fetchJson(`${api}/skills/${slug}?${new URLSearchParams({ ownerHandle: publisher })}`)
    if (detail.skill?.slug === slug && detail.owner?.handle === publisher) return detail.latestVersion?.version
    return
  }
  const { package: row } = await fetchJson(`${api}/packages/${encodeURIComponent(ref)}`)
  if (row?.name === ref && ['code-plugin', 'bundle-plugin'].includes(row.family)) return row.latestVersion
}

async function discoverTools({ kind, q, category, intent, cursor }) {
  const catalog = await import('./openclaw-discovery-dist/catalog.mjs')
  const params = { ...discoveryOptions, query: q, category, cursor, limit: 24 }
  if (kind === 'skill') {
    const overview = !q && !category && !cursor
    const [page, taxonomy] = await Promise.all([
      catalog.searchClawHubSkillsPage(params),
      overview ? catalog.fetchClawHubSkillCategories(discoveryOptions).catch(() => undefined) : undefined,
    ])
    return {
      tools: page.results.flatMap((row) => toolEntry(kind, row)),
      categories: taxonomy?.categories,
      nextCursor: page.nextCursor,
    }
  }
  const overview = !q && !category && !cursor && intent === 'all'
  const page = overview
    ? await catalog.fetchClawHubPluginOverview(discoveryOptions)
    : await catalog.fetchClawHubPluginCatalog({ ...params, intent })
  return {
    tools: page.items.flatMap((row) => toolEntry(kind, row)),
    categories: overview ? page.categories : undefined,
    nextCursor: page.nextCursor,
  }
}

async function fetchBytes(url, limit) {
  const response = await fetch(url, { redirect: 'error', signal: AbortSignal.timeout(6500) })
  if (!response.ok || !response.body) throw new Error('ClawHub unavailable')
  const chunks = []
  let size = 0
  for await (const chunk of response.body) {
    size += chunk.length
    if (size > limit) throw new Error('ClawHub response too large')
    chunks.push(chunk)
  }
  return Buffer.concat(chunks)
}

async function fetchJson(url) {
  return JSON.parse((await fetchBytes(url, 512 * 1024)).toString('utf8'))
}

function official(row) {
  return row.family === 'template' && row.channel === 'official' && row.isOfficial === true && packageRef.test(row.name)
}

function entry(row, publisher) {
  const hash = typeof row.icon === 'string' && row.icon.match(iconPath)?.[1]
  const [, handle, slug] = packageRef.exec(row.name)
  return {
    id: row.name,
    name: row.displayName || slug,
    summary: row.summary || '',
    categories: Array.isArray(row.categories) ? row.categories : [],
    version: row.latestVersion,
    publisher: publisher || (handle === 'openclaw' ? 'OpenClaw' : `@${handle}`),
    handle,
    icon: hash ? `/api/preview/clawhub-template-icons/${hash}` : undefined,
    url: `${registry}/${handle}/templates/${slug}`,
    updatedAt: row.updatedAt,
    downloads: row.stats?.downloads,
  }
}

function clawHubTemplatePreview({ cache = new Map() } = {}) {
  // Coalesce reloads across browser sessions. A failed request can be retried immediately.
  function cached(key, load) {
    const existing = cache.get(key)
    if (existing && existing.expires > Date.now()) return existing.result
    if (cache.size >= 128) cache.delete(cache.keys().next().value)
    const result = Promise.resolve().then(load).catch((error) => {
      if (cache.get(key)?.result === result) cache.delete(key)
      throw error
    })
    cache.set(key, { result, expires: Date.now() + cacheTime })
    return result
  }

  function list() {
    return cached('list', async () => {
      const items = []
      let cursor
      let pages = 0
      do {
        const query = new URLSearchParams({ family: 'template', channel: 'official', limit: '100', ...(cursor ? { cursor } : {}) })
        const page = await fetchJson(`${api}/packages?${query}`)
        if (!Array.isArray(page.items)) throw new Error('Invalid ClawHub catalog')
        items.push(...page.items.filter((row) => official(row) && row.ownerOfficial === true &&
          row.ownerHandle === packageRef.exec(row.name)[1] && row.latestVersion).map((row) => entry(row)))
        cursor = page.nextCursor
        pages++
      } while (cursor && pages < 4)
      return items
    })
  }

  function detail(selected) {
    return cached(`${selected.id}@${selected.version}`, async () => {
      const path = `${api}/packages/${encodeURIComponent(selected.id)}`
      const [data, audit] = await Promise.all([
        fetchJson(`${path}?view=template-detail`),
        fetchJson(`${path}/versions/${encodeURIComponent(selected.version)}/security`).catch(() => null),
      ])
      if (!data.package || !official(data.package) || data.package.name !== selected.id ||
        data.owner?.official !== true || data.owner.handle !== selected.handle || data.package.latestVersion !== selected.version) {
        throw new Error('ClawHub template changed')
      }
      const release = data.templateRelease
      const published = release?.version === selected.version && typeof release.contents === 'string' ? release.contents : ''
      const soul = published.replace(/^\ufeff?---\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/, '').trim()
      const trust = audit?.package?.name === selected.id && audit.release?.version === selected.version ? audit.trust : null
      const manifest = data.package.templateManifestSummary
      const frontmatter = /^\uFEFF?---\r?\n([\s\S]*?)\r?\n---(?:\s|$)/.exec(published)
      const { parseManifestYaml } = await import('./openclaw-discovery-dist/catalog.mjs')
      const declarations = frontmatter ? parseManifestYaml(frontmatter[1]) : {}
      const dependencies = ['plugin', 'skill'].flatMap(kind => (declarations?.[kind + 's'] ?? []).flatMap(item => {
        const ref = item.ref ?? item.path
        return typeof ref === 'string' ? [{ kind, ref, label: item.name || item.id || ref, version: item.version }] : []
      }))
      const counts = [
        [manifest?.packages?.skillCount, 'skill'],
        [manifest?.packages?.pluginCount, 'plugin'],
        [manifest?.mcpServerCount, 'MCP server'],
        [manifest?.cronJobCount, 'scheduled job'],
      ]
      return {
        ...entry(data.package, data.owner.displayName),
        soul: soul.length <= 32_000 ? soul : '',
        files: manifest?.workspace?.fileCount,
        dependencies,
        includes: counts.flatMap(([count, label]) => Number.isInteger(count) && count > 0
          ? [`${count} ${label}${count === 1 ? '' : 's'}`] : []),
        trust: trust?.scanStatus,
        auditUrl: trust ? `${selected.url}/security-audit?version=${encodeURIComponent(selected.version)}` : undefined,
        usable: Boolean(soul && soul.length <= 32_000 && !trust?.blockedFromDownload),
      }
    })
  }

  async function readIcon(path) {
    const match = previewIcon.exec(path)
    if (!match) return
    const [, source, hash] = match
    if (source === 'template' && !(await list()).some((item) => item.icon === path)) return
    return cached(`icon:${hash}`, async () => {
      const image = await fetchBytes(`${api}/skill-icons/${hash}`, 512 * 1024)
      if (!image.subarray(0, 8).equals(png)) throw new Error('Unsupported ClawHub icon')
      return image
    })
  }

  async function handle(req, res, url) {
    const catalog = url.pathname === '/api/preview/clawhub-templates'
    const tools = url.pathname === '/api/preview/clawhub-tools'
    if (!catalog && !tools && !previewIcon.test(url.pathname)) return false
    function send(status, data) {
      res.writeHead(status, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(JSON.stringify(data))
    }
    if (req.method !== 'GET') { send(405, { error: 'Read only.' }); return true }
    try {
      if (tools) {
        const kind = url.searchParams.get('kind')
        const q = (url.searchParams.get('q') ?? '').trim()
        const category = url.searchParams.get('category') || undefined
        const cursor = url.searchParams.get('cursor') || undefined
        const intent = url.searchParams.get('intent') || 'all'
        const ref = url.searchParams.get('ref')
        if ((kind !== 'skill' && kind !== 'plugin') || q.length > 100 ||
            (category && !/^[a-z][a-z0-9-]{0,63}$/.test(category)) || (cursor && cursor.length > 4096) ||
            !['all', 'featured', 'trending'].includes(intent) || (ref !== null && !packageRef.test(ref))) {
          send(400, { error: 'Choose skills or plugins.' })
          return true
        }
        if (ref !== null) {
          const version = await cached(`tool:${kind}:${ref}`, () => resolveToolVersion(kind, ref))
          if (!releaseVersion.test(version)) {
            send(404, { error: 'No release is available for this tool.' })
          } else {
            send(200, { version })
          }
          return true
        }
        const selection = { kind, q, category, intent, cursor }
        send(200, await cached('tools:' + JSON.stringify(selection), () => discoverTools(selection)))
      } else if (catalog) {
        const id = url.searchParams.get('id')
        const items = await list()
        const selected = items.find((item) => item.id === id && item.version === url.searchParams.get('version'))
        if (!id) send(200, { templates: items })
        else if (!selected) send(404, { error: 'This release is no longer in the catalog.' })
        else send(200, { template: await detail(selected) })
      } else {
        const image = await readIcon(url.pathname)
        if (!image) send(404, { error: 'Picture not found.' })
        else res.writeHead(200, { 'content-type': 'image/png', 'x-content-type-options': 'nosniff', 'cache-control': 'public, max-age=300' }).end(image)
      }
    } catch {
      send(502, { error: 'Could not load ClawHub. Try again.' })
    }
    return true
  }

  return { handle, readIcon, list, detail }
}

module.exports = { clawHubTemplatePreview }
