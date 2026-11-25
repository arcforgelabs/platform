import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { MailCheck } from 'lucide-react'
import { createAccount, type NewAccount } from '@/lib/accounts-api'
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

// "Add an organisation": step 1 names it, and the Worker makes it empty.
// Step 2 guides the person to its first agent, with a Skip. An empty
// organisation is allowed; a first agent is only the onboarding path
// (Samuel, 24 Nov 2026).
export function AddOrgDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const client = useQueryClient()
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [made, setMade] = useState<NewAccount | null>(null)

  function change(next: boolean) {
    onOpenChange(next)
    if (!next) {
      setName('')
      setError('')
      setMade(null)
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setMade(await createAccount(name))
      await client.invalidateQueries({ queryKey: ['me'] })
    } catch (err) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : 'The organisation was not made. Try again.'
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={change}>
      <DialogContent className='sm:max-w-md'>
        {made ? (
          <>
            <DialogHeader>
              <DialogTitle>{made.name} is ready</DialogTitle>
              <DialogDescription>
                It has no agents yet. Create its first agent now, or skip and do
                it later.
              </DialogDescription>
            </DialogHeader>
            {made.pending && (
              <p className='flex gap-2 rounded-md border bg-muted/40 p-3 text-sm'>
                <MailCheck className='mt-0.5 size-4 shrink-0 text-primary' />
                <span>
                  We sent you an email. Open its link to become the Owner. The
                  organisation shows in this list after that.
                </span>
              </p>
            )}
            <DialogFooter>
              <Button variant='ghost' onClick={() => change(false)}>
                Skip
              </Button>
              <Button asChild>
                <Link to='/create-agent' onClick={() => change(false)}>
                  Create first agent
                </Link>
              </Button>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={submit} className='grid gap-4'>
            <DialogHeader>
              <DialogTitle>Add an organisation</DialogTitle>
              <DialogDescription>
                An organisation has its own agents, people and billing.
              </DialogDescription>
            </DialogHeader>
            <div className='grid gap-2'>
              <Label htmlFor='org-name'>Name</Label>
              <Input
                id='org-name'
                value={name}
                maxLength={60}
                autoFocus
                required
                onChange={(e) => setName(e.target.value)}
                aria-invalid={!!error}
                aria-describedby={error ? 'org-name-error' : undefined}
              />
              {error && (
                <p
                  id='org-name-error'
                  role='alert'
                  className='text-sm text-destructive'
                >
                  {error}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button
                type='button'
                variant='ghost'
                onClick={() => change(false)}
              >
                Cancel
              </Button>
              <Button type='submit' disabled={busy || !name.trim()}>
                {busy ? 'Adding…' : 'Add organisation'}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
