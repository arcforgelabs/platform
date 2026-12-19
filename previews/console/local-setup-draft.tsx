export function localSetupLayout() {
  const layout = new URLSearchParams(window.location.search).get('local')
  if (layout === 'guided' || layout === 'stations' || layout === 'gateways') return layout
}

function LocalSetupAction({ label, icon, onClick, disabled, primary, href }: {
  label: string
  icon: React.ReactNode
  onClick?: () => void
  disabled?: boolean
  primary?: boolean
  href?: string
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        {href ? (
          <Button asChild type='button' size='icon' variant='outline'>
            <a href={href} aria-label={label} download>{icon}</a>
          </Button>
        ) : (
          <Button type='button' size='icon' variant={primary ? 'default' : 'outline'}
            aria-label={label} disabled={disabled} onClick={onClick}>{icon}</Button>
        )}
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

const examplePairingCommand = 'node arcforge-local-pair.mjs ACCOUNT PAIRING_CODE "Gateway name"'
const examplePairingResponse = '{ "version": 1, "name": "Studio gateway", "key": "preview", "signature": "preview" }'
const pairingStages = [
  { label: 'Code', icon: KeyRound },
  { label: 'Run', icon: Terminal },
  { label: 'Pair', icon: Link2 },
]

export function LocalSetupDraft({ account, accountPicker, canPair, embedded, animateArt = true, onBack, onPaired }: {
  account?: string
  accountPicker?: React.ReactNode
  canPair: boolean
  embedded?: boolean
  animateArt?: boolean
  onBack: () => void
  onPaired?: React.ReactNode
}) {
  const layout = localSetupLayout() ?? 'guided'
  const [stage, setStage] = useState(0)
  const [furthestStage, setFurthestStage] = useState(0)
  const [reply, setReply] = useState('')
  const [gateway, setGateway] = useState('')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [connectOpen, setConnectOpen] = useState(false)
  const [pairing, setPairing] = useState(layout !== 'gateways')
  const heading = useRef<HTMLHeadingElement>(null)
  const journey = useRef<HTMLElement>(null)
  const previousStage = useRef(stage)
  useEffect(() => {
    if (previousStage.current !== stage) (embedded ? journey.current : heading.current)?.focus({ preventScroll: true })
    previousStage.current = stage
  }, [embedded, stage])

  function enterStage(next: number) {
    setStage(next)
    setFurthestStage((furthest) => Math.max(furthest, next))
    setNotice('')
    setError('')
  }

  function newCode() {
    setReply('')
    enterStage(1)
  }

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(examplePairingCommand)
      setNotice('Example command copied.')
    } catch {
      setNotice('You can select and copy the command.')
    }
  }

  function confirmPairing() {
    try {
      const response = JSON.parse(reply)
      if (response?.version !== 1 || typeof response.name !== 'string' || !response.name.trim() ||
        typeof response.key !== 'string' || typeof response.signature !== 'string') {
        throw new Error('Invalid response')
      }
      setGateway(response.name.trim())
      enterStage(3)
    } catch {
      setError('Paste the JSON response from the helper.')
    }
  }

  const code = (
    <div className='local-draft-controls'>
      <LocalSetupAction label={stage ? 'Generate a new pairing code' : 'Get a pairing code'}
        icon={layout === 'guided' ? <ArrowRight aria-hidden /> : stage ? <RefreshCw aria-hidden /> : <KeyRound aria-hidden />} primary={!stage} disabled={!canPair}
        onClick={layout === 'guided' && furthestStage >= 1 ? () => enterStage(1) : newCode} />
    </div>
  )
  const terminal = (
    <>
      {stage >= 1 && <pre className='local-draft-command'>{examplePairingCommand}</pre>}
      <div className='local-draft-controls'>
        {stage >= 1 && <LocalSetupAction label='Download pairing helper' icon={<Download aria-hidden />} href='/arcforge-local-pair.mjs' />}
        <LocalSetupAction label='Copy example command' icon={<Copy aria-hidden />} disabled={stage < 1}
          onClick={() => void copyCommand()} />
        {layout !== 'stations' && <LocalSetupAction label='Go to pairing response' icon={<ArrowRight aria-hidden />}
          primary disabled={stage < 1} onClick={() => enterStage(2)} />}
      </div>
    </>
  )
  const response = (
    <>
      <textarea aria-label='Pairing response' placeholder='Pairing response' rows={3}
        value={reply} disabled={stage < 1} onChange={(event) => { setReply(event.target.value); setError('') }} />
      <div className='local-draft-controls'>
        <LocalSetupAction label='Use a sample response' icon={<ClipboardPaste aria-hidden />} disabled={stage < 1}
          onClick={() => { setReply(examplePairingResponse); setError('') }} />
        <LocalSetupAction label='Confirm pairing' icon={layout === 'guided' ? <ArrowRight aria-hidden /> : <Check aria-hidden />} primary disabled={!reply.trim()}
          onClick={confirmPairing} />
      </div>
      {error && <p className='local-draft-error' role='alert'>{error}</p>}
    </>
  )
  const stepContent = [code, terminal, response]
  const paired = gateway && (
    <section className='local-draft-linked' aria-label='Paired gateway'>
      <Server aria-hidden />
      <div><strong>{gateway}</strong><span>Paired</span></div>
      <Tooltip>
        <TooltipTrigger asChild><button type='button' className='local-draft-status' aria-label='Browser access is off'><GlobeLock aria-hidden /></button></TooltipTrigger>
        <TooltipContent>Browser access is off</TooltipContent>
      </Tooltip>
    </section>
  )

  if (layout === 'guided') {
    const progress = (
      <SetupProgress steps={pairingStages.map(({ label }) => label)} current={stage} label='Pairing progress'
        furthest={furthestStage} onStep={(next) => { if (next <= furthestStage) enterStage(next) }}
        onBack={embedded ? undefined : () => {
          if (!stage) { onBack(); return }
          enterStage(stage - 1)
        }} />
    )
    const card = (
      <section ref={journey} tabIndex={embedded ? -1 : undefined}
        className='local-draft-journey local-draft-guided' data-step={stage} aria-label='Pair a gateway'>
        <div className='local-draft-van'><LocalPlanArt motion={animateArt} /></div>
        {embedded && <div className='local-draft-pairing-nav'>{progress}</div>}
        <div className='local-draft-step'>
          {stage === 0 ? <><span className='local-draft-sample'>Sample pairing code</span>{code}</> :
            stage < 3 ? stepContent[stage] : <div className='local-draft-guided-done' role='status'>
              <Check aria-hidden /><strong>{gateway}</strong><span>Pairing preview complete</span>
            </div>}
          {stage === 3 && onPaired}
          {notice && <p role='status' className='local-draft-notice'>{notice}</p>}
        </div>
      </section>
    )
    const connectComputer = account && <div className='mt-4 flex justify-center'>
      <Button type='button' variant='outline' size='sm' onClick={() => setConnectOpen(true)}>Connect a computer</Button>
      <ConnectComputerDialog accounts={[{ id: account, name: 'Preview team', role: 'owner' }]}
        open={connectOpen} onOpenChange={setConnectOpen}
        preview={{ box: 'studio-preview', url: 'https://studio-gateway.example.test', can_approve: false,
          checked_at: null, requests: [], devices: [], job: null, last: null }} />
    </div>
    if (embedded) return <>{accountPicker}{card}{connectComputer}</>
    return (
      <Page title={setupTitle} titleRef={heading} inlineTitle contentClassName='local-draft-page md:pt-4'>
        {progress}
        {accountPicker}
        {card}
        {connectComputer}
      </Page>
    )
  }

  return (
    <Page title={setupTitle} inlineTitle contentClassName='local-draft-page'>
      <div className='local-draft-top'>
        <LocalSetupAction label='Back to Cloud setup' icon={<ArrowLeft aria-hidden />} onClick={onBack} />
        <span>Preview</span>
      </div>
      {accountPicker}
      {layout === 'gateways' && (
        <div className='local-draft-gateways'>
          {paired || <div className='local-draft-empty'><Server aria-hidden /> No gateways paired</div>}
          <div className='local-draft-van local-draft-add'>
            <LocalPlanArt />
            <LocalSetupAction label='Pair a gateway' icon={<Plus aria-hidden />} primary disabled={!canPair}
              onClick={() => { setPairing(true); newCode() }} />
          </div>
        </div>
      )}
      {layout !== 'gateways' && stage >= 3 ? paired : pairing && (layout !== 'gateways' || stage !== 3) && (
        layout === 'stations' ? (
          <>
            <div className='local-draft-van'><LocalPlanArt /></div>
            <div className='local-draft-stations'>
              {pairingStages.map(({ label, icon: Icon }, index) => (
                <section key={label} className='local-draft-station'>
                  <h2><Icon aria-hidden />{label}</h2>
                  {stepContent[index]}
                </section>
              ))}
            </div>
          </>
        ) : (
          <section className='local-draft-journey' aria-label='Pair a gateway'>
            <ol className='local-draft-steps' aria-label='Pairing progress'>
              {pairingStages.map(({ label, icon: Icon }, index) => (
                <li key={label} aria-current={index === stage ? 'step' : undefined} data-complete={index < stage || undefined}>
                  <span><Icon aria-hidden /></span>{label}
                </li>
              ))}
            </ol>
            <div className='local-draft-step'>{stepContent[stage]}</div>
          </section>
        )
      )}
      {notice && <p role='status' className='local-draft-notice'>{notice}</p>}
    </Page>
  )
}
