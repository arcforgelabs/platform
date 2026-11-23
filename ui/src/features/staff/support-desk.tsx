import { useEffect, useState } from 'react'
import { useMe } from '@/lib/api'
import { useAccountSearch } from '@/lib/staff-api'
import { identifierFrom } from '@/lib/support-desk'
import { Button } from '@/components/ui/button'
import { QueryView } from '@/components/page'
import { AccountCard } from './accounts'

// Shown by the support desk beside each ticket: the customer's accounts,
// and each account's card. Read only, like the Staff page's search; the
// Worker checks the staff role on every call.
export function SupportDeskPanel() {
  const me = useMe()
  const desk = me.data?.supportDesk ?? null
  const [uid, setUid] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    if (!desk || window.parent === window) return
    const listen = (e: MessageEvent) => {
      if (e.source !== window.parent) return
      const id = identifierFrom(desk, e)
      if (id !== undefined) setUid(id)
    }
    window.addEventListener('message', listen)
    window.parent.postMessage('chatwoot-dashboard-app:fetch-info', desk)
    return () => window.removeEventListener('message', listen)
  }, [desk])
  if (me.data && !me.data.staff)
    return (
      <p className='p-4 text-muted-foreground'>
        This page is for Arc Forge staff.
      </p>
    )
  if (me.data && !desk)
    return (
      <p className='p-4 text-muted-foreground'>
        The support desk is not set up.
      </p>
    )
  return (
    <main className='space-y-4 p-4'>
      {uid === undefined && (
        <p className='text-muted-foreground'>Waiting for the ticket…</p>
      )}
      {uid === null && (
        <p>
          This ticket is not from a signed-in console person (Chatwoot did not
          verify it). Check who they are before you do anything for an account.
        </p>
      )}
      {uid && <PersonAccounts key={uid} uid={uid} />}
    </main>
  )
}

function PersonAccounts({ uid }: { uid: string }) {
  const search = useAccountSearch(uid)
  const [open, setOpen] = useState<string | null>(null)
  return (
    <QueryView query={search} what='The accounts of this person'>
      {(r) => {
        // One account opens at once.
        const shown =
          open ?? (r.accounts.length === 1 ? r.accounts[0].id : null)
        return (
          <div className='space-y-4'>
            {r.accounts.length === 0 && (
              <p className='text-muted-foreground'>
                This person is in no account.
              </p>
            )}
            <div className='flex flex-wrap gap-2'>
              {r.accounts.map((a) => (
                <Button
                  key={a.id}
                  variant={shown === a.id ? 'default' : 'outline'}
                  onClick={() => setOpen(a.id)}
                >
                  {a.name} <span className='font-mono text-xs'>{a.id}</span>
                </Button>
              ))}
            </div>
            {shown && <AccountCard id={shown} />}
          </div>
        )
      }}
    </QueryView>
  )
}
