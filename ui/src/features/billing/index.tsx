import { useState } from 'react'
import { ExternalLink, FileText } from 'lucide-react'
import { toast } from 'sonner'
import { demo } from '@/lib/api'
import {
  type Billing as BillingData,
  type PortalBox,
  openBillingPortal,
  useBilling,
} from '@/lib/console-api'
import { day } from '@/lib/format'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'
import { ModelSettings } from './model-settings'

const soon = () =>
  toast('Billing opens the Stripe customer portal when it is connected.')

export function Billing() {
  const query = useBilling()
  return (
    <Page title='Billing' description='One bill for everything.'>
      <QueryView query={query} what='Billing'>
        {(billing) => <BillingView billing={billing} />}
      </QueryView>
    </Page>
  )
}

// The plan and one button. Invoices and model settings stay closed.
// The button opens the Stripe customer portal: card, invoices and cancel
// (with a reason step). Only an Owner may open it; the Worker checks.
function BillingView({ billing }: { billing: BillingData }) {
  const [boxes, setBoxes] = useState<PortalBox[] | null>(null)
  const [busy, setBusy] = useState(false)
  const manage = async (orderId?: string) => {
    if (demo) return soon()
    setBusy(true)
    try {
      const res = await openBillingPortal(orderId)
      if ('url' in res) window.location.assign(res.url)
      else setBoxes(res.boxes)
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Billing did not open.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card className='max-w-xl'>
      <CardHeader>
        <CardTitle className='text-xl'>{billing.plan}</CardTitle>
        <CardDescription>
          Renews {day(billing.renews)} ·{' '}
          {billing.items.map((it) => it.name).join(', ')}
        </CardDescription>
      </CardHeader>
      <CardContent className='space-y-4'>
        <More label='Invoices'>
          <ul className='divide-y text-sm'>
            {billing.invoices.map((inv) => (
              <li
                key={inv.id}
                className='flex items-center justify-between gap-3 py-1.5'
              >
                <span className='whitespace-nowrap'>{day(inv.date)}</span>
                <span className='min-w-0 flex-1 truncate text-muted-foreground'>
                  {inv.items}
                </span>
                <Button variant='ghost' size='sm' onClick={soon}>
                  <FileText /> PDF
                </Button>
              </li>
            ))}
          </ul>
        </More>
        <More label='Model settings'>
          <ModelSettings />
        </More>
      </CardContent>
      <CardFooter className='flex-col gap-2'>
        {boxes ? (
          boxes.map((b) => (
            <Button
              key={b.order_id}
              className='w-full'
              variant='outline'
              disabled={busy}
              onClick={() => manage(b.order_id)}
            >
              {b.name ?? b.sku} <ExternalLink />
            </Button>
          ))
        ) : (
          <Button className='w-full' disabled={busy} onClick={() => manage()}>
            Manage billing or cancel <ExternalLink />
          </Button>
        )}
      </CardFooter>
    </Card>
  )
}
