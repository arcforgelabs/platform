import { useId, useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { ArrowLeft, ArrowRight, CheckIcon } from 'lucide-react'
import {
  AccountError,
  type Product,
  startOrder,
  useProducts,
} from '@/lib/accounts-api'
import {
  AGENT_NAME_ERROR,
  AGENT_NAME_PATTERN,
  AGENT_NAMES,
} from '@/lib/agent-names'
import { ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'
import { AgentSetup } from './agent-setup'
import { readPurchaseIntent, readPurchaseSelection } from './purchase-intent'

// A$ with cents only when there are cents: A$865, A$951.50.
function aud(v: number) {
  return (
    'A$' +
    v.toLocaleString('en-AU', {
      minimumFractionDigits: Number.isInteger(v) ? 0 : 2,
      maximumFractionDigits: 2,
    })
  )
}

// The total with GST, in small print under the price (Samuel, 16 Nov 2026:
// put the offer and the spend in front of the buyer, fairly; 17 Nov 2026:
// fewer words, so the buyer can scan the plan).
function gstLine(p: Product) {
  const gst = p.gst_percent ?? 0
  if (p.price_aud_month == null || !gst) return ''
  const total = aud(Math.round(p.price_aud_month * (100 + gst)) / 100)
  return p.gst_australia_only
    ? `${total}/mo with GST in Australia. No GST elsewhere.`
    : `${total}/mo with GST.`
}

const TERMS = 'https://arcforge.au/terms'

// The Owner buys a box for one account. With no account, this is the first
// box, and the person names the account too: the account is made when the
// first payment lands. The buyer sees the selected or suggested name before
// checkout.
export function BuyBox({
  account,
  actions,
  accountPicker,
}: {
  account?: string
  actions?: React.ReactNode
  accountPicker?: React.ReactNode
}) {
  const navigate = useNavigate()
  const products = useProducts(account)
  const [saved] = useState(() => readPurchaseSelection(account))
  const [step, setStep] = useState<'Name' | 'Plan'>(
    saved?.sku ? 'Plan' : 'Name'
  )
  const [picked, setPicked] = useState(saved?.sku ?? '')
  const [name, setName] = useState(saved?.accountName ?? '')
  const [agentName, setAgentName] = useState(saved?.agentName ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const nameFormId = useId()
  const nameErrorId = useId()
  const blocked = busy || (!account && !name.trim())

  // Only plans whose buy button works are listed (Samuel, 16 Nov 2026:
  // the console matches the pricing page; other plans are "Notify me" there).
  const list = (products.data ?? []).filter((p) => p.on_sale !== false)
  // A fresh checkout preselects the sole plan. The buyer explicitly chooses
  // any replacement for a retired plan from a saved checkout.
  const sku = list.some((p) => p.sku === picked)
    ? picked
    : list.length === 1 && !saved?.sku
      ? list[0].sku
      : ''
  const priced = list.some((p) => p.price_aud_month != null)
  const canResume =
    saved?.sku && products.isSuccess && !list.some((p) => p.sku === saved.sku)
  const notConnected =
    products.error instanceof ApiError && products.error.status === 404

  function continueToPlans() {
    const chosen = agentName.trim()
    if (chosen && !AGENT_NAME_PATTERN.test(chosen)) {
      setError(AGENT_NAME_ERROR)
      return
    }
    // Keep an older unnamed order's selection replayable. New drafts commit
    // the shown suggestion as the name before the user chooses a plan.
    setAgentName(
      chosen ||
        (saved?.sku && !saved.agentName
          ? ''
          : AGENT_NAMES[Math.floor(Math.random() * AGENT_NAMES.length)])
    )
    setError('')
    setStep('Plan')
  }

  async function pay(resume = false) {
    setError('')
    setBusy(true)
    try {
      // Store only the purchase intent/UUID, never a Stripe client secret.
      // A lost admission response and a reload reuse this same request.
      const order =
        resume && saved ? saved : { sku, accountName: name, agentName }
      const chosenName = order.agentName.trim()
      const selection = JSON.stringify([
        account ?? null,
        order.sku,
        account ? null : order.accountName.trim(),
        ...(chosenName ? [chosenName] : []),
      ])
      const previous = readPurchaseIntent()
      if (resume && previous?.selection !== selection)
        throw new AccountError(409, 'This checkout is no longer available.')
      const intent =
        previous?.selection === selection
          ? previous
          : { selection, request: crypto.randomUUID() }
      sessionStorage.setItem('purchase-intent', JSON.stringify(intent))
      const { order_id } = intent.order_id
        ? { order_id: intent.order_id }
        : await startOrder(account, {
            sku: order.sku,
            ...(!account ? { account_name: order.accountName } : {}),
            ...(chosenName ? { agent_name: chosenName } : {}),
            request_id: intent.request,
          })
      // Acknowledged admission survives a failed navigation. Do not replace a
      // different purchase started while this response was in flight.
      if (readPurchaseIntent()?.request === intent.request)
        sessionStorage.setItem(
          'purchase-intent',
          JSON.stringify({ ...intent, order_id })
        )
      await navigate({
        to: '/purchase/$order',
        params: { order: order_id },
        search: { account },
      })
    } catch (err) {
      setError(
        err instanceof AccountError
          ? err.message
          : 'Could not start the payment. Try again.'
      )
      setBusy(false)
    }
  }

  const editor =
    step === 'Name' && !products.error
      ? {
          form: (
            <form
              id={nameFormId}
              className='contents'
              onSubmit={(event) => {
                event.preventDefault()
                if (!blocked) continueToPlans()
              }}
            >
              {accountPicker}
              {!account && (
                <div className='flex flex-col gap-2'>
                  <Label htmlFor='account-name'>Team or business name</Label>
                  <Input
                    id='account-name'
                    value={name}
                    maxLength={60}
                    required
                    onChange={(event) => setName(event.target.value)}
                  />
                </div>
              )}
            </form>
          ),
          control: (
            <div className='flex min-w-0 flex-1 items-center gap-2'>
              <Input
                form={nameFormId}
                aria-label='Agent name'
                aria-describedby={error ? nameErrorId : undefined}
                aria-invalid={!!error}
                placeholder='Agent name'
                value={agentName}
                maxLength={40}
                className='h-8 rounded-none border-x-0 border-t-0 bg-transparent px-0 text-lg shadow-none focus-visible:border-primary focus-visible:ring-0 md:text-lg dark:bg-transparent'
                onChange={(event) => {
                  setAgentName(event.target.value)
                  setError('')
                }}
              />
              <Button
                form={nameFormId}
                type='submit'
                size='icon'
                className='size-8'
                aria-label='See plans'
                title='See plans'
                disabled={blocked}
              >
                <ArrowRight aria-hidden />
              </Button>
            </div>
          ),
          message: error && (
            <p
              id={nameErrorId}
              role='alert'
              className='mt-2 text-xs text-destructive'
            >
              {error}
            </p>
          ),
        }
      : undefined

  return (
    <AgentSetup
      step={step}
      title={step === 'Name' ? 'Name your agent' : 'Choose a plan'}
      name={agentName}
      actions={actions}
      editor={editor}
    >
      {!editor && accountPicker}
      {editor ? null : notConnected ? (
        <p className='text-sm text-muted-foreground'>
          You can’t buy a plan here yet.
        </p>
      ) : products.error ? (
        <p className='text-sm text-destructive' role='alert'>
          {products.error instanceof ApiError && products.error.status === 403
            ? 'Only the account owner can buy a plan.'
            : 'Could not load the plans. Try again.'}
        </p>
      ) : (
        <form
          className='flex flex-col gap-4'
          onSubmit={(e) => {
            e.preventDefault()
            if (!blocked && sku) void pay()
          }}
        >
          {products.isPending && (
            <p role='status' className='text-sm text-muted-foreground'>
              Loading plans…
            </p>
          )}
          {products.isSuccess && !list.length && !canResume && (
            <p className='text-sm text-muted-foreground'>No plans yet.</p>
          )}
          <RadioGroup
            aria-label='Plan'
            value={sku}
            onValueChange={setPicked}
            className='min-w-0 gap-0 divide-y'
          >
            {list.map((p) => (
              <div key={p.sku} className='flex flex-col gap-3 py-3 text-sm'>
                <span className='flex items-center gap-2.5'>
                  <RadioGroupItem
                    id={`sku-${p.sku}`}
                    value={p.sku}
                    aria-describedby={`plan-${p.sku}-terms`}
                  />
                  <Label htmlFor={`sku-${p.sku}`}>{p.label}</Label>
                </span>
                <span
                  id={`plan-${p.sku}-terms`}
                  className='flex flex-col gap-3'
                >
                  {p.price_aud_month != null && (
                    <span className='block'>
                      <span className='text-xl font-normal tracking-tight text-strong'>
                        {aud(p.price_aud_month)}
                      </span>
                      <span className='text-muted-foreground'>
                        /mo{p.gst_percent ? ' + GST' : ''}
                      </span>
                    </span>
                  )}{' '}
                  <span className='flex flex-col gap-1.5'>
                    {[
                      p.summary?.replace(/\.$/, ''),
                      p.ai_allowance && 'AI use included',
                      p.cancel_anytime && 'Cancel any time',
                    ]
                      .filter(Boolean)
                      .map((point) => (
                        <span key={String(point)} className='flex gap-2'>
                          <CheckIcon
                            aria-hidden
                            className='mt-0.5 size-4 shrink-0 text-primary'
                          />
                          {point}{' '}
                        </span>
                      ))}
                  </span>{' '}
                  {(gstLine(p) || p.ai_allowance) && (
                    <span className='block text-xs text-muted-foreground'>
                      {gstLine(p)}
                      {p.ai_allowance && ' AI stops at your monthly limit.'}
                    </span>
                  )}
                </span>
              </div>
            ))}
          </RadioGroup>
          {priced && (
            <p className='text-xs text-muted-foreground'>
              By continuing, you agree to the{' '}
              <a
                href={TERMS}
                target='_blank'
                rel='noreferrer'
                className='underline underline-offset-2 hover:text-foreground'
              >
                Terms
              </a>
              .
            </p>
          )}
          {error && (
            <p className='text-sm text-destructive' role='alert'>
              {error}
            </p>
          )}
          <div className='flex flex-wrap items-center gap-3'>
            <Button
              type='button'
              variant='ghost'
              disabled={busy}
              onClick={() => {
                setError('')
                setStep('Name')
              }}
            >
              <ArrowLeft aria-hidden /> Back
            </Button>
            <Button type='submit' disabled={blocked || !sku}>
              Pay with Stripe
              <ArrowRight aria-hidden />
            </Button>
          </div>
          {canResume && (
            <Button
              type='button'
              variant='outline'
              disabled={busy}
              className='self-start'
              onClick={() => void pay(true)}
            >
              Resume checkout
            </Button>
          )}
        </form>
      )}
    </AgentSetup>
  )
}
