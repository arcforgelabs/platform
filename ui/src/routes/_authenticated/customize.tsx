import { createFileRoute } from '@tanstack/react-router'
import { CustomizeWorkspace } from '@/features/gateways/workspaces'

export const Route = createFileRoute('/_authenticated/customize')({
  validateSearch: (
    s: Record<string, unknown>
  ): { section?: 'templates'; account?: string } => ({
    ...(s.section === 'templates' ? { section: 'templates' } : {}),
    ...(typeof s.account === 'string' ? { account: s.account } : {}),
  }),
  component: CustomizeWorkspace,
})
