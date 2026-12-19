export type ProfileImage = { id: string; card: string; thumbnail: string; openClaw: string }
type ProfileImages = {
  images: ProfileImage[]
  selected: string | null
  remaining: number
  limit: number
  error?: string
}

const openClawMark = '/profile-images/openclaw-mark.svg'

export function profileDraftId(account?: string) {
  const key = `profile-image-preview:${account ?? 'new'}`
  const saved = sessionStorage.getItem(key)
  if (saved) return saved
  const id = crypto.randomUUID()
  sessionStorage.setItem(key, id)
  return id
}

export async function previewProfileImages(draft: string, init?: RequestInit) {
  const response = await fetch(`/api/preview/profile-images?${new URLSearchParams({ draft })}`, init)
  return await response.json() as ProfileImages
}

function ProfileAvatar({ image, compact }: { image?: ProfileImage; compact?: boolean }) {
  const portrait = <img className='plan-profile-avatar' src={image ? (compact ? image.thumbnail : image.card) : openClawMark}
    alt='' width={compact ? 32 : 96} height={compact ? 32 : 96} />
  if (!image?.card.includes('/profile-uploads/')) return portrait
  return <picture><source media='(prefers-reduced-motion: reduce)' srcSet={image.openClaw} />{portrait}</picture>
}

type PictureDraft = { id: string; display: string; avatar: string; card?: string }
const maxPictureSize = 2 * 1024 * 1024

async function preparePicture(file: File): Promise<PictureDraft> {
  if (!['image/svg+xml', 'image/jpeg', 'image/png', 'image/apng', 'image/gif', 'image/webp'].includes(file.type)) {
    throw new Error('Choose an SVG, JPG, PNG, GIF or WebP.')
  }
  if (file.size > maxPictureSize) throw new Error('Choose a file under 2 MB.')
  const source = URL.createObjectURL(file)
  try {
    const image = new Image()
    image.src = source
    await image.decode()
    if (!image.naturalWidth || !image.naturalHeight || Math.max(image.naturalWidth, image.naturalHeight) > 4096) {
      throw new Error('Choose a picture up to 4096 pixels wide or tall.')
    }
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 256
    const context = canvas.getContext('2d')
    if (!context) throw Error('Could not read this picture.')
    const scale = 256 / Math.max(image.naturalWidth, image.naturalHeight)
    const width = image.naturalWidth * scale, height = image.naturalHeight * scale
    context.drawImage(image, (256 - width) / 2, (256 - height) / 2, width, height)
    const avatar = canvas.toDataURL('image/png')
    const keepsOriginal = ['image/gif', 'image/webp', 'image/png', 'image/apng'].includes(file.type)
    if (!keepsOriginal) {
      URL.revokeObjectURL(source)
      return { id: crypto.randomUUID(), avatar, display: avatar }
    }
    const card = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result).split(',')[1])
      reader.onerror = reject
      reader.readAsDataURL(file)
    })
    return { id: crypto.randomUUID(), avatar, display: source, card }
  } catch (error) {
    URL.revokeObjectURL(source)
    throw error
  }
}

async function storeProfilePicture(account: string, candidate: PictureDraft): Promise<ProfileImage> {
  const response = await fetch(`/api/accounts/${account}/profile-uploads`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ id: candidate.id, avatar: candidate.avatar.split(',')[1], card: candidate.card }),
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error)
  return data.image
}

async function keepTemplatePicture(account: string, icon: string) {
  const response = await fetch(icon)
  if (!response.ok) throw new Error('Could not load the template picture.')
  const image = await response.blob()
  const candidate = await preparePicture(new File([image], 'clawhub.png', { type: image.type }))
  try {
    return await storeProfilePicture(account, candidate)
  } finally {
    if (candidate.display.startsWith('blob:')) URL.revokeObjectURL(candidate.display)
  }
}

