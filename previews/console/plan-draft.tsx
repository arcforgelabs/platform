type BasePlanTheme = 'houses' | 'shells' | 'workshop'
type PlanTheme = BasePlanTheme | HouseSet
type PlanArt = 'small' | 'large' | 'cluster' | 'local'

const labArtNames: Record<BasePlanTheme, Record<PlanArt, string>> = {
  houses: { small: 'Bungalow', large: 'Shared villa with an open lounge and pool', cluster: 'Apartment building', local: 'Camper van' },
  shells: { small: 'Scallop shell', large: 'Conch shell', cluster: 'Shell bed', local: 'Hermit crab carrying its shell' },
  workshop: { small: 'Desktop computer', large: 'Server rack', cluster: 'Rack cluster', local: 'Laptop plugged into a workbench' },
}

const labPalettes: Record<BasePlanTheme, string[]> = {
  houses: ['#3b2623', '#8e392d', '#ed6744', '#ffae77', '#ffe0a1', '#275b70', '#50a1b1', '#a3e3d8'],
  shells: ['#301c2c', '#85354e', '#e66a75', '#ff9c9c', '#ffd2ad'],
  workshop: ['#253039', '#3b6473', '#70aeb7', '#bbe2d7', '#ffad66'],
}

function planTheme(): PlanTheme {
  const theme = new URLSearchParams(window.location.search).get('theme')
  return theme === 'houses' || theme === 'shells' || theme === 'workshop' || isHouseSet(theme) ? theme : 'coast'
}

function planLayout() {
  const layout = new URLSearchParams(window.location.search).get('layout')
  if (layout === 'rail' || layout === 'row' || layout === 'footer' || layout === 'hybrid' || layout === 'dock') return layout
  if (!window.location.search) return 'hybrid'
}

export function planBadgeStyle() {
  if (planLayout() !== 'hybrid') return
  const badge = new URLSearchParams(window.location.search).get('badge')
  if (badge === 'capsule' || badge === 'stack' || badge === 'segments' || badge === 'summary' || badge === 'character') return badge
  if (!window.location.search) return 'character'
}

function compactPlanAgent(layout: ReturnType<typeof planLayout>) {
  return layout === 'footer' || layout === 'hybrid' || layout === 'dock'
}

function useCharacterDock(enabled: boolean) {
  const main = useRef<HTMLElement>(null)
  const [canDock, setCanDock] = useState(() => window.innerWidth >= 960)
  useLayoutEffect(() => {
    if (!enabled || !main.current) return
    const panelWidth = 54 * Number.parseFloat(getComputedStyle(document.documentElement).fontSize)
    const observer = new ResizeObserver(([entry]) => setCanDock(entry.contentRect.width >= panelWidth))
    observer.observe(main.current)
    return () => observer.disconnect()
  }, [enabled])
  return { main, canDock }
}

export function movePlanPreview(change: () => void) {
  // The comparison embeds the live page. Replay opens the top-level page for the native transition.
  if (window.top !== window || window.matchMedia('(prefers-reduced-motion: reduce)').matches || !document.startViewTransition) {
    change()
    return
  }
  document.startViewTransition(() => flushSync(change))
}

