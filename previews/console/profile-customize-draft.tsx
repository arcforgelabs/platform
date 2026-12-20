type ToolCatalogItem = Omit<ProfileDependency, 'version'> & {
  version?: string
  official: boolean
  categories: string[]
  featured?: boolean
  trending?: boolean
  featuredRank?: number
  trendingRank?: number
}

type ToolCatalogPage = {
  tools: ToolCatalogItem[]
  categories?: { slug: string; label: string }[]
  nextCursor?: string
}

async function readToolCatalog<T>(params: URLSearchParams, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api/preview/clawhub-tools?' + params, { signal })
  if (!response.ok) throw new Error('Could not load ClawHub.')
  return response.json() as Promise<T>
}

function ProfileToolIcon({ icon, kind }: { icon?: string; kind: ProfileDependency['kind'] }) {
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const Placeholder = kind === 'skill' ? BookOpenText : Plug
  const src = icon && /^\/api\/preview\/clawhub-tool-icons\/[a-f0-9]{64}$/.test(icon) ? icon : undefined
  return <span className='profile-catalog-icon' aria-hidden>
    {status !== 'ready' && <Placeholder />}
    {src && status !== 'failed' && <img src={src} alt='' width={38} height={38} loading='lazy'
      data-loading={status === 'loading' || undefined}
      onLoad={() => setStatus('ready')} onError={() => setStatus('failed')} />}
  </span>
}

function ProfileDraftTools({ tools, onRemove, disabled }: {
  tools: ProfileDependency[]
  onRemove: (item: ProfileDependency) => void
  disabled?: boolean
}) {
  return <ul className='profile-tool-list' aria-label='Manually added tools'>
    {tools.map((item) => <li key={item.kind + item.ref}>
      <div className='profile-tool-list-item'>
        <ProfileToolIcon key={item.icon} icon={item.icon} kind={item.kind} />
        <div><strong>{item.label}</strong><small>{item.kind === 'skill' ? 'Skill' : 'Plugin'} · {item.version}</small></div>
      </div>
      <Button type='button' size='sm' variant='outline' disabled={disabled} aria-label={`Remove ${item.label}`}
        onClick={() => onRemove(item)}>Remove</Button>
    </li>)}
  </ul>
}

function ProfileBundledTools({ source }: { source?: ProfileValues['source'] }) {
  if (!source) return null
  const included = source.includes?.join(' · ')
  return <div className='profile-included'>
    <strong>From the template</strong>
    {included && <span>{included}</span>}
    <span>See the full list in the OpenClaw review.</span>
  </div>
}

