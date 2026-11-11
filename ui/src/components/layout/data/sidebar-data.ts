import {
  AppWindow,
  ArchiveRestore,
  BarChart3,
  Bot,
  CreditCard,
  FileText,
  LifeBuoy,
  Users,
} from 'lucide-react'
import { type SidebarData } from '../types'

// Design: arcforgelabs/platform#172.
export const sidebarData: SidebarData = {
  navGroups: [
    {
      title: 'Run',
      items: [
        { title: 'Agents', url: '/', icon: Bot },
        { title: 'Backups', url: '/backups', icon: ArchiveRestore },
        { title: 'Apps', url: '/apps', icon: AppWindow },
        { title: 'Support', url: '/support', icon: LifeBuoy },
        { title: 'Reports', url: '/reports', icon: FileText },
      ],
    },
    {
      title: 'Manage',
      items: [
        { title: 'Team', url: '/team', icon: Users },
        { title: 'Usage', url: '/usage', icon: BarChart3 },
        { title: 'Billing', url: '/billing', icon: CreditCard },
      ],
    },
  ],
}
