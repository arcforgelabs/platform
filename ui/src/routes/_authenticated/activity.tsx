import { createFileRoute } from '@tanstack/react-router'
import { Activity } from '@/features/team/activity'

export const Route = createFileRoute('/_authenticated/activity')({
  validateSearch: (s: Record<string, unknown>): { account?: string } =>
    typeof s.account === 'string' ? { account: s.account } : {},
  component: Activity,
})