// React adaptation of OpenClaw's MIT-licensed catalog discovery controls and row view
// (openclaw/openclaw ba32dcf, ui/src/components/solid/catalog-discovery.tsx and
// ui/src/pages/plugins/catalog-results.tsx).
function ProfileToolBrowser({ creator, view, workspace }: {
  workspace?: { gateway?:React.ReactNode; warning?:React.ReactNode; offline?:boolean; sharedGateway?:string; settings: () => void; bundled: Set<string> }
  creator: { values: Pick<ProfileValues, 'customize' | 'source'>; customize: (settings: ProfileCustomization) => void }
  view: Exclude<ProfileAdvancedView, 'templates'>
}) {
  const showSelected = view === 'selected'
  const kind = view === 'plugin' ? 'plugin' : 'skill'
  const settings = creator.values.customize ?? emptyCustomization
  const tools = settings.tools
  const onChange = (tools: ProfileDependency[]) => creator.customize({ ...settings, tools })
  const onRemove = (item: ProfileDependency) => onChange(tools.filter((tool) => tool !== item))
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [page, setPage] = useState<ToolCatalogPage>()
  const [taxonomy, setTaxonomy] = useState<NonNullable<ToolCatalogPage['categories']>>([])
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [more, setMore] = useState(false)
  const [moreError, setMoreError] = useState(false)
  const [adding, setAdding] = useState<string>()
  const [addError, setAddError] = useState('')
  const requestRef = useRef<AbortController>(null)
  const additionRef = useRef<AbortController>(null)
  const selected = (item: ToolCatalogItem) => tools.find((tool) => tool.kind === item.kind && tool.ref === item.ref)
  const category = filter.startsWith('category:') ? filter.slice(9) : undefined
  const intent = category ? 'all' : filter
  const addedOnly = filter === 'added'
  const search = query.trim()
  const overview = !search && filter === 'all'
  const scroll = useRef<HTMLDivElement>(null)

  function catalogParams(cursor?: string) {
    return new URLSearchParams({ kind, q: search, intent, ...(category && { category }), ...(cursor && { cursor }) })
  }

  useEffect(() => {
    if (showSelected || addedOnly) return
    const request = new AbortController()
    requestRef.current = request
    setPage(undefined)
    setError(false)
    setMore(false)
    setMoreError(false)
    scroll.current?.scrollTo(0, 0)
    const timer = setTimeout(() => {
      void readToolCatalog<ToolCatalogPage>(catalogParams(), request.signal).then((result) => {
        if (request.signal.aborted) return
        setPage(result)
        if (result.categories) setTaxonomy(result.categories)
      }).catch(() => {
        if (!request.signal.aborted) setError(true)
      })
    }, search ? 300 : 0)
    return () => { clearTimeout(timer); request.abort() }
  }, [kind, filter, search, attempt, showSelected])

  useEffect(() => () => additionRef.current?.abort(), [])

  async function loadMore() {
    const request = requestRef.current
    if (!page?.nextCursor || !request || more) return
    setMore(true)
    setMoreError(false)
    try {
      const next = await readToolCatalog<ToolCatalogPage>(catalogParams(page.nextCursor), request.signal)
      if (!request.signal.aborted) {
        const merged = new Map([...page.tools, ...next.tools].map((item) => [item.ref, item]))
        setPage({ ...next, tools: [...merged.values()] })
      }
    } catch {
      if (!request.signal.aborted) setMoreError(true)
    } finally {
      if (!request.signal.aborted) setMore(false)
    }
  }

  async function toggle(item: ToolCatalogItem) {
    const tool = selected(item)
    if (tool) {
      onRemove(tool)
      return
    }
    if (adding || tools.length >= 12) return
    const request = new AbortController()
    additionRef.current = request
    setAdding(item.ref)
    setAddError('')
    try {
      const { kind, ref, label, summary, icon } = item
      const version = item.version ?? (await readToolCatalog<{ version: string }>(
        new URLSearchParams({ kind, ref }), request.signal)).version
      if (!request.signal.aborted) onChange([...tools, { kind, ref, version, label, summary, icon }])
    } catch {
      if (!request.signal.aborted) setAddError(`Could not add ${item.label}. Try again.`)
    } finally {
      if (!request.signal.aborted) setAdding(undefined)
    }
  }

  function chooseFilter(next: string) {
    setFilter(next)
    if (next === 'featured' || next === 'trending') setQuery('')
  }

  const filters = [
    { key: 'all', label: 'All' },
    ...(workspace ? [] : [{ key: 'added', label: 'Added' }]),
    ...(kind === 'plugin' ? [{ key: 'featured', label: 'Featured' }] : []),
    { key: 'trending', label: 'Trending' },
    ...taxonomy.map(({ slug, label }) => ({ key: 'category:' + slug, label })),
  ]
  const items = page?.tools ?? []
  const shelves = overview ? [
    ...(kind === 'plugin' ? [
      { key: 'featured', label: 'Featured', items: items.filter((item) => item.featured)
        .toSorted((a, b) => (a.featuredRank ?? Number.MAX_SAFE_INTEGER) - (b.featuredRank ?? Number.MAX_SAFE_INTEGER)) },
      { key: 'trending', label: 'Trending', items: items.filter((item) => item.trending)
        .toSorted((a, b) => (a.trendingRank ?? Number.MAX_SAFE_INTEGER) - (b.trendingRank ?? Number.MAX_SAFE_INTEGER)) },
    ] : [{ key: 'trending', label: 'Trending', items }]),
    ...taxonomy.map(({ slug, label }) => ({
      key: 'category:' + slug, label, items: items.filter((item) => item.categories.includes(slug)),
    })),
  ].filter((shelf) => shelf.items.length) : []
  const title = kind === 'skill' ? 'Skills' : 'Plugins'
  const addedItems = addedOnly ? tools.filter((tool) => tool.kind === kind &&
    `${tool.label} ${tool.ref} ${tool.summary ?? ''}`.toLowerCase().includes(search.toLowerCase())) : []

  function rows(entries: ToolCatalogItem[]) {
    return <ul className='profile-catalog-rows'>
      {entries.map((item) => {
        const bundled = workspace && kind === 'plugin' && workspace.bundled.has(item.ref)
        const added = Boolean(selected(item)) || bundled
        const action = added ? 'Remove' : workspace && kind === 'plugin' ? 'Install' : 'Add'
        return <li key={item.ref} className='profile-catalog-row'>
          <ProfileToolIcon key={item.icon} icon={item.icon} kind={item.kind} />
          <div className='profile-catalog-copy'>
            <div className='profile-catalog-byline'>
              <strong title={item.label}>{item.label}</strong>
              {item.official && <span title='Official' aria-label='Official'><BadgeCheck aria-hidden /></span>}
              <span>{item.ref.split('/')[0]}</span>
            </div>
            {item.summary && <p title={item.summary}>{item.summary}</p>}
          </div>
          {bundled ? <small className="oc-installed">Installed</small> : <Button type='button' size='sm' variant='secondary' className='profile-catalog-action' aria-pressed={added}
            disabled={workspace?.offline || Boolean(adding) || (!added && tools.length >= 12)}
            aria-label={`${action} ${item.label}`}
            onClick={() => void toggle(item)}>
            {adding === item.ref ? 'Adding…' : added ? <><Check aria-hidden /> {workspace ? 'Installed' : 'Added'}</> : action}
          </Button>}
        </li>
      })}
    </ul>
  }

  return <div className='profile-catalog-main'>
      {workspace ? <header className="oc-heading"><div><h2>{title}</h2>
        <p>{kind === 'plugin' ? (workspace.sharedGateway?'Plugins apply to every agent on this computer.':'Add capabilities with plugins.') : 'Manage your agent skills.'} <a href={'https://docs.openclaw.ai/tools/' + title.toLowerCase()} target="_blank" rel="noreferrer">Learn more</a></p></div>
        <div className="oc-catalog-actions">{kind === "plugin" && workspace.gateway}<button aria-haspopup="dialog" aria-label={title + ' settings'} onClick={workspace.settings}><Settings size={17} /></button></div>
      </header> : <DialogHeader>
        <DialogTitle>{showSelected ? 'Selected tools' : title}</DialogTitle>
        <DialogDescription>{showSelected ? 'Skills and plugins you’ve added to this draft.' : `Choose ClawHub ${title.toLowerCase()} for this agent.`}</DialogDescription>
      </DialogHeader>}
      {workspace?.warning}
      {showSelected ? <div className='profile-catalog-scroll profile-selected-tools'>
        {tools.length ? <ProfileDraftTools tools={tools} onRemove={onRemove} disabled={Boolean(adding)} />
          : <p role='status' className='profile-catalog-status'>No tools added yet.</p>}
        <ProfileBundledTools source={creator.values.source} />
        <label className='profile-sandbox-option'>
          <span><strong>Allow all tools in the sandbox</strong><small>Gateway tool limits still apply.</small></span>
          <input type='checkbox' role='switch' checked={settings.sandboxAll}
            onChange={(event) => creator.customize({ ...settings, sandboxAll: event.currentTarget.checked })} />
        </label>
      </div> : <div className="oc-catalog-controls" inert={workspace?.offline}>
      <label className='template-browser-search profile-catalog-search'>
        <Search aria-hidden />
        <input type='search' value={query} maxLength={100} data-tool-search
          placeholder={`Search ${title.toLowerCase()}`} aria-label={`Search ${title.toLowerCase()}`}
          onChange={(event) => {
            setQuery(event.currentTarget.value)
            if (!category && !addedOnly && filter !== 'all') setFilter('all')
          }} />
      </label>
      <div className='profile-catalog-chips' role='group' aria-label={`${title} categories`}>
        {filters.map(({ key, label }) => <button key={key} type='button' aria-pressed={key === filter}
          onClick={() => chooseFilter(key)}>{label}</button>)}
      </div>
      {addError && <p role='alert' className='text-sm text-destructive'>{addError}</p>}
      <div className='profile-catalog-scroll' ref={scroll} aria-busy={!addedOnly && (!page && !error || more)}>
        {addedOnly ? addedItems.length ?
          <ProfileDraftTools tools={addedItems} onRemove={onRemove} disabled={Boolean(adding)} />
          : <p role='status' className='profile-catalog-status'>{search ? 'No matching tools in this draft.' : `No ${title.toLowerCase()} added yet.`}</p>
          : error ? <div role='alert' className='profile-catalog-status'>Could not load ClawHub.
          <Button type='button' size='sm' variant='ghost' onClick={() => setAttempt(attempt + 1)}>Try again</Button>
        </div> : !page ? <p role='status' className='profile-catalog-status'>Loading {title.toLowerCase()}…</p> :
          shelves.length ? shelves.map((shelf) => <section key={shelf.key} className='profile-catalog-section'>
            <header><h3>{shelf.label}</h3><Button type='button' size='sm' variant='ghost'
              aria-label={`View all ${shelf.label.toLowerCase()} ${title.toLowerCase()}`}
              onClick={() => chooseFilter(shelf.key)}>View all</Button></header>
            {rows(shelf.items.slice(0, kind === 'plugin' ? 8 : 4))}
          </section>) : items.length ? rows(items) : <p role='status' className='profile-catalog-status'>No matching tools.</p>}
        {!addedOnly && !overview && page?.nextCursor && <Button type='button' variant='outline' size='sm' disabled={more}
          onClick={() => void loadMore()}>{more ? 'Loading…' : moreError ? 'Retry loading more' : 'Load more'}</Button>}
      </div>
      </div>}
      {!workspace && <DialogFooter><DialogClose asChild><Button type='button'>Done</Button></DialogClose></DialogFooter>}
  </div>
}

