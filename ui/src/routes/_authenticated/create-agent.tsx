import { useState, useContext } from 'react'
import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { Laptop, Cloud } from 'lucide-react'
import { useAccounts } from '@/lib/accounts-api'
import { consolePreview } from '@/lib/console-preview'
import { Button } from '@/components/ui/button'
import { Header } from '@/components/layout/header'
import { useOrganisation } from '@/components/layout/use-organisation'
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
    return <AgentSetup />
  },
})

function AgentSetup() {
  const { data: accounts, isError } = useAccounts()
  const { active, requested } = useOrganisation()
  const message = isError
    ? 'Account unavailable.'
    : !accounts
      ? 'Loading accounts...'
      : (accounts.length || requested !== undefined) && active?.role !== 'owner'
        ? 'Only an account owner can create an agent.'
        : null
  if (message)
    return (
      <>
        <Header title='Create an agent' />
        <p role='status'>{message}</p>
      </>
    )
  return <Setup key={active?.id} account={active?.id} name={active?.name} />
}
function Setup({ account, name }: { account?: string; name?: string }) {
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
  const showFunding = fresh && consolePreview
  if (showFunding && !review)
    return (
      <>
        <AgentsPage />
        <NewAgent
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
              search: { section: 'templates', account },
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
  const local = (
    <Button
      type='button'
      size='sm'
      variant='outline'
      onClick={() => setMode('local')}
    >
      <Laptop />
      Local
    </Button>
  )
  return (
    <>
      <Header title='Create an agent' />
      <main
        id='content'
        className='mx-auto w-full max-w-5xl px-5 py-7 md:px-10'
      >
        <div className='flex flex-wrap items-center justify-between gap-4'>
          <h1 className='console-page-title text-2xl font-semibold tracking-tight'>
            Create an agent
          </h1>
          {!showFunding && mode === 'cloud' && local}
        </div>
        <div hidden={mode !== 'cloud'}>
          {account && showFunding ? (
            <CloudAgent
              local={local}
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
            <div className='flex items-start gap-4 rounded-xl border bg-card p-5'>
              <div className='hidden sm:block'>
                <PlanArt art='local' />
              </div>
              <div className='flex-1'>
                <div className='flex flex-wrap items-center justify-between gap-2'>
                  <h2 className='font-medium'>Connect a local gateway</h2>
                  <Button
                    type='button'
                    size='sm'
                    variant='outline'
                    onClick={() => setMode('cloud')}
                  >
                    <Cloud />
                    Cloud
                  </Button>
                </div>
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
    </>
  )
}
