import { Check, ChevronsUpDown, Plus } from 'lucide-react'
import { useMe } from '@/lib/api'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'

function Initials({ name }: { name: string }) {
  return (
    <span
      aria-hidden='true'
      className='flex size-5 shrink-0 items-center justify-center rounded-[5px] bg-primary text-[10px] leading-none font-semibold text-primary-foreground'
    >
      {name.slice(0, 2).toUpperCase()}
    </span>
  )
}

// The organisation menu under the word mark, as the Blacksmith console.
// v0 has one organisation only (Samuel, 26 Nov 2026): the menu shows the
// current one with a tick and "Add or switch organisations" as Coming soon.
// Real switching, a second organisation and workspaces are V1, issue #1871
// (the earlier "Add an organisation" dialog is in git history there). The person's own items live in
// the Settings menu in the rail (settings-menu.tsx).
export function OrgSwitcher() {
  const { isMobile } = useSidebar()
  const { data: me } = useMe()
  const current = me?.accounts?.[0]
  const name = current?.name ?? me?.name ?? ''

  return (
    <SidebarMenu>
      <SidebarMenuItem className='md:flex md:h-9 md:items-center'>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              tooltip={name}
              aria-label={name || 'Organisation'}
              className='h-9 border border-sidebar-border group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:border-transparent group-data-[collapsible=icon]:p-0! data-[state=open]:bg-sidebar-accent'
            >
              <Initials name={name} />
              <span className='truncate font-medium text-strong group-data-[collapsible=icon]:hidden'>
                {name}
              </span>
              <ChevronsUpDown className='ms-auto text-muted-foreground group-data-[collapsible=icon]:hidden' />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className='w-(--radix-dropdown-menu-trigger-width) min-w-60 rounded-lg'
            side={isMobile ? 'bottom' : 'right'}
            align='start'
            sideOffset={4}
          >
            {current && (
              <>
                <DropdownMenuItem className='justify-between'>
                  <span className='flex min-w-0 items-center gap-2'>
                    <Initials name={current.name} />
                    <span className='truncate font-medium'>{current.name}</span>
                  </span>
                  <Check className='text-strong' />
                </DropdownMenuItem>
                <DropdownMenuSeparator />
              </>
            )}
            <DropdownMenuItem disabled className='justify-between'>
              <span className='flex items-center gap-2'>
                <Plus />
                Add or switch organisations
              </span>
              <span className='rounded-sm border px-1.5 text-[10px] font-medium text-muted-foreground'>
                Coming soon
              </span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
