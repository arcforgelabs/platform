import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMe, WRITE_OUTCOME_UNKNOWN } from '@/lib/api'
import { useCreateOrganisation } from '@/lib/create-organisation'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Header } from '@/components/layout/header'

export function FirstOrganisation({ invitation }: { invitation?: string }) {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [waiting, setWaiting] = useState(false)
  const { data: me, refetch, isFetching } = useMe()
  const client = useQueryClient()
  const create = useCreateOrganisation()
  const receiptKey = (id: string) => [
    'invitation-name',
    me?.uid ?? me?.email,
    id,
  ]
  const organisation = invitation
    ? client.getQueryData<string>(receiptKey(invitation))
    : create.data?.name
  const unknown = create.error?.message === WRITE_OUTCOME_UNKNOWN
  const checkEmail = Boolean(invitation || create.data || unknown)

  const title = checkEmail ? 'Check your email' : 'Create your organisation'

  return (
    <>
      <Header title={title} />
      <main id='content' className='mx-auto w-full max-w-lg px-5 py-12'>
        <ol
          aria-label='Setup steps'
          className='mb-8 flex flex-wrap gap-4 text-sm text-muted-foreground'
        >
          {['Organisation', 'Email', 'Agent'].map((step, index) => (
            <li
              key={step}
              aria-current={index === Number(checkEmail) ? 'step' : undefined}
              className='aria-[current=step]:font-semibold aria-[current=step]:text-foreground'
            >
              {index + 1}. {step}
            </li>
          ))}
        </ol>
        <h1 className='console-page-title mb-3 text-2xl font-semibold tracking-tight'>
          {title}
        </h1>
        {checkEmail ? (
          <div className='space-y-5'>
            {unknown ? (
              <p role='alert'>
                We couldn’t confirm the request. Check for an invitation before
                you try again. Open the email link to finish setup.
              </p>
            ) : (
              <p role='status'>
                Open the invitation
                {organisation && (
                  <>
                    {' '}
                    for <strong>{organisation}</strong>
                  </>
                )}{' '}
                sent to <strong className='wrap-anywhere'>{me?.email}</strong>.
                Accept it to become the owner, then come back here.
              </p>
            )}
            {!unknown && (
              <Button
                disabled={isFetching || !invitation}
                onClick={async () => {
                  const result = await refetch()
                  setWaiting(
                    result.isError ||
                      !result.data?.accounts?.some(
                        (a) => a.id === invitation && a.role === 'owner'
                      )
                  )
                }}
              >
                {isFetching ? 'Checking…' : 'I accepted the invitation'}
              </Button>
            )}
            {waiting && (
              <p role='status'>
                We can’t see your organisation yet. Check that you accepted the
                invitation with this email, then try again.
              </p>
            )}
          </div>
        ) : (
          <form
            className='space-y-5'
            onSubmit={(event) => {
              event.preventDefault()
              if (name.trim() && !create.isPending)
                create.mutate(name.trim(), {
                  onSuccess: ({ id, name }) => {
                    client.setQueryData(receiptKey(id), name)
                    void navigate({
                      to: '/create-agent',
                      search: { account: id, invitation: id },
                      replace: true,
                    })
                  },
                })
            }}
          >
            <p className='text-muted-foreground'>
              Your organisation is where you keep your agents. If you work
              alone, you can use your own name.
            </p>
            <div className='space-y-2'>
              <Label htmlFor='organisation-name'>Organisation name</Label>
              <Input
                id='organisation-name'
                required
                maxLength={60}
                value={name}
                disabled={create.isPending}
                onChange={(event) => setName(event.target.value)}
              />
            </div>
            <p className='text-sm text-muted-foreground'>
              We’ll send an invitation to{' '}
              <strong className='wrap-anywhere'>{me?.email}</strong>. You don’t
              need to choose a plan yet.
            </p>
            {create.error && <p role='alert'>{create.error.message}</p>}
            <Button type='submit' disabled={!name.trim() || create.isPending}>
              {create.isPending ? 'Creating…' : 'Create organisation'}
            </Button>
          </form>
        )}
      </main>
    </>
  )
}
