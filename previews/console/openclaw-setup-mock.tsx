import { AgentBuildCard, type AgentBuild } from "arc-preview-build-card"
import { Network as SharedGateway } from 'lucide-react'
import { Select as HostSelect, SelectTrigger as HostTrigger, SelectContent as HostContent, SelectItem as HostItem, SelectValue as HostValue } from '@/components/ui/select'
const mockAgentDefaults = {
  hosting: { provider: 'Vultr', vcpu: 2, memoryGb: 8 },
  bundledTools: 'Arc Forge tools',
} as const
const releaseCoordinatorTemplate = '@openclaw/release-coordinator'

function ExistingGatewayOption({host,choices}:{host:typeof previewHosts[number];choices:CustomizeAgent[]}) {
  const {health,label}=usePreviewConnector(host.gatewayId)
  return <HostItem value={host.gatewayId} disabled={health!=='online'}>
    <span className="flex items-center gap-2">{host.gatewayId}
      {host.members.map(a=><img key={a.id} alt="" width={18} height={18} src={'/lobsterdex/'+readPalette(a.id,a.palette)+'.svg'}/>)}
      <span className="text-muted-foreground">{health==='online'?host.members.map(a=>choices.find(c=>c.id===a.id)?.name).join(', '):label}</span>
    </span>
  </HostItem>
}

