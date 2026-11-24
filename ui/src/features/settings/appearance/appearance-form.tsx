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
import { SettingRow, SettingsCard } from '../components/content-section'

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
    <>
      <SettingsCard>
        <SettingRow
          id='color-mode'
          label='Theme'
          help='Choose your colour scheme. System follows your device.'
          below={
            <div
              role='radiogroup'
              aria-labelledby='color-mode'
              className='flex flex-wrap justify-center gap-4 py-2'
            >
              {modes.map((m) => {
                const on = m.value === mode
                return (
                  <button
                    key={m.value}
                    type='button'
                    role='radio'
                    aria-checked={on}
                    aria-label={m.label}
                    onClick={() => setMode(m.value)}
                    className='group grid justify-items-center gap-2 text-sm'
                  >
                    <span
                      className={cn(
                        'block overflow-hidden rounded-lg border-2 transition-colors',
                        on
                          ? 'border-strong'
                          : 'border-border group-hover:border-muted-foreground'
                      )}
                    >
                      <ModePreview mode={m.value} />
                    </span>
                    <span
                      className={cn(
                        on ? 'font-medium text-strong' : 'text-muted-foreground'
                      )}
                    >
                      {m.label}
                    </span>
                  </button>
                )
              })}
            </div>
          }
        />
      </SettingsCard>
      <SettingsCard>
        <AgentPictures />
      </SettingsCard>
    </>
  )
}

// A small picture of a page in each mode. The colours are fixed on purpose:
// the Light picture stays light while the console is dark.
const SHADES = {
  light: { bg: '#f4f1ec', card: '#ffffff', bar: '#d6d3ce', line: '#e4e1dc' },
  dark: { bg: '#0e1015', card: '#191c24', bar: '#3a3e48', line: '#2a2e38' },
}

function Pane({ shade }: { shade: keyof typeof SHADES }) {
  const c = SHADES[shade]
  return (
    <span
      className='flex h-full flex-1 flex-col gap-1.5 p-2'
      style={{ background: c.bg }}
    >
      <span className='h-1.5 w-12 rounded-full' style={{ background: c.bar }} />
      <span className='h-1.5 w-8 rounded-full' style={{ background: c.line }} />
      <span
        className='mt-1 flex flex-1 flex-col gap-1.5 rounded-sm p-2'
        style={{ background: c.card }}
      >
        <span
          className='h-1 w-14 rounded-full'
          style={{ background: c.line }}
        />
        <span
          className='h-1 w-10 rounded-full'
          style={{ background: c.line }}
        />
        <span
          className='h-1 w-12 rounded-full'
          style={{ background: c.line }}
        />
      </span>
    </span>
  )
}

function ModePreview({ mode }: { mode: ThemeMode }) {
  return (
    <span aria-hidden className='flex h-24 w-44'>
      {mode === 'dark' ? (
        <Pane shade='dark' />
      ) : mode === 'light' ? (
        <Pane shade='light' />
      ) : (
        <>
          <Pane shade='light' />
          <Pane shade='dark' />
        </>
      )}
    </span>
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
