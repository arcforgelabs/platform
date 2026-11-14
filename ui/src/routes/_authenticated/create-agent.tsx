import { useState } from 'react'
import { createFileRoute } from '@tanstack/react-router'
import { useAccounts } from '@/lib/accounts-api'
import { BuyBox } from '@/features/onboarding/buy-box'

export const Route = createFileRoute('/_authenticated/create-agent')({
  component: function CreateAgent() {
    const { data: accounts } = useAccounts()
    const owners = accounts?.filter((a) => a.role === 'owner') ?? []
    const [chosen, setChosen] = useState('')
    if (!accounts) return <p role='status'>Loading accounts…</p>
    if (accounts.length === 0) return <BuyBox />
    if (!owners.length)
      return <p role='status'>Only an account owner can create an agent.</p>
    const account = owners.find((a) => a.id === chosen)?.id ?? owners[0].id
    return (
      <div>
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
        <BuyBox key={account} account={account} />
      </div>
    )
  },
})
