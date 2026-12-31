const registry = 'https://clawhub.ai'
const api = '/api/v1'
const cacheTime = 60_000
const iconPath = /^\/api\/v1\/skill-icons\/([a-f0-9]{64})$/
const previewIcon =
  /^\/api\/preview\/clawhub-(template|tool)-icons\/([a-f0-9]{64})$/
const packageRef = /^@([a-z0-9][a-z0-9-]{0,63})\/([a-z0-9][a-z0-9-]{0,100})$/
const releaseVersion = /^\d[\w.+-]{0,63}$/
const png = Buffer.from('89504e470d0a1a0a', 'hex')
async function discoverTools({ kind, q, category, cursor }) {
  const skill = kind === 'skill'
  const params = new URLSearchParams({ limit: '24' })
  if (q) params.set('q', q)
  if (category) params.set('category', category)
  if (cursor && !q) params.set('cursor', cursor)
  let path
  if (skill) {
    path = q ? 'search' : category ? 'skills' : 'trending'
    if (path === 'trending') params.set('kind', 'skills')
  } else {
    path = q
      ? 'plugins/search'
      : category || cursor
        ? 'plugins'
        : 'plugins/overview'
    if (path === 'plugins') {
      params.set('sort', 'downloads')
      if (category) params.set('curated', 'true')
    }
  }
  const [page, taxonomy] = await Promise.all([
    fetchJson(
      api + '/' + path + (path === 'plugins/overview' ? '' : '?' + params),
      6 * 1024 * 1024
    ),
    skill && !category && !q && !cursor
      ? fetchJson(api + '/skills/-/categories').catch(() => null)
      : null,
  ])
  const rows = q ? page.results : page.items
  if (!Array.isArray(rows)) throw Error('Invalid ClawHub page')
  const tools = rows.flatMap((entry) => {
    const row = entry.package ?? entry
    const owner = row.ownerHandle || row.publisher?.handle
    const ref = skill
      ? row.install?.reference ||
        (owner && row.slug ? owner + '/' + row.slug : '')
      : row.name
    if (!ref || typeof ref !== 'string') return []
    const id = ref.startsWith('@') ? ref : '@' + ref
    if (!packageRef.test(id)) return []
    const version = skill
      ? (row.version ?? row.latestVersion?.version)
      : row.latestVersion
    return [
      {
        kind,
        ref: id,
        icon:
          typeof row.icon === 'string' && iconPath.test(row.icon)
            ? row.icon.replace(
                '/api/v1/skill-icons/',
                '/api/preview/clawhub-tool-icons/'
              )
            : undefined,
        label: String(row.displayName || id).slice(0, 120),
        summary:
          typeof row.summary === 'string'
            ? row.summary.slice(0, 240)
            : undefined,
        version:
          typeof version === 'string' && releaseVersion.test(version)
            ? version
            : undefined,
        categories: Array.isArray(row.categories)
          ? row.categories.filter((c) => typeof c === 'string')
          : category
            ? [category]
            : [],
      },
    ]
  })
  const categories = (taxonomy?.categories ?? page.categories ?? [])
    .map((c) => c.slug)
    .filter((c) => typeof c === 'string')
  return {
    tools,
    categories,
    nextCursor:
      !q && typeof page.nextCursor === 'string' ? page.nextCursor : undefined,
  }
}
async function fetchBytes(path, limit) {
  const url = new URL(registry)
  const query = path.indexOf('?')
  url.pathname = query < 0 ? path : path.slice(0, query)
  if (query >= 0) url.search = path.slice(query)
  if (!url.pathname.startsWith(api + '/')) throw Error('Invalid ClawHub path')
  const response = await fetch(url, {
    redirect: 'error',
    signal: AbortSignal.timeout(6500),
  })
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

async function fetchJson(path, limit = 512 * 1024) {
  return JSON.parse((await fetchBytes(path, limit)).toString('utf8'))
}

async function pluginDetails(ref, version) {
  const path = api + '/packages/' + encodeURIComponent(ref)
  const data = await fetchJson(path)
  const p = data.package
  if (p?.name !== ref) throw Error('Unexpected package')
  const release = version || p.latestVersion
  if (!releaseVersion.test(release)) throw Error('Missing release')
  const [info, readme] = await Promise.all([
    fetchJson(
      path + '/versions/' + encodeURIComponent(release),
      2 * 1024 * 1024
    ).catch(() => null),
    fetchBytes(
      path + '/file?path=README.md&version=' + encodeURIComponent(release),
      160 * 1024
    ).catch(() => null),
  ])
  const v = info?.version
  const manifest = v?.pluginManifestSummary
  const repo = v?.verification?.sourceRepo
  return {
    publisher: data.owner?.displayName,
    handle: data.owner?.handle,
    summary: p.summary,
    version: release,
    categories: p.categories,
    downloads: p.stats?.downloads,
    updated: p.updatedAt,
    published: p.createdAt,
    scan: v?.verification?.scanStatus,
    repository:
      typeof repo === 'string' && /^[\w.-]+\/[\w.-]+$/.test(repo)
        ? repo
        : undefined,
    readme: readme?.toString('utf8'),
    capabilities: Object.entries(manifest?.contracts ?? {})
      .filter(([, values]) => Array.isArray(values) && values.length)
      .map(([key, values]) => ({
        name: key.replace(/([a-z])([A-Z])/g, '$1 $2'),
        description: values.join(', '),
      })),
    credentials: (manifest?.configFields ?? [])
      .filter((f) => f.sensitive)
      .map((f) => f.name),
  }
}
function official(row) {
  return (
    row.family === 'template' &&
    row.channel === 'official' &&
    row.isOfficial === true &&
    packageRef.test(row.name)
  )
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

// With templates off, template requests fall through to the frozen catalogue.
function clawHubPreview({ cache = new Map(), templates = true } = {}) {
  // Coalesce reloads across browser sessions. A failed request can be retried immediately.
  function cached(key, load) {
    const existing = cache.get(key)
    if (existing && existing.expires > Date.now()) return existing.result
    if (cache.size >= 128) cache.delete(cache.keys().next().value)
    const result = Promise.resolve()
      .then(load)
      .catch((error) => {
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
        const query = new URLSearchParams({
          family: 'template',
          channel: 'official',
          limit: '100',
          ...(cursor ? { cursor } : {}),
        })
        const page = await fetchJson(`${api}/packages?${query}`)
        if (!Array.isArray(page.items))
          throw new Error('Invalid ClawHub catalog')
        items.push(
          ...page.items
            .filter(
              (row) =>
                official(row) &&
                row.ownerOfficial === true &&
                row.ownerHandle === packageRef.exec(row.name)[1] &&
                row.latestVersion
            )
            .map((row) => entry(row))
        )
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
        fetchJson(
          `${path}/versions/${encodeURIComponent(selected.version)}/security`
        ).catch(() => null),
      ])
      if (
        !data.package ||
        !official(data.package) ||
        data.package.name !== selected.id ||
        data.owner?.official !== true ||
        data.owner.handle !== selected.handle ||
        data.package.latestVersion !== selected.version
      ) {
        throw new Error('ClawHub template changed')
      }
      const release = data.templateRelease
      const published =
        release?.version === selected.version &&
        typeof release.contents === 'string'
          ? release.contents
          : ''
      const soul = published
        .replace(/^\ufeff?---\r?\n[\s\S]*?\r?\n---[ \t]*(?:\r?\n|$)/, '')
        .trim()
      const trust =
        audit?.package?.name === selected.id &&
        audit.release?.version === selected.version
          ? audit.trust
          : null
      const manifest = data.package.templateManifestSummary
      const frontmatter = /^\uFEFF?---\r?\n([\s\S]*?)\r?\n---(?:\s|$)/.exec(
        published
      )
      const { parse: parseManifestYaml } = require('yaml')
      const declarations = frontmatter ? parseManifestYaml(frontmatter[1]) : {}
      const dependencies = ['plugin', 'skill'].flatMap((kind) =>
        (declarations?.[kind + 's'] ?? []).flatMap((item) => {
          const ref = item.ref ?? item.path
          return typeof ref === 'string'
            ? [
                {
                  kind,
                  ref,
                  label: item.name || item.id || ref,
                  version: item.version,
                },
              ]
            : []
        })
      )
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
        includes: counts.flatMap(([count, label]) =>
          Number.isInteger(count) && count > 0
            ? [`${count} ${label}${count === 1 ? '' : 's'}`]
            : []
        ),
        trust: trust?.scanStatus,
        auditUrl: trust
          ? `${selected.url}/security-audit?version=${encodeURIComponent(selected.version)}`
          : undefined,
        usable: Boolean(
          soul && soul.length <= 32_000 && !trust?.blockedFromDownload
        ),
      }
    })
  }

  async function readIcon(path) {
    const match = previewIcon.exec(path)
    if (!match) return
    const [, source, hash] = match
    if (
      source === 'template' &&
      !(await list()).some((item) => item.icon === path)
    )
      return
    return cached(`icon:${hash}`, async () => {
      const image = await fetchBytes(`${api}/skill-icons/${hash}`, 512 * 1024)
      if (!image.subarray(0, 8).equals(png))
        throw new Error('Unsupported ClawHub icon')
      return image
    })
  }

  const offered = new Map()
  async function handle(req, res, url) {
    if (!templates && url.pathname.startsWith('/api/preview/clawhub-template'))
      return false
    const catalog = url.pathname === '/api/preview/clawhub-templates'
    const tools = url.pathname === '/api/preview/clawhub-tools'
    const plugin = url.pathname === '/api/preview/clawhub-plugin'
    if (!plugin && !catalog && !tools && !previewIcon.test(url.pathname))
      return false
    function send(status, data) {
      res
        .writeHead(status, {
          'content-type': 'application/json',
          'cache-control': 'no-store',
        })
        .end(JSON.stringify(data))
    }
    if (req.method !== 'GET') {
      send(405, { error: 'Read only.' })
      return true
    }
    try {
      if (plugin) {
        const ref = url.searchParams.get('ref')
        const version = url.searchParams.get('version')
        if (
          !ref ||
          !packageRef.test(ref) ||
          (version && !releaseVersion.test(version))
        )
          send(400, { error: 'Invalid plugin' })
        else
          send(
            200,
            await cached('plugin:' + ref + ':' + version, () =>
              pluginDetails(ref, version)
            )
          )
      } else if (tools) {
        const kind = url.searchParams.get('kind')
        const q = (url.searchParams.get('q') ?? '').trim()
        const category = url.searchParams.get('category') || undefined
        const cursor = url.searchParams.get('cursor') || undefined
        if (
          (kind !== 'skill' && kind !== 'plugin') ||
          q.length > 100 ||
          (category && !/^[a-z][a-z0-9-]{0,63}$/.test(category)) ||
          (cursor && cursor.length > 4096)
        ) {
          send(400, { error: 'Choose skills or plugins.' })
          return true
        }
        const selection = { kind, q, category, cursor }
        const page = await cached('tools:' + JSON.stringify(selection), () =>
          discoverTools(selection)
        )
        for (const tool of page.tools) {
          if (offered.size >= 4096) offered.delete(offered.keys().next().value)
          offered.set(kind + ':' + tool.ref, tool)
        }
        send(200, page)
      } else if (catalog) {
        const id = url.searchParams.get('id')
        const items = await list()
        const selected = items.find(
          (item) =>
            item.id === id && item.version === url.searchParams.get('version')
        )
        if (!id) send(200, { templates: items })
        else if (!selected)
          send(404, { error: 'This release is no longer in the catalog.' })
        else send(200, { template: await detail(selected) })
      } else {
        const image = await readIcon(url.pathname)
        if (!image) send(404, { error: 'Picture not found.' })
        else
          res
            .writeHead(200, {
              'content-type': 'image/png',
              'x-content-type-options': 'nosniff',
              'cache-control': 'public, max-age=300',
            })
            .end(image)
      }
    } catch {
      send(502, { error: 'Could not load ClawHub. Try again.' })
    }
    return true
  }

  return {
    handle,
    ...(templates && { list, detail }),
    offered: (kind, ref) => offered.get(kind + ':' + ref),
  }
}

module.exports = { clawHubPreview }
