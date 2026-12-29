import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowUpRight, Check, Layers, Loader2, LockKeyhole } from 'lucide-react'
import { getJson, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from '@/components/ui/dialog'

type Pack = { sku: string; label: string; price_cents: number }

export function CreditPacks({ accountId }: { accountId: string }) {
  const [selection, setSelection] = useState<string>()
  const path = '/api/accounts/' + encodeURIComponent(accountId) + '/topups'
  const { data } = useQuery({
    queryKey: ['credit-packs', path],
    queryFn: () => getJson<{ packs: Pack[] }>(path),
    retry: false,
    gcTime: 0,
  })
  const checkout = useMutation({
    retry: false,
    mutationFn: async (sku: string) => {
      const { url } = await sendJson<{ url: string }>('POST', path, { sku })
      const destination = new URL(url)
      if (destination.origin !== 'https://checkout.stripe.com')
        throw new Error('Invalid checkout')
      return destination.href
    },
  })
  if (!data?.packs?.length) return null
  const selected =
    data.packs.find((pack) => pack.sku === selection) ?? data.packs[0]
  const price = (pack: Pack) => 'A$' + (pack.price_cents / 100).toFixed(2)
  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) {
          setSelection(undefined)
          if (!checkout.isPending) checkout.reset()
        }
      }}
    >
      <DialogTrigger asChild>
        <Button size='sm' className='rounded-full'>
          Add credits
        </Button>
      </DialogTrigger>
      <DialogContent className='gap-5 rounded-3xl sm:max-w-[420px]'>
        <DialogHeader className='text-left'>
          <DialogTitle className='text-xl'>Add credits</DialogTitle>
          <DialogDescription>
            One-time top-up for your organisation.
          </DialogDescription>
        </DialogHeader>
        <div className='relative isolate overflow-hidden rounded-2xl border border-primary/20 bg-linear-to-br from-primary/15 via-primary/5 to-card p-5'>
          <div
            aria-hidden='true'
            className='absolute inset-0 -z-10 bg-[radial-gradient(currentColor_1px,transparent_1px)] mask-l-from-0% mask-l-to-80% bg-size-[9px_9px] text-primary/30'
          />
          <Layers
            aria-hidden='true'
            className='absolute end-5 top-5 size-9 text-primary'
            strokeWidth={1.5}
          />
          <p className='text-xs font-medium text-muted-foreground'>
            Prepaid credits
          </p>
          <p className='mt-2 text-4xl font-semibold tracking-tight tabular-nums'>
            {price(selected)}
          </p>
          <p className='mt-3 text-sm text-muted-foreground'>{selected.label}</p>
        </div>
        {data.packs.length > 1 && (
          <div role='group' aria-label='Credit packs' className='grid gap-2'>
            {data.packs.map((pack) => (
              <Button
                key={pack.sku}
                variant='outline'
                aria-pressed={selected.sku === pack.sku}
                className='h-auto justify-start py-3 text-start whitespace-normal aria-pressed:border-primary'
                disabled={checkout.isPending}
                onClick={() => {
                  setSelection(pack.sku)
                  checkout.reset()
                }}
              >
                {selected.sku === pack.sku && (
                  <Check aria-hidden='true' className='text-primary' />
                )}
                {pack.label}
                <span className='ms-auto'>{price(pack)}</span>
              </Button>
            ))}
          </div>
        )}
        <div className='space-y-3'>
          <Button
            className='h-11 w-full rounded-full'
            disabled={checkout.isPending}
            onClick={() =>
              checkout.mutate(selected.sku, {
                onSuccess: (url) => window.location.assign(url),
              })
            }
          >
            {checkout.isPending ? (
              <>
                <Loader2 className='motion-safe:animate-spin' />
                Opening checkout…
              </>
            ) : (
              <>
                Continue to Stripe <ArrowUpRight />
              </>
            )}
          </Button>
          <p className='flex items-center justify-center gap-1.5 text-xs text-muted-foreground'>
            <LockKeyhole className='size-3' />
            Review the total before you pay.
          </p>
        </div>
        {checkout.isError && (
          <p role='alert'>Could not open checkout. Please try again.</p>
        )}
      </DialogContent>
    </Dialog>
  )
}
