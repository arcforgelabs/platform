import { createFileRoute } from '@tanstack/react-router'
import { SettingsSecurity } from '@/features/settings/security'

const DONE = [
  'success',
  'cancelled',
  'error',
  'other-person',
  'sign-in',
] as const

export const Route = createFileRoute('/_authenticated/settings/security')({
  // The result of a change on the sign-in pages (ui/worker/routes/me-account.ts).
  validateSearch: (
    search: Record<string, unknown>
  ): { done?: (typeof DONE)[number] } =>
    DONE.includes(search.done as (typeof DONE)[number])
      ? { done: search.done as (typeof DONE)[number] }
      : {},
  component: SettingsSecurity,
})
