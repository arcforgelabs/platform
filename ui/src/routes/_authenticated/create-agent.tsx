import { useState, useContext } from 'react'
import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { ChevronDown } from 'lucide-react'
import { useAccounts } from '@/lib/accounts-api'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { AgentsPage } from '@/features/gateways/pilot'
import { BuyBox, PlanArt } from '@/features/onboarding/buy-box'
import { CloudAgent } from '@/features/onboarding/cloud-agent'
import { LocalGateway } from '@/features/onboarding/local-gateway'
import { NewAgent, type Identity } from '@/features/onboarding/new-agent'
import { readPurchaseSelection } from '@/features/onboarding/purchase-intent'
import { TemplateContext } from '@/features/onboarding/template-draft'

export const Route = createFileRoute('/_authenticated/create-agent')({
  validateSearch: (search: Record<string, unknown>): { account?: string } => ({
    account: typeof search.account === 'string' ? search.account : undefined,
  }),
  component: function CreateAgent() {
    const { account: requested } = Route.useSearch()
    return (
      <>
        <Header title='Create an agent' />
        <AgentSetup key={requested} requested={requested} />
      </>
    )
  },
})

function AgentSetup({ requested }: { requested?: string }) {
  const { save: pendingCleanup } = useContext(TemplateContext)
  const { data: accounts } = useAccounts()
  const owners = accounts?.filter((a) => a.role === 'owner') ?? []
  const [chosen, setChosen] = useState(requested ?? '')

  if (!accounts) return <p role='status'>Loading accounts…</p>
  if (
    (accounts.length > 0 && !owners.length) ||
    (chosen && !owners.some((a) => a.id === chosen))
  )
    return <p role='status'>Only an account owner can create an agent.</p>
  const selected = owners.find((a) => a.id === chosen) ?? owners[0]
  const account = selected?.id

  return (
    <Setup
      key={account}
      account={account}
      name={selected?.name}
      picker={
        owners.length > 1 && (
          <label className='relative flex items-center gap-2 text-sm text-muted-foreground'>
            Account
            <select
              aria-label='Account'
              className='max-w-44 appearance-none rounded-lg border bg-card py-2 ps-3 pe-9 text-foreground'
              value={account}
              onChange={(e) => {
                pendingCleanup()
                setChosen(e.target.value)
              }}
            >
              {owners.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <ChevronDown className='pointer-events-none absolute end-3 size-4' />
          </label>
        )
      }
    />
  )
}
function Setup({
  account,
  name,
  picker,
}: {
  account?: string
  name?: string
  picker: React.ReactNode
}) {
  const [mode, setMode] = useState<'cloud' | 'local'>('cloud')
  const pending = useContext(TemplateContext)
  const navigate = useNavigate()
  const [returned] = useState(() =>
    pending.draft?.account === account ? pending.draft : null
  )
  const [draft, save] = useState<Identity>(
    returned?.review ?? { name: '', avatar: '' }
  )
  const [resume, setResume] = useState(returned?.identity)
  const [review, openReview] = useState(false)
  const fresh = account && !readPurchaseSelection(account)?.sku
  if (fresh && !review)
    return (
      <>
        <AgentsPage />
        <NewAgent
          picker={picker}
          onCancelEdit={() => {
            setResume(undefined)
            openReview(true)
          }}
          initial={resume ?? draft}
          editing={!!draft.name}
          onBrowse={(identity) => {
            pending.save({ account, identity, review: draft })
            void navigate({
              to: '/customize',
              search: { section: 'templates' },
              replace: true,
            })
          }}
          onReview={(next) => {
            setResume(undefined)
            save(next)
            openReview(true)
          }}
        />
      </>
    )
  return (
    <main id='content' className='mx-auto w-full max-w-5xl px-5 py-7 md:px-10'>
      <div className='flex flex-wrap items-center justify-between gap-4'>
        <h1 className='text-2xl font-semibold tracking-tight max-md:sr-only'>
          Create an agent
        </h1>
        {picker}
      </div>
      <div
        className='mt-7 inline-flex gap-1 rounded-lg bg-muted p-1'
        aria-label='Gateway hosting'
        role='group'
      >
        {(['cloud', 'local'] as const).map((m) => (
          <Button
            type='button'
            key={m}
            size='sm'
            variant={mode === m ? 'secondary' : 'ghost'}
            className={mode === m ? 'bg-background shadow-sm' : ''}
            aria-pressed={mode === m}
            onClick={() => setMode(m)}
          >
            {m === 'cloud' ? 'Cloud' : 'Local'}
          </Button>
        ))}
      </div>
      <div hidden={mode !== 'cloud'}>
        {account && !readPurchaseSelection(account)?.sku ? (
          <CloudAgent
            key={account}
            account={account}
            name={name}
            draft={draft}
            edit={() => openReview(false)}
          />
        ) : (
          <BuyBox account={account} />
        )}
      </div>
      {mode === 'local' && (
        <div className='mt-7 space-y-6'>
          <div className='flex items-center gap-5 rounded-xl border bg-card p-5'>
            <PlanArt art='local' />
            <div>
              <h2 className='text-lg font-medium'>Connect a local gateway</h2>
              <p className='mt-1 text-sm text-muted-foreground'>
                Use your own Linux computer. Pairing does not give Arc Forge
                access to it.
              </p>
            </div>
          </div>
          {account ? (
            <LocalGateway
              account={account}
              accountName={name ?? 'account'}
              canManage
            />
          ) : (
            <p>An Arc Forge account owner can pair a Local Gateway.</p>
          )}
        </div>
      )}
    </main>
  )
}
