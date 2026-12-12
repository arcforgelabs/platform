import { useEffect, useState } from 'react'
import { useMe } from '@/lib/api'
import { useAccountSearch } from '@/lib/staff-api'
import { useIssueSupportCode } from '@/lib/support-api'
import { deskContextFrom } from '@/lib/support-desk'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { QueryView } from '@/components/page'
import { AccountCard } from './accounts'

// Shown by the support desk beside each ticket: the customer's accounts,
// and each account's card, or a code for linking an email or SMS request.
export function SupportDeskPanel() {
  const me = useMe()
  const desk = me.data?.supportDesk ?? null
  const [context, setContext] = useState<ReturnType<typeof deskContextFrom>>()
  useEffect(() => {
    if (!desk || window.parent === window) return
    const listen = (e: MessageEvent) => {
      if (e.source !== window.parent) return
      const next = deskContextFrom(desk, e)
      if (next) setContext(next)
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
      {!context && (
        <p className='text-muted-foreground'>Waiting for the ticket…</p>
      )}
      {context?.uid === null && (
        <p>
          This ticket is not from a signed-in console person (Chatwoot did not
          verify it). Check who they are before you do anything for an account.
        </p>
      )}
      {context?.uid && <PersonAccounts key={context.uid} uid={context.uid} />}
      {context?.external && me.data?.supportClaims && (
        <SupportCode
          key={`${context.external.inboxId}/${context.external.conversationId}`}
          conversation={context.external}
        />
      )}
    </main>
  )
}

function SupportCode({
  conversation,
}: {
  conversation: { inboxId: number; conversationId: number }
}) {
  const issue = useIssueSupportCode()
  return (
    <section className='space-y-3'>
      <Button
        disabled={issue.isPending || !!issue.data}
        onClick={() => issue.mutate(conversation)}
      >
        {issue.isPending ? 'Generating…' : 'Generate support code'}
      </Button>
      {issue.data && (
        <div className='space-y-2'>
          <Label htmlFor='chatwoot-support-code'>
            Reply in this conversation with this message
          </Label>
          <Textarea
            id='chatwoot-support-code'
            readOnly
            rows={4}
            onFocus={(event) => event.target.select()}
            value={`To add this request to your Arc Forge account, sign in, open Support, and choose Link a request. Enter this code within 24 hours: ${issue.data.code}`}
          />
        </div>
      )}
      {issue.error && (
        <p role='alert' className='text-sm text-destructive'>
          {issue.error.message}
        </p>
      )}
    </section>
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
