export type ProfileIdentity = { creature: string; vibe: string; emoji: string; summary: string }
type ProfileSpokenVoice = typeof profileSpokenVoices[number]['id']
export type ProfileValues = {
  name: string
  avatar?: ProfileImage
  soul: string
  identity: ProfileIdentity
  voice: ProfileSpokenVoice | ''
  source?: { ref: string; version: string; includes?: string[]; soulEdited?: boolean }
  customize?: ProfileCustomization
}
export type ProfileDependency = { kind: 'skill' | 'plugin'; ref: string; version: string; label: string; summary?: string; icon?: string }
type ProfileCustomization = { tools: ProfileDependency[]; sandboxAll: boolean }
const emptyCustomization: ProfileCustomization = { tools: [], sandboxAll: false }
export type ProfileSuggestion = ProfileValues & { id: string }

export function changedProfileFields(values: ProfileValues, original?: ProfileValues) {
  return {
    name: values.name !== (original?.name ?? ''),
    avatar: values.avatar?.id !== original?.avatar?.id,
    identity: values.identity.creature !== (original?.identity.creature ?? ''),
    soul: values.soul !== (original?.soul ?? ''),
    voice: values.voice !== (original?.voice ?? ''),
    source: values.source?.ref !== original?.source?.ref || values.source?.version !== original?.source?.version,
    customize: JSON.stringify(values.customize ?? emptyCustomization) !== JSON.stringify(original?.customize ?? emptyCustomization),
  }
}

const profileSouls = [
  { label: 'Calm guide', summary: 'Gives you one clear step at a time.', example: 'Let’s take it one step at a time. What needs to happen first?', text: 'Keep a steady, friendly tone. Lead with one useful next step and offer more detail when it helps.' },
  { label: 'Curious friend', summary: 'Explains why things work and makes room for a little fun.', example: 'What part feels hardest? I bet there’s a clue in there.', text: 'Speak with quiet curiosity. Explain why a choice matters, and use a little wit when the moment is right.' },
  { label: 'Straight talk', summary: 'Gives the answer first and keeps it short.', example: 'Pick the most urgent task. Move the rest to tomorrow.', text: 'Be quick and direct. Give the decision first, then the shortest useful reason. Stay calm when things break.' },
  { label: 'Upbeat coach', summary: 'Cheers you on and shows you how with examples.', example: 'You’ve got this. Pick one ten-minute task and call it your first win.', text: 'Stay practical and upbeat. Give examples that make the choice easier to see.' },
  { label: 'Careful eye', summary: 'Spots small details and tells you when it’s unsure.', example: 'Before we pick a task, let’s check what’s due and what we still need.', text: 'Speak plainly and pay attention to detail. Flag uncertainty early and keep the pace relaxed.' },
  { label: 'Kind helper', summary: 'Helps you get unstuck with one small thing to try.', example: 'That sounds like a lot. Let’s pick one small thing we can do together.', text: 'Be warm and brief. When someone is stuck, offer one small thing they can try right away.' },
]
const profileCharacters: ProfileIdentity[] = [
  { creature: 'Harbor keeper', vibe: 'Steady and kind', emoji: '🦀', summary: 'A friendly crab who keeps watch and helps you find your way.' },
  { creature: 'Lantern fox', vibe: 'Curious and clever', emoji: '🦊', summary: 'A clever fox who carries a light and likes to look around corners.' },
  { creature: 'Arcade pilot', vibe: 'Quick and bold', emoji: '🏁', summary: 'A racing pilot who likes a challenge and stays cool under pressure.' },
  { creature: 'Compass octopus', vibe: 'Patient explorer', emoji: '🐙', summary: 'A patient octopus who loves maps and takes time to find a route.' },
  { creature: 'Beacon robot', vibe: 'Clear and cheerful', emoji: '🤖', summary: 'A small robot who lights dark paths and loves to fix things.' },
  { creature: 'Star mapper', vibe: 'Curious and calm', emoji: '✨', summary: 'A quiet stargazer who notices things others miss.' },
]
const starterPortraits = ['harbor-crab', 'copper-woodcut', 'arcade-plasma']

function soulChoice(soul: string) {
  return profileSouls.find(({ text }) => text === soul)
}

function spokenVoice(voice: ProfileValues['voice']) {
  return profileSpokenVoices.find(({ id }) => id === voice) ?? profileSpokenVoices[0]
}

function starterAvatar(asset: string): ProfileImage {
  return { id: `starter-${asset}`, card: `/profile-images/${asset}-card.webp`,
    thumbnail: `/profile-images/${asset}-small.webp`, openClaw: `/profile-images/${asset}-openclaw.png` }
}

export function initialProfileSuggestions() {
  const names = ['Barnacle', 'Veyra', 'HexRush']
  return starterPortraits.map((portrait, index): ProfileSuggestion => ({
    id: `preset-${portrait}`,
    name: names[index],
    avatar: starterAvatar(portrait),
    identity: profileCharacters[index],
    soul: profileSouls[index].text,
    voice: profileSpokenVoices[index].id,
  }))
}

const savedProfileKey = (draft: string) => `agent-profile-preview:${draft}`

type SavedProfileDraft = {
  values: ProfileValues
  selected?: ProfileSuggestion
}

export function loadProfileDraft(draft?: string): SavedProfileDraft | undefined {
  if (!draft) return
  try {
    const saved = sessionStorage.getItem(savedProfileKey(draft))
    return saved ? JSON.parse(saved) : undefined
  } catch {
    return undefined
  }
}

export function saveProfileDraft(draft: string, profile: SavedProfileDraft) {
  const template = profile.values.name ? profileTemplate(draft, profile.values) : undefined
  try {
    sessionStorage.setItem(savedProfileKey(draft), JSON.stringify({ ...profile, template }))
  } catch {
    // The account library still holds the saved template if browser storage is full.
  }
}

