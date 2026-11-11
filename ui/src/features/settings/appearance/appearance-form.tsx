import { Check } from 'lucide-react'
import { BUILTIN_THEMES, type ThemeMode } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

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
    </div>
  )
}
