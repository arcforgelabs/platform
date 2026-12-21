import { useLayout } from '@/context/layout-provider'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarRail,
} from '@/components/ui/sidebar'
import { AppTitle } from './app-title'
import { sidebarData } from './data/sidebar-data'
import { NavGroup } from './nav-group'
import { OrgSwitcher } from './org-switcher'
import { PilotInbox } from './pilot-inbox'
import { SidebarLive } from './sidebar-live'

// As the Blacksmith console: word mark, account switcher, the work, then
// the account items and the live box at the foot.
export function AppSidebar() {
  const { collapsible, variant } = useLayout()
  return (
    <Sidebar collapsible={collapsible} variant={variant}>
      <SidebarHeader className='gap-1 pb-0'>
        <AppTitle />
        <OrgSwitcher />
      </SidebarHeader>
      <SidebarContent>
        {sidebarData.navGroups.map((props) => (
          <NavGroup key={props.title} {...props} />
        ))}
      </SidebarContent>
      <SidebarFooter>
        <PilotInbox />
        <SidebarLive />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
