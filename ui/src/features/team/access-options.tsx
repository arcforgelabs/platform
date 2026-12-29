import {
  Check,
  CircleOff,
  Play,
  ShieldCheck,
  PanelsTopLeft,
  Table2,
  ListChecks,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Agent } from '../gateways/system-access'
import { AgentGroup } from '../gateways/system-agents'

const styles = [
  ['Profile', PanelsTopLeft],
  ['Matrix', Table2],
  ['Guide', ListChecks],
] as const
export type Layout = (typeof styles)[number][0]

export function LayoutPicker({
  layout,
  choose,
}: {
  layout: Layout
  choose: (layout: Layout) => void
}) {
  return (
    <div
      role='group'
      aria-label='Permission layout'
      className='grid grid-cols-3 gap-1 rounded-xl bg-background/60 p-1'
    >
      {styles.map(([text, Icon]) => (
        <button
          key={text}
          aria-pressed={layout === text}
          onClick={() => choose(text)}
          className='flex items-center justify-center gap-1 rounded-lg py-2 text-xs text-muted-foreground hover:text-foreground aria-pressed:bg-muted aria-pressed:text-foreground'
        >
          <Icon className='size-3.5' />
          {text}
        </button>
      ))}
    </div>
  )
}

const choices = [
  ['none', 'None', 'No access to this computer.', CircleOff],
  ['operate', 'Operator', 'Can use agents without managing them.', Play],
  ['administer', 'Admin', 'Can use and manage agents.', ShieldCheck],
] as const
type Access = (typeof choices)[number][0]
export function AccessOptions({
  layout,
  agents,
  label,
  value,
  disabled,
  admin,
  blocked,
  choose,
}: {
  layout: Layout
  agents: Agent[]
  label: string
  value: string
  disabled: boolean
  admin: boolean
  blocked: boolean
  choose: (level: Access) => void
}) {
  const matrix = layout === 'Matrix'
  const guide = layout === 'Guide'
  const selected = choices.find(([key]) => key === value)
  return (
    <div
      role='group'
      aria-label={label + ' access'}
      className={cn(
        'min-w-0 text-sm',
        matrix
          ? 'grid grid-cols-[minmax(0,1fr)_3rem_4rem_3rem] items-center border-t py-2'
          : guide
            ? 'space-y-2 border-t py-3'
            : 'mb-2 space-y-3 rounded-2xl border bg-background/50 p-3',
        disabled && 'opacity-60'
      )}
    >
      <div
        className={cn(
          'flex min-w-0 items-center gap-2',
          matrix ? 'flex-wrap gap-1 text-xs' : 'font-medium'
        )}
      >
        {agents.length > 0 && <AgentGroup agents={agents} />}
        <span className='min-w-0 wrap-anywhere'>
          {guide ? 'What can they do with ' + label + '?' : label}
        </span>
      </div>
      {!matrix && agents.length > 1 && (
        <p className='text-xs text-muted-foreground'>
          These agents share one computer and access level.
        </p>
      )}
      <div
        className={cn(
          matrix
            ? 'contents'
            : guide
              ? 'grid gap-2'
              : 'grid grid-cols-3 rounded-xl bg-muted/70 p-1'
        )}
      >
        {choices.map(([level, name, detail, Icon]) => {
          const active = level === value
          const locked =
            (admin && level === 'operate') ||
            (blocked && !admin && level === 'administer')
          return (
            <button
              type='button'
              key={level}
              aria-label={name}
              aria-pressed={active}
              disabled={disabled || locked}
              onClick={() => choose(level)}
              className={cn(
                'flex items-center rounded-lg text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-40',
                matrix
                  ? 'h-10 justify-center hover:bg-muted'
                  : guide
                    ? 'gap-3 border px-3 py-2.5 text-left'
                    : 'h-9 justify-center font-medium',
                active && !matrix
                  ? guide
                    ? 'border-primary/60 bg-primary/5'
                    : 'bg-primary/10 text-primary ring-1 ring-primary/40'
                  : 'text-muted-foreground hover:text-foreground'
              )}
            >
              {matrix ? (
                <span
                  className={cn(
                    'grid size-5 place-items-center rounded-md border',
                    active
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'bg-background/60'
                  )}
                >
                  {active && <Check className='size-3.5' />}
                </span>
              ) : guide ? (
                <>
                  <Icon
                    className={cn('size-4 shrink-0', active && 'text-primary')}
                  />
                  <span className='grid gap-1'>
                    <strong className='font-medium text-foreground'>
                      {name}
                    </strong>
                    {locked
                      ? admin
                        ? 'Choose Member to allow Operator.'
                        : 'Restore Operator access first.'
                      : detail}
                  </span>
                  {active && (
                    <Check className='ml-auto size-4 shrink-0 text-primary' />
                  )}
                </>
              ) : (
                name
              )}
            </button>
          )
        })}
      </div>
      {!guide && !matrix && (
        <p className='text-xs text-muted-foreground'>
          {selected?.[2] ?? 'Select a level to replace inherited access.'}
        </p>
      )}
    </div>
  )
}
