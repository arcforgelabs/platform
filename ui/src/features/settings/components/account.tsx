import { useEffect } from 'react'
import { toast } from 'sonner'
import {
  type MeAccount,
  useMeAccount,
  connectMeAccount,
  NeedAccountSignIn,
} from '@/lib/me-account-api'
import { Button } from '@/components/ui/button'
import { ContentSection } from './content-section'

// The parts of the person's account page that General and Security share.
// Both read the account through the Worker, as the person; a change runs on
// the Arc Forge sign-in pages and comes back to the page it started on.

export const DONE = [
  'success',
  'cancelled',
  'error',
  'other-person',
  'sign-in',
] as const
export type Done = (typeof DONE)[number]

// The result of a change on the sign-in pages (ui/worker/routes/me-account.ts).
export function validateDone(search: Record<string, unknown>): {
  done?: Done
} {
  return DONE.includes(search.done as Done) ? { done: search.done as Done } : {}
}

export const shown = {
  success: 'Saved.',
  cancelled: 'Nothing was changed.',
  error: 'That did not work. Try again.',
  'other-person':
    'That sign-in was another person. To use another account, sign out first.',
}

export function when(ms: number | null): string {
  if (!ms) return ''
  return new Date(ms).toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function Row({
  title,
  detail,
  children,
}: {
  title: string
  detail?: string
  children?: React.ReactNode
}) {
  return (
    <div className='flex min-h-14 items-center justify-between gap-4 py-3'>
      <div className='min-w-0'>
        <p className='truncate text-sm font-medium'>{title}</p>
        {detail && (
          <p className='truncate text-xs text-muted-foreground'>{detail}</p>
        )}
      </div>
      <div className='flex shrink-0 gap-2'>{children}</div>
    </div>
  )
}

export function Go({
  href,
  children,
  variant = 'outline',
}: {
  href: string
  children: React.ReactNode
  variant?: 'outline' | 'destructive'
}) {
  return (
    <Button asChild size='sm' variant={variant}>
      <a href={href}>{children}</a>
    </Button>
  )
}

export function Part({
  title,
  desc,
  children,
}: {
  title: string
  desc: string
  children: React.ReactNode
}) {
  return (
    <section>
      <div className='px-5 pt-4 pb-1'>
        <h2 className='text-sm font-medium text-strong'>{title}</h2>
        <p className='text-sm text-muted-foreground'>{desc}</p>
      </div>
      <div className='divide-y px-5'>{children}</div>
    </section>
  )
}

// One account page: the result of the last change, then the account, or
// what to do when it cannot be read.
export function AccountPage({
  title,
  done,
  clearDone,
  children,
}: {
  title: string
  done?: Done
  clearDone: () => void
  children: (a: MeAccount) => React.ReactNode
}) {
  const { data, error, isError, isPending } = useMeAccount()
  const signIn = error instanceof NeedAccountSignIn

  useEffect(() => {
    if (!done) return
    if (done === 'success') toast.success(shown.success)
    else if (done === 'cancelled') toast(shown.cancelled)
    else if (done !== 'sign-in') toast.error(shown[done])
    clearDone()
  }, [done, clearDone])

  return (
    <ContentSection title={title}>
      {data ? (
        children(data)
      ) : signIn ? (
        <div className='space-y-3'>
          <p className='text-sm text-muted-foreground'>
            To see your account settings, confirm it is you.
          </p>
          <Button size='sm' onClick={() => connectMeAccount({ ask: true })}>
            Confirm it is you
          </Button>
        </div>
      ) : isError ? (
        <div className='space-y-3'>
          <p className='text-sm text-muted-foreground'>
            Your account settings are not available right now.
          </p>
          <Button
            variant='outline'
            size='sm'
            onClick={() => connectMeAccount()}
          >
            Try again
          </Button>
        </div>
      ) : isPending ? (
        <p className='text-sm text-muted-foreground'>Loading…</p>
      ) : (
        <></>
      )}
    </ContentSection>
  )
}
