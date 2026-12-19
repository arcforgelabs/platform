type RegistryTemplate = {
  id: string
  name: string
  publisher: string
  handle: string
  summary: string
  icon?: string
  url: string
  version: string
  categories: string[]
  updatedAt?: number
  downloads?: number
}

type RegistryTemplateDetail = RegistryTemplate & {
  dependencies?: ProfileDependency[]
  soul: string
  files?: number
  includes?: string[]
  trust?: string
  auditUrl?: string
  usable: boolean
}

type TemplateChoice =
  | { kind: 'registry'; item: RegistryTemplate }
  | { kind: 'arcforge'; item: { id: string; profile: ProfileSuggestion } }
  | { kind: 'saved'; item: SavedAgentTemplate }

const templateCategories = ['Engineering', 'Operations', 'Household', 'Entertainment', 'Travel', 'Productivity', 'Research', 'Health', 'Sales', 'Product', 'Other']
const templateSections = [
  { key: 'registry', label: 'ClawHub' }, { key: 'arcforge', label: 'Arc Forge' }, { key: 'saved', label: 'Saved' },
] as const

async function publishedTemplates<T>(query: URLSearchParams, signal: AbortSignal) {
  const response = await fetch(`/api/preview/clawhub-templates?${query}`, { signal })
  if (!response.ok) throw Error('Could not load ClawHub.')
  return await response.json() as T
}

function TemplateIcon({ choice, detail }: { choice: TemplateChoice; detail?: RegistryTemplateDetail }) {
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)
  if (choice.kind !== 'registry') return <ProfileAvatar image={choice.item.profile.avatar} compact={!detail} />
  const src = detail?.icon ?? choice.item.icon
  return <>
    {(!src || failed || !loaded) && <OpenClawMark outline />}
    {src && !failed && <img src={src} alt='' width={40} height={40} loading='lazy' data-loading={!loaded || undefined}
      onLoad={() => setLoaded(true)} onError={() => setFailed(true)} />}
  </>
}

function TemplatePublisher({ choice, detail }: { choice: TemplateChoice; detail?: RegistryTemplateDetail }) {
  if (choice.kind === 'saved') return null
  if (choice.kind === 'arcforge') return <span className='template-badge' data-brand='arcforge'>Arc Forge</span>
  const publisher = detail ?? choice.item
  const handle = `@${publisher.handle}`
  return <>
    <span className='template-badge'><BadgeCheck aria-hidden /> Official</span>
    {detail ? <a href={`https://clawhub.ai/${publisher.handle}`} target='_blank' rel='noreferrer'>
      {publisher.publisher !== handle && `${publisher.publisher} `}{handle}
    </a> : <span className='template-publisher'>{handle}</span>}
  </>
}

function templateName(choice: TemplateChoice) {
  return choice.kind === 'registry' ? choice.item.name : choice.item.profile.name
}

function templateSummary(choice: TemplateChoice) {
  return choice.kind === 'registry' ? choice.item.summary : choice.item.profile.identity.summary
}

function TemplateCatalogRow({ choice, onOpen }: { choice: TemplateChoice; onOpen: () => void }) {
  return <li>
    <button type='button' className='template-catalog-row' onClick={onOpen}>
      <div className='template-icon'><TemplateIcon choice={choice} /></div>
      <div className='template-row-body'>
        <strong>{templateName(choice)}</strong>
        <div className='template-byline'><TemplatePublisher choice={choice} /></div>
        <p>{templateSummary(choice)}</p>
      </div>
      <ChevronRight aria-hidden />
    </button>
  </li>
}

export type ProfileAdvancedView = 'templates' | 'plugin' | 'skill' | 'selected'