function ProfileToolsSummary({ creator }: { creator: ProfileCreator }) {
  const settings = creator.values.customize ?? emptyCustomization
  const { tools } = settings
  const included = creator.values.source?.includes?.join(' · ')
  if (!creator.viewTools || (!tools.length && !included && !settings.sandboxAll)) return null
  const visible = tools.slice(0, 4)
  const remaining = tools.length - visible.length
  return <button type='button' className='profile-tools-summary' aria-haspopup='dialog' aria-label='View selected tools'
    onClick={(event) => creator.viewTools?.(event.currentTarget)}>
    <span className='profile-tools-summary-details'>
      <strong>Tools</strong>
      <small>{tools.length ? `${tools.length} added` : included ? 'From template' : 'Sandbox access'}</small>
    </span>
    <span className='profile-tools-summary-icons' aria-hidden>
      {visible.map((tool) => <span key={tool.kind + tool.ref} title={tool.label}>
        <ProfileToolIcon key={tool.icon} icon={tool.icon} kind={tool.kind} />
      </span>)}
      {remaining > 0 && <span className='profile-tools-summary-count'>+{remaining}</span>}
      {included && <span className='profile-tools-summary-count' title={included}><OpenClawMark outline /></span>}
      {settings.sandboxAll && !tools.length && !included && <Settings2 />}
    </span>
    <ChevronRight aria-hidden />
  </button>
}
