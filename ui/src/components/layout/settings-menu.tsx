import { Link } from '@tanstack/react-router'
import { Inbox } from 'lucide-react'
import { useClaws } from '@/lib/api'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { SoonLabel } from '@/components/future-action'

export function NotificationsButton() {
  const { data, isPending, isError, refetch, isFetching } = useClaws()
  const { isMobile, setOpenMobile } = useSidebar()
  const issues = isError
    ? []
    : (data ?? []).flatMap((c) => {
        const reason =
          c.status === 'offline'
            ? 'Gateway offline'
            : c.connection === 'stale'
              ? 'Connection lost'
              : c.connection === 'unknown'
                ? 'Awaiting report'
                : c.nameUpdate?.state === 'failed'
                  ? 'Rename failed'
                  : null
        return reason ? [{ agent: c, reason }] : []
      })
  const title = isError
    ? 'Status unavailable'
    : isPending
      ? 'Checking status'
      : issues.length + ' notification' + (issues.length === 1 ? '' : 's')
  return (
    <SidebarMenuItem>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton
            tooltip={title}
            aria-label={'Inbox, ' + title}
            className='relative'
          >
            <Inbox />
            <span>Inbox</span>
            {issues.length > 0 && (
              <i
                aria-hidden
                className='absolute end-2 top-1/2 size-2 -translate-y-1/2 rounded-full bg-primary ring-2 ring-sidebar group-data-[collapsible=icon]:end-1 group-data-[collapsible=icon]:top-1 group-data-[collapsible=icon]:translate-y-0'
              />
            )}
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          side={isMobile ? 'top' : 'right'}
          align='end'
          sideOffset={8}
          className='w-72 max-w-[calc(100vw-2rem)] p-2'
        >
          <div className='flex items-center justify-between px-2 py-1.5'>
            <strong>Inbox</strong>
            <span className='text-xs text-muted-foreground'>System</span>
          </div>
          <DropdownMenuSeparator />
          {isError ? (
            <DropdownMenuItem
              disabled={isFetching}
              onSelect={(e) => {
                e.preventDefault()
                void refetch()
              }}
            >
              Status unavailable · Retry
            </DropdownMenuItem>
          ) : !issues.length ? (
            <p className='p-3 text-sm text-muted-foreground'>
              {isPending ? 'Checking status…' : 'No active alerts'}
            </p>
          ) : (
            issues.map(({ agent, reason }) => (
              <DropdownMenuItem key={agent.name} asChild>
                <Link
                  to='/agents'
                  onClick={() => setOpenMobile(false)}
                  className='flex gap-3 py-2'
                >
                  <i
                    aria-hidden
                    className='size-2 shrink-0 rounded-full bg-amber-500'
                  />
                  <div className='min-w-0'>
                    <p className='truncate font-medium'>{agent.label}</p>
                    <p className='text-xs text-muted-foreground'>{reason}</p>
                  </div>
                </Link>
              </DropdownMenuItem>
            ))
          )}
          <DropdownMenuItem disabled className='justify-between'>
            Incident history <SoonLabel />
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  )
}
