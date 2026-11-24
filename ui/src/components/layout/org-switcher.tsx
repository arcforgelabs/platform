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
    <span className='flex size-5 shrink-0 items-center justify-center rounded-[5px] bg-primary text-[10px] font-semibold text-primary-foreground'>
      {name.slice(0, 2).toUpperCase()}
    </span>
  )
}

// The organisation switcher under the word mark, as the Blacksmith console:
// only organisations, a tick on the current one, then "Add an
// organisation" (Samuel, 24 Nov 2026). The person's own items live in the
// Settings menu in the rail (settings-menu.tsx). The console works on the
// first organisation for now; the others are listed.
export function OrgSwitcher() {
  const { isMobile } = useSidebar()
  const { data: me } = useMe()
  const accounts = me?.accounts ?? []
  const current = accounts[0]
  const name = current?.name ?? me?.name ?? ''

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              tooltip={name}
              className='h-9 border border-sidebar-border group-data-[collapsible=icon]:border-transparent data-[state=open]:bg-sidebar-accent'
            >
              <Initials name={name} />
              <span className='truncate font-medium text-strong'>{name}</span>
              <ChevronsUpDown className='ms-auto text-muted-foreground' />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className='w-(--radix-dropdown-menu-trigger-width) min-w-60 rounded-lg'
            side={isMobile ? 'bottom' : 'right'}
            align='start'
            sideOffset={4}
          >
            {/* Making an organisation on its own is not built yet: today
                one is made with its first agent. */}
            <DropdownMenuItem disabled className='justify-between'>
              <span className='flex items-center gap-2'>
                <Plus />
                Add an organisation
              </span>
              <span className='rounded-md border px-1.5 text-[10px] text-muted-foreground'>
                Soon
              </span>
            </DropdownMenuItem>
            {accounts.length > 0 && <DropdownMenuSeparator />}
            {accounts.map((a) => (
              <DropdownMenuItem
                key={a.id}
                disabled={a.id !== current?.id}
                className='justify-between'
              >
                <span className='flex min-w-0 items-center gap-2'>
                  <Initials name={a.name} />
                  <span className='truncate font-medium'>{a.name}</span>
                </span>
                {a.id === current?.id && <Check className='text-strong' />}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
