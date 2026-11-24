import { useState } from 'react'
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
import { AddOrgDialog } from './add-org-dialog'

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
  const [adding, setAdding] = useState(false)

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
            <DropdownMenuItem onSelect={() => setAdding(true)}>
              <Plus />
              Add an organisation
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
        <AddOrgDialog open={adding} onOpenChange={setAdding} />
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
