const { createRequire, isBuiltin } = require('node:module')
const { copyFileSync, cpSync, readFileSync } = require('node:fs')
const { execFileSync } = require('node:child_process')
const { resolve } = require('node:path')
const { pathToFileURL } = require('node:url')

const ui = resolve(__dirname,'../../ui')
const openclaw = process.env.OPENCLAW_SOURCE || resolve(__dirname,'../../../openclaw')
const { build } = createRequire(resolve(ui, 'package.json'))('vite')
const profileVoices = readFileSync(resolve(__dirname, 'profile-voices.json'), 'utf8')
const releaseIcon = resolve(ui, '../extensions/local-browser/assets/icon.png')
const boxPlugins = require('./planned-box-plugins.cjs').map(plugin =>
  plugin.id.startsWith('arcforgelabs-') ? { ...plugin, iconFile: releaseIcon } : plugin)
const draft = 'const profileSpokenVoices = ' + profileVoices.trim() + ' as const\n'
  + 'const plannedBoxPlugins = ' + JSON.stringify(boxPlugins.map(({ iconFile, ...item }) => ({ ...item, icon: iconFile ? '/plugin-icons/' + item.id + '.png' : undefined }))) + '\n'
  + ['plan-draft.tsx', 'plan-set-art.ts', 'plan-fixed-sprites.ts', 'identity-setup-draft.tsx', 'local-setup-draft.tsx', 'profile-image-draft.tsx', 'profile-template-draft.ts', 'profile-character-draft.tsx', 'profile-customize-draft.tsx', 'profile-template-picker.tsx', 'native-template-build.tsx', 'openclaw-setup-mock.tsx', 'customize-page.tsx', 'systems-page.tsx']
  .map((file) => readFileSync(resolve(__dirname, file), 'utf8')).join('\n')
// Reuse OpenClaw's MIT-licensed motion without importing its pet UI or global styles.
function stockMotion(file, names) {
  const css = readFileSync(resolve(openclaw, 'ui/src/styles', file), 'utf8')
  return names.map(name => {
    const frames = css.match(new RegExp('@keyframes ' + name + ' \\{[^]*?\\n\\}'))
    if (!frames) throw Error('Missing OpenClaw animation ' + name)
    return frames[0]
  }).join('\n')
}
const style = [
  stockMotion('lobsterdex.css', ['lobsterdex-card-highlight']),
  stockMotion('lobster-pet.css', ['waddle','duck-bob','cryptid-sway','balloon-float','breathe'].map(name => 'lobster-pet-' + name)),
  readFileSync(resolve(__dirname, 'plan-draft.css'), 'utf8'),
  readFileSync(resolve(__dirname, 'console-surfaces.css'), 'utf8'),
  readFileSync(resolve(openclaw, 'ui/src/styles/skill-workshop.css'), 'utf8'),
  readFileSync(resolve(__dirname, 'workshop.css'), 'utf8'),
].join('\n')
// Use the merged Connect a computer feature in this older Console preview base.
const computerRelease = '94f66c62d3a9497fdd3e364898fa437b0416cfae'
const computerSources = new Map([
  'features/onboarding/connect-computer.tsx',
  'features/onboarding/computer-setup-prompt.ts',
  'lib/downloads.ts',
].map((path) => [
  resolve(ui, 'src', path).replaceAll('\\', '/'),
  execFileSync('git', ['-C', ui, 'show', `${computerRelease}:ui/src/${path}`], { encoding: 'utf8' }),
]))
const metadataPath = resolve(ui, 'src/features/claws/agent-card-metadata.tsx').replaceAll('\\', '/')
computerSources.set(metadataPath, execFileSync('git', ['-C', ui, 'show', '5fa3347d:ui/src/features/claws/agent-card-metadata.tsx'], {encoding:'utf8'})
  .replace('<Tooltip\n', '<Tooltip delayDuration={350}\n')
  .replace("<div className='mt-0.5 text-muted-foreground'>{url}</div>", ''))
