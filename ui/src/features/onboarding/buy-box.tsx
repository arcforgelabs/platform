import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { CheckIcon } from 'lucide-react'
import {
  AccountError,
  type Product,
  type SetupProfile,
  startOrder,
  useProducts,
} from '@/lib/accounts-api'
import { ApiError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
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
    ? `${total}/mo with GST in Australia. No GST outside Australia.`
    : `${total}/mo with GST.`
}

const TERMS = 'https://arcforge.au/terms'

// The Owner buys a box for one account. With no account, this is the first
// box, and the person names the account too: the account is made when the
// first payment lands. The buyer can choose the agent's name or let the
// Worker pick one.
export function BuyBox({ account }: { account?: string }) {
  const navigate = useNavigate()
  const products = useProducts(account)
  const [saved] = useState(() => readPurchaseSelection(account))
  const [picked, setPicked] = useState(saved?.sku ?? '')
  const [name, setName] = useState(saved?.accountName ?? '')
  const [agentName, setAgentName] = useState(saved?.agentName ?? '')
  const [templateRef, setTemplateRef] = useState(
    saved?.profile?.template?.ref ?? ''
  )
  const [templateVersion, setTemplateVersion] = useState(
    saved?.profile?.template?.version ?? ''
  )
  const [voice, setVoice] = useState<SetupProfile['voice']>(
    saved?.profile?.voice
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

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
  const hasProfile = list.some((p) => p.sku === sku && p.agent_profile)
  const canResume =
    saved?.sku && products.isSuccess && !list.some((p) => p.sku === saved.sku)
  const notConnected =
    products.error instanceof ApiError && products.error.status === 404

  async function pay(resume = false) {
    setError('')
    setBusy(true)
    try {
      // Store only the purchase intent/UUID, never a Stripe client secret.
      // A lost admission response and a reload reuse this same request.
      const template = templateRef.trim()
        ? { ref: templateRef.trim(), version: templateVersion.trim() }
        : undefined
      const profile = hasProfile
        ? { ...(template && { template }), ...(voice && { voice }) }
        : undefined
      const order =
        resume && saved ? saved : { sku, accountName: name, agentName, profile }
      const chosenName = order.agentName.trim()
      const selection = JSON.stringify([
        account ?? null,
        order.sku,
        account ? null : order.accountName.trim(),
        ...(chosenName || order.profile ? [chosenName] : []),
        ...(order.profile ? [order.profile] : []),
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
            ...(order.profile && { profile: order.profile }),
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

  return (
    <main id='content' className='flex flex-1 justify-center p-4 sm:p-8'>
      <form
        className='flex w-full max-w-sm flex-col gap-4'
        onSubmit={(e) => {
          e.preventDefault()
          void pay()
        }}
      >
        <h1 className='text-xl font-semibold'>Create an agent</h1>
        {notConnected ? (
          <p className='text-sm text-muted-foreground'>
            Buying is not connected yet.
          </p>
        ) : products.error ? (
          <p className='text-sm text-destructive' role='alert'>
            {products.error instanceof ApiError && products.error.status === 403
              ? 'Only the account owner can buy a box.'
              : 'Could not load the plans. Try again.'}
          </p>
        ) : (
          <>
            <fieldset className='flex flex-col gap-3'>
              <legend className='sr-only'>Plan</legend>
              {list.map((p) => (
                <label
                  key={p.sku}
                  className='flex cursor-pointer flex-col gap-3 rounded-lg border p-4 text-sm has-checked:border-primary has-checked:ring-1 has-checked:ring-primary'
                >
                  <span className='flex items-center justify-between gap-3'>
                    <span
                      id={`plan-${p.sku}`}
                      className='text-base font-semibold'
                    >
                      {p.label}
                    </span>
                    <input
                      type='radio'
                      name='sku'
                      value={p.sku}
                      checked={sku === p.sku}
                      onChange={() => setPicked(p.sku)}
                      aria-labelledby={`plan-${p.sku}`}
                      aria-describedby={`plan-${p.sku}-terms`}
                      className='accent-primary'
                    />
                  </span>
                  <span
                    id={`plan-${p.sku}-terms`}
                    className='flex flex-col gap-3'
                  >
                    {p.price_aud_month != null && (
                      <span className='block'>
                        <span className='text-2xl font-semibold tracking-tight'>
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
                        p.ai_allowance && 'Monthly AI allowance included',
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
                        {p.ai_allowance &&
                          ' AI use stops when the allowance is used up.'}
                      </span>
                    )}
                  </span>
                </label>
              ))}
            </fieldset>
            {!account && (
              <div className='flex flex-col gap-2'>
                {/* The business or team, not the person (Samuel, 25 Nov
                    2026): it is the organisation's name everywhere. */}
                <Label htmlFor='account-name'>Organisation name</Label>
                <Input
                  id='account-name'
                  value={name}
                  maxLength={60}
                  required
                  placeholder='Your business or team'
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
            )}
            <div className='flex flex-col gap-2'>
              <Label htmlFor='agent-name'>Agent name (optional)</Label>
              <Input
                id='agent-name'
                value={agentName}
                maxLength={40}
                aria-describedby='agent-name-hint'
                onChange={(e) => setAgentName(e.target.value)}
              />
              <p id='agent-name-hint' className='text-xs text-muted-foreground'>
                Leave blank to get an OpenClaw-themed name.
              </p>
            </div>
            {hasProfile && (
              <fieldset className='grid gap-2'>
                <legend className='text-sm font-medium'>Profile</legend>
                <Label htmlFor='template-ref'>
                  ClawHub template (optional)
                </Label>
                <Input
                  id='template-ref'
                  value={templateRef}
                  maxLength={166}
                  placeholder='@publisher/template'
                  onChange={(e) => setTemplateRef(e.target.value)}
                />
                {templateRef.trim() && (
                  <>
                    <Label htmlFor='template-version'>Template version</Label>
                    <Input
                      id='template-version'
                      value={templateVersion}
                      maxLength={64}
                      required
                      onChange={(e) => setTemplateVersion(e.target.value)}
                    />
                  </>
                )}
                <Label htmlFor='profile-voice'>Spoken voice</Label>
                <select
                  id='profile-voice'
                  className='rounded-md border bg-background p-2'
                  value={voice ?? ''}
                  onChange={(e) =>
                    setVoice(
                      (e.target.value || undefined) as SetupProfile['voice']
                    )
                  }
                >
                  <option value=''>Gateway default</option>
                  <option value='marin'>Warm</option>
                  <option value='cedar'>Steady</option>
                  <option value='coral'>Bright</option>
                  <option value='alloy'>Clear</option>
                </select>
              </fieldset>
            )}
            {error && (
              <p className='text-sm text-destructive' role='alert'>
                {error}
              </p>
            )}
            <Button
              type='submit'
              disabled={busy || !sku || (!account && !name.trim())}
            >
              Continue to payment
            </Button>
            {canResume && (
              <Button
                type='button'
                variant='outline'
                disabled={busy}
                onClick={() => void pay(true)}
              >
                Resume previous checkout
              </Button>
            )}
            {priced && (
              <p className='text-center text-xs text-muted-foreground'>
                Billed monthly. By continuing you agree to the{' '}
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
          </>
        )}
      </form>
    </main>
  )
}
