import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { useAccounts } from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import { Page } from '@/components/page'
import { BuyBox } from '@/features/onboarding/buy-box'
import { LocalGateway } from '@/features/onboarding/local-gateway'

export const Route = createFileRoute('/_authenticated/create-agent')({
  component: function CreateAgent() {
    const { data: accounts } = useAccounts()
    const owners = accounts?.filter((a) => a.role === 'owner') ?? []
    const [chosen, setChosen] = useState('')
    const [mode, setMode] = useState<'cloud' | 'local'>('cloud')
    if (!accounts) return <p role='status'>Loading accounts…</p>
    if (accounts.length > 0 && !owners.length)
      return <p role='status'>Only an account owner can create an agent.</p>
    const selected = owners.find((a) => a.id === chosen) ?? owners[0]
    const account = selected?.id
    // One account needs no picker (Samuel, 16 Nov 2026: no engine noise).
    const accountPicker = owners.length > 1 && (
      <label className='mb-4 flex flex-wrap items-center gap-2 text-sm'>
        Account{' '}
        <select
          aria-label='Account'
          className='max-w-full rounded-md border bg-background px-2 py-1.5'
          value={account}
          onChange={(e) => setChosen(e.target.value)}
        >
          {owners.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
    )
    if (mode === 'cloud')
      return (
        <BuyBox
          key={account}
          account={account}
          accountPicker={accountPicker}
          actions={
            <Button
              variant='link'
              className='px-0'
              onClick={() => setMode('local')}
            >
              Local setup
            </Button>
          }
        />
      )

    return (
      <Page
        title='Local setup'
        actions={
          <Button
            variant='link'
            className='px-0'
            onClick={() => setMode('cloud')}
          >
            Cloud setup
          </Button>
        }
      >
        {accountPicker}
        {account ? (
          <div className='space-y-4 text-sm'>
            <p className='text-muted-foreground'>
              Connect a Gateway you run on Linux. This does not grant Arc Forge
              access to your machine.
            </p>
            <LocalGateway
              key={account}
              account={account}
              accountName={selected?.name ?? 'account'}
              canManage
            />
          </div>
        ) : (
          <p>An Arc Forge account owner can pair a Local Gateway.</p>
        )}
      </Page>
    )
  },
})
