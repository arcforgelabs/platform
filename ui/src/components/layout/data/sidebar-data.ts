import {
  BarChart3,
  Bell,
  Bot,
  CreditCard,
  House,
  LifeBuoy,
  Palette,
  Settings,
  ShieldCheck,
  Users,
  Wrench,
} from 'lucide-react'
import { type SidebarData } from '../types'

// As the Blacksmith console: the work at the top, the account at the foot,
// no group headings. A section with more than one page opens its own second
// sidebar (sections below).
export const sidebarData: SidebarData = {
  navGroups: [
    {
      title: 'Run',
      items: [
        { title: 'Home', url: '/', icon: House },
        { title: 'Agents', url: '/agents', icon: Bot },
        { title: 'Support', url: '/support', icon: LifeBuoy },
      ],
    },
    {
      title: 'Manage',
      place: 'bottom',
      items: [
        { title: 'Team', url: '/team', icon: Users },
        { title: 'Staff', url: '/staff', icon: Wrench, staffOnly: true },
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
          url: '/settings/security',
          icon: Settings,
          match: ['/settings'],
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
      title: 'Settings',
      paths: ['/settings', '/usage', '/billing'],
      items: [
        { title: 'Usage', url: '/usage', icon: BarChart3 },
        { title: 'Billing', url: '/billing', icon: CreditCard },
        {
          title: 'Sign-in and security',
          url: '/settings/security',
          icon: ShieldCheck,
        },
        { title: 'Appearance', url: '/settings/appearance', icon: Palette },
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
