import { createFileRoute } from '@tanstack/react-router'
import { CustomizeWorkspace } from '@/features/gateways/workspaces'

export const Route = createFileRoute('/_authenticated/customize')({
  validateSearch: (s: Record<string, unknown>): { section?: 'templates' } =>
    s.section === 'templates' ? { section: 'templates' } : {},
  component: CustomizeWorkspace,
})
