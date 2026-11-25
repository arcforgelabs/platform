import { useRef, useState } from 'react'
import { Bot } from 'lucide-react'
import { lastState, lineColor } from '@/lib/agent-status'
import { type Claw, useClaws } from '@/lib/api'
import { cn } from '@/lib/utils'
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from '@/components/ui/popover'
import { useSidebar } from '@/components/ui/sidebar'

// The live box at the foot of the sidebar, as the Blacksmith console's
// vCPU box: how many agents are online now, in Arcforge Petch, and one
// honest status line under it. The rail shows the number only.
export function SidebarLive() {
  const { state, isMobile } = useSidebar()
  const { data: claws, isError } = useClaws()
  const total = claws?.length ?? 0
  const online = claws?.filter((c) => c.status === 'online').length ?? 0
  // An agent with no status has not reported one: it is not offline.
  const known = claws?.filter((c) => c.status).length ?? 0
  const down = known - online
  const shown = known ? String(online) : '–'
  const ok = !isError && known > 0 && down === 0
  const line =
    isError || (total > 0 && known === 0)
      ? 'Status unknown'
      : total === 0
        ? 'No agents yet'
        : down === 0
          ? 'All agents online'
          : `${down} ${down === 1 ? 'agent' : 'agents'} offline`

  const panel = <LivePanel claws={claws} shown={shown} ok={ok} line={line} />

  // The rail: a click opens the full box in a small pop-out beside it, and
  // the sidebar stays collapsed (Samuel, 24 Nov 2026).
  if (state === 'collapsed' && !isMobile)
    return <RailLive {...{ shown, line, ok, panel }} />

  return panel
}

// The rail: on hover (and on click or focus for touch and keyboard) a small
// drawer slides out of the rail over this spot, and shows the foot of the
// open sidebar, the same size and in the same place (Samuel, 25 Nov 2026:
// part of the sidebar, not a pop-out). The sidebar stays collapsed.
function RailLive({
  shown,
  line,
  ok,
  panel,
}: {
  shown: string
  line: string
  ok: boolean
  panel: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const enter = () => {
    clearTimeout(timer.current)
    setOpen(true)
  }
  const leave = () => {
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setOpen(false), 150)
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger
        onPointerEnter={enter}
        onPointerLeave={leave}
        aria-label={`${shown} agents online. ${line}. Show status.`}
        onClick={(e) => e.stopPropagation()}
        className='flex w-8 flex-col items-center gap-1 rounded-md py-2 text-muted-foreground outline-hidden transition-colors hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring'
      >
        <Bot className='size-4' />
        <span className='font-number text-xl leading-none font-medium text-strong tabular-nums'>
          {shown}
        </span>
        <span
          className={`mt-1 size-1.5 rounded-full ${ok ? 'bg-ok' : 'bg-warn'}`}
        />
      </PopoverTrigger>
      <PopoverContent
        side='right'
        align='end'
        // Back over the rail: the drawer starts at the rail's left edge,
        // where the open sidebar's foot starts (8 px padding + 32 px item).
        sideOffset={-40}
        className='w-(--sidebar-width) rounded-s-none rounded-e-lg border-0 border-e border-sidebar-border bg-sidebar p-2 shadow-lg data-[side=right]:slide-in-from-left-12 data-[state=closed]:zoom-out-100 data-[state=open]:zoom-in-100'
        onPointerEnter={enter}
        onPointerLeave={leave}
        onOpenAutoFocus={(e) => e.preventDefault()}
      >
        {panel}
      </PopoverContent>
    </Popover>
  )
}

// The overall status: green with a quiet pulse when every agent is online,
// else amber and still.
function StatusDot({ ok, className }: { ok: boolean; className?: string }) {
  return (
    <span
      className={cn(
        'relative size-1.5 shrink-0 rounded-full',
        ok ? 'status-pulse bg-ok text-ok' : 'bg-warn',
        className
      )}
    />
  )
}

function LivePanel({
  claws,
  shown,
  ok,
  line,
}: {
  claws: Claw[] | undefined
  shown: string
  ok: boolean
  line: string
}) {
  return (
    <div className='flex flex-col gap-2'>
      <div className='rounded-md border border-sidebar-border px-3 py-2.5'>
        <div className='flex items-center justify-between'>
          <span className='text-[10.5px] font-medium tracking-[0.09em] text-muted-foreground uppercase'>
            Agents online
          </span>
          <span className='flex items-center gap-1.5'>
            <span className='font-number text-3xl leading-none font-medium text-strong tabular-nums'>
              {shown}
            </span>
            <Bot className='size-4 text-muted-foreground' />
          </span>
        </div>
        {/* One segment per agent, coloured by its latest check, so the
            line shows the whole fleet at a glance (Samuel, 24 Nov 2026). */}
        {claws && claws.length > 0 && (
          <div aria-hidden className='mt-2 flex h-[3px] gap-[2px] opacity-80'>
            {claws.map((c) => (
              <span
                key={c.name}
                className={cn('min-w-0 flex-1', lineColor[lastState(c)])}
              />
            ))}
          </div>
        )}
      </div>
      <div className='flex items-center gap-2 px-1 text-[10.5px] font-medium tracking-[0.08em] text-muted-foreground uppercase'>
        <StatusDot ok={ok} />
        {line}
      </div>
    </div>
  )
}
