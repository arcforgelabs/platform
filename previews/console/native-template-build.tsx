type NativeReviewFile = { path?: string; name?: string; content?: string; text?: string; size?: number; kind?: string }
type NativeReviewAction = { kind: string; id: string; action: string; reason?: string }
type NativeReviewPlugin = {
  pluginId: string
  ownerAction: string
  ref?: string
  path?: string
  version?: string
  declaredCapabilities?: unknown
  capabilityGrants?: unknown
  capabilityGrantsByPluginId?: unknown
  riskWarning?: string
}
type NativeTemplateReview = {
  reviewId: string
  files: NativeReviewFile[]
  plugins: NativeReviewPlugin[]
  skillWarnings: { ref?: string; path?: string; riskWarning: string }[]
  actions?: NativeReviewAction[]
  capabilities?: { kind: string; id: string; action: string; reason: string }[]
  configuredAccess?: unknown
  scheduledJobs?: unknown
  skills?: { name: string; ref?: string; version?: string; path?: string }[]
  integrations?: { name: string; kind: string; ref?: string; version?: string; path?: string }[]
  integrity?: string
  blockers: string[]
  needsConsent: boolean
  trustWarning?: string
}
type NativeTemplateResult = { id: string; status: 'complete' | 'partial'; warning?: string }
type NativeTemplateResponse = { review?: NativeTemplateReview; result?: NativeTemplateResult; error?: string; agentId?: string }

export async function saveTemplateSetup(account: string, draft: string, profile: ProfileValues) {
  const response = await fetch(`/api/accounts/${account}/agent-setup/${draft}`, {
    method: 'PUT', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ template: profile.source, fields: {
      'agent.name': profile.name.trim(), 'agent.voice': spokenVoice(profile.voice).speakerVoice,
    } }),
  })
  if (!response.ok) throw Error('Could not save the setup choices.')
  const data = await response.json() as { setup: { wanted: { version: number } } }
  return data.setup.wanted.version
}

function NativeTemplateBuild({ account, draft, profile }: { account: string; draft: string; profile: ProfileValues }) {
  const [open, setOpen] = useState(false)
  const [pending, setPending] = useState<'review' | 'add'>()
  const [review, setReview] = useState<NativeTemplateReview>()
  const [revision, setRevision] = useState<number>()
  const [approved, setApproved] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<NativeTemplateResult>()
  const source = profile.source

  async function request(action: 'review' | 'add') {
    if (pending || !source) return
    setPending(action)
    setError('')
    if (action === 'review') {
      setReview(undefined)
      setApproved(false)
    }
    try {
      let savedRevision = revision
      if (action === 'review') {
        const response = await fetch(`/api/accounts/${account}/agent-setup/${draft}`)
        const { setup } = await response.json() as { setup?: { template: NonNullable<ProfileValues['source']>; wanted: { version: number } } }
        if (!response.ok || !setup || setup.template.ref !== source.ref || setup.template.version !== source.version) {
          setError('Return to Profile and continue to save this template choice.')
          return
        }
        savedRevision = setup.wanted.version
      }
      setRevision(savedRevision)
      const response = await fetch(`/api/preview/clawhub-template-${action}`, {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ draft, revision: savedRevision, ...(action === 'add' && { reviewId: review?.reviewId, consent: approved }) }),
      })
      const data = await response.json() as NativeTemplateResponse
      if (!response.ok) {
        setError(data.error || 'OpenClaw could not complete this request.')
        if (action === 'add') setReview(undefined)
      } else if (data.result) {
        setResult(data.result)
        setOpen(false)
      } else if (data.review) setReview(data.review)
    } catch {
      setError('Could not reach the local OpenClaw gateway.')
      if (action === 'add') setReview(undefined)
    } finally { setPending(undefined) }
  }

  function changeOpen(next: boolean) {
    if (pending) return
    setOpen(next)
    if (next) void request('review')
    else if (review) void fetch('/api/preview/clawhub-template-review', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ draft, reviewId: review.reviewId, cancel: true }),
    }).catch(() => {})
  }

  return <div className='mt-4 grid justify-items-center gap-2'>
    {result ? <div role='status' className='text-sm text-muted-foreground'>
      <p>{result.status === 'complete' ? 'Template added to the local preview.' : 'OpenClaw kept the agent and needs more setup.'}</p>
      {result.warning && <p>{result.warning}</p>}
    </div> :
      <Dialog open={open} onOpenChange={changeOpen}>
        <DialogTrigger asChild><Button type='button' variant='outline' disabled={Boolean(pending)}>Review template</Button></DialogTrigger>
        <DialogContent className='native-template-review' showCloseButton={!pending}>
          <DialogHeader>
            <DialogTitle>Review before adding</DialogTitle>
            <DialogDescription>{source?.ref} · {source?.version}</DialogDescription>
          </DialogHeader>
          <div className='native-template-review-body'>
            {pending === 'review' && <p role='status'>OpenClaw is reviewing this release…</p>}
            {error && <p role='alert' className='text-destructive'>{error}</p>}
            {review && <NativeReviewContents review={review} />}
          </div>
          {review?.needsConsent && !review.blockers.length && <label className='native-template-consent'>
            <input type='checkbox' checked={approved} disabled={pending === 'add'} onChange={(event) => setApproved(event.target.checked)} />
            <span>I approve the changes, access, and warnings in this review.</span>
          </label>}
          <DialogFooter>
            <DialogClose asChild><Button type='button' variant='outline' disabled={Boolean(pending)}>Cancel</Button></DialogClose>
            {review ? <Button type='button' disabled={Boolean(pending) || Boolean(review.blockers.length) || (review.needsConsent && !approved)}
              onClick={() => void request('add')}>{pending === 'add' ? 'Adding…' : 'Add agent'}</Button> :
              error && <Button type='button' disabled={Boolean(pending)} onClick={() => void request('review')}>Review again</Button>}
          </DialogFooter>
        </DialogContent>
      </Dialog>}
  </div>
}

