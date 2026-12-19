export const setupTitle = 'Create an agent'
export const cloudSetupSteps = ['Name', 'Plan', 'Pay'] as const
const setupStepLabels = ['Customize', 'Hosting', 'Finish'] as const

function SetupProgress({ steps, current, label, onBack, furthest = current, onStep, trailing }: {
  steps: readonly string[]
  current: number
  label: string
  onBack?: () => void
  furthest?: number
  onStep?: (index: number) => void
  trailing?: React.ReactNode
}) {
  return (
    <div className='plan-progress-row'>
      {onBack && <Button type='button' variant='ghost' className='plan-progress-back' onClick={onBack}>
        <ArrowLeft aria-hidden /> Back
      </Button>}
      <nav className='plan-progress-dots' aria-label={label}>
        <ol className='grid grid-cols-3 text-sm'>
          {steps.map((step, index) => {
            const reached = index <= furthest
            const accessible = Boolean(onStep) && reached && index !== current
            const marker = <>
              <span aria-hidden className={cn(
                'relative z-10 grid size-5 place-items-center rounded-full border bg-background',
                reached ? 'border-primary' : 'border-muted-foreground/60'
              )}>
                {index <= current && <span className='size-2 rounded-full bg-primary' />}
              </span>
              {step}
            </>
            return <li key={step} aria-current={index === current ? 'step' : undefined} className={cn(
              'relative flex justify-center text-muted-foreground',
              'not-last:after:absolute not-last:after:start-1/2 not-last:after:top-2.5 not-last:after:h-px not-last:after:w-full',
              index < current ? 'after:bg-primary' : 'after:bg-muted-foreground/40',
              index === current && 'font-medium text-strong'
            )}>
              {accessible ? <button type='button' className='plan-progress-step plan-progress-link' onClick={() => onStep?.(index)}>
                {marker}
              </button> : <span className='plan-progress-step'>{marker}</span>}
            </li>
          })}
        </ol>
      </nav>
      {trailing}
    </div>
  )
}

export function ProfileChoices({ starters, selected, modified, formId, disabled, onChoose }: {
  starters: ProfileSuggestion[]
  selected?: string
  modified: boolean
  formId: string
  disabled: boolean
  onChoose: (suggestion: ProfileSuggestion) => void
}) {
  const [replacement, setReplacement] = useState<ProfileSuggestion>()
  const replacementTrigger = useRef<HTMLInputElement>(null)

  function requestChoice(suggestion: ProfileSuggestion, input: HTMLInputElement) {
    if (!modified) {
      onChoose(suggestion)
      return
    }
    replacementTrigger.current = input
    setReplacement(suggestion)
  }

  function renderCard(suggestion: ProfileSuggestion) {
    const { name, avatar, identity, id } = suggestion
    const active = id === selected && !modified
    const customized = id === selected && modified
    return (
      <div key={id} className='setup-card-choice'>
        <Card className='profile-preset-card' data-selected={active || undefined}
          data-customized={customized || undefined} data-dimmed={modified || undefined}>
          <label className='profile-preset'>
            <input className='sr-only' type='radio' name='draft-profile' checked={active} aria-label={name}
              aria-describedby={`preset-${id}`} onChange={(event) => requestChoice(suggestion, event.currentTarget)} />
            <div className='profile-preset-art'><ProfileAvatar image={avatar} /></div>
            {(active || customized) && <span className='profile-preset-marker' aria-hidden>
              {customized && <Pencil />}
            </span>}
            <div className='profile-preset-body'>
              <div className='profile-preset-title'>
                <span className='profile-preset-mark' aria-hidden><OpenClawMark outline /></span>
                <strong>{name}</strong>
              </div>
              <div className='profile-preset-meta'>
                <span id={`preset-${id}`} className='profile-choice-vibe'>{identity.creature}</span>
              </div>
            </div>
          </label>
        </Card>
        {active && <Button type='submit' form={formId} className='plan-draft-next' disabled={disabled}>
          Next <ArrowRight aria-hidden />
        </Button>}
      </div>
    )
  }

  return (
    <>
      <fieldset className='plan-draft-options name-draft-options'>
        <legend className='sr-only'>Profile options</legend>
        {starters.map(renderCard)}
      </fieldset>
      <Dialog open={Boolean(replacement)} onOpenChange={(open) => { if (!open) setReplacement(undefined) }}>
        <DialogContent showCloseButton={false} onCloseAutoFocus={(event) => {
          event.preventDefault()
          replacementTrigger.current?.focus({ preventScroll: true })
        }}>
          <DialogHeader>
            <DialogTitle>Discard changes?</DialogTitle>
            <DialogDescription>This will replace your current profile with {replacement?.name}.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <DialogClose asChild><Button type='button' variant='outline'>Keep editing</Button></DialogClose>
            <Button type='button' variant='destructive' onClick={() => {
              if (!replacement) return
              onChoose(replacement)
              setReplacement(undefined)
            }}>Discard changes</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
