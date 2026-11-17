import {
  AppWindow,
  ArchiveRestore,
  BarChart3,
  Bot,
  CreditCard,
  FileText,
  House,
  LifeBuoy,
  Palette,
  Settings,
  ShieldCheck,
  Users,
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
        { title: 'Backups', url: '/backups', icon: ArchiveRestore },
        { title: 'Apps', url: '/apps', icon: AppWindow },
        { title: 'Reports', url: '/reports', icon: FileText },
        { title: 'Support', url: '/support', icon: LifeBuoy },
      ],
    },
    {
      title: 'Manage',
      place: 'bottom',
      items: [
        { title: 'Team', url: '/team', icon: Users },
        {
          title: 'Usage and billing',
          url: '/usage',
          icon: BarChart3,
          match: ['/usage', '/billing'],
        },
        {
          title: 'Settings',
          url: '/settings/security',
          icon: Settings,
          match: ['/settings'],
        },
      ],
    },
  ],
  sections: [
    {
      title: 'Usage and billing',
      paths: ['/usage', '/billing'],
      items: [
        { title: 'Usage', url: '/usage', icon: BarChart3 },
        { title: 'Billing', url: '/billing', icon: CreditCard },
      ],
    },
    {
      title: 'Settings',
      paths: ['/settings'],
      items: [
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
