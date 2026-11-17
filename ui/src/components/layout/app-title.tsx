import { Link } from '@tanstack/react-router'
import { PanelLeft, X } from 'lucide-react'
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { ArcForgeMark } from '../arc-forge-mark'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'

// The sidebar head, as the Blacksmith console: the open sidebar shows the
// mark and the ARC FORGE word mark in Geist Pixel, with the collapse button
// at its right. The icon rail shows only the mark; a click on it opens the
// sidebar again, and a tooltip says so.
export function AppTitle() {
  const { setOpenMobile, state, isMobile, toggleSidebar } = useSidebar()

  if (state === 'collapsed' && !isMobile) {
    return (
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton
            size='lg'
            tooltip='Expand sidebar'
            onClick={toggleSidebar}
            className='justify-center'
          >
            <ArcForgeMark aria-hidden className='size-5! shrink-0' />
            <span className='sr-only'>Expand sidebar</span>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    )
  }

  return (
    <SidebarMenu>
      <SidebarMenuItem className='flex h-12 items-center gap-1 ps-2'>
        <Link
          to='/'
          onClick={() => setOpenMobile(false)}
          aria-label='Arc Forge console home'
          className='flex min-w-0 flex-1 items-center gap-2.5 rounded-md outline-hidden focus-visible:ring-2 focus-visible:ring-sidebar-ring'
        >
          <ArcForgeMark aria-hidden className='size-6 shrink-0' />
          <span className='truncate pt-px font-pixel text-2xl leading-none tracking-[0.02em] text-strong'>
            ARC FORGE
          </span>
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
