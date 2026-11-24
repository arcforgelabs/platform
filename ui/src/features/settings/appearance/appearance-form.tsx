import { Check, CircleUserRound } from 'lucide-react'
import {
  AGENT_PICTURES,
  type AgentPicture,
  type BlobMotion,
  setAgentPicture,
  setBlobMotion,
  useAgentPicture,
  useBlobMotion,
} from '@/lib/agent-picture'
import { type ThemeMode } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { AsciiArt } from '@/components/ascii-art'
import { MascotPreview } from '@/components/mascot-preview'
import { MASCOTS } from '@/components/mascots'
import { SettingRow } from '../components/content-section'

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
    <div>
      <SettingRow
        id='color-mode'
        label='Colour mode'
        help='Follow the system, or pick one.'
      >
        <Tabs value={mode} onValueChange={(v) => setMode(v as ThemeMode)}>
          <TabsList aria-labelledby='color-mode'>
            {modes.map((m) => (
              <TabsTrigger key={m.value} value={m.value}>
                {m.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </SettingRow>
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
    return <MascotPreview rows={MASCOTS.lobster} cell={4} />
  if (picture === 'lobsterdex')
    return <img src='/lobsterdex/crimson.svg' alt='' className='size-12' />
  return <CircleUserRound className='size-10 text-muted-foreground' />
}

// The picture on each agent card. The OpenClaw profile picture needs each box
// to report it first, so it is shown but not yet selectable.
function AgentPictures() {
  const picture = useAgentPicture()
  const blobs = useBlobMotion()
  return (
    <>
      <SettingRow
        id='agent-picture'
        label='Agent pictures'
        help='The picture on each agent card.'
        below={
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
                    on
                      ? 'border-primary ring-1 ring-primary'
                      : 'hover:bg-muted/50',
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
        }
      />
      {picture === 'ascii' && (
        <SettingRow
          id='blob-motion'
          label='Blob motion'
          help='For ASCII art only.'
        >
          <Tabs
            value={blobs}
            onValueChange={(v) => setBlobMotion(v as BlobMotion)}
          >
            <TabsList aria-labelledby='blob-motion'>
              <TabsTrigger value='still'>Still</TabsTrigger>
              <TabsTrigger value='drift'>Drift</TabsTrigger>
            </TabsList>
          </Tabs>
        </SettingRow>
      )}
    </>
  )
}
