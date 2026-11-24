import { Link, useLocation } from '@tanstack/react-router'
import { PanelLeft, X } from 'lucide-react'
import {
  SidebarMenu,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { ArcForgeWordmark, ArcForgeWordmarkAF } from '../arc-forge-wordmark'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'
import { sectionOf } from './data/sidebar-data'

// The sidebar head, as the Blacksmith console: the open sidebar shows the
// Arc Forge word mark, with the collapse button at its right. The icon rail
// shows only the AF of the word mark, at the same size and in the same place,
// so the AF does not move when the sidebar opens or closes. The rail is
// 3.5rem wide so the full AF fits. A click on it
// opens the sidebar again, and a tooltip says so. When a section shows its
// second sidebar, the collapse button moves to the head of that sidebar, at
// the far edge of the two, as in the Blacksmith console. On the rail the AF
// sits in a centred 40 px square (its hover shape), pulled 4 px left so the AF
// stays where the open word mark has it (Samuel, 24 Nov 2026: the hover box
// was a tall strip with the AF on its left edge).
export function AppTitle() {
  const { setOpenMobile, state, isMobile, toggleSidebar } = useSidebar()
  const inSection = useLocation({ select: (l) => !!sectionOf(l.pathname) })

  if (state === 'collapsed' && !isMobile) {
    return (
      <SidebarMenu>
        <SidebarMenuItem className='flex h-14 items-center'>
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type='button'
                onClick={toggleSidebar}
                className='-ms-1 flex size-10 items-center justify-center rounded-md text-strong outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring'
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
        {inSection && !isMobile ? (
          // As Blacksmith: beside a second sidebar the word mark itself
          // collapses the sidebar; there is no separate button here.
          <button
            type='button'
            onClick={toggleSidebar}
            aria-label='Collapse sidebar'
            className='flex min-w-0 flex-1 items-center rounded-md outline-hidden focus-visible:ring-2 focus-visible:ring-sidebar-ring'
          >
            <ArcForgeWordmark aria-hidden className='h-8 w-auto text-strong' />
          </button>
        ) : (
          <Link
            to='/'
            onClick={() => setOpenMobile(false)}
            aria-label='Arc Forge console home'
            className='flex min-w-0 flex-1 items-center gap-2.5 rounded-md outline-hidden focus-visible:ring-2 focus-visible:ring-sidebar-ring'
          >
            <ArcForgeWordmark aria-hidden className='h-8 w-auto text-strong' />
          </Link>
        )}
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
        ) : inSection ? null : (
          <CollapseButton />
        )}
      </SidebarMenuItem>
    </SidebarMenu>
  )
}

export function CollapseButton() {
  const { toggleSidebar } = useSidebar()
  return (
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
  )
}
