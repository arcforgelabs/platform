import {
  BarChart3,
  Bell,
  Bot,
  CreditCard,
  House,
  MonitorCog,
  Palette,
  Plug,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Ticket,
  Users,
  Wrench,
} from 'lucide-react'
import { type SidebarData } from '../types'

// As the Blacksmith console: the work at the top (Support is Contact
// Support in the Settings menu, Samuel 25 Nov 2026), the account at the foot,
// no group headings. A section with more than one page opens its own second
// sidebar (sections below).
export const sidebarData: SidebarData = {
  navGroups: [
    {
      title: 'Run',
      items: [
        { title: 'Home', url: '/', icon: House },
        { title: 'Agents', url: '/agents', icon: Bot },
      ],
    },
    {
      title: 'Manage',
      place: 'bottom',
      items: [
        {
          title: 'Staff',
          url: '/staff',
          icon: Wrench,
          match: ['/staff'],
          staffOnly: true,
        },
        // Usage keeps its own button, but its pages sit in Settings
        // (Samuel, 24 Nov 2026): the button opens Settings on Usage.
        {
          title: 'Usage',
          url: '/usage',
          icon: BarChart3,
          match: ['/usage', '/billing'],
        },
        // Opens the person's menu, as the Blacksmith console.
        {
          title: 'Settings',
          url: '/settings/general',
          icon: Settings,
          match: ['/settings', '/team'],
          menu: 'settings',
        },
        {
          title: 'Notifications',
          url: '/',
          icon: Bell,
          menu: 'notifications',
        },
      ],
    },
  ],
  sections: [
    {
      title: 'Staff',
      paths: ['/staff'],
      staffOnly: true,
      items: [
        { title: 'Accounts', url: '/staff/accounts', icon: Users },
        { title: 'Provisioning', url: '/staff/provisioning', icon: MonitorCog },
        { title: 'Tickets', url: '/staff/tickets', icon: Ticket },
      ],
    },
    {
      title: 'Settings',
      paths: ['/settings', '/usage', '/billing', '/team'],
      items: [
        // General first: the settings about the person (Samuel, 25 Nov).
        { title: 'General', url: '/settings/general', icon: SlidersHorizontal },
        { title: 'Usage', url: '/usage', icon: BarChart3 },
        { title: 'Billing', url: '/billing', icon: CreditCard },
        { title: 'Security', url: '/settings/security', icon: ShieldCheck },
        { title: 'Appearance', url: '/settings/appearance', icon: Palette },
        { title: 'Integrations', url: '/settings/integrations', icon: Plug },
        // Team sits in Settings, as the Blacksmith console (Samuel, 25 Nov).
        { title: 'Team', url: '/team', icon: Users },
        // Each product's settings, under the product's own rail icon and
        // name (Samuel, 25 Nov 2026).
        { title: 'Agents', url: '/settings/agents', icon: Bot },
      ],
    },
  ],
}

// The section whose second sidebar this path opens, if any.
export function sectionOf(pathname: string) {
  return sidebarData.sections.find((s) =>
    s.paths.some((p) => pathname === p || pathname.startsWith(`${p}/`))
  )
}
