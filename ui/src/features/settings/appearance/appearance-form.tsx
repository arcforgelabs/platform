import { Monitor, Moon, Sun } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

const themes = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
] as const

// One choice. It applies at once and stays on this device.
export function AppearanceForm() {
  const { theme, setTheme } = useTheme()
  return (
    <RadioGroup
      aria-label='Theme'
      value={theme}
      onValueChange={(v) => setTheme(v as (typeof themes)[number]['value'])}
      className='grid max-w-md grid-cols-3 gap-3'
    >
      {themes.map(({ value, label, icon: Icon }) => (
        <Label
          key={value}
          className={cn(
            'flex min-h-11 cursor-pointer flex-col items-center gap-2 rounded-md border p-3 font-normal hover:bg-accent',
            theme === value && 'border-primary'
          )}
        >
          <RadioGroupItem value={value} className='sr-only' />
          <Icon aria-hidden className='size-5' />
          {label}
        </Label>
      ))}
    </RadioGroup>
  )
}