function drawPlanArt(canvas: HTMLCanvasElement, theme: PlanTheme, art: PlanArt) {
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const colors = isHouseSet(theme) ? houseSetPalettes[theme] : labPalettes[theme]
  ctx.clearRect(0, 0, canvas.width, canvas.height)
  function box(x: number, y: number, w: number, h: number, ink: number) {
    ctx!.fillStyle = colors[ink]
    ctx!.fillRect(x, y, w, h)
  }
  if (isHouseSet(theme)) {
    paintHouseSet(theme, art, box)
    return
  }
  function house(x: number, y: number, w: number, h: number) {
    const roof = Math.floor(w / 2)
    box(x - 1, y + h, w + 2, 1, 0)
    box(x, y, w, h, 2)
    box(x + w - 3, y, 3, h, 1)
    for (let i = 0; i < roof; i++) box(x + i - 1, y - i, w + 2 - 2 * i, 1, i % 2 ? 2 : 3)
    box(x + w - 3, y - roof + 1, 2, roof - 2, 1)
    box(x + 2, y + 2, 3, 3, 4)
    box(x + 3, y + 2, 1, 3, 1)
    box(x + Math.floor(w / 2), y + h - 5, 3, 5, 0)
  }
  function shell(x: number, y: number, width: number, height: number, spiral: boolean) {
    const mid = x + Math.floor(width / 2)
    for (let row = 0; row < height; row++) {
      const inset = row < 2 ? 2 - row : Math.max(0, Math.floor((row - height / 2) * 1.1))
      box(x + inset, y + row, width - inset * 2, 1, row > height / 2 ? 2 : 3)
      for (let column = x + inset + 1; column < x + width - inset; column++) {
        if ((column - mid + Math.floor(row / 3) + 60) % 3 === 0) box(column, y + row, 1, 1, 1)
      }
    }
    box(mid - 2, y + height, 5, 2, 1)
    if (spiral) {
      box(x + 5, y - 3, width - 10, 4, 2)
      box(x + 8, y - 5, width - 16, 3, 3)
      box(mid - 4, y + 3, 8, 6, 1)
      box(mid - 3, y + 3, 5, 4, 3)
      box(mid - 2, y + 4, 3, 2, 1)
      box(mid - 1, y + 4, 1, 1, 4)
    }
  }
  function rack(x: number, y: number, w: number, units: number) {
    box(x + 1, y, w - 1, units * 4 + 1, 0)
    for (let i = 0; i < units; i++) {
      const top = y + 1 + i * 4
      box(x, top, w, 3, 2)
      box(x + 1, top + 1, w - 3, 1, 1)
      box(x + 2, top + 1, Math.min(4, w - 6), 1, 3)
      box(x + w - 3, top + 1, 1, 1, 4)
    }
    box(x + 1, y + units * 4 + 1, 2, 1, 1)
    box(x + w - 3, y + units * 4 + 1, 2, 1, 1)
  }

  box(4, 25, 32, 1, 0)
  if (theme === 'houses') {
    if (art === 'small') house(13, 14, 14, 10)
    if (art === 'large') {
      // Low roof, open lounge and a pool across the front terrace.
      box(4, 6, 26, 2, 3)
      box(24, 3, 10, 3, 2)
      box(26, 3, 5, 1, 3)
      box(3, 8, 34, 2, 2)
      box(5, 10, 30, 11, 1)
      box(6, 10, 7, 10, 2)
      box(8, 12, 3, 4, 4)
      box(14, 10, 16, 9, 0)
      box(15, 11, 14, 1, 3)
      box(17, 12, 2, 1, 4)
      box(25, 12, 2, 1, 4)
      box(15, 16, 6, 2, 2)
      box(15, 15, 2, 1, 3)
      box(24, 15, 4, 3, 3)
      box(21, 18, 5, 1, 4)
      box(31, 11, 2, 8, 3)
      box(4, 20, 33, 2, 3)
      box(3, 22, 34, 4, 1)
      box(7, 22, 4, 1, 4)
      box(6, 24, 5, 1, 3)
      box(14, 21, 20, 5, 5)
      box(15, 22, 18, 3, 6)
      box(17, 22, 6, 1, 7)
      box(24, 24, 6, 1, 7)
      box(31, 22, 2, 2, 7)
    }
    if (art === 'cluster') {
      box(7, 13, 9, 12, 1)
      box(8, 11, 8, 2, 3)
      box(14, 5, 20, 20, 2)
      box(31, 5, 4, 20, 1)
      box(13, 4, 23, 2, 3)
      box(20, 2, 8, 2, 1)
      for (const floor of [7, 11, 15, 19]) {
        for (const pane of [16, 21, 26]) box(pane, floor, 3, 2, 4)
        box(15, floor + 2, 15, 1, 1)
        box(32, floor, 2, 2, 0)
      }
      box(9, 16, 3, 2, 4)
      box(9, 20, 3, 2, 3)
      box(21, 22, 6, 3, 0)
      box(23, 22, 1, 2, 4)
      box(19, 25, 10, 1, 3)
    }
    if (art === 'local') {
      box(6, 9, 22, 13, 2)
      box(8, 8, 18, 2, 3)
      box(28, 13, 4, 9, 2)
      box(32, 16, 3, 6, 3)
      box(8, 11, 7, 5, 1)
      box(29, 14, 3, 3, 4)
      box(19, 12, 5, 10, 1)
      box(20, 13, 3, 4, 4)
      box(7, 20, 28, 2, 1)
      box(10, 21, 5, 4, 0)
      box(27, 21, 5, 4, 0)
      box(11, 22, 3, 2, 4)
      box(28, 22, 3, 2, 4)
    }
  } else if (theme === 'shells') {
    if (art === 'small') shell(11, 10, 18, 12, false)
    if (art === 'large') shell(7, 9, 26, 15, true)
    if (art === 'cluster') {
      shell(13, 8, 14, 10, false)
      shell(4, 14, 14, 10, false)
      shell(22, 14, 14, 10, false)
    }
    if (art === 'local') {
      shell(15, 9, 20, 12, true)
      box(10, 17, 21, 5, 2)
      box(9, 15, 5, 4, 3)
      box(11, 12, 1, 3, 3)
      box(11, 12, 2, 1, 4)
      box(5, 16, 5, 3, 3)
      box(5, 14, 2, 2, 4)
      box(6, 19, 6, 2, 2)
      for (const leg of [12, 19, 26]) {
        box(leg, 21, 3, 3, 1)
        box(leg - 2, 24, 4, 1, 2)
      }
    }
  } else {
    if (art === 'small') {
      box(10, 9, 20, 12, 2)
      box(12, 11, 16, 8, 0)
      box(14, 13, 5, 1, 3)
      box(14, 15, 8, 1, 2)
      box(19, 21, 2, 3, 1)
      box(16, 24, 8, 1, 2)
    }
    if (art === 'large') rack(10, 4, 20, 5)
    if (art === 'cluster') {
      rack(4, 8, 10, 4)
      rack(15, 4, 10, 5)
      rack(26, 8, 10, 4)
    }
    if (art === 'local') {
      box(6, 8, 21, 12, 2)
      box(8, 10, 17, 8, 0)
      box(10, 12, 5, 1, 3)
      box(10, 14, 7, 1, 2)
      box(4, 20, 25, 3, 3)
      box(5, 22, 23, 1, 1)
      box(29, 21, 5, 1, 4)
      box(33, 17, 1, 5, 4)
      box(32, 15, 3, 2, 4)
      box(5, 24, 30, 1, 1)
    }
  }
}

