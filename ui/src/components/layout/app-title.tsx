import { Link } from '@tanstack/react-router'
import { PanelLeft, X } from 'lucide-react'
import {
  SidebarMenu,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { ArcForgeWordmark, ArcForgeWordmarkAF } from '../arc-forge-wordmark'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'

// The sidebar head, as the Blacksmith console: the open sidebar shows the
// Arc Forge word mark, with the collapse button at its right. The icon rail
// shows only the AF of the word mark, at the same size and in the same place,
// so the AF does not move when the sidebar opens or closes. The rail is
// 3.5rem wide so the full AF fits. A click on it
// opens the sidebar again, and a tooltip says so.
export function AppTitle() {
  const { setOpenMobile, state, isMobile, toggleSidebar } = useSidebar()

  if (state === 'collapsed' && !isMobile) {
    return (
      <SidebarMenu>
        <SidebarMenuItem className='flex h-14 items-center'>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type='button'
                onClick={toggleSidebar}
                className='flex h-12 w-full items-center rounded-md text-strong outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring'
              >
                <ArcForgeWordmarkAF aria-hidden className='h-8 w-auto' />
                <span className='sr-only'>Expand sidebar</span>
              </button>
            </TooltipTrigger>
            <TooltipContent side='right'>Expand sidebar</TooltipContent>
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
        {isMobile ? (
          // The phone drawer closes with a cross, as before.
          <Button
            variant='ghost'
            size='icon'
            className='size-8 scale-125'
            onClick={() => setOpenMobile(false)}
          >
            <X />
            <span className='sr-only'>Close navigation</span>
          </Button>
        ) : (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant='ghost'
                size='icon'
                data-slot='sidebar-trigger'
                className='size-8 text-muted-foreground'
                onClick={toggleSidebar}
              >
                <PanelLeft />
                <span className='sr-only'>Collapse sidebar</span>
              </Button>
            </TooltipTrigger>
            <TooltipContent side='right'>Collapse sidebar</TooltipContent>
          </Tooltip>
        )}
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