function ProfilePictureUpload({ account, image, name, draft, onUse }: {
  account: string
  image?: ProfileImage
  name?: string
  draft?: string
  onUse: (image: ProfileImage) => void
}) {
  const [open, setOpen] = useState(false)
  const [preview, setPreview] = useState(false)
  const [mode, setMode] = useState<'upload' | 'generate'>('upload')
  const [candidate, setCandidate] = useState<PictureDraft>()
  const [filename, setFilename] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => () => {
    if (candidate?.display.startsWith('blob:')) URL.revokeObjectURL(candidate.display)
  }, [candidate])

  function changeOpen(next: boolean) {
    if (busy) return
    setOpen(next)
    if (!next) {
      setCandidate(undefined)
      setFilename('')
      setMode('upload')
      setPreview(false)
      setError('')
    }
  }

  async function pick(file?: File) {
    if (!file) return
    setBusy(true)
    setError('')
    try {
      setCandidate(await preparePicture(file))
      setFilename(file.name)
      setPreview(true)
    } catch (error) {
      setError(error instanceof Error && error.message.startsWith('Choose') ? error.message : 'Could not read this picture.')
    } finally {
      setBusy(false)
    }
  }

  async function usePicture() {
    if (!candidate || busy) return
    setBusy(true)
    setError('')
    try {
      onUse(await storeProfilePicture(account, candidate))
      setOpen(false)
      setCandidate(undefined)
      setFilename('')
      setPreview(false)
    } catch {
      setError('Could not save this picture. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const display = candidate?.display ?? image?.card ?? openClawMark
  const avatar = candidate?.avatar ?? image?.openClaw ?? openClawMark
  return <Dialog open={open} onOpenChange={changeOpen}>
    <DialogTrigger asChild>
      <button type='button' className='profile-portrait-edit' aria-label='Edit profile picture'>
        <ProfileAvatar image={image} />
        <span aria-hidden><Pencil /></span>
      </button>
    </DialogTrigger>
    <DialogContent className='plan-profile-dialog profile-upload-dialog'>
      <DialogHeader>
        <DialogTitle>Profile picture</DialogTitle>
        <DialogDescription>Upload a picture or describe one to generate.</DialogDescription>
      </DialogHeader>
      {draft && <div className='flex gap-2' role='group' aria-label='Picture source'>
        <Button type='button' size='sm' variant={mode === 'upload' ? 'secondary' : 'ghost'} aria-pressed={mode === 'upload'}
          disabled={busy} onClick={() => setMode('upload')}><Upload aria-hidden /> Upload</Button>
        <Button type='button' size='sm' variant={mode === 'generate' ? 'secondary' : 'ghost'} aria-pressed={mode === 'generate'}
          disabled={busy} onClick={() => setMode('generate')}><WandSparkles aria-hidden /> Generate</Button>
      </div>}
      {mode === 'generate' && draft ? <ProfileImageEditor draft={draft} image={image} embedded onUse={(next) => {
        onUse(next)
        changeOpen(false)
      }} /> : <>
      <input ref={input} type='file' aria-label='Picture file' className='sr-only' tabIndex={-1}
        accept='.svg,.jpg,.jpeg,.png,.apng,.gif,.webp' onChange={(event) => {
          void pick(event.currentTarget.files?.[0])
          event.currentTarget.value = ''
        }} />
      <div className='profile-upload-actions'>
        <Button type='button' variant='outline' disabled={busy} onClick={() => input.current?.click()}><Upload aria-hidden /> Choose file</Button>
        <span className='truncate text-sm text-muted-foreground'>{filename}</span>
        <Button type='button' variant='ghost' aria-pressed={preview} onClick={() => setPreview(!preview)}><Eye aria-hidden /> Preview</Button>
      </div>
      {preview && <div className='profile-upload-previews' role='group' aria-label='Picture previews'>
        <figure>
          <div className='plan-character-portrait'>
            <picture><source media='(prefers-reduced-motion: reduce)' srcSet={avatar} /><img src={display} alt='' /></picture>
            <strong>{name || 'Your agent'}</strong>
          </div>
          <figcaption>Setup card</figcaption>
        </figure>
        <figure>
          <Card className='profile-preview-agent'>
            <div className='profile-preset-art'>
              <picture><source media='(prefers-reduced-motion: reduce)' srcSet={avatar} /><img src={display} alt='' /></picture>
            </div>
            <div className='profile-preset-title'><OpenClawMark outline /><strong>{name || 'Your agent'}</strong></div>
          </Card>
          <figcaption>Arc Forge card</figcaption>
        </figure>
        <figure>
          <div className='profile-preview-round'><img src={avatar} alt='' /></div>
          <figcaption>OpenClaw icon</figcaption>
        </figure>
      </div>}
      {error && <p role='alert' className='text-sm text-destructive'>{error}</p>}
      <DialogFooter>
        <DialogClose asChild><Button type='button' variant='ghost' disabled={busy}>Cancel</Button></DialogClose>
        <Button type='button' disabled={!candidate || busy} onClick={() => void usePicture()}>Use picture</Button>
      </DialogFooter>
      </>}
    </DialogContent>
  </Dialog>
}

function ProfileImageEditor({ draft, image, embedded, onUse }: {
  draft: string
  image?: ProfileImage
  embedded?: boolean
  onUse: (image: ProfileImage) => void
}) {
  const [open, setOpen] = useState(false)
  const [prompt, setPrompt] = useState('')
  const [catalog, setCatalog] = useState<ProfileImages>()
  const [chosen, setChosen] = useState(image?.id)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<{ subject: string; id: string }>(null)
  const canGenerate = !!catalog?.remaining && Boolean(prompt.trim()) && !busy

  useEffect(() => {
    if (!embedded && !open) return
    let active = true
    setError('')
    void previewProfileImages(draft).then((data) => {
      if (!active) return
      if (!Array.isArray(data.images)) throw Error()
      setCatalog(data)
      setChosen(data.images.some(({ id }) => id === image?.id) ? image?.id : data.selected ?? data.images.at(-1)?.id)
    }).catch(() => { if (active) setError('Could not load profile images. Try opening this again.') })
    return () => { active = false }
  }, [draft, embedded, image?.id, open])

  async function generate() {
    if (!canGenerate) return
    const subject = prompt.trim()
    if (request.current?.subject !== subject) request.current = { subject, id: crypto.randomUUID() }
    const requestId = request.current.id
    setBusy(true)
    setError('')
    try {
      const data = await previewProfileImages(draft, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt: subject, requestId }),
      })
      if (Array.isArray(data.images)) setCatalog(data)
      request.current = null
      if (data.error) setError(data.error)
      else setChosen(requestId)
    } catch {
      setError('Could not generate an image. Try again.')
    } finally {
      setBusy(false)
    }
  }

  async function useImage() {
    const candidate = catalog?.images.find(({ id }) => id === chosen)
    if (!candidate || busy) return
    setBusy(true)
    setError('')
    try {
      const data = await previewProfileImages(draft, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ imageId: candidate.id }),
      })
      if (data.selected !== candidate.id) throw Error()
      onUse(candidate)
      setOpen(false)
    } catch {
      setError('Could not save that image. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const controls = <>
        <form className='plan-profile-composer' onSubmit={(event) => { event.preventDefault(); void generate() }}>
          <textarea rows={3} maxLength={600} value={prompt} onChange={(event) => setPrompt(event.target.value)}
            aria-label='Describe your profile picture' placeholder='Describe your profile picture' disabled={catalog?.remaining === 0} />
          <div className='plan-profile-toolbar'>
            <span role='status'>{busy ? 'Working…' : catalog ? `Sample results · ${catalog.remaining} of ${catalog.limit} attempts left` : 'Loading…'}</span>
            <Button type='submit' size='icon' disabled={!canGenerate} aria-label='Generate image' title='Generate image'>
              <ArrowUp aria-hidden />
            </Button>
          </div>
        </form>
        {error && <p role='alert' className='text-sm text-destructive'>{error}</p>}
        {Boolean(catalog?.images.length) && (
          <>
            <fieldset className='plan-profile-choices'>
              <legend className='sr-only'>Generated portraits</legend>
              {catalog?.images.map((candidate, index) => (
                <label key={candidate.id} data-selected={candidate.id === chosen || undefined}>
                  <input type='radio' className='sr-only' name='profile-picture' checked={chosen === candidate.id}
                    aria-label={`Portrait ${index + 1}`} onChange={() => setChosen(candidate.id)} />
                  <img src={candidate.card} alt='' width='96' height='96' />
                </label>
              ))}
            </fieldset>
            <DialogFooter>
              <Button type='button' disabled={!catalog?.images.some(({ id }) => id === chosen) || busy} onClick={() => void useImage()}>Use image</Button>
            </DialogFooter>
          </>
        )}
  </>
  if (embedded) return controls
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild>
      <Button type='button' variant='ghost' size='icon' className='plan-profile-magic' aria-label='Generate profile picture'>
        <WandSparkles aria-hidden />
      </Button>
    </DialogTrigger>
    <DialogContent className='plan-profile-dialog'>
      <DialogHeader><DialogTitle>Profile picture</DialogTitle><DialogDescription>Describe an image, then pick a portrait.</DialogDescription></DialogHeader>
      {controls}
    </DialogContent>
  </Dialog>
}
