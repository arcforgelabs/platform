import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { useMe } from '@/lib/api'
import { Button } from '@/components/ui/button'

// After first sign-in the console suggests two-step sign-in. It is the
// person's choice (Samuel, 11 Nov 2026): Skip hides it on this device.
const KEY = 'two-step-nudge'

function seen() {
  try {
    return localStorage.getItem(KEY) === 'done'
  } catch {
    return false
  }
}

function remember() {
  try {
    localStorage.setItem(KEY, 'done')
  } catch {
    // Storage blocked: the suggestion shows again next time.
  }
}

export function TwoStepNudge() {
  const { data: me } = useMe()
  const [hidden, setHidden] = useState(seen)
  if (hidden || !me?.accountsUrl) return null

  const done = () => {
    remember()
    setHidden(true)
  }
  const href = `${me.accountsUrl.replace(/\/+$/, '')}/account-security/signing-in`

  return (
    <div className='mb-6 flex flex-wrap items-center gap-3 rounded-xl border p-4'>
      <ShieldCheck className='size-5 shrink-0' />
      <p className='min-w-0 flex-1 text-sm'>Turn on two-step sign-in.</p>
      <div className='flex gap-2'>
        <Button size='sm' asChild>
          <a href={href} onClick={done}>
            Set up
          </a>
        </Button>
        <Button size='sm' variant='ghost' onClick={done}>
          Skip
        </Button>
      </div>
    </div>
  )
}