function usesFixedPlanSprites() {
  return new URLSearchParams(window.location.search).get('art') === 'pixel'
}

export function CoastMotionControl({ paused, onToggle }: { paused: boolean; onToggle: () => void }) {
  if (planTheme() !== 'coast' || usesFixedPlanSprites()) return null
  const label = paused ? 'Play illustrations' : 'Pause illustrations'
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button type='button' variant='ghost' size='icon' className='plan-coast-motion-toggle size-8'
          aria-label={label} onClick={onToggle}>
          {paused ? <Play aria-hidden /> : <Pause aria-hidden />}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

function PlanPixelArt({ art, className, motion }: { art: PlanArt; className?: string; motion?: boolean }) {
  const theme = planTheme()
  if (isHouseSet(theme) && usesFixedPlanSprites()) {
    return (
      <span className={cn(className, 'plan-fixed-sprite')} role='img' aria-label={houseSetArt[theme][art]}>
        <MascotPreview rows={fixedPlanSprites[theme][art]} cell={7} />
      </span>
    )
  }
  if (theme === 'coast' && motion !== undefined) {
    return <CoastArt option={art} active={motion} label={houseSetArt.coast[art]} className={className} />
  }
  return <PlanIllustration art={art} className={className} theme={theme} />
}

function PlanIllustration({ art, className, theme }: { art: PlanArt; className?: string; theme: PlanTheme }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (ref.current) drawPlanArt(ref.current, theme, art)
  }, [art, theme])
  const labels = isHouseSet(theme) ? houseSetArt[theme] : labArtNames[theme]
  return <canvas ref={ref} width={40} height={28} className={className ?? 'plan-pixel-art'} role='img' aria-label={labels[art]} />
}

export function LocalPlanArt({ className, motion }: { className?: string; motion?: boolean }) {
  return <PlanPixelArt art='local' className={className} motion={motion} />
}