export function OpenClawSetupMock({ scenario, accountPicker, embedded }: {
  embedded?: boolean
  scenario: string | null
  accountPicker?: React.ReactNode
}) {
  const [templates, setTemplates] = useState<RegistryTemplate[]>()
  const [catalogError, setCatalogError] = useState(false)
  const [catalogAttempt, setCatalogAttempt] = useState(0)
  const [category, setCategory] = useState(scenario === 'household' ? 'Household' : 'All')
  const [query, setQuery] = useState('')
  const [templateId, setTemplateId] = useState(scenario === 'release' ? releaseCoordinatorTemplate : '')
  const [detail, setDetail] = useState<RegistryTemplateDetail>()
  const [detailError, setDetailError] = useState(false)
  const [detailAttempt, setDetailAttempt] = useState(0)
  const [reviewing, setReviewing] = useState(false)
  const [reuse,setReuse]=useState(false)
  const [gateway,setGateway]=useState('')
  const sharedHost=reuse?previewHosts.find(h=>h.gatewayId===gateway):undefined
  const {health,label:connectionLabel,checkConnection}=usePreviewConnector(sharedHost?.gatewayId)
  const choices=previewAgentChoices()
  const [name, setName] = useState('')
  const [nameStatus, setNameStatus] = useState('')
  const [nameEdited, setNameEdited] = useState(false)
  const [upload, setUpload] = useState<{ review: NativeTemplateReview; template: { name: string; ref: string; version: string; includes: string[] } }>()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [approved, setApproved] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const [customize, setCustomize] = useState<ProfileCustomization>(emptyCustomization)
  const [pluginTab, setPluginTab] = useState<'catalog' | 'installed' | 'advanced'>()
  const [deny, setDeny] = useState<string[]>([])
  const [allow, setAllow] = useState<string[]>([])
  const [pluginsEnabled, setPluginsEnabled] = useState(true)
  const [memorySlot, setMemorySlot] = useState('')
  const [pluginSearch, setPluginSearch] = useState('')
  const [order, setOrder] = useState<{
    build: AgentBuild
    name: string
    template?: { ref: string; name: string; version: string; includes?: string[] }
  } & typeof mockAgentDefaults>()
  const heading = useRef<HTMLHeadingElement>(null)
  const template = templates?.find((entry) => entry.id === templateId)
  const templateVersion = template?.version
  const step = order ? 'complete' : reviewing ? 'review' : upload ? 'import' : template ? 'details' : 'catalog'

  useEffect(() => {
    const request = new AbortController()
    setCatalogError(false)
    void publishedTemplates<{ templates: RegistryTemplate[] }>(new URLSearchParams(), request.signal).then(
      ({ templates }) => {
        if (!request.signal.aborted) setTemplates(templates.filter((entry) => entry.handle === 'openclaw'))
      },
      () => { if (!request.signal.aborted) setCatalogError(true) },
    )
    return () => request.abort()
  }, [catalogAttempt])

  useEffect(() => {
    if (!templateVersion) return
    const request = new AbortController()
    setDetail(undefined)
    setDetailError(false)
    void publishedTemplates<{ template: RegistryTemplateDetail }>(
      new URLSearchParams({ id: templateId, version: templateVersion }), request.signal,
    ).then(({ template }) => {
      if (!request.signal.aborted) setDetail(template)
    }, () => {
      if (!request.signal.aborted) setDetailError(true)
    })
    return () => request.abort()
  }, [detailAttempt, templateId, templateVersion])

  useEffect(() => { heading.current?.focus() }, [step])

  function openTemplate(id: string) {
    setUpload(undefined)
    setApproved(false)
    setMessage('')
    setDetail(undefined)
    setDetailError(false)
    setName('')
    setTemplateId(id)
  }

  const search = query.trim().toLocaleLowerCase()
  const rows = (templates ?? []).filter((entry) =>
    `${entry.name} ${entry.summary}`.toLocaleLowerCase().includes(search))
  const groups = (category === 'All' ? templateCategories : [category]).map((label) => ({
    label,
    templates: rows.filter((entry) => entry.categories.includes(label.toLowerCase())),
  })).filter((group) => group.templates.length)
  const choice = template && { kind: 'registry' as const, item: template }
  const selectedRelease = detail?.id === template?.id && detail?.version === templateVersion ? detail : undefined
  const nameKey = 'arc-forge:create-agent:name:' + (upload?.template.ref || templateId || 'default')
  function saveDraftName(value: string) {
    setName(value)
    try {
      if (value.trim()) sessionStorage.setItem(nameKey, value)
      else sessionStorage.removeItem(nameKey)
      setNameStatus(value.trim() ? 'Saved to draft' : 'Enter a name')
    } catch { setNameStatus('Kept on this page only') }
  }
  function reviewWithName(initial: string) {
    setNameEdited(false)
    let value = initial
    try { value = sessionStorage.getItem(nameKey) || initial } catch { /* Storage can be unavailable. */ }
    saveDraftName(value)
    setReviewing(true)
  }
  const templateTools = upload ? [
    ...upload.review.plugins.map(p => ({ kind: 'plugin' as const, ref: p.ref || p.pluginId, label: p.pluginId, version: p.version })),
    ...(upload.review.actions ?? []).filter(action => /skill/i.test(action.kind)).map(action => ({
      kind: 'skill' as const, ref: action.id, label: action.id, version: undefined,
    })),
  ] : selectedRelease?.dependencies ?? []
  const requiredRefs = new Set(templateTools.map(tool => tool.ref))
  const baseRefs = new Set(plannedBoxPlugins.flatMap(p => [p.id, p.ref]))
  type PlannedRow = { key: string; label: string; source: string; description?: string; kind: ProfileDependency['kind']; icon?: string; required?: boolean; removed?: boolean; toggle?: () => void }
  const plannedRows: PlannedRow[] = [
    ...plannedBoxPlugins.map(p => {
      const required = p.required || requiredRefs.has(p.id) || requiredRefs.has(p.ref)
      const removed = !required && deny.includes(p.id)
      return { key: p.id, label: p.label, source: p.source, description: p.description, kind: 'plugin' as const, icon: p.icon,
        required, removed, toggle: required ? undefined : () => setDeny(previous => previous.includes(p.id) ? previous.filter(id => id !== p.id) : [...previous, p.id]) }
    }),
    ...templateTools.filter(tool => !baseRefs.has(tool.ref)).map(tool => ({
      key: tool.kind + tool.ref, label: tool.label, source: 'From the template', description: [tool.ref, tool.version].filter(Boolean).join(' · '), kind: tool.kind, required: true,
    })),
    ...customize.tools.filter(tool => !requiredRefs.has(tool.ref) && !baseRefs.has(tool.ref)).map(tool => ({
      key: tool.ref, label: tool.label, source: tool.ref + ' · ' + tool.version, description: tool.summary, kind: tool.kind, icon: tool.icon,
      toggle: () => setCustomize(current => ({ ...current, tools: current.tools.filter(t => t.ref !== tool.ref) })),
    })),
  ].sort((a, b) => a.label.localeCompare(b.label))
  const visibleRows = plannedRows.filter(row => [row.label, row.source, row.key, row.description].join(' ').toLowerCase().includes(pluginSearch.trim().toLowerCase()))
  async function inspect(file?: File) {
    if (!file) return
    setMessage('')
    if (!/\.tgz$/i.test(file.name) || !file.size || file.size > 1048576) {
      setMessage('Choose an OpenClaw .tgz archive up to 1 MiB.')
      return
    }
    setBusy(true)
    try {
      const response = await fetch('/api/preview/template-upload', { method: 'POST', body: file })
      const data = await response.json()
      if (!response.ok) throw Error(data.error)
      setUpload(data)
      setApproved(false)
      setName(data.template.name)
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Could not review this archive.') }
    finally { setBusy(false) }
  }

  const content = <>
    {accountPicker}
    {message && <p role='alert' className='template-catalog-message'>{message}</p>}
    {step === 'catalog' && <>
      <div className='template-setup-catalog-header'>
        <h2 tabIndex={-1} ref={heading} className='template-setup-heading'>Templates</h2>
        <div className='flex flex-wrap gap-2'><input hidden ref={fileInput} type='file' accept='.tgz' aria-label='Template archive'
          onChange={event => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; void inspect(file) }} />
        <Button type='button' variant='outline' disabled={busy} onClick={() => fileInput.current?.click()}>
          <Upload aria-hidden />{busy ? 'Reviewing archive…' : 'Import'}
        </Button>
        <Button type='button' variant='outline' disabled={busy} onClick={() => {
          openTemplate('')
          reviewWithName('My agent')
        }}><Plus aria-hidden /> Default agent</Button></div>
      </div>
      <label className='template-browser-search profile-catalog-search'>
        <Search aria-hidden />
        <input type='search' aria-label='Search templates' placeholder='Search templates' value={query}
          onChange={(event) => setQuery(event.currentTarget.value)} />
      </label>
      <nav className='profile-catalog-chips' aria-label='Template categories'>
        {['All', ...templateCategories].map((label) => <button key={label} type='button'
          aria-pressed={category === label} onClick={() => setCategory(label)}>{label}</button>)}
      </nav>
      {catalogError ? <p role='alert' className='template-catalog-message'>
        Could not load templates. <Button type='button' variant='ghost' size='sm'
          onClick={() => setCatalogAttempt((attempt) => attempt + 1)}>Try again</Button>
      </p> : !templates ? <p role='status' className='template-catalog-message'>Loading OpenClaw templates…</p> :
        groups.length ? <div className='template-setup-catalog'>
          {groups.map((group) => <section className='template-category' key={group.label}>
            <h3>{group.label}</h3>
            <ul className='template-catalog-list'>{group.templates.map((entry) =>
              <TemplateCatalogRow key={entry.id} choice={{ kind: 'registry', item: entry }}
                onOpen={() => { if (!busy) openTemplate(entry.id) }} />)}</ul>
          </section>)}
        </div> : <p role='status' className='template-catalog-message'>No matching templates.</p>}
    </>}

    {step === 'details' && choice && <section className='template-details'>
      <Button type='button' variant='ghost' size='sm' onClick={() => openTemplate('')}>
        <ArrowLeft aria-hidden /> Templates
      </Button>
      <div className='template-details-heading'>
        <div className='template-icon'><TemplateIcon key={choice.item.id} choice={choice} detail={selectedRelease} /></div>
        <div>
          <h2 tabIndex={-1} ref={heading} className='template-setup-heading'>{choice.item.name}</h2>
          <div className='template-byline'><TemplatePublisher choice={choice} detail={selectedRelease} /></div>
        </div>
        <Button type='button' className='template-setup-select' disabled={!selectedRelease?.usable} onClick={() => {
          reviewWithName(name || choice.item.name)
        }}>Use template <ArrowRight aria-hidden /></Button>
      </div>
      <div className='template-details-body'>
        <div>
          <p>{choice.item.summary}</p>
          {selectedRelease?.soul && <details className='template-personality'>
            <summary>Personality <span>SOUL.md</span></summary>
            <pre>{selectedRelease.soul}</pre>
          </details>}
          {detailError ? <p role='alert' className='template-catalog-message'>
            Could not load this release. <Button type='button' variant='ghost' size='sm'
              onClick={() => setDetailAttempt((attempt) => attempt + 1)}>Try again</Button>
          </p> : !selectedRelease ? <p role='status' className='template-catalog-message'>Loading release details…</p> :
            !selectedRelease.usable && <p role='status' className='template-catalog-message'>This release is unavailable for setup.</p>}
        </div>
        <dl className='template-details-facts'>
          <div><dt>Version</dt><dd>{choice.item.version}</dd></div>
          {selectedRelease?.files !== undefined && <div><dt>Workspace files</dt><dd>{selectedRelease.files}</dd></div>}
          {selectedRelease?.includes?.length ? <div><dt>Included</dt><dd>{selectedRelease.includes.join(' · ')}</dd></div> : null}
        </dl>
      </div>
    </section>}

    {step === 'import' && upload && <section className='template-setup-review'>
      <h2 ref={heading} tabIndex={-1} className='template-setup-heading'>Review import</h2>
      <h3>{upload.template.name}</h3>
      <NativeReviewContents review={upload.review} />
      {upload.review.needsConsent && <label><input type='checkbox' checked={approved}
        onChange={e => setApproved(e.currentTarget.checked)} /> I approve the access shown in this review.</label>}
      <div className='template-setup-footer'><Button variant='outline' onClick={() => openTemplate('')}>Cancel</Button>
        <Button disabled={!!upload.review.blockers.length || (upload.review.needsConsent && !approved)} onClick={() => reviewWithName(name || upload.template.name)}>Import</Button></div>
    </section>}
    {step === 'review' && <section className='template-setup-review agent-review'>
      <header className='agent-review-heading'>
      <Button type='button' variant='ghost' size='sm' className='template-setup-back' onClick={() => setReviewing(false)}>
        <ArrowLeft aria-hidden /> {upload ? 'Import review' : choice ? 'Template details' : 'Templates'}
      </Button>
      <h2 className='template-setup-heading' tabIndex={-1} ref={heading}>Review agent</h2>
      </header>
      <form className='template-setup-review-form' onSubmit={async (event) => {
        event.preventDefault()
        const trimmed = name.trim()
        if (!trimmed || (templateId && !selectedRelease?.usable)) return
        if (busy || (reuse && (!sharedHost || checkConnection()!=='online'))) return
        setBusy(true)
        setMessage('')
        try {
          const response = await fetch('/api/preview/template-orders', { method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ name: trimmed, gatewayId:sharedHost?.gatewayId ?? null, consent: approved, plugins: customize.tools,
              pluginPolicy: { enabled: pluginsEnabled, allow, deny, ...(memorySlot.trim() && { slots: { memory: memorySlot.trim() } }) },
              template: upload ? { kind: 'upload', reviewId: upload.review.reviewId } : selectedRelease && {
                kind: 'registry', ref: selectedRelease.id, name: selectedRelease.name, version: selectedRelease.version, includes: selectedRelease.includes,
              } }) })
          const data = await response.json()
          if (!response.ok) throw Error(data.error)
          setOrder(data.order)
          try { sessionStorage.removeItem(nameKey) } catch { /* The order has already been saved. */ }
        } catch (error) { setMessage(error instanceof Error ? error.message : 'Could not save order.') }
        finally { setBusy(false) }
      }}>
        <div className='agent-review-card'>
          <section className='template-setup-agent' aria-label='Agent setup and name'>
            <div className='template-setup-agent-header'>
              <div className='template-icon'>{choice
                ? <TemplateIcon choice={choice} detail={selectedRelease} /> : upload ? <OpenClawMark outline /> : <img src='/openclaw-lobster.svg' alt='OpenClaw lobster' width={44} height={44} />}</div>
              <div className='review-identity'>
                <label className='review-name-line'>
                  <input aria-label='Agent name' placeholder='Agent name' required maxLength={64} value={name}
                    onChange={event => { setNameEdited(true); saveDraftName(event.currentTarget.value) }}
                    onKeyDown={event => { if (event.key === 'Enter' && !event.nativeEvent.isComposing) { event.preventDefault(); event.currentTarget.blur() } }} />
                  <Pencil aria-hidden />
                </label>
                <div className='review-name-meta'>
                  {choice ? <TemplatePublisher choice={choice} detail={selectedRelease} /> : <span>{upload ? 'Imported template' : 'Default agent'}</span>}
                  <span role='status' className='draft-name-status' data-saved={nameStatus === 'Saved to draft'}>
                    {(nameEdited || nameStatus !== 'Saved to draft') && <>{nameStatus === 'Saved to draft' && <Check aria-hidden />}{nameStatus}</>}
                  </span>
                </div>
              </div>
            </div>
          </section>
          <fieldset className="gateway-choice" disabled={busy}>
            <legend className="sr-only">Gateway</legend>
            <div className="gateway-options">
              {[false,true].map(shared=><label key={String(shared)} data-active={reuse===shared}>
                <input type="radio" name="hosting" checked={reuse===shared} onChange={()=>setReuse(shared)}/>
                {shared?<SharedGateway/>:<Server/>}
                <strong>{shared?'Existing gateway':'New gateway'}</strong>
                {!shared&&<small>Recommended</small>}
                <span>{shared?'Share an existing computer':'Dedicated computer · 2 vCPU · 8 GB'}</span>
                <span><b className="font-number">{shared?'A$0.00':'A$10.91'}</b> / day</span>
              </label>)}
            </div>
            {reuse&&<HostSelect value={gateway} onValueChange={setGateway} disabled={busy}>
              <HostTrigger aria-label="Existing gateway" className="w-full"><HostValue placeholder="Select a gateway"/></HostTrigger>
              <HostContent position="popper">{previewHosts.map(h=><ExistingGatewayOption key={h.gatewayId} host={h} choices={choices}/>)}</HostContent>
            </HostSelect>}
            {sharedHost && health!=='online' && <p role="status">{connectionLabel}</p>}
            <p aria-live="polite">{reuse?'Shares resources, access, plugins and backups. No extra hosting charge.':'Vultr · Sydney · A$9.50 compute + A$1.41 backups per day.'} Token usage is billed separately.</p>
          </fieldset>
          <button type='button' className='agent-review-row agent-review-tools' onClick={() => setPluginTab('installed')}>
            <Plug aria-hidden /><span>Included tools</span><small>Manage</small><ChevronRight aria-hidden />
          </button>
        </div>
        <footer className='template-setup-footer'>
          <p>Preview only · No charge</p>
          <Button type='submit' disabled={busy || !name.trim() || (reuse && (!sharedHost || health!=='online'))}>Create agent <ArrowRight aria-hidden /></Button>
        </footer>
      </form>
    </section>}

    <Dialog open={!!pluginTab} onOpenChange={open => { if (!open) setPluginTab(undefined) }}>
      <DialogContent className='plan-profile-dialog profile-catalog-dialog'>
        <nav className='profile-catalog-sidebar' aria-label='Plugin settings'>
          <strong>Plugins</strong>
          <Button type='button' variant={pluginTab === 'catalog' ? 'secondary' : 'ghost'} onClick={() => setPluginTab('catalog')}><Plug /> Browse plugins</Button>
          <Button type='button' variant={pluginTab !== 'catalog' ? 'secondary' : 'ghost'} onClick={() => setPluginTab('installed')}><Settings /> Settings</Button>
        </nav>
        {pluginTab === 'catalog' ? <ProfileToolBrowser creator={{ values: { customize }, customize: setCustomize }} view='plugin' /> :
          <div className='profile-catalog-main draft-plugin-settings'><DialogHeader><DialogTitle>Plugin settings</DialogTitle><DialogDescription>Manage the tools and plugin access planned for this agent.</DialogDescription></DialogHeader>
          <div role='group' aria-label='Settings view' className='draft-settings-switch'>{(['installed','advanced'] as const).map(tab =>
            <button type='button' key={tab} aria-pressed={pluginTab === tab} onClick={() => setPluginTab(tab)}>{tab === 'installed' ? 'Planned' : 'Advanced'}</button>)}</div>
          {pluginTab === 'installed' ? <><label className='template-browser-search'><Search aria-hidden /><input aria-label='Search planned tools' placeholder='Search planned tools' value={pluginSearch} onChange={e => setPluginSearch(e.currentTarget.value)} /></label>
            <ul className='draft-settings-list draft-plugin-inventory' aria-label='Planned tools'>{visibleRows.map(row =>
              <li key={row.key}><details><summary>
                {row.icon?.startsWith('/api/') ? <ProfileToolIcon kind={row.kind} icon={row.icon} /> :
                  <img className='draft-inventory-icon' alt='' src={row.icon || '/openclaw-lobster.svg'} />}
                <span className='draft-inventory-copy'><strong>{row.label}</strong><small>{row.description || row.source}</small></span>
                <span className='draft-inventory-state' data-removed={row.removed}>{row.required ? 'Required' : row.removed ? 'Removed' : 'Planned'}</span>
                <ChevronRight aria-hidden /></summary>
                <div className='draft-inventory-detail'><small>{row.source}</small>
                  {row.toggle && <Button type='button' variant='outline' size='sm' onClick={row.toggle}
                    aria-label={(row.removed ? 'Restore ' : 'Remove ') + row.label}>{row.removed ? 'Restore to plan' : 'Remove from plan'}</Button>}</div>
              </details></li>)}</ul>
            {!visibleRows.length && <p role='status'>No matching tools.</p>}</> :
            <><label className='profile-sandbox-option'><strong>Enable plugins</strong><input type='checkbox' checked={pluginsEnabled} onChange={e => setPluginsEnabled(e.currentTarget.checked)} /></label>
            <label className='template-setup-name'>Allowed plugin IDs<input defaultValue={allow.join(', ')} placeholder='Use gateway defaults'
              onChange={e => setAllow([...new Set(e.currentTarget.value.split(',').map(s => s.trim()).filter(Boolean))])} /></label>
            <label className='template-setup-name'>Blocked plugin IDs<input defaultValue={deny.join(', ')} placeholder='Comma-separated plugin IDs'
              onChange={e => setDeny([...new Set(e.currentTarget.value.split(',').map(s => s.trim()).filter(Boolean))])} /></label>
            <label className='template-setup-name'>Memory plugin<input value={memorySlot} placeholder='Use gateway default' onChange={e => setMemorySlot(e.currentTarget.value)} /></label></>}
          <DialogFooter><DialogClose asChild><Button>Done</Button></DialogClose></DialogFooter></div>}
      </DialogContent>
    </Dialog>
    {step === 'complete' && order && <section className='agent-creation-status'>
      <p className='creation-preview'>Order preview</p>
      <h2 tabIndex={-1} ref={heading}>Creating your agent</h2>
      <p className="text-sm text-muted-foreground">{order.build.hosting}</p>
      <AgentBuildCard build={order.build} />
      <Button asChild><a href='/agents'>My Agents <ArrowRight aria-hidden /></a></Button>
    </section>}
  </>
  return embedded ? <div className='template-setup-page'>{content}</div> : <Page title='Create an agent' contentClassName='template-setup-page'>{content}</Page>
}
