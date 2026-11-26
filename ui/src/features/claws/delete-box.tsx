import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ApiError, type Claw, demo, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

// The fresh sign-in (worker/routes/removals.ts): with no session on the
// step-up app yet, Cloudflare Access answers with a redirect to its sign-in
// page on another origin, so fetch fails with no answer to read. A 401 with
// reason "fresh" means the last sign-in is more than 10 minutes old.
const SIGN_IN_AGAIN = 'sign in again'
const freshHref = (back: string) =>
  `/api/high/ready?to=${encodeURIComponent(back)}`

function useDeleteBox(claw: Claw) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      if (demo) return
      try {
        await sendJson(
          'POST',
          `/api/high/claws/${encodeURIComponent(claw.name)}/removal`,
          { confirm: claw.name }
        )
      } catch (e) {
        // The failed fetch carries nothing to keep.
        // eslint-disable-next-line preserve-caught-error
        if (e instanceof TypeError) throw new Error(SIGN_IN_AGAIN)
        if (e instanceof ApiError && e.status === 401)
          // eslint-disable-next-line preserve-caught-error
          throw new Error(SIGN_IN_AGAIN)
        throw e
      }
    },
    onSuccess: () => {
      toast.success(
        `${claw.label} will be deleted. Its bill stops now and its backups stay 30 days.`
      )
      void client.invalidateQueries({ queryKey: ['removal', claw.name] })
    },
  })
}

// Delete box (Samuel, 5 Nov 2026: a retype confirm like a GitHub repository
// delete, and the delete stops the box's bill). Only the account Owner sees
// it. The red button works only when the typed text is the box ID.
export function DeleteBox({
  claw,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  claw: Claw
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus?: (e: Event) => void
}) {
  const [typed, setTyped] = useState('')
  const del = useDeleteBox(claw)
  const signIn = del.error?.message === SIGN_IN_AGAIN
  const match = typed === claw.name
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          setTyped('')
          del.reset()
        }
        onOpenChange(next)
      }}
    >
      <DialogContent
        className='sm:max-w-md'
        onCloseAutoFocus={onCloseAutoFocus}
      >
        <DialogHeader>
          <DialogTitle>Delete {claw.label}</DialogTitle>
          <DialogDescription>
            This removes the box and stops its bill now.
          </DialogDescription>
        </DialogHeader>
        <div className='grid gap-3 text-sm'>
          <div>
            <p className='font-medium'>What goes</p>
            <p className='text-muted-foreground'>
              The box, its agent and the chat history on the box. Nobody can
              open {claw.url.replace(/^https:\/\//, '').replace(/\/$/, '')}{' '}
              after the delete.
            </p>
          </div>
          <div>
            <p className='font-medium'>What stays</p>
            <p className='text-muted-foreground'>
              The box's backups, for 30 days. We take a last backup first.
              Contact support in that time to bring the box back.
            </p>
          </div>
          <p className='text-muted-foreground'>
            The current month is not refunded.
          </p>
          <div className='grid gap-1.5'>
            <Label htmlFor={`delete-${claw.name}`}>
              Type <span className='font-mono'>{claw.name}</span> to confirm
            </Label>
            <Input
              id={`delete-${claw.name}`}
              autoComplete='off'
              spellCheck={false}
              className='font-mono'
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
            />
          </div>
          {del.error && !signIn && (
            <p role='alert' className='text-destructive'>
              {del.error.message}
            </p>
          )}
          {signIn && (
            <p role='alert'>
              To delete a box, sign in again first.{' '}
              <a
                className='underline'
                href={freshHref(window.location.pathname)}
              >
                Sign in again
              </a>
              , then open this dialog again.
            </p>
          )}
        </div>
        <DialogFooter>
          <Button
            variant='destructive'
            disabled={!match || del.isPending || del.isSuccess}
            onClick={() =>
              del.mutate(undefined, { onSuccess: () => onOpenChange(false) })
            }
          >
            Delete this box
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