function PlanLocalEntry({ action, styled, motionPaused }: { action?: React.ReactNode; styled?: boolean; motionPaused?: boolean }) {
  const [previewing, setPreviewing] = useState(false)
  if (!isValidElement<React.ComponentProps<typeof Button>>(action)) return null
  return (
    <div className='plan-draft-local'>
      {cloneElement(action, {
        'aria-label': 'Local setup',
        variant: styled ? 'ghost' : action.props.variant,
        onPointerEnter: (event: React.PointerEvent) => { if (event.pointerType !== 'touch') setPreviewing(true) },
        onPointerLeave: () => setPreviewing(false),
        children: <>
          <LocalPlanArt motion={previewing && !motionPaused} />
          <span>{action.props.children}</span>
          {styled && <ChevronRight className='plan-local-chevron' aria-hidden />}
        </>,
      })}
    </div>
  )
}

const labOffers = [
  { id: 'small', title: 'Small', price: '626.51' },
  { id: 'large', title: 'Team server', price: '3,331.28' },
  { id: 'cluster', title: 'Cluster' },
] as const
const houseOfferNames = { small: 'Pro', large: 'Team', cluster: 'Enterprise' } as const
export type PreviewPlan = 'small' | 'large'

function previewOfferName(offer: typeof labOffers[number], theme: PlanTheme) {
  return theme === 'houses' || isHouseSet(theme) ? houseOfferNames[offer.id] : offer.title
}

function PlanAgentBadge({ badge, name, plan }: {
  badge: Exclude<NonNullable<ReturnType<typeof planBadgeStyle>>, 'character'>
  name?: string
  plan?: PreviewPlan
}) {
  const theme = planTheme()
  const offer = labOffers.find((entry) => entry.id === plan)
  const title = offer && previewOfferName(offer, theme)
  return (
    <div className='plan-progress-badge' data-variant={badge} role='group' aria-label='Agent badge'>
      <span className='plan-badge-identity'>
        <span className='plan-badge-avatar' aria-hidden><MascotPreview rows={MASCOTS.lobster} cell={3} /></span>
        <strong title={name}>{name?.trim() || 'Your agent'}</strong>
      </span>
      <span className='plan-badge-choice' data-filled={Boolean(offer) || undefined} aria-live='polite'>
        {offer ? (
          <>
            {badge === 'segments' && (
              <span className='plan-badge-plan-art' aria-hidden><PlanIllustration art={offer.id} theme={theme} /></span>
            )}
            <span className='sr-only'>Selected plan: </span><span>{title}</span>
            {badge === 'stack' && 'price' in offer && (
              <span className='plan-badge-price'><span className='font-number'>A${offer.price}</span> /mo</span>
            )}
          </>
        ) : (
          <>
            {badge !== 'summary' && <span aria-hidden>Plan</span>}
            <span className='sr-only'>Plan not chosen</span>
          </>
        )}
      </span>
    </div>
  )
}

const characterMascots = [
  { id: 'lobster', label: 'Lobster' },
  { id: 'octopus', label: 'Octopus' },
  { id: 'robot', label: 'Robot' },
] as const
export type CharacterOptions = {
  mascot: typeof characterMascots[number]['id']
  instructions: string
  timeZone: string
  image?: ProfileImage
}

export const defaultCharacterOptions: CharacterOptions = { mascot: 'lobster', instructions: '', timeZone: '' }

type ProfileNameEditor = {
  inputRef: React.Ref<HTMLInputElement>
  formId?: string
  error?: string
  change: (name: string) => void
  account?: string
  disabled: boolean
  showNext: boolean
  creator: ProfileCreator
}

function characterPlanTitle(plan?: PreviewPlan) {
  const offer = labOffers.find((entry) => entry.id === plan)
  return offer && previewOfferName(offer, planTheme())
}

function PlanCharacterCard({ name, plan, local, image, buttonRef, onOpen }: {
  name?: string
  plan?: PreviewPlan
  local?: boolean
  image?: ProfileImage
  buttonRef: React.Ref<HTMLButtonElement>
  onOpen: () => void
}) {
  const label = name?.trim() || 'Your agent'
  const tier = local ? 'Local setup' : characterPlanTitle(plan)

  return (
    <button ref={buttonRef} type='button' className='plan-character-card plan-character-compact' aria-label={`Agent details for ${label}`} aria-haspopup='dialog' onClick={onOpen}>
      <span className='plan-character-art' aria-hidden>
        <ProfileAvatar image={image} compact />
      </span>
      <span className='plan-character-label'>
        <strong title={label}>{label}</strong>
        {tier && <span className='plan-character-tier' aria-live='polite'>{tier}</span>}
      </span>
      <Settings2 className='plan-character-chevron' aria-hidden />
    </button>
  )
}

