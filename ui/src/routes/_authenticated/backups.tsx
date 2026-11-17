import { createFileRoute } from '@tanstack/react-router'
import { Backups } from '@/features/backups'

// ?agent=<name> shows that agent's backups only (from the agent card menu).
export const Route = createFileRoute('/_authenticated/backups')({
  validateSearch: (s: Record<string, unknown>): { agent?: string } =>
    typeof s.agent === 'string' && s.agent ? { agent: s.agent } : {},
  component: Backups,
})