const computerClasses = [...computerSources.values()].flatMap((source) =>
  [...source.matchAll(/className='([^']+)'/g)].flatMap((match) => match[1].split(/\s+/)))

function computerPreview(source) {
  source = rewrite(source, 'export function BoxDevices({ box }: { box: Box }) {',
    'export function BoxDevices({ box, preview }: { box: Box; preview?: Devices }) {')
  source = rewrite(source, 'queryFn: () => request<Devices>(path),',
    'queryFn: () => preview ? Promise.resolve(preview) : request<Devices>(path),')
  source = rewrite(source, 'export function ConnectComputerDialog({\n  accounts,',
    'export function ConnectComputerDialog({\n  accounts,\n  preview,')
  source = rewrite(source, '  accounts: AccountSummary[]\n',
    '  accounts: AccountSummary[]\n  preview?: Devices\n')
  source = rewrite(source, '    enabled: open,', '    enabled: open && !preview,')
  source = rewrite(source, '  const list = boxes.data ?? []',
    "  const list: Box[] = preview ? [{ id: preview.box, label: 'Studio gateway (preview)', account: accounts[0].id, role: 'member' }] : boxes.data ?? []")
  return rewrite(source, 'box={selected} />', 'box={selected} preview={preview} />')
}

function rewrite(source, from, to) {
  if (!source.includes(from)) throw new Error('The preview source changed near ' + from.split('\n')[0])
  return source.replace(from, to)
}

function setup(source) {
  source = rewrite(source, "import { useEffect, useRef } from 'react'", `import { cloneElement, isValidElement, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { CoastArt } from './coast-art'
import { COAST_PALETTE, paintCoast } from './coast-plan-art'
import { ConnectComputerDialog } from './connect-computer'
import { flushSync } from 'react-dom'
import { ArrowLeft, ArrowRight, ArrowUp, BadgeCheck, BookOpenText, ChevronRight, ClipboardPaste, Copy, Download, ExternalLink, Eye, GlobeLock, KeyRound, Link2, LockKeyhole, LockKeyholeOpen, MessageCircle, Pause, Pencil, Play, Plug, Plus, RefreshCw, Search, Server, Settings, Settings2, Shuffle, Sparkles, Terminal, Upload, WandSparkles } from 'lucide-react'
import { MascotPreview } from '@/components/mascot-preview'
import { MASCOTS } from '@/components/mascots'
import { OpenClawMark } from '@/components/openclaw-mark'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'`)
  source = rewrite(source, "import { Button } from '@/components/ui/button'", "import { Button } from '@/components/ui/button'\nimport { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'\nimport { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'")
  source = rewrite(source, "import { Sheet, SheetContent, SheetTitle }", "import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'\nimport { Sheet, SheetContent, SheetTitle }")
  source = rewrite(source, '  const current = STEPS.indexOf(step)', `  const current = STEPS.indexOf(step)
  const plan = step === 'Plan'
  const layout = plan ? planLayout() : undefined
  const badge = plan || profile ? planBadgeStyle() : undefined
  const character = badge === 'character'
  const agentBadge = badge && badge !== 'character' && <PlanAgentBadge badge={badge} name={name} plan={badgePlan} />
  const [draftOptions, setDraftOptions] = useState(defaultCharacterOptions)
  const characterOptions = profile?.options ?? draftOptions
  const [openCharacterStep, setOpenCharacterStep] = useState<typeof step | undefined>(() =>
    character && (new URLSearchParams(window.location.search).get('details') === 'open' || !window.location.search) ? step : undefined
  )
  const characterOpen = openCharacterStep === step
  const setCharacterOpen = (open: boolean) => setOpenCharacterStep(open ? step : undefined)
  const characterButton = useRef<HTMLButtonElement>(null)
  const { main, canDock } = useCharacterDock(character)
  const docked = character && canDock
  const inlineProfile = character && step === 'Name' && Boolean(nameEditor)
  const characterCard = character && !canDock && !inlineProfile && <PlanCharacterCard name={name} plan={badgePlan} local={localHosting} image={characterOptions.image} buttonRef={characterButton} onOpen={() => setCharacterOpen(true)} />
  const characterPanel = character && (canDock || inlineProfile || characterOpen) && (
    <PlanCharacterPanel key={step} name={name} plan={badgePlan} local={localHosting} options={characterOptions} mobile={!canDock && !inlineProfile} imageDraft={profile?.imageDraft}
      nameEditor={nameEditor} expanded={characterOpen} onOptionsChange={profile?.change ?? setDraftOptions} onExpandedChange={setDetailsExpanded} />
  )
  function setDetailsExpanded(expanded: boolean) {
    if (!canDock && !inlineProfile && !expanded) {
      flushSync(() => setCharacterOpen(expanded))
      characterButton.current?.focus({ preventScroll: true })
    } else setCharacterOpen(expanded)
  }
  useEffect(() => { document.documentElement.dataset.planTheme = planTheme() }, [])`)
  source = rewrite(source, 'actions={actions}', 'actions={plan || character ? undefined : actions}')
  source = rewrite(source, '      titleRef={heading}', `      titleRef={heading}
      titleAccessory={character && !canDock ? characterCard : agentBadge}
      inlineTitle={Boolean(badge)}
      mainRef={main}
      contentAside={docked || inlineProfile ? characterPanel : undefined}`)
  source = rewrite(source, '  footer,\n}: {', '  footer,\n  onPlanBack,\n  stepNavigation,\n  badgePlan,\n  localHosting,\n  profile,\n  nameEditor,\n  progressAction,\n}: {')
  source = rewrite(source, '  footer?: React.ReactNode\n', '  footer?: React.ReactNode\n  onPlanBack?: () => void\n  stepNavigation?: { furthest: number; select: (index: number) => void }\n  badgePlan?: PreviewPlan\n  localHosting?: boolean\n  profile?: { options: CharacterOptions; change: (options: CharacterOptions) => void; imageDraft?: string }\n  nameEditor?: ProfileNameEditor\n  progressAction?: React.ReactNode\n')
  source = rewrite(source, "contentClassName='sm:max-w-sm md:pt-4'", "contentClassName={cn(character ? 'plan-character-page' : badge ? 'plan-setup-column' : plan ? 'sm:max-w-5xl' : 'sm:max-w-sm', 'md:pt-4')}")
  source = rewrite(source, "      <nav className='mb-6 max-w-sm md:mb-8'", `      {badge ? (
        <SetupProgress steps={character ? setupStepLabels : STEPS} current={current} label='Agent setup progress'
          furthest={stepNavigation?.furthest} onStep={stepNavigation && ((index) => { setCharacterOpen(false); stepNavigation.select(index) })}
          onBack={onPlanBack && (() => { setCharacterOpen(false); onPlanBack() })} trailing={progressAction} />
      ) : <nav className={cn('mb-6 max-w-sm md:mb-8', plan && 'mx-auto')}`)
  source = rewrite(source, "      </nav>\n      <div className='grid gap-4 md:gap-8'>", `      </nav>}
      <div className={plan || character ? 'plan-draft-stage' : 'grid gap-4 md:gap-8'} data-layout={plan || character ? planLayout() : undefined} data-badge={badge}
        data-name-step={inlineProfile || undefined}
        tabIndex={docked ? 0 : undefined}>`)
  source = rewrite(source, '{editor?.form}', '{!nameEditor && editor?.form}')
  const cardOpen = "<div className='min-w-0 sm:w-60 sm:justify-self-center'>"
  const mainContent = "{!editor && children && <div className='min-w-0'>{children}</div>}"
  const cardStart = source.indexOf(cardOpen)
  const cardEnd = source.indexOf(mainContent, cardStart)
  if (cardStart < 0 || cardEnd < 0) throw new Error('Could not locate the agent card')
  const card = source.slice(cardStart, cardEnd).trimEnd()
    .replace(cardOpen, "<div className={cn('plan-draft-agent min-w-0', !plan && 'sm:w-60 sm:justify-self-center')}>")
    .replace('            preview\n            previewName=', "            preview\n            layout={compactPlanAgent(layout) ? 'row' : 'poster'}\n            previewName=")
    .replace("mascot: 'lobster',", "mascot: characterOptions.mascot,")
    .replace('          />\n        </div>', `          />
          {layout === 'hybrid' && onPlanBack && (
            <Button type='button' variant='ghost' className='plan-agent-back' onClick={onPlanBack}>
              <ArrowLeft aria-hidden /> Back
            </Button>
          )}
        </div>`)
  source = source.slice(0, cardStart) + `{badge || layout === 'dock' ? null : layout ? (
          <div className='plan-draft-rail min-w-0'>
            {agent}
            {layout === 'rail' && <PlanLocalEntry action={actions} styled />}
          </div>
        ) : agent}
        ` + source.slice(cardEnd)
  source = rewrite(source, mainContent, `{(!editor || nameEditor) && children && (
          <div className={plan || character ? 'min-w-0 plan-draft-content' : 'min-w-0'}>
            {nameEditor && editor?.form}
            {layout === 'dock' && isValidElement<{ agent?: React.ReactNode }>(children)
              ? cloneElement(children, { agent })
              : children}
          </div>
        )}
        {plan && !layout && <PlanLocalEntry action={actions} />}`)
  source = rewrite(source, '  return (\n    <Page', `  const agent = (
        ${card}
  )
  return (
    <Page`)
  source = rewrite(source, '      {footer}', '      {!canDock && !inlineProfile && characterPanel}\n      {footer}')
  return source + '\n' + draft
}

function page(source) {
  source = rewrite(source, '  titleRef?: React.Ref<HTMLHeadingElement>', '  titleRef?: React.Ref<HTMLHeadingElement>\n  titleAccessory?: React.ReactNode\n  inlineTitle?: boolean\n  contentAside?: React.ReactNode\n  mainRef?: React.Ref<HTMLElement>')
  source = rewrite(source, '  titleRef,', '  titleRef,\n  titleAccessory,\n  inlineTitle,\n  contentAside,\n  mainRef,')
  source = rewrite(source, '<Header title={title} actionsRef={setSlot} />', '<Header title={inlineTitle ? undefined : title} actionsRef={setSlot} />')
  source = rewrite(source, "className='mb-4 flex flex-wrap items-end justify-between gap-4'", "className={cn('mb-4 flex flex-wrap items-end justify-between gap-4', inlineTitle && 'plan-summary-heading')}")
  source = rewrite(source, "className='text-xl font-normal tracking-tight text-strong max-md:sr-only'", "className={cn('console-page-title', !inlineTitle && 'max-md:sr-only')}")
  source = rewrite(source, '            {actions && (', '            {titleAccessory}\n            {actions && (')
  source = rewrite(source, "<Main id='content' fluid={soon || fluid}>", `<Main id='content' ref={mainRef} fluid={soon || fluid} className={contentAside ? 'plan-workspace-host' : undefined}>
        <div className={contentAside ? 'plan-character-workspace' : 'contents'}>`)
  source = rewrite(source, '      </Main>', `        {contentAside}
        </div>
      </Main>`)
  return "import { LocalPlanArt } from '@/features/onboarding/agent-setup'\n" +
    rewrite(source, '<HeaderActionsSlot value={slot}>{children}</HeaderActionsSlot>', "<HeaderActionsSlot value={slot}>{title === 'Local setup' && !inlineTitle && <LocalPlanArt className='plan-local-hero' />}{children}</HeaderActionsSlot>")
}

function createAgentRoute(source) {
  source = source.replace(/^import \{ Page \} from ['"]@\/components\/page['"];?\n/m, '')
  source = rewrite(source, "import { LocalGateway } from '@/features/onboarding/local-gateway'",
    "import { LocalSetupDraft, OpenClawSetupMock, localSetupLayout, planBadgeStyle } from '@/features/onboarding/agent-setup'")
  source = rewrite(source, "useState<'cloud' | 'local'>('cloud')",
    "useState<'cloud' | 'local'>(() => localSetupLayout() ? 'local' : 'cloud')")
  const start = source.indexOf("    if (mode === 'cloud')")
  const end = source.lastIndexOf('\n  },')
  if (start < 0 || end <= start) throw new Error('Could not locate Local setup')
  return source.slice(0, start) + `    const previewOptions = new URLSearchParams(window.location.search)
    if (!window.location.search || previewOptions.has('scenario')) {
      return <OpenClawSetupMock key={account} scenario={previewOptions.get('scenario')} accountPicker={accountPicker} />
    }
    const localLayout = localSetupLayout()
    const inlineLocal = planBadgeStyle() === 'character' && (!localLayout || localLayout === 'guided')
    return (
      <BuyBox key={account} account={account} accountPicker={accountPicker}
        inlineLocal={inlineLocal} initialLocal={inlineLocal && localLayout === 'guided'}
      localSetup={!inlineLocal && mode === 'local' && <LocalSetupDraft account={account} accountPicker={accountPicker} canPair={Boolean(account)} onBack={() => setMode('cloud')} />}
        actions={<Button variant='link' className='px-0' onClick={() => setMode('local')}>Local setup</Button>} />
    )` + source.slice(end)
}

function buy(source) {
  source = rewrite(source, "import { useId, useState } from 'react'", "import { useEffect, useId, useRef, useState } from 'react'")
  source = rewrite(source, "import { AgentSetup } from './agent-setup'", "import { AgentSetup, CoastMotionControl, ProfileAdvancedPicker, ProfileChoices, ProfileSetupBuild, LocalSetupDraft, PlanDraft, PlanPaymentDraft, changedProfileFields, cloudSetupSteps, defaultCharacterOptions, initialProfileSuggestions, loadProfileDraft, movePlanPreview, planBadgeStyle, profileDraftId, profileTemplateLibrary, saveProfileDraft, saveTemplateSetup, setupTitle, type CharacterOptions, type ProfileAdvancedView, type ProfileCreator, type ProfileSuggestion, type ProfileValues, type PreviewPlan } from './agent-setup'")
  source = rewrite(source, '  accountPicker,\n}: {', '  accountPicker,\n  localSetup,\n  inlineLocal,\n  initialLocal,\n}: {')
  source = rewrite(source, '  accountPicker?: React.ReactNode\n', '  accountPicker?: React.ReactNode\n  localSetup?: React.ReactNode\n  inlineLocal?: boolean\n  initialLocal?: boolean\n')
  source = rewrite(source, "  const [step, setStep] = useState<'Name' | 'Plan'>(\n    saved?.sku ? 'Plan' : 'Name'\n  )", `  const preview = new URLSearchParams(window.location.search).get('preview')
  const guided = planBadgeStyle() === 'character'
  const [step, setStep] = useState<typeof cloudSetupSteps[number]>(
    initialLocal ? 'Pay' : preview === 'name' ? 'Name' : saved?.sku || preview === 'plan' ? 'Plan' : 'Name'
  )
  const [furthestStep, setFurthestStep] = useState(() => cloudSetupSteps.indexOf(step))
  const [badgePlan, setBadgePlan] = useState<PreviewPlan>()
  const [hosting, setHosting] = useState<'cloud' | 'local'>(initialLocal ? 'local' : 'cloud')
  const [motionPaused, setMotionPaused] = useState(false)
  const [imageDraft] = useState(() => guided ? profileDraftId(account) : undefined)
  const [savedProfile] = useState(() => loadProfileDraft(imageDraft))
  const [starters] = useState(() => guided ? initialProfileSuggestions() : [])
  const seed = starters[0]
  const [activeProfile, setActiveProfile] = useState(() => {
    const savedSelection = savedProfile?.selected
    return savedSelection && (starters.find((starter) =>
      !Object.values(changedProfileFields(savedSelection, starter)).some(Boolean)
    ) ?? savedSelection)
  })
  const [options, setOptions] = useState(() => ({ ...defaultCharacterOptions,
    image: savedProfile?.values.avatar ?? seed?.avatar,
  }))
  const [soul, setSoul] = useState(() => savedProfile?.values.soul || seed?.soul || '')
  const [identity, setIdentity] = useState(() => savedProfile?.values.identity.creature ? savedProfile.values.identity : seed?.identity ?? { creature: '', vibe: '', emoji: '', summary: '' })
  const [voice, setVoice] = useState<ProfileValues['voice']>(() => savedProfile?.values.voice || seed?.voice || '')
  const [source, setSource] = useState(() => savedProfile?.values.source)
  const [customize, setCustomize] = useState(() => savedProfile?.values.customize)
  const [advanced, setAdvanced] = useState<ProfileAdvancedView>()
  const toolsSummaryTrigger = useRef<HTMLButtonElement>(null)
  const [saveMessage, setSaveMessage] = useState('')
  const [saving, setSaving] = useState(false)
  const nameInput = useRef<HTMLInputElement>(null)`)
  source = rewrite(source, "  const [agentName, setAgentName] = useState(saved?.agentName ?? '')",
    `  const [agentName, setAgentName] = useState(savedProfile?.values.name || saved?.agentName || seed?.name || '')
  const profileValues: ProfileValues = { name: agentName, avatar: options.image, soul, identity, voice, source, customize }
  useEffect(() => {
    if (imageDraft) saveProfileDraft(imageDraft, { values: { name: agentName, avatar: options.image, soul, identity, voice, source, customize }, selected: activeProfile })
  }, [imageDraft, agentName, options.image, soul, identity, voice, source, customize, activeProfile])
  function completeProfile() {
    if (agentName.trim() && soul && identity.creature && voice) return
    if (!seed) return
    setAgentName(agentName.trim() || seed.name)
    if (!soul) setSoul(seed.soul)
    if (!identity.creature) setIdentity(seed.identity)
    if (!voice) setVoice(seed.voice)
  }`)
  source = rewrite(source, '  function continueToPlans() {', "  async function continueToPlans(target: 'Plan' | 'Pay' = 'Plan') {")
  source = rewrite(source, "    setStep('Plan')\n  }", "    setFurthestStep((previous) => Math.max(previous, cloudSetupSteps.indexOf(target)))\n    setStep(target)\n  }")
  const start = source.indexOf('    setAgentName(', source.indexOf('  async function continueToPlans'))
  const end = source.indexOf("    setStep(target)", start) + "    setStep(target)".length
  if (start < 0 || end <= start) throw new Error('Could not locate the transition boundary')
  source = source.slice(0, start) + `    if (guided && source && account && imageDraft) {
      setBusy(true)
      try {
        await saveTemplateSetup(account, imageDraft, { ...profileValues, name: chosen || seed?.name || 'Agent' })
      } catch {
        setError('Could not save the setup choices. Try again.')
        return
      } finally { setBusy(false) }
    }
    movePlanPreview(() => {
    if (guided) completeProfile()
    else ` +
    source.slice(start, end).trimStart() + '\n    })' + source.slice(end)
  return rewrite(source, "  return (\n    <AgentSetup", `  if (localSetup) return localSetup
  const backToName = () => movePlanPreview(() => { setError(''); setStep('Name') })
  function jumpToStep(index: number) {
    const target = cloudSetupSteps[index]
    if (!target || index > furthestStep || target === step) return
    if (step === 'Name' && target !== 'Name') {
      if (!blocked) continueToPlans(target)
      return
    }
    setError('')
    setStep(target)
  }
  if (guided && (!products.error || hosting === 'local')) {
    const localHosting = hosting === 'local'
    const showLocal = step === 'Pay' && localHosting
    const backToHosting = () => setStep('Plan')
    const modified = changedProfileFields(profileValues, activeProfile ?? seed)
    const hasChanges = Object.values(modified).some(Boolean)
    const selectedStarter = starters.find((starter) => starter.id === activeProfile?.id)
    function editProfile() {
      setSaveMessage('')
    }
    function applyProfile(profile: ProfileValues) {
      setAgentName(profile.name)
      setOptions((current) => ({ ...current, image: profile.avatar }))
      setSoul(profile.soul)
      setIdentity(profile.identity)
      setVoice(profile.voice)
      setSource(profile.source)
      setCustomize(profile.customize)
      setSaveMessage('')
      setError('')
    }
    function choose(suggestion: ProfileSuggestion) {
      applyProfile(suggestion)
      setActiveProfile(suggestion)
    }
    function useTemplate(template: ProfileValues) {
      applyProfile(template)
      setActiveProfile(undefined)
    }
    function changeOptions(next: CharacterOptions) {
      if (next.image?.id !== options.image?.id) {
        editProfile()
      }
      setOptions(next)
    }
    const creator: ProfileCreator = {
      values: profileValues, message: saveMessage, saving,
      viewTools: account ? (trigger) => {
        toolsSummaryTrigger.current = trigger
        setAdvanced('selected')
      } : undefined,
      customize: (next) => { setCustomize(next); editProfile() },
      save: async () => {
        if (!account || !imageDraft || saving) return
        const name = agentName.trim() || seed?.name || ''
        if (!AGENT_NAME_PATTERN.test(name)) { setError(AGENT_NAME_ERROR); return }
        const values = { ...profileValues, name }
        setSaving(true)
        setSaveMessage('')
        try {
          await profileTemplateLibrary(account, values)
          saveProfileDraft(imageDraft, { values, selected: activeProfile })
          setAgentName((current) => current === agentName ? name : current)
          setError('')
          setSaveMessage('Template saved')
        } catch {
          setSaveMessage('Could not save this template.')
        } finally {
          setSaving(false)
        }
      },
      editSoul: (next) => {
        setSoul(next)
        setSource((current) => current && !current.soulEdited ? { ...current, soulEdited: true } : current)
        editProfile()
      },
      editVoice: (next) => { setVoice(next); editProfile() },
    }
    const nameEditor = {
      inputRef: nameInput, formId: step === 'Name' ? nameFormId : undefined, error,
      account, disabled: blocked, showNext: !selectedStarter || hasChanges, creator,
      change: (next: string) => { setAgentName(next); editProfile(); setError('') },
    }
    async function finish(target: 'cloud' | 'local') {
      if (busy) return
      if (source && account && imageDraft) {
        setBusy(true)
        try {
          await saveTemplateSetup(account, imageDraft, { ...profileValues, name: agentName.trim() || seed?.name || 'Agent' })
        } catch {
          setError('Could not save the setup choices. Try again.')
          return
        } finally { setBusy(false) }
      }
      completeProfile()
      setHosting(target)
      setFurthestStep(cloudSetupSteps.indexOf('Pay'))
      setStep('Pay')
    }
    const localAction = inlineLocal
      ? <Button type='button' variant='link' onClick={() => finish('local')} data-selected={localHosting || undefined}>Local setup</Button>
      : actions
    let content: React.ReactNode
    const buildPreview = imageDraft && <ProfileSetupBuild account={account} draft={imageDraft} profile={profileValues} />
    let progressAction: React.ReactNode
    if (step === 'Name') {
      content = <ProfileChoices starters={starters} selected={selectedStarter?.id} modified={hasChanges}
        formId={nameFormId} disabled={blocked} onChoose={choose} />
      progressAction = account && <ProfileAdvancedPicker account={account} modified={hasChanges} creator={creator}
        starters={starters} view={advanced} onViewChange={setAdvanced} toolsSummaryTrigger={toolsSummaryTrigger}
        onChoose={useTemplate} onStarter={choose} />
    } else if (step === 'Plan') {
      content = <><PlanDraft localAction={localAction} onBack={backToName} onContinue={() => finish('cloud')} motionPaused={motionPaused}
        selection={{ plan: localHosting ? undefined : badgePlan, select: (plan) => { setBadgePlan(plan); setHosting('cloud') } }} />
        {error && <p role='alert' className='text-sm text-destructive'>{error}</p>}</>
    } else if (!localHosting && badgePlan) {
      content = <><PlanPaymentDraft plan={badgePlan} />{buildPreview}</>
    }
    if (step === 'Plan' || showLocal) {
      progressAction = <CoastMotionControl paused={motionPaused} onToggle={() => setMotionPaused((paused) => !paused)} />
    }
    return (
      <AgentSetup step={step} title={setupTitle} name={agentName} profile={{ options, change: changeOptions, imageDraft }} editor={editor}
        badgePlan={badgePlan} localHosting={localHosting} nameEditor={nameEditor}
        progressAction={progressAction}
        onPlanBack={step === 'Plan' ? backToName : step === 'Pay' ? backToHosting : undefined}
        stepNavigation={{ furthest: furthestStep, select: jumpToStep }}>
        {content}
        {inlineLocal && <div hidden={!showLocal}>
          <LocalSetupDraft embedded animateArt={showLocal && !motionPaused} account={account} accountPicker={accountPicker} canPair={Boolean(account)} onBack={backToHosting} onPaired={buildPreview} />
        </div>}
      </AgentSetup>
    )
  }
  if (step === 'Plan' && !products.error) {
    const selection = planBadgeStyle() ? { plan: badgePlan, select: setBadgePlan } : undefined
    return (
      <AgentSetup step='Plan' title='Choose a plan' name={agentName} actions={actions} onPlanBack={backToName} badgePlan={badgePlan}>
        <PlanDraft localAction={actions} onBack={backToName} selection={selection} />
      </AgentSetup>
    )
  }
  return (
    <AgentSetup`)
}

function buildCatalogReader() {
  const entry = 'virtual:openclaw-discovery'
  return build({
    root: openclaw,
    configFile: false,
    publicDir: false,
    ssr: { noExternal: true },
    build: {
      ssr: true,
      outDir: resolve(__dirname, 'openclaw-discovery-dist'),
      emptyOutDir: true,
      rollupOptions: { input: entry, external: isBuiltin, output: { entryFileNames: 'catalog.mjs' } },
    },
    plugins: [{
      name: 'openclaw-discovery',
      resolveId(id) { if (id === entry) return '\0' + entry },
      transform(source, id) {
        if (!id.endsWith('/src/infra/net/undici-dispatcher-options.ts')) return
        // Keep the upstream lazy require relative to OpenClaw's installed dependencies.
        const origin = pathToFileURL(resolve(openclaw, 'package.json')).href
        return rewrite(source, 'const requireUndici = createRequire(import.meta.url);',
          `const requireUndici = createRequire(new URL(${JSON.stringify(origin)}));`)
      },
      load(id) {
        if (id !== '\0' + entry) return
        return [
          "export { searchClawHubSkillsPage } from '/src/infra/clawhub-skills.ts'",
          "export { parse as parseManifestYaml } from 'yaml'",
          "export { fetchClawHubSkillCategories } from '/src/infra/clawhub-skill-categories.ts'",
          "export { fetchClawHubPluginCatalog, fetchClawHubPluginOverview } from '/src/infra/clawhub-plugin-catalog.ts'",
        ].join('\n')
      },
    }],
  }).then(() => copyFileSync(resolve(openclaw, 'LICENSE'), resolve(__dirname, 'openclaw-discovery-dist/LICENSE')))
}

process.chdir(ui)
Promise.all([buildCatalogReader(), build({
  root: ui,
  configFile: resolve(ui, 'vite.config.ts'),
  build: { outDir: resolve(__dirname, 'plan-draft-dist'), emptyOutDir: true },
  plugins: [{
    name: 'local-plan-draft',
    enforce: 'pre',
    resolveId(id, importer) {
      if(id==='arc-console-inbox')return resolve(ui,'src/console-inbox.tsx').replaceAll('\\','/')
      if (id==='sonner' && importer?.includes('/src/') && !importer.includes('/node_modules/') && !importer.endsWith('/console-notify.tsx') && !importer.endsWith('/ui/sonner.tsx'))
        return resolve(ui,'src/console-notify.tsx').replaceAll('\\','/')
      if (id === 'arc-card-metadata') return metadataPath
      if (id === 'arc-preview-build-card') return resolve(ui, 'src/features/onboarding/preview-build-card.tsx').replaceAll('\\', '/')
      if (id === './computer-setup-prompt' && importer?.endsWith('/connect-computer.tsx')) {
        return resolve(ui, 'src/features/onboarding/computer-setup-prompt.ts').replaceAll('\\', '/')
      }
      if (importer?.includes('/features/onboarding/') && /^\.\/coast-(art|motion|plan-art)$/.test(id)) {
        const extension = id === './coast-art' ? '.tsx' : '.ts'
        return resolve(ui, 'src/features/onboarding', id + extension).replaceAll('\\', '/')
      }
    },
    load(id) {
      if(id.endsWith('/src/console-notify.tsx')||id.endsWith('/src/console-inbox.tsx'))return readFileSync(resolve(__dirname,id.split('/').pop()),'utf8')
      if (/\/preview-build-card(?:\.tsx)?$/.test(id)) {
        // Inline the stock animated SVG so Home can inherit the console accent.
        const lobster = readFileSync(resolve(openclaw, 'ui/public/favicon.svg'), 'utf8')
          .replace(/<!--[^]*?-->/g, '')
          .replace('<svg ', '<svg width="108" height="108" role="img" aria-label="OpenClaw lobster" ')
          .replaceAll('lobster-gradient', 'home-lobster-gradient')
          .replaceAll('stop-color', 'stopColor').replaceAll('stroke-width', 'strokeWidth').replaceAll('stroke-linecap', 'strokeLinecap')
          .replaceAll('#ff4d4d', 'var(--primary)')
          .replaceAll('#991b1b', 'color-mix(in srgb, var(--primary) 72%, black)')
        return readFileSync(resolve(__dirname, 'agent-build-card.tsx'), 'utf8') + '\nfunction HomeLobster() { return (' + lobster + ') }'
      }
      if (computerSources.has(id)) {
        const source = computerSources.get(id)
        return id.endsWith('/connect-computer.tsx') ? computerPreview(source) : source
      }
      if (id.endsWith('/styles/index.css')) return readFileSync(id, 'utf8') + '\n' + style +
        '\n@source inline(' + JSON.stringify([...new Set(computerClasses)].join(' ')) + ');\n'
      const coast = id.match(/\/features\/onboarding\/(coast-(?:art|motion|plan-art)\.tsx?)$/)
      if (coast) return readFileSync(resolve(__dirname, coast[1]), 'utf8')
      const [filename] = id.split('?')
      if (filename.endsWith('/routes/_authenticated/billing.tsx')) {
        return `import { createFileRoute, redirect } from '@tanstack/react-router'
export const Route = createFileRoute('/_authenticated/billing')({
  beforeLoad: () => { throw redirect({ to: '/usage', search: {view:'billing'}, replace:true }) }
})`
      }
      if (filename.endsWith('/routes/_authenticated/usage.tsx')) {
        return readFileSync(resolve(__dirname, 'usage-page.tsx'), 'utf8')
      }
      if (filename.endsWith('/routes/_authenticated/support.tsx')) {
        return readFileSync(resolve(__dirname, 'support-page.tsx'), 'utf8')
      }
      if (filename.endsWith('/routes/_authenticated/team.tsx')) {
        return readFileSync(resolve(__dirname, 'people-page.tsx'), 'utf8')
      }
      if (filename.endsWith('/routes/_authenticated/create-agent.tsx')) {
        return createAgentRoute(readFileSync(filename, 'utf8').replace(/\r\n/g, '\n'))
      }
    },
    transform(source, id) {
      const code = source.replace(/\r\n/g, '\n')
      if(id.endsWith('/routes/__root.tsx'))return code.replace('<Toaster duration={5000} />','<Toaster position="top-center" visibleToasts={3} closeButton duration={6000} />')
      if (id.endsWith('/features/usage/index.tsx')) {
        return code.replace('function UsageView(', 'export function UsageView(')
      }
      if (id.endsWith('/routeTree.gen.ts')) {
        return "import { createRoute } from '@tanstack/react-router'\nimport { SettingsAccount, SettingsNotifications } from '@/features/settings/general'\nimport { CustomizePage, SystemsPage } from '@/features/onboarding/agent-setup'\n" +
          rewrite(code.replaceAll("'/team'", "'/people'").replaceAll("'/_authenticated/team'", "'/_authenticated/people'")
            .replace('    AuthenticatedSettingsGeneralRoute: AuthenticatedSettingsGeneralRoute,', `    AuthenticatedSettingsGeneralRoute: AuthenticatedSettingsGeneralRoute,
    AccountRoute: createRoute({ getParentRoute: () => AuthenticatedSettingsRouteRoute, path: 'account', component: SettingsAccount }),
    NotificationsRoute: createRoute({ getParentRoute: () => AuthenticatedSettingsRouteRoute, path: 'notifications', component: SettingsNotifications }),`), '  AuthenticatedAgentsRoute: AuthenticatedAgentsRoute,', `  AuthenticatedAgentsRoute: AuthenticatedAgentsRoute,
  SystemsRoute: createRoute({ getParentRoute: () => AuthenticatedRouteRoute, path: 'systems', component: SystemsPage }),
  CustomizeRoute: createRoute({ getParentRoute: () => AuthenticatedRouteRoute, path: 'customize', component: CustomizePage }),`)
      }
      if (id.endsWith('/features/settings/general/index.tsx')) {
        return code.replace('export function SettingsGeneral()', 'function LiveGeneral()') + '\n' + readFileSync(resolve(__dirname, 'personal-settings.tsx'), 'utf8')
      }
      if (id.endsWith('/features/settings/components/account.tsx')) {
        return rewrite(code, 'export function AccountPage({', 'export function AccountPage({\n  footer,')
          .replace('  children: (a: MeAccount)', '  footer?: React.ReactNode\n  children: (a: MeAccount)')
          .replace('</ContentSection>', '  {footer}\n    </ContentSection>')
      }
      if (id.endsWith('/routes/_authenticated/settings/security.tsx')) {
        return rewrite(code,'validateSearch: validateDone,', "validateSearch: search => ({...validateDone(search), view: typeof search.view === 'string' ? search.view : undefined}),")
      }
      if (id.endsWith('/features/settings/security/index.tsx')) {
        return "import { SupportAccess } from '../agents/support-access'\nimport { SettingsCard } from '../components/content-section'\n" +
          rewrite(code, "<AccountPage title='Security'", "<AccountPage title='Security' footer={<SettingsCard><SupportAccess /></SettingsCard>}")
            .replace('export function SettingsSecurity()', 'function LiveSecurity()')
            .replaceAll('rounded-lg border bg-card', 'rounded-lg border console-panel')
          + '\n' + readFileSync(resolve(__dirname,'security-page.tsx'),'utf8')
      }
      const retiredSetting = id.match(/\/routes\/_authenticated\/settings\/(agents|integrations)\.tsx$/)?.[1]
      if (retiredSetting) {
        return `import { createFileRoute, redirect } from '@tanstack/react-router'
export const Route = createFileRoute('/_authenticated/settings/${retiredSetting}')({
  beforeLoad: () => { throw redirect({ to: '/settings/${retiredSetting === 'agents' ? 'security' : 'general'}', replace: true }) },
})`
      }
      if (id.includes('/features/settings/') || id.endsWith('/features/team/index.tsx') || id.endsWith('/features/support/index.tsx')) {
        if (code.includes('rounded-lg border bg-card')) return code.replaceAll('rounded-lg border bg-card', 'rounded-lg border console-panel')
      }
      if (id.endsWith('/features/staff/account-workspace.tsx')) {
        return code.replaceAll('rounded-lg border bg-background', 'rounded-lg border console-panel')
      }
      if (id.endsWith('/components/layout/section-sidebar.tsx')) {
        return "import { useEffect, useRef } from 'react'\nimport { useNavigate } from '@tanstack/react-router'\nimport { SettingsLogout, SettingsSignOutDialog } from './settings-menu'\n" + code
          .replace('export function SectionSidebar() {', 'export function SectionSidebar() { return <><SettingsSignOutDialog/><SectionPanel/></> }\nfunction SectionPanel() {')
          .replace('const section = useSection()', `const current = useSection()
  const navigate = useNavigate()
  const [previewSettings, showSettings] = useState(false)
  const section = previewSettings ? sectionOf('/settings/general') : current`)
          .replace(/  if \(!section\) return null\s+if \(!open\)[^]*?    <nav\s+aria-label=\{section.title\}/, `  const [peek, setPeek] = useState(false)
  const timer = useRef<number>()
  const hold = () => window.clearTimeout(timer.current)
  const leave = () => {
    hold()
    timer.current = window.setTimeout(() => { setPeek(false); showSettings(false) }, 180)
  }
  useEffect(() => {
    setPeek(false)
    showSettings(false)
    const reveal = () => { hold(); if (!open) setPeek(true) }
    const settings = () => {
      if ((current && open) || document.querySelector('.oc-workspace:is([data-compact="false"],[data-peek="true"]) > aside')) return
      hold()
      showSettings(current?.title !== 'Settings')
      setPeek(true)
    }
    const pin = () => { hold(); showSettings(false); setPeek(false); setOpen(true) }
    window.addEventListener('settings-peek', settings)
    window.addEventListener('section-peek', reveal)
    window.addEventListener('section-leave', leave)
    window.addEventListener('section-open', pin)
    return () => {
      hold()
      window.removeEventListener('settings-peek', settings)
      window.removeEventListener('section-peek', reveal)
      window.removeEventListener('section-leave', leave)
      window.removeEventListener('section-open', pin)
    }
  }, [current, open])
  if (!section || (!open && !peek)) return null
  return (
    <div className="section-anchor" data-peek={!open || previewSettings}>
    <nav onPointerEnter={hold} onPointerLeave={leave}
      onClick={event => { if (event.target.closest('a')) { hold(); setOpen(true); setPeek(false); showSettings(false) } }}
      onKeyDown={event => { if (event.key === 'Escape') { setPeek(false); showSettings(false) } }}
      aria-label={section.title}`)
          .replace("className='my-2 hidden", "className='console-section-sidebar hidden")
          .replace('label={`Hide ${section.title}`}', "label={(open && !previewSettings ? 'Hide ' : 'Pin ') + section.title}")
          .replace('onClick={() => setOpen(false)}', "onClick={() => { hold(); setPeek(false); setOpen(previewSettings || !open); if(previewSettings) navigate({to:'/settings/general'}); showSettings(false) }}")
          .replaceAll('</nav>', "{section.title==='Settings' && <SettingsLogout/>}</nav>")
          .replace('</nav>', '</nav></div>')
      }
      if (id.endsWith('/components/layout/settings-menu.tsx')) {
        return `import { useEffect, useState } from 'react'
import { Link } from '@tanstack/react-router'
import { Bell, LogOut, Settings } from 'lucide-react'
import { useMe } from '@/lib/api'
import { SidebarMenuButton, SidebarMenuItem, useSidebar } from '@/components/ui/sidebar'
import { SignOutDialog } from './sign-out-dialog'

export function SettingsSignOutDialog(){
  const {data:me}=useMe()
  const [signingOut,setSigningOut]=useState(false)
  useEffect(()=>{
    const confirm=()=>setSigningOut(true)
    window.addEventListener('settings-logout',confirm)
    return ()=>window.removeEventListener('settings-logout',confirm)
  },[])
  return <SignOutDialog open={signingOut} onOpenChange={setSigningOut} who={me?.email||me?.name||''}/>
}

export function SettingsMenu({active}:{active:boolean}) {
  const {setOpenMobile} = useSidebar()
  return <SidebarMenuItem>
    <SidebarMenuButton asChild isActive={active} aria-label="Settings"
      onPointerEnter={e=>{if(e.pointerType==='mouse') window.dispatchEvent(new Event('settings-peek'))}}
      onPointerLeave={()=>window.dispatchEvent(new Event('section-leave'))}>
      <Link to="/settings/general" onClick={e=>{
        if(active && !e.metaKey && !e.ctrlKey) e.preventDefault()
        window.dispatchEvent(new Event('section-open'))
        setOpenMobile(false)
      }}><Settings/><span>Settings</span></Link>
    </SidebarMenuButton>
  </SidebarMenuItem>
}

export function SettingsLogout(){
  return <button type="button" className="flex h-8 items-center gap-2 rounded-md px-2 text-sm whitespace-nowrap hover:bg-sidebar-accent md:mt-auto"
      onClick={()=>window.dispatchEvent(new Event('settings-logout'))}>
      <LogOut className="size-4"/>Log out
    </button>
}
export {NotificationsButton} from 'arc-console-inbox'
`
      }
      if (id.endsWith('/components/layout/nav-group.tsx')) {
        return rewrite(code, '  const { setOpenMobile } = useSidebar()\n  return (\n    <SidebarMenuItem>', `  const { setOpenMobile } = useSidebar()
  if (item.url === '/staff' && checkIsActive(href, item)) {
    return <SidebarMenuItem>
      <SidebarMenuButton asChild isActive tooltip={item.title}
        onPointerEnter={e => { if (e.pointerType === 'mouse') window.dispatchEvent(new Event('section-peek')) }}
        onPointerLeave={() => window.dispatchEvent(new Event('section-leave'))}>
        <Link to={item.url} onClick={() => { window.dispatchEvent(new Event('section-open')); setOpenMobile(false) }}>
          {item.icon && <item.icon />}<span>{item.title}</span>
        </Link>
      </SidebarMenuButton>
    </SidebarMenuItem>
  }
  if (['/people','/support','/usage'].includes(item.url) && href.split('?')[0] === item.url) {
    const section = item.url.slice(1)
    return <SidebarMenuItem>
      <SidebarMenuButton isActive tooltip={item.title} aria-controls={section+'-sidebar'}
        onPointerEnter={e => { if (e.pointerType === 'mouse') window.dispatchEvent(new Event(section+'-peek')) }}
        onPointerLeave={() => window.dispatchEvent(new Event(section+'-leave'))}
        onClick={() => { window.dispatchEvent(new Event(section+'-open')); setOpenMobile(false) }}>
        {item.icon && <item.icon />}<span>{item.title}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  }
  if (item.url === '/customize' && href.split('?')[0] === '/customize') {
    return <SidebarMenuItem>
      <SidebarMenuButton isActive tooltip="Customize" aria-controls="customize-sidebar"
        onPointerEnter={e => { if (e.pointerType === 'mouse') window.dispatchEvent(new Event('customize-peek')) }}
        onPointerLeave={() => window.dispatchEvent(new Event('customize-leave'))}
        onClick={() => {
          window.dispatchEvent(new Event('customize-open'))
          setOpenMobile(false)
        }}>
        {item.icon && <item.icon />}<span>Customize</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  }
  return (
    <SidebarMenuItem>`)
      }
      if (id.endsWith('/components/layout/data/sidebar-data.ts')) {
        const team = "{ title: 'Team', url: '/team', icon: Users },"
        const sidebar = rewrite(code, "{ title: 'Agents', url: '/settings/agents', icon: Bot },", '')

          .replace('  SlidersHorizontal,','  SlidersHorizontal, UserRound,')
          .replace("icon: SlidersHorizontal },", "icon: SlidersHorizontal },\n        { title: 'Account', url: '/settings/account', icon: UserRound },")
          .replace("title: 'Appearance', url: '/settings/appearance'", "title: 'Notifications', url: '/settings/notifications', icon: Bell },\n        { title: 'Appearance', url: '/settings/appearance'")
          .replace("title: 'Security', url: '/settings/security'", "title: 'Security and login', url: '/settings/security'")
          .replace("{ title: 'Integrations', url: '/settings/integrations', icon: Plug },", '')
          .replace(team, '').replaceAll(", '/team']", "]")
          .replace("paths: ['/settings', '/usage', '/billing']", "paths: ['/settings']")
          .replace("{ title: 'Usage', url: '/usage', icon: BarChart3 },", '')
          .replace("{ title: 'Billing', url: '/billing', icon: CreditCard },", '')
          .replace("title: 'Usage',", "title: 'Usage & Billing',")
          .replace("match: ['/usage', '/billing']", "match: ['/usage']")
          .replace('  BarChart3,', '  BarChart3, LifeBuoy,')
          .replace('// Usage keeps', "{ title: 'Support', url: '/support', icon: LifeBuoy },\n        // Usage keeps")
        const agents = "{ title: 'Agents', url: '/agents', icon: Bot },"
        return "import { Grid2x2Plus, Server as SystemsIcon } from 'lucide-react'\n" + rewrite(sidebar, agents, agents + "\n        { title: 'Customize', url: '/customize', icon: Grid2x2Plus },\n        { title: 'Systems', url: '/systems', icon: SystemsIcon },\n        { title: 'People', url: '/people', icon: Users },")
      }
      if (id.endsWith('/features/claws/index.tsx')) {
        return 'import { PreviewAgents, useAgentBuilds } from "arc-preview-build-card"\n' +
          code.replace('const query = useClaws()', 'const query = useClaws()\n  const builds = useAgentBuilds()')
            .replace(/const VIEW_KEY[\s\S]*?\n\}\n/, '')
            .replace('const [view, setView] = useState<View>(savedView)', "const view = 'cards' as const")
            .replace(/  function pick\(v: string\)[\s\S]*?\n  \}/, '')
            .replace(/<Tabs value=\{view\}[\s\S]*?<\/Tabs>/, '')
            .replace(/function ViewTab\([\s\S]*?\n\}\n/, '')
            .replace('<QueryView query={query}', `{builds.isError && <p role="status">Build status is unavailable.</p>}
      <PreviewAgents search={search} builds={builds.data ?? []} />
      <QueryView query={query}`)
            .replace('{(claws) => (', '{(claws) => !claws.length ? null : (')
      }
      if (id.endsWith('/features/home/index.tsx')) {
        return 'import { examples, recentAgentId, rememberAgent, HomePortrait } from "arc-preview-build-card"\n' +
          rewrite(code, "  const claw: Claw | undefined =\n    claws?.find((c) => c.status === 'online') ?? claws?.[0]", `
  const recent = recentAgentId()
  const available = claws?.filter(c => !c.archive || c.archive === 'available')
  const visited = available?.find(c => c.name === recent)
  const claw = visited ?? available?.find(c => c.status === 'online') ?? available?.[0]
  const example = claws?.length === 0 && examples.find(e => 'example-' + e.name.toLowerCase() === recent)
  let title = example?.name
  if (example) {
    try { title = JSON.parse(localStorage.getItem('preview-agent-names') || '{}')[example.name] || example.name } catch {}
  }`)
          .replaceAll("'/team'", "'/people'").replace('Invite your team','People').replace('Every member can use every agent.', 'View members and agent access.')
          .replace("to?: '/usage'", "to?: '/usage' | '/people'")
          .replace(/function WideRow\([^]*?to=\{to\}/, row => row + "\n      search={to === '/people' ? { view: 'activity' } : {}}")
          .replace('glyph={GLYPHS.activity}', "to='/people' glyph={GLYPHS.activity}")
          .replace(/title='Activity'\s+tag=\{[^]*?text='What each agent did, and who changed what\.'/,"title='Activity' text='View recent sessions and current work.'")
          .replace(/picture=\{\s*<span className='text-primary\/40'>[^]*?<\/span>\s*\}/, 'picture={<HomePortrait id={example ? recent : undefined} palette={example?.palette} />}')
          .replace("title='No agent yet'", "title={title || 'No agent yet'}")
          .replace("to='/create-agent'\n            className", "to={example ? '/agents' : '/create-agent'} search={example ? {previewAgent:recent} : {}}\n            className")
          .replace('            Create agent\n', "            {example ? 'Open agent' : 'Create agent'}\n")
          .replace(/picture=\{\s*<span className='text-primary'>[^]*?<\/span>\s*\}/, 'picture={<HomePortrait id={visited?.name} palette={visited?.appearance?.palette} />}')
          .replace('href={claw.url}', 'href={claw.url} onClick={() => rememberAgent(claw.name)}')
      }
      if (id.endsWith('/features/claws/claw-card.tsx')) {
        return 'import { LobsterPortrait, AvatarPicker, rememberAgent, reportedHealth } from "arc-preview-build-card"\n' + code.replace("const picture = useAgentPicture()", "const picture = 'lobsterdex' as const")
          .replace('canRename={canRename}', 'canRename={canRename && reportedHealth(claw)==="online"}')
          .replace('<DropdownMenuItem onSelect={() => setAvatarOpen(true)}>', '<DropdownMenuItem disabled={reportedHealth(claw)!=="online"} onSelect={() => setAvatarOpen(true)}>')
          .replace('open={avatarOpen}', 'open={avatarOpen && reportedHealth(claw)==="online"}')
          .replace('href={claw.url}', 'href={claw.url} onClick={() => rememberAgent(claw.name)}')
          .replace("className='absolute inset-0'", "className='absolute inset-0 pointer-events-none [&_button]:pointer-events-auto'")
          .replace(/<AgentAvatar claw=\{claw\} className=\{row \? 'size-14' : 'size-24'\} \/>/, '<LobsterPortrait id={claw.name} fallback={agentPalette(claw).id} />')
          .replace(/<MascotPicker\s+claw=\{claw\}/, '<AvatarPicker id={claw.name} fallback={agentPalette(claw).id}')
          .replace('Change avatar', 'Avatar')
      }
      if (id.endsWith('/features/settings/index.tsx')) return rewrite(code, 'mx-auto flex w-full max-w-3xl', 'console-settings mx-auto flex w-full')
      if (id.endsWith('/components/page.tsx')) return page(code)
      if (id.endsWith('/features/onboarding/agent-setup.tsx')) return setup(code)
      if (id.endsWith('/features/onboarding/buy-box.tsx')) return buy(code)
    },
  }],
})]).then(() => {
  copyFileSync(resolve(__dirname,'sample-invoices.zip'),resolve(__dirname,'plan-draft-dist/sample-invoices.zip'))
  for (const month of ['Oct','Nov','Dec']) {
    const file = 'sample-invoice-' + month + '.pdf'
    copyFileSync(resolve(__dirname,file),resolve(__dirname,'plan-draft-dist',file))
  }
  copyFileSync(resolve(__dirname, 'plan-layouts.html'), resolve(__dirname, 'plan-draft-dist/plan-layouts.html'))
  for (const photo of ['forest','mountain','water','pines'])
    copyFileSync(resolve(ui, '../ansible/roles/openclaw-gateway/files/desktop/wallpapers', photo+'.jpg'), resolve(__dirname, 'plan-draft-dist', photo+'.jpg'))
  copyFileSync(resolve(openclaw, 'ui/public/favicon.svg'), resolve(__dirname, 'plan-draft-dist/openclaw-lobster.svg'))
  require('node:fs').mkdirSync(resolve(__dirname, 'plan-draft-dist/plugin-icons'), { recursive: true })
  for (const plugin of boxPlugins) if (plugin.iconFile) copyFileSync(plugin.iconFile, resolve(__dirname, 'plan-draft-dist/plugin-icons', plugin.id + '.png'))
  cpSync(resolve(__dirname, 'profile-images'), resolve(__dirname, 'plan-draft-dist/profile-images'), { recursive: true })
}).catch((error) => {
  process.stderr.write(String(error.stack || error) + '\n')
  process.exitCode = 1
})