function PlanCharacterPanel({ name, plan, local, options, mobile, expanded, nameEditor, imageDraft, onOptionsChange, onExpandedChange }: {
  name?: string
  plan?: PreviewPlan
  local?: boolean
  options: CharacterOptions
  mobile: boolean
  expanded: boolean
  nameEditor?: ProfileNameEditor
  imageDraft?: string
  onOptionsChange: (options: CharacterOptions) => void
  onExpandedChange: (expanded: boolean) => void
}) {
  const label = name?.trim() || 'Your agent'
  const tier = local ? 'Local setup' : characterPlanTitle(plan)
  const settingsId = useId()
  const nameErrorId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)
  const fields = useRef<HTMLDivElement>(null)
  const portrait = useRef<HTMLDivElement>(null)
  const footer = useRef<HTMLDivElement>(null)
  const animation = useRef<Animation>(null)
  const [closing, setClosing] = useState(false)
  const detailsVisible = expanded && !closing
  const [editingName, setEditingName] = useState(false)
  const [draftName, setDraftName] = useState('')
  const nameButton = useRef<HTMLButtonElement>(null)
  useEffect(() => () => animation.current?.cancel(), [])

  function commitName() {
    setEditingName(false)
    if (draftName.trim()) nameEditor?.change(draftName.trim())
  }

  function changeDetails(open: boolean) {
    if (!open && !mobile) toggle.current?.focus({ preventScroll: true })
    const drawer = panel.current
    if (!drawer?.animate || !fields.current || !portrait.current ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      animation.current?.cancel()
      setClosing(false)
      onExpandedChange(open)
      return
    }

    const from = drawer.getBoundingClientRect().height
    animation.current?.cancel()
    let to: number
    if (open) {
      flushSync(() => { setClosing(false); onExpandedChange(true) })
      to = drawer.getBoundingClientRect().height
    } else {
      setClosing(true)
      const border = getComputedStyle(drawer)
      const padding = getComputedStyle(fields.current)
      to = portrait.current.getBoundingClientRect().height +
        (footer.current?.getBoundingClientRect().height ?? 0) +
        parseFloat(padding.paddingBlockStart) + parseFloat(padding.paddingBlockEnd) +
        parseFloat(border.borderBlockStartWidth) + parseFloat(border.borderBlockEndWidth)
    }
    const movement = drawer.animate([{ blockSize: `${from}px` }, { blockSize: `${to}px` }], {
      duration: 390, easing: 'cubic-bezier(.45, 0, .25, 1)', fill: 'both',
    })
    animation.current = movement
    movement.onfinish = () => {
      if (!open) flushSync(() => { setClosing(false); onExpandedChange(false) })
      movement.cancel()
      animation.current = null
    }
  }

  const imageEditor = imageDraft && <ProfileImageEditor draft={imageDraft} image={options.image}
    onUse={(image) => onOptionsChange({ ...options, image })} />
  const nameField = nameEditor && <div className='profile-section'>
    <button ref={nameButton} type='button' className='profile-name-row' aria-label={`Edit agent name, ${label}`}
      aria-expanded={editingName} onPointerDown={(event) => { if (editingName) event.preventDefault() }} onClick={() => {
        if (editingName) commitName()
        else { setDraftName(name ?? ''); setEditingName(true) }
      }}>
      <span>Name</span><span title={label}>{label}</span><Pencil aria-hidden />
    </button>
    {editingName && <div className='profile-section-body'>
      <input autoFocus ref={nameEditor.inputRef} className='profile-inline-name' aria-label='Agent name' maxLength={40}
        aria-describedby={nameEditor.error ? nameErrorId : undefined} aria-invalid={Boolean(nameEditor.error)}
        value={draftName} onChange={(event) => setDraftName(event.currentTarget.value)}
        onBlur={commitName} onKeyDown={(event) => {
          if (event.key !== 'Enter' && event.key !== 'Escape') return
          event.preventDefault()
          if (event.key === 'Enter') commitName()
          else setEditingName(false)
          requestAnimationFrame(() => nameButton.current?.focus())
        }} />
    </div>}
  </div>
  const content = (
    <>
      {mobile && <SheetTitle ref={heading} tabIndex={-1} className='sr-only'>Agent details</SheetTitle>}
      <div className='plan-character-fields' ref={fields}>
        <div className='plan-character-portrait' ref={portrait}>
          {!nameEditor && imageEditor}
          <Tooltip>
            <TooltipTrigger asChild>
              <Button ref={toggle} type='button' variant='ghost' size='icon' className='plan-character-toggle size-8'
                aria-label={detailsVisible ? 'Hide profile settings' : 'Show profile settings'}
                aria-expanded={detailsVisible} aria-controls={settingsId}
                onClick={() => changeDetails(!detailsVisible)}>
                <Settings2 aria-hidden />
              </Button>
            </TooltipTrigger>
            <TooltipContent>{detailsVisible ? 'Hide profile settings' : 'Show profile settings'}</TooltipContent>
          </Tooltip>
          {nameEditor?.formId && nameEditor.account
            ? <ProfilePictureUpload account={nameEditor.account} image={options.image} name={name}
                draft={imageDraft} onUse={(image) => onOptionsChange({ ...options, image })} />
            : <ProfileAvatar image={options.image} />}
          {!nameEditor?.formId && <strong>{label}</strong>}
          {tier && <span className='plan-character-tier'>{tier}</span>}
        </div>
        <div id={settingsId} className='plan-character-settings' hidden={!expanded} inert={closing}>
          {expanded && nameEditor?.formId && <ProfileCreatorControls creator={nameEditor.creator} nameField={nameField} />}
          {!nameEditor?.formId && <div className='plan-character-config'>
            <label>
              Instructions
              <textarea rows={4} value={options.instructions} placeholder='How should this agent work?'
                onChange={(event) => onOptionsChange({ ...options, instructions: event.currentTarget.value })} />
            </label>
            <label>
              Time zone
              <select value={options.timeZone}
                onChange={(event) => onOptionsChange({ ...options, timeZone: event.currentTarget.value })}>
                <option value=''>Use my time zone</option>
                <option value='UTC'>UTC</option>
                {Intl.supportedValuesOf('timeZone').map((zone) => <option key={zone} value={zone}>{zone}</option>)}
              </select>
            </label>
          </div>}
        </div>
      </div>
      {nameEditor?.formId && (nameEditor.showNext || nameEditor.error) && <div className='profile-panel-footer' ref={footer}>
        {nameEditor.error && <p id={nameErrorId} role='alert' className='text-xs text-destructive'>{nameEditor.error}</p>}
        {nameEditor.showNext && <Button type='submit' form={nameEditor.formId} className='plan-draft-next' disabled={nameEditor.disabled}>
          Next <ArrowRight aria-hidden />
        </Button>}
      </div>}
      {mobile && <div className='plan-character-panel-actions'>
          <Button type='button' size='sm' onClick={() => changeDetails(false)}>Back to setup</Button>
      </div>}
    </>
  )

  if (mobile) return (
    <Sheet open onOpenChange={(open) => { if (!open) changeDetails(false) }}>
      <SheetContent side='bottom' className='plan-character-panel plan-character-mobile' aria-describedby={undefined}
        onOpenAutoFocus={(event) => { event.preventDefault(); heading.current?.focus() }}
        onCloseAutoFocus={(event) => event.preventDefault()}>
        {content}
      </SheetContent>
    </Sheet>
  )

  return (
    <aside ref={panel} className='plan-character-panel'
      data-expanded={expanded || undefined} data-closing={closing || undefined}
      aria-label='Agent details' onKeyDown={(event) => {
      if (!detailsVisible || event.key !== 'Escape' || event.defaultPrevented) return
      event.preventDefault()
      changeDetails(false)
    }}>
      {content}
    </aside>
  )
}

