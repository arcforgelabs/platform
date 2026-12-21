import { createFileRoute } from '@tanstack/react-router'
import { AgentsPage } from '@/features/gateways/pilot'

export const Route = createFileRoute('/_authenticated/agents')({
  validateSearch: (
    s: Record<string, unknown>
  ): { backup?: string; tool?: 'import' } =>
    s.tool === 'import'
      ? { tool: 'import' }
      : typeof s.backup === 'string' && s.backup
        ? { backup: s.backup }
        : {},
  component: AgentsPage,
})
