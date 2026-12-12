import { createFileRoute } from '@tanstack/react-router'
import { Support } from '@/features/support'

export const Route = createFileRoute('/_authenticated/support')({
  validateSearch: (
    search: Record<string, unknown>
  ): { account?: string; ticket?: string } => {
    const account = search.account
    if (
      typeof account !== 'string' ||
      !/^c[0-9a-hjkmnp-tv-z]{5}$/.test(account)
    )
      return {}
    const ticket = search.ticket
    return {
      account,
      ticket:
        typeof ticket === 'string' && /^s[0-9a-hjkmnp-tv-z]{9}$/.test(ticket)
          ? ticket
          : undefined,
    }
  },
  component: Support,
})
