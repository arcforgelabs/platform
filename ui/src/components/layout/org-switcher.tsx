import { ChevronsUpDown } from 'lucide-react'
import { useMe } from '@/lib/api'
import useDialogState from '@/hooks/use-dialog-state'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { SignOutDialog } from '@/components/sign-out-dialog'
import { UserMenuItems } from '@/components/user-menu-items'

const roleName = { owner: 'Owner', admin: 'Admin', member: 'Member' }

// The account switcher under the word mark, as the Blacksmith console's
// organisation menu. It also holds the person's own menu (sign-in and
// security, appearance, sign out), so the foot of the sidebar is free for
// the live box. One account for now; more accounts list here with seats.
export function OrgSwitcher() {
  const { isMobile } = useSidebar()
  const [open, setOpen] = useDialogState()
  const { data: me } = useMe()
  const account = me?.accounts?.[0]
  const name = account?.name ?? me?.name ?? ''
  const initials = name.slice(0, 2).toUpperCase()

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <SidebarMenuButton
                tooltip={name}
                className='h-9 border border-sidebar-border group-data-[collapsible=icon]:border-transparent data-[state=open]:bg-sidebar-accent'
              >
                <span className='flex size-5 shrink-0 items-center justify-center rounded-[5px] bg-primary text-[10px] font-semibold text-primary-foreground'>
                  {initials}
                </span>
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
              {account && (
                <>
                  <DropdownMenuLabel className='text-xs font-normal text-muted-foreground'>
                    Account
                  </DropdownMenuLabel>
                  <div className='flex items-center justify-between gap-2 px-2 pb-1.5 text-sm'>
                    <span className='truncate font-medium'>{account.name}</span>
                    <span className='text-xs text-muted-foreground'>
                      {roleName[account.role]}
                    </span>
                  </div>
                  <DropdownMenuSeparator />
                </>
              )}
              <DropdownMenuLabel className='grid font-normal'>
                <span className='truncate text-sm font-medium'>{me?.name}</span>
                <span className='truncate text-xs text-muted-foreground'>
                  {me?.email}
                </span>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              <UserMenuItems onSignOut={() => setOpen(true)} />
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>
      <SignOutDialog open={!!open} onOpenChange={setOpen} />
    </>
  )
}