function NativeReviewContents({ review }: { review: NativeTemplateReview }) {
  return <>
    {(review.blockers.length > 0 || review.trustWarning) && <section className='native-template-review-section' aria-label='Warnings'>
      <h3>Warnings</h3>
      {review.trustWarning && <p>{review.trustWarning}</p>}
      {review.blockers.map((blocker, index) => <p className='text-destructive' key={index}>{blocker}</p>)}
    </section>}
    <section className='native-template-review-section' aria-label='Workspace files'>
      <h3>Workspace files</h3>
      {review.files.length ? <ul>{review.files.map((file, index) => {
        const path = file.path || file.name || `File ${index + 1}`
        const text = file.content ?? file.text
        return <li key={index}>{typeof text === 'string' && text ? <details>
          <summary>{path}</summary><pre>{text}</pre>
        </details> : <span>{path}</span>}</li>
      })}</ul> : <p className='text-muted-foreground'>None included</p>}
    </section>
    {review.skills?.length ? <section className='native-template-review-section' aria-label='Skills'>
      <h3>Skills</h3>
      <ul>{review.skills.map((skill, index) => <li key={index}>
        <strong>{skill.name}</strong>{(skill.ref || skill.path) && ` · ${skill.ref ?? skill.path}`}{skill.version && ` · ${skill.version}`}
      </li>)}</ul>
    </section> : null}
    {review.integrations?.length ? <section className='native-template-review-section' aria-label='Integrations'>
      <h3>Integrations</h3>
      <ul>{review.integrations.map((item, index) => <li key={index}>
        <strong>{item.name}</strong>{(item.ref || item.path) && ` · ${item.ref ?? item.path}`}{item.version && ` · ${item.version}`}
      </li>)}</ul>
    </section> : null}
    {review.actions?.length ? <section className='native-template-review-section' aria-label='Setup changes'>
      <h3>Setup changes</h3>
      <ul>{review.actions.map((action, index) => <li key={index}>
        <strong>{action.id}</strong> <span className='text-muted-foreground'>{action.action} · {action.kind}</span>
        {action.reason && <p>{action.reason}</p>}
      </li>)}</ul>
    </section> : null}
    {review.plugins.length > 0 && <section className='native-template-review-section' aria-label='Plugins and permissions'>
      <h3>Plugins and permissions</h3>
      <ul>{review.plugins.map((plugin, index) => <li key={index}><details open>
        <summary>{plugin.pluginId}{plugin.version && ` · ${plugin.version}`}</summary>
        <p>{plugin.ownerAction === 'install' ? 'Install' : 'Reuse installed plugin'}{(plugin.ref || plugin.path) && ` · ${plugin.ref ?? plugin.path}`}</p>
        {plugin.riskWarning && <p>{plugin.riskWarning}</p>}
        <pre>{JSON.stringify(plugin.capabilityGrantsByPluginId ?? plugin.capabilityGrants ?? plugin.declaredCapabilities, null, 2)}</pre>
      </details></li>)}</ul>
    </section>}
    {review.skillWarnings.length > 0 && <section className='native-template-review-section' aria-label='Skill warnings'>
      <h3>Skill warnings</h3>
      <ul>{review.skillWarnings.map((skill, index) => <li key={index}><strong>{skill.ref ?? skill.path}</strong><p>{skill.riskWarning}</p></li>)}</ul>
    </section>}
    {review.capabilities?.length ? <section className='native-template-review-section' aria-label='Requested access'>
      <h3>Requested access</h3>
      <ul>{review.capabilities.map((item, index) => <li key={index}><strong>{item.id}</strong><p>{item.action} · {item.reason}</p></li>)}</ul>
    </section> : null}
    {review.configuredAccess != null && <details className='native-template-review-section'>
      <summary>Configured access</summary><pre>{JSON.stringify(review.configuredAccess, null, 2)}</pre>
    </details>}
    {review.scheduledJobs != null && <details className='native-template-review-section'>
      <summary>Scheduled jobs</summary><pre>{JSON.stringify(review.scheduledJobs, null, 2)}</pre>
    </details>}
    {review.integrity && <details className='native-template-review-section'>
      <summary>Release fingerprint</summary><pre>{review.integrity}</pre>
    </details>}
  </>
}
