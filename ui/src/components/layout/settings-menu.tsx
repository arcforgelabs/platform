import { useState } from 'react'
import { Link } from '@tanstack/react-router'
import {
  Bell,
  LifeBuoy,
  LogOut,
  Monitor,
  Moon,
  Palette,
  Settings,
  Sun,
} from 'lucide-react'
import { useClaws, useMe } from '@/lib/api'
import { type ThemeMode } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { useTheme } from '@/context/theme-provider'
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
import { SignOutDialog } from './sign-out-dialog'

const modes: { value: ThemeMode; label: string; icon: React.ElementType }[] = [
  { value: 'system', label: 'System', icon: Monitor },
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
]

// The Settings button in the rail opens the person's menu, as the
// Blacksmith console (Samuel, 24 Nov 2026): Settings, Contact Support,
// Appearance with the three modes inline, then Log out with the person's
// name. Log out is not red.
export function SettingsMenu({ active }: { active: boolean }) {
  const { isMobile, setOpenMobile } = useSidebar()
  const { data: me } = useMe()
  const { mode, setMode } = useTheme()
  // The sign-in the person used. Today the console knows the email of
  // the sign-in (Google: the Google email; password: the email). The GitHub
  // username needs the sign-in's provider from Keycloak first.
  const who = me?.email || me?.name || ''
  const [signingOut, setSigningOut] = useState(false)
  return (
    <SidebarMenuItem>
      <SignOutDialog open={signingOut} onOpenChange={setSigningOut} who={who} />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton tooltip='Settings' isActive={active}>
            <Settings />
            <span>Settings</span>
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent
          side={isMobile ? 'top' : 'right'}
          align='end'
          sideOffset={8}
          className='min-w-60 rounded-lg'
        >
          <DropdownMenuItem asChild>
            <Link to='/settings/general' onClick={() => setOpenMobile(false)}>
              <Settings />
              Settings
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to='/support' onClick={() => setOpenMobile(false)}>
              <LifeBuoy />
              Contact Support
            </Link>
          </DropdownMenuItem>
          <div className='flex items-center gap-2 px-2 py-1.5 text-sm'>
            <Palette className='size-4 text-muted-foreground' />
            <span id='menu-appearance'>Appearance</span>
            <div
              role='radiogroup'
              aria-labelledby='menu-appearance'
              className='ms-auto flex gap-0.5'
            >
              {modes.map((m) => (
                <button
                  key={m.value}
                  type='button'
                  role='radio'
                  aria-checked={mode === m.value}
                  aria-label={m.label}
                  onClick={() => setMode(m.value)}
                  className={cn(
                    'flex size-6 items-center justify-center rounded-md text-muted-foreground outline-hidden transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring',
                    mode === m.value && 'bg-accent text-foreground'
                  )}
                >
                  <m.icon className='size-3.5' />
                </button>
              ))}
            </div>
          </div>
          <DropdownMenuSeparator />
          {/* Asks first, on the console (sign-out-dialog.tsx). */}
          <DropdownMenuItem onSelect={() => setSigningOut(true)}>
            <LogOut />
            Log out
            <span
              title={who}
              className='ms-auto max-w-36 truncate text-xs text-muted-foreground'
            >
              {who}
            </span>
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  )
}

export function NotificationsButton() {
  const { data: me } = useMe()
  const { data: claws } = useClaws()
  const archives = claws?.filter(
    (claw) =>
      claw.archiveId &&
      (claw.archive === 'archiving' ||
        claw.archive === 'archive-blocked' ||
        claw.archive === 'archive-cancel-blocked' ||
        claw.archive === 'archived' ||
        claw.archive === 'restore-blocked') &&
      me?.accounts?.some(
        (account) => account.id === claw.account && account.role === 'owner'
      )
  )
  if (!archives?.length)
    return (
      <SidebarMenuItem>
        <SidebarMenuButton tooltip='No new notifications'>
          <Bell />
          <span>Notifications</span>
        </SidebarMenuButton>
      </SidebarMenuItem>
    )

  return (
    <SidebarMenuItem>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <SidebarMenuButton
            aria-label={`Notifications (${archives.length})`}
            tooltip='Notifications'
          >
            <Bell />
            <span>Notifications ({archives.length})</span>
          </SidebarMenuButton>
        </DropdownMenuTrigger>
        <DropdownMenuContent side='right' align='start'>
          {archives.map((claw) => (
            <DropdownMenuItem key={claw.archiveId} asChild>
              <Link to='/agents' search={{ undo: claw.archiveId }}>
                {claw.archive === 'archived' ||
                claw.archive === 'restore-blocked'
                  ? `Unarchive ${claw.label}`
                  : `Cancel archive for ${claw.label}`}
              </Link>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </SidebarMenuItem>
  )
}
