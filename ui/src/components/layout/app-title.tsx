import { Link } from '@tanstack/react-router'
import { X } from 'lucide-react'
import {
  SidebarMenu,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { ArcForgeWordmark, ArcForgeWordmarkAF } from '../arc-forge-wordmark'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'

// The sidebar head. Desktop: the rail is always icons, so the head is the
// AF of the word mark, a link home (Samuel, 24 Nov 2026, as the Blacksmith
// console). The phone drawer shows the full word mark and a close cross.
export function AppTitle() {
  const { setOpenMobile, isMobile } = useSidebar()

  if (!isMobile) {
    return (
      <SidebarMenu>
        <SidebarMenuItem className='flex h-14 items-center'>
          <Tooltip>
            <TooltipTrigger asChild>
              <Link
                to='/'
                aria-label='Arc Forge console home'
                className='-ms-1 flex size-10 items-center justify-center rounded-md text-strong outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring'
              >
                <ArcForgeWordmarkAF aria-hidden className='h-8 w-auto' />
              </Link>
            </TooltipTrigger>
            <TooltipContent side='right'>Home</TooltipContent>
          </Tooltip>
        </SidebarMenuItem>
      </SidebarMenu>
    )
  }

  return (
    <SidebarMenu>
      <SidebarMenuItem className='flex h-14 items-center gap-1'>
        <Link
          to='/'
          onClick={() => setOpenMobile(false)}
          aria-label='Arc Forge console home'
          className='flex min-w-0 flex-1 items-center gap-2.5 rounded-md outline-hidden focus-visible:ring-2 focus-visible:ring-sidebar-ring'
        >
          <ArcForgeWordmark aria-hidden className='h-8 w-auto text-strong' />
        </Link>
        <Button
          variant='ghost'
          size='icon'
          className='size-8 scale-125'
          onClick={() => setOpenMobile(false)}
        >
          <X />
          <span className='sr-only'>Close navigation</span>
        </Button>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
