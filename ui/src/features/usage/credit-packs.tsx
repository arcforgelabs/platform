import { useMutation, useQuery } from '@tanstack/react-query'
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
  return (
    <Dialog
      onOpenChange={(open) => {
        if (!open) checkout.reset()
      }}
    >
      <DialogTrigger asChild>
        <Button size='sm' className='rounded-full'>
          Add credits
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add credits</DialogTitle>
          <DialogDescription>
            Choose a pack to continue to Stripe Checkout.
          </DialogDescription>
        </DialogHeader>
        {data.packs.map((pack) => (
          <Button
            key={pack.sku}
            className='justify-between'
            variant='outline'
            disabled={checkout.isPending}
            onClick={() =>
              checkout.mutate(pack.sku, {
                onSuccess: (url) => window.location.assign(url),
              })
            }
          >
            <span>{pack.label}</span>
            <span>A${(pack.price_cents / 100).toFixed(2)}</span>
          </Button>
        ))}
        {checkout.isError && (
          <p role='alert'>Could not open checkout. Please try again.</p>
        )}
      </DialogContent>
    </Dialog>
  )
}
