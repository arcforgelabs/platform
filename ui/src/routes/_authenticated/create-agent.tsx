import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { useAccounts } from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import { BuyBox } from '@/features/onboarding/buy-box'
import { LocalGateway } from '@/features/onboarding/local-gateway'

export const Route = createFileRoute('/_authenticated/create-agent')({
  validateSearch: (search: Record<string, unknown>): { account?: string } => ({
    account: typeof search.account === 'string' ? search.account : undefined,
  }),
  component: function CreateAgent() {
    const { account: requested } = Route.useSearch()
    return <AgentSetup key={requested} requested={requested} />
  },
})

function AgentSetup({ requested }: { requested?: string }) {
  const { data: accounts } = useAccounts()
  const owners = accounts?.filter((a) => a.role === 'owner') ?? []
  const [chosen, setChosen] = useState(requested ?? '')
  const [mode, setMode] = useState<'cloud' | 'local'>('cloud')
  if (!accounts) return <p role='status'>Loading accounts…</p>
  if (
    (accounts.length > 0 && !owners.length) ||
    (chosen && !owners.some((a) => a.id === chosen))
  )
    return <p role='status'>Only an account owner can create an agent.</p>
  const selected = owners.find((a) => a.id === chosen) ?? owners[0]
  const account = selected?.id
  // One account needs no picker (Samuel, 16 Nov 2026: no engine noise).
  return (
    <div>
      <div className='flex flex-wrap gap-2 p-4' aria-label='Gateway hosting'>
        <Button
          variant={mode === 'cloud' ? 'default' : 'outline'}
          aria-pressed={mode === 'cloud'}
          onClick={() => setMode('cloud')}
        >
          Cloud
        </Button>
        <Button
          variant={mode === 'local' ? 'default' : 'outline'}
          aria-pressed={mode === 'local'}
          onClick={() => setMode('local')}
        >
          Local
        </Button>
      </div>
      {owners.length > 1 && (
        <label className='block p-4'>
          Account{' '}
          <select
            aria-label='Account'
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
      )}
      {mode === 'cloud' ? (
        <BuyBox key={account} account={account} />
      ) : account ? (
        <div className='space-y-4 p-4'>
          <p>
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
        <p className='p-4'>
          An Arc Forge account owner can pair a Local Gateway.
        </p>
      )}
    </div>
  )
}