export function ProfileAdvancedPicker({ account, modified, creator, starters, view, onViewChange, toolsSummaryTrigger, onChoose, onStarter }: {
  account: string
  modified: boolean
  creator: ProfileCreator
  starters: ProfileSuggestion[]
  view?: ProfileAdvancedView
  onViewChange: (view?: ProfileAdvancedView) => void
  toolsSummaryTrigger: React.RefObject<HTMLButtonElement | null>
  onChoose: (profile: ProfileValues) => void
  onStarter: (profile: ProfileSuggestion) => void
}) {
  const profile = creator.values
  const [section, setSection] = useState<TemplateChoice['kind']>('registry')
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('All')
  const [catalog, setCatalog] = useState<RegistryTemplate[]>()
  const [saved, setSaved] = useState<SavedAgentTemplate[]>()
  const [choice, setChoice] = useState<TemplateChoice>()
  const [detail, setDetail] = useState<RegistryTemplateDetail>()
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [loadError, setLoadError] = useState(false)
  const [detailError, setDetailError] = useState(false)
  const [useError, setUseError] = useState(false)
  const [retry, setRetry] = useState(0)
  const scroll = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (view !== 'templates' || section === 'arcforge') return
    const request = new AbortController()
    setLoadError(false)
    const failed = () => { if (!request.signal.aborted) setLoadError(true) }
    if (section === 'registry') {
      setCatalog(undefined)
      void publishedTemplates<{ templates: RegistryTemplate[] }>(new URLSearchParams(), request.signal)
        .then(({ templates }) => { if (!request.signal.aborted) setCatalog(templates) }, failed)
    } else {
      setSaved(undefined)
      void profileTemplateLibrary(account).then(({ templates }) => { if (!request.signal.aborted) setSaved(templates ?? []) }, failed)
    }
    return () => request.abort()
  }, [account, view, retry, section])

  useEffect(() => {
    if (choice?.kind !== 'registry') return
    const request = new AbortController()
    const { id, version } = choice.item
    void publishedTemplates<{ template: RegistryTemplateDetail }>(new URLSearchParams({ id, version }), request.signal).then(({ template }) => {
      if (!request.signal.aborted) setDetail(template)
    }, () => { if (!request.signal.aborted) setDetailError(true) })
    return () => request.abort()
  }, [choice])

  function review(next?: TemplateChoice) {
    setChoice(next)
    setDetail(undefined)
    setDetailError(false)
    setUseError(false)
    setConfirm(false)
    if (scroll.current) scroll.current.scrollTop = 0
  }

  function changeOpen(next: boolean) {
    if (busy) return
    onViewChange(next ? 'templates' : undefined)
    if (!next) review()
  }

  async function useTemplate() {
    if (!choice || busy) return
    if (modified && !confirm) { setConfirm(true); return }
    setUseError(false)
    if (choice.kind === 'arcforge') onStarter(choice.item.profile)
    else if (choice.kind === 'saved') onChoose(choice.item.profile)
    else {
      if (!detail?.usable) return
      setBusy(true)
      try {
        const avatar = detail.icon ? await keepTemplatePicture(account, detail.icon) : profile.avatar
        onChoose({
          name: detail.name,
          avatar,
          identity: { creature: detail.name, vibe: '', emoji: '', summary: detail.summary.slice(0, 256) },
          soul: detail.soul,
          voice: profile.voice,
          source: { ref: detail.id, version: detail.version, includes: detail.includes },
        })
      } catch {
        setUseError(true)
        return
      } finally {
        setBusy(false)
      }
    }
    onViewChange(undefined)
    review()
  }

  const keyword = query.trim().toLocaleLowerCase()
  const matches = (item: TemplateChoice) => {
    const publisher = item.kind === 'registry' ? `${item.item.publisher} @${item.item.handle}` : item.kind === 'arcforge' ? 'Arc Forge' : ''
    return `${templateName(item)} ${templateSummary(item)} ${publisher}`.toLocaleLowerCase().includes(keyword)
  }
  const registryRows = (catalog ?? []).map((item): TemplateChoice => ({ kind: 'registry', item })).filter(matches)
  const localRows: TemplateChoice[] = section === 'arcforge'
    ? starters.map((profile) => ({ kind: 'arcforge', item: { id: profile.id, profile } }))
    : (saved ?? []).map((item) => ({ kind: 'saved', item }))
  const groups = section === 'registry' ? (category === 'All' ? templateCategories : [category]).flatMap((title) => {
    const items = registryRows.filter((choice) => choice.kind === 'registry' && (
      choice.item.categories.includes(title.toLowerCase()) || (title === 'Other' && !choice.item.categories.some((category) =>
        templateCategories.some((known) => known.toLowerCase() === category)))
    ))
    return items.length ? [{ title, items }] : []
  }) : [{ title: '', items: localRows.filter(matches) }].filter(({ items }) => items.length)
  const loading = section === 'registry' ? !catalog : section === 'saved' && !saved
  const selected = choice?.kind === 'registry' ? detail ?? choice.item : undefined
  const selectedSoul = choice?.kind === 'registry' ? detail?.soul : choice?.item.profile.soul

  const tabs = [
    { key: 'templates', label: 'Templates', Icon: OpenClawMark },
    { key: 'plugin', label: 'Plugins', Icon: Plug },
    { key: 'skill', label: 'Skills', Icon: Sparkles },
    { key: 'selected', label: 'Selected tools', Icon: Check },
  ] as const

  return <Dialog open={Boolean(view)} onOpenChange={changeOpen}>
    <Tooltip>
      <TooltipTrigger asChild>
        <DialogTrigger asChild>
          <Button type='button' size='icon' variant='ghost' className='plan-progress-settings' aria-label='Advanced settings'>
            <Settings aria-hidden />
          </Button>
        </DialogTrigger>
      </TooltipTrigger>
      <TooltipContent>Advanced settings</TooltipContent>
    </Tooltip>
    <DialogContent className='plan-profile-dialog profile-catalog-dialog' showCloseButton={!busy}
      onCloseAutoFocus={(event) => {
        const trigger = toolsSummaryTrigger.current
        toolsSummaryTrigger.current = null
        if (trigger?.isConnected) {
          event.preventDefault()
          trigger.focus()
        }
      }}>
      <nav className='profile-catalog-sidebar' aria-label='Advanced views'>
        <strong>Advanced</strong>
        {tabs.map(({ key, label, Icon }) => <Button key={key} type='button' disabled={busy}
          variant={view === key ? 'secondary' : 'ghost'} aria-pressed={view === key}
          className={key === 'selected' ? 'profile-catalog-selected-nav' : undefined}
          onClick={() => {
            if (view === key) return
            if (choice) review()
            onViewChange(key)
          }}>
          <Icon aria-hidden /> {label}
          {key === 'selected' && <span className='profile-catalog-selected-count'>{profile.customize?.tools.length ?? 0}</span>}
        </Button>)}
      </nav>
      {view && view !== 'templates' ? <ProfileToolBrowser key={view} creator={creator} view={view} /> :
      <div className='profile-catalog-main'>
      <DialogHeader>
        <DialogTitle>Templates</DialogTitle>
        <DialogDescription className='sr-only'>Browse published templates and saved profiles.</DialogDescription>
      </DialogHeader>
      {!choice && <div className='template-browser-tools'>
        <nav aria-label='Template sources' className='template-browser-filters'>
          {templateSections.map(({ key, label }) => <Button key={key} type='button' size='sm'
            variant={section === key ? 'secondary' : 'ghost'} aria-pressed={section === key} onClick={() => { setSection(key); setCategory('All') }}>
            {label}
          </Button>)}
        </nav>
        <label className='template-browser-search'>
          <Search aria-hidden />
          <input type='search' value={query} onChange={(event) => setQuery(event.target.value)}
            placeholder='Search templates' aria-label='Search templates' />
        </label>
        {section === 'registry' && <nav aria-label='Template categories' className='template-browser-filters'>
          {['All', ...templateCategories.filter((name) => name === 'Other' || catalog?.some((item) => item.categories.includes(name.toLowerCase())))].map((name) =>
            <Button key={name} type='button' size='sm' disabled={loading} variant={category === name ? 'secondary' : 'ghost'}
              aria-pressed={category === name} onClick={() => setCategory(name)}>{name}</Button>)}
        </nav>}
      </div>}
      <div className='template-browser-scroll' ref={scroll}>
        {choice ? <div className='template-details'>
          <Button variant='ghost' size='sm' onClick={() => review()} disabled={busy}><ArrowLeft aria-hidden /> Back to templates</Button>
          <div className='template-details-heading'>
            <div className='template-icon' key={choice.item.id}><TemplateIcon choice={choice} detail={detail} /></div>
            <div><h3>{templateName(choice)}</h3><div className='template-byline'><TemplatePublisher choice={choice} detail={detail} /></div></div>
          </div>
          <div className='template-details-body'>
            <div>
              <p>{templateSummary(choice)}</p>
              {selectedSoul && <details className='template-personality' key={choice.item.id}>
                <summary>Personality <span>SOUL.md</span></summary>
                <pre>{selectedSoul}</pre>
              </details>}
              {choice.kind === 'registry' && !detail && !detailError && <p role='status'>Loading release details…</p>}
              {detailError && <p role='alert'>Could not load this release.</p>}
            </div>
            {selected && <dl className='template-details-facts'>
              <div><dt>Version</dt><dd>{selected.version}</dd></div>
              {detail?.trust && <div><dt>Security audit</dt><dd><a href={detail.auditUrl} target='_blank' rel='noreferrer'>
                {detail.trust === 'clean' ? 'Clean' : 'Review needed'} <ExternalLink aria-hidden />
              </a></dd></div>}
              {selected.updatedAt && <div><dt>Updated</dt><dd>{new Date(selected.updatedAt).toLocaleDateString('en-AU', { dateStyle: 'medium' })}</dd></div>}
              {typeof selected.downloads === 'number' && <div><dt>Downloads</dt><dd>{selected.downloads.toLocaleString()}</dd></div>}
              {typeof detail?.files === 'number' && <div><dt>Workspace files</dt><dd>{detail.files}</dd></div>}
            </dl>}
          </div>
          {selected && <p className='template-use-note'>Review the files and access this template needs in Finish.</p>}
          {useError && <p role='alert'>Could not use the template. Try again.</p>}
          <DialogFooter>
            {confirm ? <>
              <p role='status' className='template-use-note'>Replace your current profile?</p>
              <Button variant='outline' disabled={busy} onClick={() => setConfirm(false)}>Keep editing</Button>
              <Button disabled={busy} onClick={() => void useTemplate()}>{busy ? 'Loading profile…' : 'Replace profile'}</Button>
            </> : <>
              {selected && <Button asChild variant='outline'><a href={selected.url} target='_blank' rel='noreferrer'>View on ClawHub <ExternalLink aria-hidden /></a></Button>}
              <Button disabled={busy || (choice.kind === 'registry' && !detail?.usable)} onClick={() => void useTemplate()}>
                {busy ? 'Loading template…' : choice.kind === 'registry' ? 'Select template' : 'Use profile'}
              </Button>
            </>}
          </DialogFooter>
        </div> : loadError ? <div className='template-catalog-message' role='alert'>
          Could not load templates. <Button type='button' variant='outline' onClick={() => setRetry(retry + 1)}>Try again</Button>
        </div> : loading ? <p className='template-catalog-message' role='status'>Loading templates…</p> : groups.length ? groups.map(({ title, items }) =>
          <section className='template-category' key={title}>
            {title && <h3>{title}</h3>}
            <ul className='template-catalog-list'>{items.map((choice) =>
              <TemplateCatalogRow key={choice.item.id} choice={choice} onOpen={() => review(choice)} />)}</ul>
          </section>
        ) : <p className='template-catalog-message'>{section === 'saved' && !keyword ? 'No saved templates yet.' : 'No matching templates.'}</p>}
      </div>
      </div>}
    </DialogContent>
  </Dialog>
}
