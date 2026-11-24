import { Check, CircleUserRound } from 'lucide-react'
import {
  AGENT_PICTURES,
  type AgentPicture,
  type BlobMotion,
  type CardBackground,
  setAgentPicture,
  setBlobMotion,
  setCardBackground,
  useAgentPicture,
  useBlobMotion,
  useCardBackground,
} from '@/lib/agent-picture'
import { type ThemeMode } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { AsciiArt } from '@/components/ascii-art'
import { MASCOTS } from '@/components/mascots'
import { PixelIcon } from '@/components/pixel-icon'

const modes: { value: ThemeMode; label: string }[] = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
]

// Appearance: light or dark mode on the Arc Forge theme, then the agent card
// picture. Both apply at once and stay on this device.
export function AppearanceForm() {
  const { mode, setMode } = useTheme()
  return (
    <div className='grid gap-6'>
      <div className='flex flex-wrap items-center justify-between gap-3'>
        <span id='color-mode' className='text-sm font-medium'>
          Colour mode
        </span>
        <Tabs value={mode} onValueChange={(v) => setMode(v as ThemeMode)}>
          <TabsList aria-labelledby='color-mode'>
            {modes.map((m) => (
              <TabsTrigger key={m.value} value={m.value}>
                {m.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>
      <AgentPictures />
    </div>
  )
}

const pictureNames: Record<AgentPicture, string> = {
  ascii: 'ASCII art',
  pixel: 'Pixel art',
  lobsterdex: 'Lobsterdex',
  openclaw: 'OpenClaw picture',
}

function PicturePreview({ picture }: { picture: AgentPicture }) {
  const drift = useBlobMotion() === 'drift'
  if (picture === 'ascii')
    return (
      <AsciiArt
        seed='arcforge'
        drift={drift}
        cols={30}
        rows={8}
        className='text-[7px] leading-[7px] text-primary/70'
      />
    )
  if (picture === 'pixel')
    return (
      <PixelIcon
        name='lobster'
        rows={MASCOTS.lobster}
        bare
        className='size-12 text-primary'
      />
    )
  if (picture === 'lobsterdex')
    return <img src='/lobsterdex/crimson.svg' alt='' className='size-12' />
  return <CircleUserRound className='size-10 text-muted-foreground' />
}

// The picture on each agent card. The OpenClaw profile picture needs each box
// to report it first, so it is shown but not yet selectable.
function AgentPictures() {
  const picture = useAgentPicture()
  const blobs = useBlobMotion()
  const background = useCardBackground()
  return (
    <div className='grid gap-3'>
      <span id='agent-picture' className='text-sm font-medium'>
        Agent pictures
      </span>
      <div
        role='radiogroup'
        aria-labelledby='agent-picture'
        className='grid grid-cols-2 gap-3 sm:grid-cols-4'
      >
        {AGENT_PICTURES.map((p) => {
          const soon = p === 'openclaw'
          const on = p === picture
          return (
            <button
              key={p}
              type='button'
              role='radio'
              aria-checked={on}
              disabled={soon}
              onClick={() => setAgentPicture(p)}
              className={cn(
                'group relative grid gap-2 rounded-xl border p-2 text-start text-sm transition-colors',
                on ? 'border-primary ring-1 ring-primary' : 'hover:bg-muted/50',
                soon && 'cursor-not-allowed opacity-60'
              )}
            >
              <span className='flex h-20 items-center justify-center overflow-hidden rounded-lg bg-primary/5'>
                <PicturePreview picture={p} />
              </span>
              <span className='flex items-center justify-between gap-2 px-1'>
                {pictureNames[p]}
                {soon && (
                  <span className='rounded-md border px-1.5 text-[10px] text-muted-foreground'>
                    Soon
                  </span>
                )}
                {on && <Check className='size-4 text-primary' />}
              </span>
            </button>
          )
        })}
      </div>
      {picture === 'ascii' && (
        <Choice
          id='blob-motion'
          label='Blob motion'
          value={blobs}
          onChange={(v) => setBlobMotion(v as BlobMotion)}
          options={[
            { value: 'still', label: 'Still' },
            { value: 'drift', label: 'Drift' },
          ]}
        />
      )}
      {picture === 'pixel' && (
        <Choice
          id='card-background'
          label='Card background'
          value={background}
          onChange={(v) => setCardBackground(v as CardBackground)}
          options={[
            { value: 'tint', label: 'Tint' },
            { value: 'black', label: 'Black' },
          ]}
        />
      )}
    </div>
  )
}

// A small labelled switch between two or three values, as Colour mode is.
function Choice({
  id,
  label,
  value,
  onChange,
  options,
}: {
  id: string
  label: string
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
}) {
  return (
    <div className='flex flex-wrap items-center justify-between gap-3'>
      <span id={id} className='text-sm text-muted-foreground'>
        {label}
      </span>
      <Tabs value={value} onValueChange={onChange}>
        <TabsList aria-labelledby={id}>
          {options.map((o) => (
            <TabsTrigger key={o.value} value={o.value}>
              {o.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
    </div>
  )
}
