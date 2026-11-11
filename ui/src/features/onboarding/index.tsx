import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { AccountError, useAccounts, useCreateAccount } from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

// First visit after self sign-up: the person has no account yet. One field,
// one button. The Worker makes the account (a Keycloak Organization) with
// the person as Owner. A person who came by an invite already has one, so
// they never see this step.
export function NameAccount() {
  const [name, setName] = useState('')
  const create = useCreateAccount()
  const navigate = useNavigate()
  const error =
    create.error instanceof AccountError
      ? create.error.message
      : create.error
        ? 'Could not create the account. Try again.'
        : null

  return (
    <main
      id='content'
      className='flex flex-1 items-center justify-center p-4 sm:p-8'
    >
      <form
        className='flex w-full max-w-sm flex-col gap-4'
        onSubmit={(e) => {
          e.preventDefault()
          create.mutate(name, {
            onSuccess: (account) => {
              if (!account.pending)
                void navigate({
                  to: '/accounts/$account/buy',
                  params: { account: account.id },
                })
            },
          })
        }}
      >
        <h1 className='text-xl font-semibold'>Name your account</h1>
        <div className='flex flex-col gap-2'>
          <Label htmlFor='account-name'>Account name</Label>
          <Input
            id='account-name'
            value={name}
            maxLength={60}
            autoFocus
            required
            placeholder='Your company or your name'
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'account-name-error' : undefined}
            onChange={(e) => setName(e.target.value)}
          />
          {error && (
            <p
              id='account-name-error'
              className='text-sm text-destructive'
              role='alert'
            >
              {error}
            </p>
          )}
        </div>
        {create.data?.pending ? (
          <p className='text-sm' role='status'>
            Open the link we sent to your email to finish.
          </p>
        ) : (
          <Button type='submit' disabled={!name.trim() || create.isPending}>
            Create account
          </Button>
        )}
      </form>
    </main>
  )
}

// Shows NameAccount in place of the page while the person has no account.
export function AccountGate({ children }: { children: React.ReactNode }) {
  const { data: accounts } = useAccounts()
  if (accounts && accounts.length === 0) return <NameAccount />
  return children
}
