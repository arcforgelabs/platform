import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { demo, getJson, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'

type Address = {
  permanentUrl: string
  request: { name: string; url: string | null } | null
}

const path = (box: string) => `/api/claws/${encodeURIComponent(box)}/address`
const key = (box: string) => ['gateway-address', box]

export function useGatewayAddress(box: string, enabled: boolean) {
  return useQuery({
    queryKey: key(box),
    queryFn: () => getJson<Address>(path(box)),
    enabled: enabled && !demo,
    retry: false,
  })
}

export function GatewayAddress({
  box,
  address,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  box: string
  address: Address
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus: (e: Event) => void
}) {
  const [name, setName] = useState('agent-')
  const client = useQueryClient()
  const submit = useMutation({
    mutationFn: () => sendJson<Address>('POST', path(box), { name }),
    onSuccess: (data) => client.setQueryData(key(box), data),
  })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent onCloseAutoFocus={onCloseAutoFocus}>
        <DialogHeader>
          <DialogTitle>Gateway address</DialogTitle>
          <DialogDescription>
            Your old address stays the same.
          </DialogDescription>
        </DialogHeader>
        <p className='text-sm break-all'>
          Permanent address:{' '}
          <a className='underline' href={address.permanentUrl}>
            {address.permanentUrl}
          </a>
        </p>
        {address.request?.url ? (
          <a className='break-all underline' href={address.request.url}>
            {address.request.url}
          </a>
        ) : address.request ? (
          <p role='status' className='text-sm break-all'>
            {address.request.name}.arcforge.space is reserved. Arc Forge must
            check sign-in before you can use it.
          </p>
        ) : (
          <form
            className='grid gap-3'
            onSubmit={(e) => {
              e.preventDefault()
              submit.mutate()
            }}
          >
            <label className='text-sm'>
              Name before .arcforge.space
              <Input
                value={name}
                maxLength={63}
                required
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            {submit.error && (
              <p role='alert' className='text-sm text-destructive'>
                {submit.error.message}
              </p>
            )}
            <Button type='submit' disabled={submit.isPending}>
              Request name
            </Button>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
