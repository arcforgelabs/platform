import { Link } from '@tanstack/react-router'
import { LogOut, Palette, ShieldCheck } from 'lucide-react'
import {
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from '@/components/ui/dropdown-menu'

// The person's account is the console's Sign-in and security page; the
// sign-in service shows no page of its own.
export function UserMenuItems({ onSignOut }: { onSignOut: () => void }) {
  return (
    <>
      <DropdownMenuGroup>
        <DropdownMenuItem asChild>
          <Link to='/settings/security'>
            <ShieldCheck />
            Sign-in and security
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to='/settings/appearance'>
            <Palette />
            Appearance
          </Link>
        </DropdownMenuItem>
      </DropdownMenuGroup>
      <DropdownMenuSeparator />
      <DropdownMenuItem variant='destructive' onClick={onSignOut}>
        <LogOut />
        Sign out
      </DropdownMenuItem>
    </>
  )
}