export function PlanDraft({ onBack, localAction, agent, selection, onContinue, motionPaused }: {
  onBack: () => void
  localAction?: React.ReactNode
  agent?: React.ReactNode
  selection?: { plan?: PreviewPlan; select: (plan: PreviewPlan) => void }
  onContinue?: () => void
  motionPaused?: boolean
}) {
  const theme = planTheme()
  const layout = planLayout()
  const [picked, setPicked] = useState<PreviewPlan>('small')
  const [hovered, setHovered] = useState<PreviewPlan>()
  const [confirm, setConfirm] = useState(false)
  const actionsOnCards = layout === 'hybrid'
  const localRow = layout === 'row' || layout === 'hybrid' || layout === 'dock'
  const next = (
    <Button type='button' className='plan-draft-next' onClick={onContinue ?? (() => setConfirm(true))}>
      {layout ? 'Next' : 'Continue'} <ArrowRight aria-hidden />
    </Button>
  )
  return (
    <>
      <fieldset className='plan-draft-options'>
        <legend className='sr-only'>Plan</legend>
        {labOffers.map((offer, index) => {
          const current = offer.id === (selection ? selection.plan : picked)
          const title = previewOfferName(offer, theme)
          const order = { '--offer-order': index } as React.CSSProperties
          const card = (
            <label key={offer.id} className='plan-draft-option' data-selected={current || undefined}
              data-soon={!('price' in offer) || undefined} style={actionsOnCards ? undefined : order}
              onPointerEnter={(event) => { if (event.pointerType !== 'touch') setHovered(offer.id) }}
              onPointerLeave={() => setHovered(undefined)}>
              <input className='sr-only' type='radio' name='draft-plan' value={offer.id}
                checked={current} disabled={offer.id === 'cluster'} aria-label={title}
                onChange={() => {
                  if (offer.id !== 'cluster') (selection?.select ?? setPicked)(offer.id)
                  setConfirm(false)
                }} />
              <span className='plan-draft-art'>
                <PlanPixelArt art={offer.id} motion={!motionPaused && (hovered === offer.id || (current && Boolean(selection)))} />
              </span>
              <span className='plan-draft-details'>
                <span className='plan-draft-title'>{title}</span>
                {'price' in offer ? (
                  <>
                    <span className='plan-draft-price'><span className='plan-draft-currency'>A$</span><span className='font-number'>{offer.price}</span></span>
                    <span className='plan-draft-caption'>/mo · incl. GST</span>
                  </>
                ) : <span className='plan-draft-caption'>Coming soon</span>}
              </span>
            </label>
          )
          return actionsOnCards ? (
            <div key={offer.id} className='plan-draft-choice setup-card-choice' data-soon={offer.id === 'cluster' || undefined} style={order}>
              {card}
              {current && next}
            </div>
          ) : card
        })}
      </fieldset>
      {localRow && <PlanLocalEntry action={localAction} styled motionPaused={motionPaused} />}
      {!actionsOnCards && (
        <div className='plan-draft-controls'>
          <Button type='button' className='plan-draft-back' variant={layout === 'row' ? 'outline' : 'ghost'} onClick={onBack}>
            <ArrowLeft aria-hidden /> Back
          </Button>
          {layout === 'footer' && <PlanLocalEntry action={localAction} styled motionPaused={motionPaused} />}
          {layout === 'dock' && agent}
          {next}
        </div>
      )}
      {confirm && <p className='plan-draft-note' role='status'>Design preview</p>}
    </>
  )
}

