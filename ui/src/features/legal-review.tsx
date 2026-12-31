import { useState } from 'react'
import { ArrowUpRight, FileText } from 'lucide-react'
import { sendJson, signOutUrl, type Me } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { ArcForgeWordmark } from '@/components/arc-forge-wordmark'

export function CookieChoices() {
  return (
    <Button
      type='button'
      variant='link'
      size='sm'
      onClick={() => {
        const consent = (
          window as Window & {
            zaraz?: { consent?: { APIReady: boolean; modal: boolean } }
          }
        ).zaraz?.consent
        if (consent?.APIReady) consent.modal = true
        else
          window.open(
            'https://arcforge.au/legal/choices',
            '_blank',
            'noopener,noreferrer'
          )
      }}
    >
      Cookie choices
    </Button>
  )
}

export function LegalReview({
  review,
  email,
}: {
  review: NonNullable<Me['legal']>
  email: string
}) {
  const [checked, check] = useState(false)
  const [busy, save] = useState(false)
  const [error, fail] = useState('')
  async function agree() {
    if (!checked || busy) return
    save(true)
    fail('')
    try {
      const receipt = await sendJson<{ accepted: boolean }>(
        'POST',
        '/api/me/legal',
        { ...review, agree: true }
      )
      if (receipt.accepted !== true) throw new Error()
      window.location.reload()
    } catch {
      fail(
        'We could not confirm your agreement. Reload this page to check the latest terms.'
      )
      save(false)
      check(false)
    }
  }
  return (
    <main className='grid min-h-svh place-items-center bg-background px-4 py-10 text-foreground'>
      <div className='w-full max-w-lg space-y-6'>
        <ArcForgeWordmark className='h-5 w-auto' aria-label='Arc Forge' />
        <section
          aria-labelledby='review-heading'
          className='space-y-6 rounded-2xl border bg-card p-6 text-card-foreground shadow-sm sm:p-8'
        >
          <header className='space-y-2'>
            <h1
              id='review-heading'
              className='text-2xl font-semibold tracking-tight'
            >
              Review your terms
            </h1>
            <p className='text-sm break-all text-muted-foreground'>
              Signed in as {email}
            </p>
          </header>
          <div className='divide-y rounded-xl border'>
            {(
              [
                ['terms', 'Terms of Service', review.termsVersion],
                ['legal/use', 'Acceptable Use Policy', review.useVersion],
              ] as const
            ).map(([path, title, version]) => (
              <a
                key={path}
                href={'https://arcforge.au/' + path}
                target='_blank'
                rel='noopener noreferrer'
                className='flex items-center gap-3 p-4 text-sm hover:bg-muted'
              >
                <FileText className='size-5 text-muted-foreground' />
                <span className='flex-1 font-medium'>
                  {title}
                  <span className='mt-1 block text-xs text-muted-foreground tabular-nums'>
                    Version {version}
                  </span>
                </span>
                <ArrowUpRight className='size-4' />
                <span className='sr-only'>Opens in a new tab</span>
              </a>
            ))}
          </div>
          <div className='flex gap-3 text-sm leading-5'>
            <Checkbox
              className='mt-0.5'
              id='agree'
              checked={checked}
              disabled={busy}
              onCheckedChange={(value) => check(value === true)}
            />
            <label htmlFor='agree'>{review.statement}</label>
          </div>
          <p className='text-sm leading-5 text-muted-foreground'>
            We save your user ID, the versions and the time you agree. Read our{' '}
            <a
              className='underline underline-offset-4'
              href='https://arcforge.au/privacy'
              target='_blank'
              rel='noreferrer'
            >
              Privacy Policy
            </a>
            .
          </p>
          {error && (
            <p role='alert' className='text-sm text-destructive'>
              {error}{' '}
              <button
                className='underline'
                onClick={() => window.location.reload()}
              >
                Reload
              </button>
            </p>
          )}
          <div className='flex flex-wrap items-center justify-between gap-3'>
            <Button asChild variant='ghost'>
              <a href={signOutUrl}>Sign out</a>
            </Button>
            <Button disabled={!checked || busy} onClick={agree}>
              {busy ? 'Saving…' : 'Agree and continue'}
            </Button>
          </div>
        </section>
        <div className='text-center'>
          <CookieChoices />
        </div>
      </div>
    </main>
  )
}
