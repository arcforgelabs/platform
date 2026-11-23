import { Bot } from 'lucide-react'
import { useClaws } from '@/lib/api'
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

  if (state === 'collapsed' && !isMobile)
    return (
      <div
        className='flex w-8 flex-col items-center gap-1 py-2 text-muted-foreground'
        title={`${shown} agents online. ${line}.`}
      >
        <Bot className='size-4' />
        <span className='font-number text-xl leading-none font-medium text-strong tabular-nums'>
          {shown}
        </span>
        <span
          className={`mt-1 size-1.5 rounded-full ${ok ? 'bg-ok' : 'bg-warn'}`}
        />
      </div>
    )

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
        <div
          aria-hidden
          className='mt-2 h-[3px] bg-[repeating-linear-gradient(90deg,var(--color-ok)_0_6px,transparent_6px_8px)] opacity-80'
          style={{ width: total ? `${(online / total) * 100}%` : '0%' }}
        />
      </div>
      <div className='flex items-center gap-2 px-1 text-[10.5px] font-medium tracking-[0.08em] text-muted-foreground uppercase'>
        <span className={`size-1.5 rounded-full ${ok ? 'bg-ok' : 'bg-warn'}`} />
        {line}
      </div>
    </div>
  )
}