export function PlanPaymentDraft({ plan }: { plan: PreviewPlan }) {
  const theme = planTheme()
  const offer = labOffers.find((candidate) => candidate.id === plan)
  if (!offer || !('price' in offer)) return null
  const title = previewOfferName(offer, theme)
  return (
    <Dialog>
      <div className='plan-draft-option plan-payment-review'>
        <span className='plan-draft-art'><PlanPixelArt art={offer.id} motion={false} /></span>
        <div className='plan-draft-details'>
          <span className='plan-draft-title'>{title}</span>
          <span className='plan-draft-price'><span className='plan-draft-currency'>A$</span><span className='font-number'>{offer.price}</span></span>
          <span className='plan-draft-caption'>/mo · incl. GST</span>
        </div>
        <DialogTrigger asChild>
          <Button type='button' className='plan-payment-checkout'>Proceed to checkout <ArrowRight aria-hidden /></Button>
        </DialogTrigger>
      </div>
      <DialogContent showCloseButton={false}>
        <DialogHeader>
          <DialogTitle>Proceed to checkout?</DialogTitle>
          <DialogDescription>{title} · A${offer.price}/mo incl. GST</DialogDescription>
        </DialogHeader>
        <p className='text-sm text-muted-foreground'>Checkout preview</p>
        <DialogFooter>
          <DialogClose asChild><Button type='button' variant='outline'>Back</Button></DialogClose>
          <Button type='button' disabled>Continue to Stripe <ArrowRight aria-hidden /></Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