type SavedAgentTemplate = { id: string; profile: ProfileValues }

export async function profileTemplateLibrary(account: string, profile?: ProfileValues) {
  const response = await fetch(`/api/accounts/${account}/agent-templates`, profile && {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ profile }),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error)
  return data as { id?: string; templates?: SavedAgentTemplate[] }
}

export function ProfileSetupBuild({ account, draft, profile }: { account?: string; draft: string; profile: ProfileValues }) {
  return profile.source && account ? <NativeTemplateBuild key={profile.source.ref + '@' + profile.source.version} account={account} draft={draft} profile={profile} /> :
    <ProfileDraftBuild draft={draft} profile={profile} />
}

function ProfileDraftBuild({ draft, profile }: { draft: string; profile: ProfileValues }) {
  const [result, setResult] = useState<{ id?: string; error?: string }>()
  const [busy, setBusy] = useState(false)
  const chosenVoice = spokenVoice(profile.voice)

  async function build() {
    setBusy(true)
    setResult(undefined)
    try {
      const response = await fetch('/api/preview/profile-build', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ draft, profile: { ...profile, name: profile.name.trim() } }),
      })
      const data = await response.json()
      if (!response.ok || data.fields?.['agent.voice'] !== chosenVoice.speakerVoice) {
        setResult({ error: data.error || 'Could not save this voice.' })
        return
      }
      setResult({ id: data.id })
    } catch {
      setResult({ error: 'Could not reach the local build.' })
    } finally {
      setBusy(false)
    }
  }

  return <div className='mt-4 grid justify-items-center gap-2'>
    <Button type='button' size='sm' variant='outline' disabled={busy} onClick={() => void build()}>
      {busy ? 'Building…' : 'Build local preview'}
    </Button>
    {result?.id && <p role='status' className='text-xs text-muted-foreground'>Voice set to {chosenVoice.label}.</p>}
    {result?.error && <p role='alert' className='text-xs text-destructive'>{result.error}</p>}
  </div>
}

export type ProfileCreator = {
  values: ProfileValues
  message: string
  saving: boolean
  save: () => void
  editSoul: (soul: string) => void
  editVoice: (voice: ProfileSpokenVoice) => void
  customize: (value: ProfileCustomization) => void
  viewTools?: (trigger: HTMLButtonElement) => void
}

function ProfileCreatorControls({ creator, nameField }: { creator: ProfileCreator; nameField: React.ReactNode }) {
  const { values } = creator
  return <div className='profile-creator-controls'>
    <div className='profile-properties' role='group' aria-label='Profile settings'>
      {nameField}
      <details className='profile-section'>
        <summary><span>Character</span><span>{values.identity.creature}</span><ChevronRight aria-hidden /></summary>
        <div className='profile-character-preview'>
          {values.identity.emoji && <span className='profile-preview-icon' aria-hidden>{values.identity.emoji}</span>}
          <p>{values.identity.summary}</p>
        </div>
      </details>
      <details className='profile-section'>
        <summary><span>Soul</span><span>{soulChoice(values.soul)?.label ?? (values.source && !values.source.soulEdited ? 'From template' : 'Custom')}</span><ChevronRight aria-hidden /></summary>
        <label className='profile-section-body'>
          <span>How your agent acts and talks</span>
          <textarea aria-label='Soul' rows={5} maxLength={values.source ? 32000 : 1000} value={values.soul}
            onChange={(event) => creator.editSoul(event.currentTarget.value)} />
        </label>
      </details>
      <details className='profile-section'>
        <summary><span>Spoken voice</span><span>{spokenVoice(values.voice).label}</span><ChevronRight aria-hidden /></summary>
        <div className='profile-section-body'><ProfileVoicePicker creator={creator} /></div>
      </details>
    </div>
    <ProfileToolsSummary creator={creator} />
  </div>
}

function ProfileVoicePicker({ creator }: { creator: ProfileCreator }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [playing, setPlaying] = useState<ProfileSpokenVoice>()
  const [previewError, setPreviewError] = useState(false)
  useEffect(() => {
    const player = audio.current
    return () => player?.pause()
  }, [])
  function play(id: ProfileSpokenVoice) {
    const player = audio.current
    if (!player) return
    player.pause()
    setPreviewError(false)
    if (playing === id) {
      setPlaying(undefined)
      return
    }
    player.src = `/api/preview/voice-sample?voice=${id}`
    setPlaying(id)
    void player.play().catch((error: DOMException) => {
      if (error.name === 'AbortError') return
      setPlaying(undefined)
      setPreviewError(true)
    })
  }
  return (
    <div className='profile-detail-choices' role='group' aria-label='Spoken voice choices'>
      {profileSpokenVoices.map(({ label, summary, id }) => (
        <div className='profile-detail-choice' key={id} data-selected={id === creator.values.voice || undefined}>
          <button className='profile-detail-select' type='button' aria-pressed={id === creator.values.voice} onClick={() => creator.editVoice(id)}>
            <strong>{label}</strong><span>{summary}</span>
          </button>
          <Button type='button' variant='ghost' size='icon' className='profile-voice-play'
            aria-label={`${playing === id ? 'Stop' : 'Play'} ${label} voice`} onClick={() => play(id)}>
            {playing === id ? <Pause aria-hidden /> : <Play aria-hidden />}
          </Button>
        </div>
      ))}
      <span className='profile-save-status'>AI voice</span><audio ref={audio} onEnded={() => setPlaying(undefined)} />
      {previewError && <span role='status' className='profile-save-status'>Could not play the sample.</span>}
    </div>
  )
}
