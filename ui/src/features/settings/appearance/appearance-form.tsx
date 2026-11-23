import { Check, CircleUserRound } from 'lucide-react'
import {
  AGENT_PICTURES,
  type AgentPicture,
  setAgentPicture,
  useAgentPicture,
} from '@/lib/agent-picture'
import { BUILTIN_THEMES, type ThemeMode } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { AsciiArt } from '@/components/ascii-art'
import { PixelIcon } from '@/components/pixel-icon'

const modes: { value: ThemeMode; label: string }[] = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
]

// The OpenClaw Control UI appearance section: a colour mode, then one card
// per theme family. Both apply at once and stay on this device.
export function AppearanceForm() {
  const { theme, mode, setTheme, setMode } = useTheme()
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
      <div className='settings-theme-grid' role='group' aria-label='Theme'>
        {BUILTIN_THEMES.map((t) => (
          <button
            key={t.id}
            type='button'
            className={cn(
              'settings-theme-card',
              `settings-theme-card--${t.id}`,
              t.id === theme && 'settings-theme-card--active'
            )}
            aria-pressed={t.id === theme}
            title={t.description}
            onClick={() => setTheme(t.id)}
          >
            <span className='settings-theme-card__swatch' aria-hidden>
              <span className='settings-theme-card__palette'>
                <span className='settings-theme-card__line' />
                <span className='settings-theme-card__line settings-theme-card__line--short' />
                <span className='settings-theme-card__chips'>
                  <span className='settings-theme-card__chip settings-theme-card__chip--accent' />
                  <span className='settings-theme-card__chip settings-theme-card__chip--accent-2' />
                </span>
              </span>
              {t.id === theme && (
                <span className='settings-theme-card__check'>
                  <Check />
                </span>
              )}
            </span>
            <span className='settings-theme-card__label'>{t.name}</span>
          </button>
        ))}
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
  if (picture === 'ascii')
    return (
      <AsciiArt
        seed='arcforge'
        cols={30}
        rows={8}
        className='text-[7px] leading-[7px] text-primary/70'
      />
    )
  if (picture === 'pixel')
    return <PixelIcon name='arcforge' className='size-12 text-primary' />
  if (picture === 'lobsterdex')
    return <img src='/lobsterdex/crimson.svg' alt='' className='size-12' />
  return <CircleUserRound className='size-10 text-muted-foreground' />
}

// The picture on each agent card. The OpenClaw profile picture needs each box
// to report it first, so it is shown but not yet selectable.
function AgentPictures() {
  const picture = useAgentPicture()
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
    </div>
  )
}
